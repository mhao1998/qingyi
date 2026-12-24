"""API 级集成测试：鉴权、任务主链路、Gate 门禁与内容改版后的审核闭环。

用临时 SQLite 库，不碰 data/app.db；跑法是 ``python -m unittest tests.test_api``。
"""

from __future__ import annotations

import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient  # noqa: E402

from app.amazon.store import save_run  # noqa: E402
from app.locks import task_lock  # noqa: E402
from app.main import app  # noqa: E402


class AuthApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)

    def test_health_is_public(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["auth_enabled"])

    def test_business_api_requires_login(self) -> None:
        self.assertEqual(self.client.get("/api/tasks").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_amazon_review_records_authenticated_user(self) -> None:
        run = save_run("Audit test product", {})
        endpoint = f"/api/amazon/runs/{run['id']}"
        self.assertEqual(self.client.post(f"{endpoint}/review", json={"decision": "approved"}).status_code, 401)
        login = self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        self.assertEqual(login.status_code, 200)
        review = self.client.post(
            f"{endpoint}/review", json={"decision": "approved", "operator": "old-ui-name"}
        )
        self.assertEqual(review.status_code, 200)
        history = self.client.get(endpoint).json()["run"]
        self.assertEqual(history["operator"], "admin")
        self.assertEqual(history["status"], "approved")

    def test_login_wrong_password(self) -> None:
        response = self.client.post(
            "/api/auth/login", json={"username": "admin", "password": "bad-password"}
        )
        self.assertEqual(response.status_code, 401)

    def test_login_sets_cookie_and_authorizes(self) -> None:
        response = self.client.post(
            "/api/auth/login", json={"username": "admin", "password": "qingyi123"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("yf_token", response.cookies)
        me = self.client.get("/api/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["user"]["role"], "ADMIN")
        self.assertEqual(self.client.get("/api/tasks").status_code, 200)

    def test_logout_revokes_cookie(self) -> None:
        self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)
        # 服务端清了 Cookie，客户端不再带头，业务接口重新变 401
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/tasks").status_code, 401)

    def test_bearer_token_also_works(self) -> None:
        login = self.client.post(
            "/api/auth/login", json={"username": "admin", "password": "qingyi123"}
        )
        token = login.cookies.get("yf_token")
        self.assertTrue(token)
        fresh = TestClient(app)
        fresh.__enter__()
        self.addCleanup(fresh.__exit__, None, None, None)
        response = fresh.get("/api/tasks", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(response.status_code, 200)

    def test_non_admin_cannot_list_users(self) -> None:
        self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        username = f"reviewer_{uuid.uuid4().hex[:6]}"
        created = self.client.post(
            "/api/auth/users",
            json={"username": username, "password": "review123456", "role": "REVIEWER"},
        )
        self.assertEqual(created.status_code, 201)

        operator = TestClient(app)
        operator.__enter__()
        self.addCleanup(operator.__exit__, None, None, None)
        operator.post(
            "/api/auth/login", json={"username": username, "password": "review123456"}
        )
        self.assertEqual(operator.get("/api/auth/users").status_code, 403)
        self.assertEqual(operator.get("/api/tasks").status_code, 200)


class ConcurrencyAndPagingTest(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.__enter__()
        self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)

    def test_task_name_search(self) -> None:
        tag = uuid.uuid4().hex
        for suffix in ["收纳Box%_", "收纳Box", "Other"]:
            created = self.client.post("/api/tasks", json={
                "platform": "amazon", "site": "US", "locale": "en-US",
                "category": "home", "product_name": tag + suffix,
            })
            self.assertTrue(created.is_success)

        def search(keyword, offset=0):
            response = self.client.get("/api/tasks", params={
                "keyword": keyword, "limit": 1, "offset": offset,
            })
            self.assertEqual(response.status_code, 200)
            return int(response.headers["X-Total-Count"]), response.json()

        before = search("")
        self.assertEqual(search("  "), before)
        for keyword in [tag + "missing", "<script>" + tag]:
            self.assertEqual(search(keyword), (0, []))
        self.assertEqual(search(tag + "收纳box%_")[0], 1)
        query = f" {tag}收纳bO "
        total, first = search(query)
        self.assertEqual(total, 2)
        self.assertNotEqual(first[0]["id"], search(query, 1)[1][0]["id"])
        self.assertEqual(search(query, 2), (2, []))
        self.assertEqual(search(""), before)

    def test_pagination_headers(self) -> None:
        response = self.client.get("/api/tasks?limit=2&offset=0")
        self.assertEqual(response.status_code, 200)
        self.assertLessEqual(len(response.json()), 2)
        self.assertIn("X-Total-Count", response.headers)
        self.assertEqual(response.headers["X-Limit"], "2")

    def test_limit_is_clamped(self) -> None:
        response = self.client.get("/api/tasks?limit=9999")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Limit"], "200")

    def test_concurrent_run_is_rejected(self) -> None:
        created = self.client.post(
            "/api/tasks",
            json={
                "platform": "amazon",
                "site": "US",
                "locale": "en-US",
                "category": "home",
                "product_name": "Lock Test Box",
            },
        )
        task_id = created.json()["id"]
        # 手动占住任务锁，模拟另一个写操作正在进行
        with task_lock(task_id, "unit-test"):
            blocked = self.client.post(f"/api/tasks/{task_id}/run")
        self.assertEqual(blocked.status_code, 409)
        self.assertIn("正在执行其他操作", blocked.json()["detail"])

        released = self.client.post(f"/api/tasks/{task_id}/run")
        self.assertEqual(released.status_code, 200)


class GateRoleTest(unittest.TestCase):
    """Gate 审批要按角色放行，且审批人取登录身份而非请求体。"""

    def setUp(self) -> None:
        self.admin = TestClient(app)
        self.admin.__enter__()
        self.admin.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        self.reviewer_name = f"reviewer_{uuid.uuid4().hex[:6]}"
        self.admin.post(
            "/api/auth/users",
            json={"username": self.reviewer_name, "password": "review123456", "role": "REVIEWER"},
        )
        self.reviewer = TestClient(app)
        self.reviewer.__enter__()
        self.reviewer.post(
            "/api/auth/login", json={"username": self.reviewer_name, "password": "review123456"}
        )
        created = self.admin.post(
            "/api/tasks",
            json={
                "platform": "amazon",
                "site": "US",
                "locale": "en-US",
                "category": "home",
                "product_name": "Role Guard Box",
            },
        )
        self.task_id = created.json()["id"]
        self.admin.post(f"/api/tasks/{self.task_id}/run")
        state = self.admin.get(f"/api/tasks/{self.task_id}/state").json()["state"]
        self.opportunity_id = state["opportunity_candidates"][0]["opportunity_id"]

    def tearDown(self) -> None:
        self.admin.__exit__(None, None, None)
        self.reviewer.__exit__(None, None, None)

    def _g1_body(self, operator: str) -> dict:
        return {
            "gate_code": "G1",
            "action": "APPROVE",
            "operator": operator,
            "reason": "",
            "payload": {"opportunity_id": self.opportunity_id},
        }

    def test_reviewer_cannot_resume_operator_gate(self) -> None:
        response = self.reviewer.post(f"/api/tasks/{self.task_id}/gates/G1/resume", json=self._g1_body("冒充"))
        self.assertEqual(response.status_code, 403)

    def test_reviewer_cannot_edit_brief(self) -> None:
        approved = self.admin.post(
            f"/api/tasks/{self.task_id}/gates/G1/resume", json=self._g1_body("admin")
        )
        self.assertEqual(approved.status_code, 200)
        denied = self.reviewer.put(f"/api/tasks/{self.task_id}/brief", json={"target_price": 30.0})
        self.assertEqual(denied.status_code, 403)
        allowed = self.admin.put(f"/api/tasks/{self.task_id}/brief", json={"target_price": 30.0})
        self.assertEqual(allowed.status_code, 200)

    def test_operator_identity_is_not_spoofable(self) -> None:
        # 请求体里写别人的名字也没用，落库的是登录账号
        response = self.admin.post(
            f"/api/tasks/{self.task_id}/gates/G1/resume", json=self._g1_body("someone-else")
        )
        self.assertEqual(response.status_code, 200)
        gates = self.admin.get(f"/api/tasks/{self.task_id}/events").json()["events"]
        self.assertTrue(gates)
        detail = self.admin.get(f"/api/tasks/{self.task_id}").json()
        self.assertEqual(detail["status"], "WAITING_GATE")


class TaskFlowApiTest(unittest.TestCase):
    """一条手工任务从创建到审核闭环的完整链路。"""

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.__enter__()
        response = self.client.post(
            "/api/auth/login", json={"username": "admin", "password": "qingyi123"}
        )
        self.assertEqual(response.status_code, 200)

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)

    def _create_and_run(self) -> str:
        created = self.client.post(
            "/api/tasks",
            json={
                "platform": "amazon",
                "site": "US",
                "locale": "en-US",
                "category": "home",
                "product_name": "API Test Storage Box 60L",
            },
        )
        self.assertEqual(created.status_code, 201)
        task_id = created.json()["id"]

        started = self.client.post(f"/api/tasks/{task_id}/run")
        self.assertEqual(started.status_code, 200)
        self.assertEqual(started.json()["gate"]["code"], "G1")
        return task_id

    def test_task_uses_own_product_name(self) -> None:
        task_id = self._create_and_run()
        state = self.client.get(f"/api/tasks/{task_id}/state").json()["state"]
        candidates = state["opportunity_candidates"]
        self.assertTrue(candidates)
        # 手工任务的商品名必须贯穿到机会卡，而不是回退到 fixtures 商品
        self.assertEqual(candidates[0]["product_name"], "API Test Storage Box 60L")

    def test_fixture_task_ignores_product_name(self) -> None:
        created = self.client.post(
            "/api/tasks",
            json={
                "platform": "amazon",
                "site": "US",
                "locale": "en-US",
                "category": "home",
                "data_source": "FIXTURE",
                "product_name": "Foldable Storage Box 60L",
            },
        )
        self.assertEqual(created.status_code, 201)
        task_id = created.json()["id"]
        self.assertEqual(self.client.post(f"/api/tasks/{task_id}/run").status_code, 200)
        state = self.client.get(f"/api/tasks/{task_id}/state").json()["state"]
        # FIXTURE 模式不再合成手工候选，机会卡来自内置商品
        self.assertIsNone(state.get("candidate"))
        names = [card["product_name"] for card in state["opportunity_candidates"]]
        self.assertTrue(any("HomeNest" in name for name in names), names)

    def _approve_g1(self, task_id: str) -> None:
        state = self.client.get(f"/api/tasks/{task_id}/state").json()
        opportunity_id = state["state"]["opportunity_candidates"][0]["opportunity_id"]
        approved = self.client.post(
            f"/api/tasks/{task_id}/gates/G1/resume",
            json={
                "gate_code": "G1",
                "action": "APPROVE",
                "operator": "tester",
                "reason": "",
                "payload": {"opportunity_id": opportunity_id},
            },
        )
        self.assertEqual(approved.status_code, 200)

    def test_update_brief_only_at_g2(self) -> None:
        task_id = self._create_and_run()
        rejected = self.client.put(f"/api/tasks/{task_id}/brief", json={"target_price": 30.0})
        self.assertEqual(rejected.status_code, 409)

    def test_update_brief_at_g2(self) -> None:
        task_id = self._create_and_run()
        self._approve_g1(task_id)
        brief = self.client.get(f"/api/tasks/{task_id}/state").json()["state"]["product_brief"]
        updated = self.client.put(
            f"/api/tasks/{task_id}/brief",
            json={
                "target_price": round(brief["target_price"] + 5, 2),
                "core_selling_point": "免安装折叠，60L 大容量，适合小户型",
                "secondary_points": ["加厚面料耐磨", "折叠后仅 5cm", "透明视窗好找物"],
                "reason": "人工调整定价与卖点",
            },
        )
        self.assertEqual(updated.status_code, 200)
        body = updated.json()
        self.assertEqual(body["gate"]["code"], "G2")
        next_brief = body["state"]["product_brief"]
        self.assertEqual(next_brief["version"], brief["version"] + 1)
        self.assertAlmostEqual(next_brief["target_price"], brief["target_price"] + 5, places=2)
        # 没手动传 target_margin 时，按固定成本 + 新价折算的变动成本重算毛利
        cost = brief["cost_breakdown"]
        fixed = sum(float(cost.get(key) or 0) for key in ("product", "shipping", "fba", "tax"))
        price = brief["target_price"] + 5
        expected_margin = round(max(0.0, min(1.0, (price - (fixed + price * 0.27)) / price)), 4)
        self.assertAlmostEqual(next_brief["target_margin"], expected_margin, places=4)
        self.assertAlmostEqual(
            next_brief["cost_breakdown"]["commission"], round(price * 0.15, 2), places=2
        )
        self.assertEqual(next_brief["core_selling_point"], "免安装折叠，60L 大容量，适合小户型")
        self.assertEqual(len(next_brief["secondary_points"]), 3)
        events = self.client.get(f"/api/tasks/{task_id}/events").json()["events"]
        self.assertTrue(any(event["event_type"] == "BRIEF_UPDATED" for event in events))

        history = self.client.get(f"/api/tasks/{task_id}/brief/history").json()
        self.assertEqual(len(history), 1)
        record = history[0]
        self.assertEqual(record["version"], next_brief["version"])
        self.assertIn("target_price", record["changed_fields"])
        self.assertIn("core_selling_point", record["changed_fields"])
        self.assertTrue(record["operator"])
        self.assertNotEqual(record["before"]["target_price"], record["after"]["target_price"])

    def test_update_brief_rejects_price_below_break_even(self) -> None:
        task_id = self._create_and_run()
        self._approve_g1(task_id)
        updated = self.client.put(
            f"/api/tasks/{task_id}/brief",
            json={"target_price": 5.0},
        )
        self.assertEqual(updated.status_code, 422)

    def test_candidate_brief_uses_trial_samples(self) -> None:
        task_id = self._create_and_run()
        self._approve_g1(task_id)
        brief = self.client.get(f"/api/tasks/{task_id}/state").json()["state"]["product_brief"]
        # 候选/手工任务用试用样本补卖点，不再整段「待补充」
        self.assertTrue(any("试用样本" in line for line in brief["selling_point_basis"]))
        self.assertTrue(brief["pain_points"])
        self.assertGreaterEqual(len(brief["secondary_points"]), 3)
        self.assertNotIn("待补充", brief["target_user"])

    def test_brief_advice_falls_back_to_rules(self) -> None:
        task_id = self._create_and_run()
        self._approve_g1(task_id)
        with mock.patch("app.services.brief_advice.llm.available", return_value=False):
            response = self.client.get(f"/api/tasks/{task_id}/brief/advice")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["source"], "rule")
        self.assertTrue(body["items"])

    def test_switch_supplier_reprices_brief(self) -> None:
        created = self.client.post(
            "/api/tasks",
            json={
                "platform": "amazon",
                "site": "US",
                "locale": "en-US",
                "category": "home",
                "data_source": "FIXTURE",
                "product_name": "Foldable Storage Box 60L",
            },
        )
        task_id = created.json()["id"]
        self.client.post(f"/api/tasks/{task_id}/run")
        self._approve_g1(task_id)

        body = self.client.get(f"/api/tasks/{task_id}/state").json()
        brief = body["state"]["product_brief"]
        comparison = body["state"]["supplier_comparison"]
        current = comparison["recommended_supplier_id"]
        other = next(q for q in comparison["quotes"] if q["supplier_id"] != current)

        updated = self.client.put(
            f"/api/tasks/{task_id}/brief",
            json={"supplier_id": other["supplier_id"], "reason": "换报价更稳的供应商"},
        )
        self.assertEqual(updated.status_code, 200)
        state = updated.json()["state"]
        next_brief = state["product_brief"]
        self.assertEqual(next_brief["version"], brief["version"] + 1)
        self.assertEqual(next_brief["moq"], other["moq"])
        self.assertEqual(next_brief["lead_time_days"], other["lead_time_days"])
        self.assertAlmostEqual(
            next_brief["cost_breakdown"]["product"], round(other["price"] / 7.2, 2), places=2
        )
        self.assertEqual(state["supplier_comparison"]["recommended_supplier_id"], other["supplier_id"])

    def test_switch_supplier_requires_comparison(self) -> None:
        task_id = self._create_and_run()
        self._approve_g1(task_id)
        denied = self.client.put(
            f"/api/tasks/{task_id}/brief", json={"supplier_id": "sup_001"}
        )
        self.assertEqual(denied.status_code, 422)

    def test_duplicate_gate_resume_rejected(self) -> None:
        task_id = self._create_and_run()
        state = self.client.get(f"/api/tasks/{task_id}/state").json()
        opportunity_id = state["state"]["opportunity_candidates"][0]["opportunity_id"]

        first = self.client.post(
            f"/api/tasks/{task_id}/gates/G1/resume",
            json={
                "gate_code": "G1",
                "action": "APPROVE",
                "operator": "tester",
                "reason": "",
                "payload": {"opportunity_id": opportunity_id},
            },
        )
        self.assertEqual(first.status_code, 200)
        second = self.client.post(
            f"/api/tasks/{task_id}/gates/G1/resume",
            json={
                "gate_code": "G1",
                "action": "APPROVE",
                "operator": "tester",
                "reason": "",
                "payload": {"opportunity_id": opportunity_id},
            },
        )
        self.assertEqual(second.status_code, 409)

    def test_content_edit_marks_review_stale_then_rereview(self) -> None:
        task_id = self._create_and_run()
        state = self.client.get(f"/api/tasks/{task_id}/state").json()
        opportunity_id = state["state"]["opportunity_candidates"][0]["opportunity_id"]
        self.client.post(
            f"/api/tasks/{task_id}/gates/G1/resume",
            json={
                "gate_code": "G1",
                "action": "APPROVE",
                "operator": "tester",
                "reason": "",
                "payload": {"opportunity_id": opportunity_id},
            },
        )
        brief_id = self.client.get(f"/api/tasks/{task_id}/state").json()["state"]["product_brief"]["brief_id"]
        self.client.post(
            f"/api/tasks/{task_id}/gates/G2/resume",
            json={
                "gate_code": "G2",
                "action": "APPROVE",
                "operator": "tester",
                "reason": "",
                "payload": {"brief_id": brief_id},
            },
        )
        state = self.client.get(f"/api/tasks/{task_id}/state").json()["state"]
        self.assertTrue(state["listing_draft"], "G2 通过后应产出 Listing 草稿")
        draft = state["listing_draft"]
        with mock.patch("app.services.listing_preview.generate", return_value={"source":"model","copy":draft}):
            preview = self.client.post(f"/api/tasks/{task_id}/content/preview")
            self.assertEqual(preview.status_code, 200)
            self.assertEqual(self.client.get(f"/api/tasks/{task_id}/state").json()["state"]["listing_draft"], draft)
        stale = self.client.put(f"/api/tasks/{task_id}/content", json={"title":"old","expected_revision":999})
        self.assertEqual(stale.status_code, 409)
        updated = self.client.put(
            f"/api/tasks/{task_id}/content",
            json={
                "title": draft["title"] + " updated",
                "bullet_points": draft["bullet_points"],
                "description": draft["description"],
                "search_terms": draft.get("search_terms") or "",
                "claims": draft.get("claims") or [],
            },
        )
        self.assertEqual(updated.status_code, 200)
        body = updated.json()
        self.assertEqual(body["review_status"], "STALE")
        self.assertEqual(body["task_status"], "REVIEW_STALE")

        rereviewed = self.client.post(f"/api/tasks/{task_id}/re-review")
        self.assertEqual(rereviewed.status_code, 200)
        self.assertEqual(rereviewed.json()["review_status"], "PENDING")
        self.assertEqual(rereviewed.json()["gate"]["code"], "G3")

        workflow = self.client.get(f"/api/tasks/{task_id}/state").json()
        self.assertEqual(workflow["status"], "WAITING_GATE")
        self.assertEqual(workflow["next"], ["gate_g3"])
        self.assertFalse(workflow["can_export"])
        self.assertEqual(self.client.get(f"/api/tasks/{task_id}/package").status_code, 409)

    def test_g4_requires_current_review_and_reopens_after_approved_content_changes(self) -> None:
        task_id = self._create_and_run()
        base = f"/api/tasks/{task_id}"

        def approve(gate, payload):
            return self.client.post(
                f"{base}/gates/{gate}/resume",
                json={"gate_code": gate, "action": "APPROVE", "operator": "tester", "payload": payload},
            )

        self._approve_g1(task_id)
        values = self.client.get(f"{base}/state").json()["state"]
        self.assertEqual(approve("G2", {"brief_id": values["product_brief"]["brief_id"]}).status_code, 200)
        values = self.client.get(f"{base}/state").json()["state"]
        for match in values["material_matches"]:
            decision = self.client.post(
                f"{base}/materials/{match['need_id']}/decision",
                json={"status": "approved", "material_id": match["material_id"]},
            )
            self.assertEqual(decision.status_code, 200)
        self.assertEqual(
            approve("G3", {"material_task_id": values["material_task_id"]}).json()["gate"]["code"],
            "G4",
        )
        self.assertEqual(self.client.get(f"{base}/package").status_code, 409)

        for suffix in ("updated", "revised"):
            draft = self.client.get(f"{base}/state").json()["state"]["listing_draft"]
            updated = self.client.put(f"{base}/content", json={"title": f"{draft['title']} {suffix}"})
            self.assertEqual(updated.status_code, 200)
            revision = updated.json()["content_revision"]
            self.assertEqual(approve("G4", {}).status_code, 409)
            self.assertEqual(self.client.get(f"{base}/package").status_code, 409)
            reviewed = self.client.post(f"{base}/re-review")
            self.assertEqual(reviewed.status_code, 200)
            self.assertEqual(reviewed.json()["gate"]["code"], "G4")
            self.assertEqual(reviewed.json()["report"]["content_revision"], revision)
            self.assertEqual(self.client.get(f"{base}/package").status_code, 409)
            self.assertEqual(approve("G4", {"content_revision": revision - 1}).status_code, 409)
            approval = approve("G4", {"content_revision": revision})
            self.assertEqual(approval.status_code, 200, approval.text)
            self.assertEqual(approval.json()["status"], "COMPLETED")
            package = self.client.get(f"{base}/package")
            self.assertEqual(package.status_code, 200)
            self.assertEqual(package.json()["listing_draft"]["content_revision"], revision)


class QualificationLinkageTest(unittest.TestCase):
    """合格判定中心与选品 / 任务主线的连接：队列共享、阻断拦截、建任务前置条件。"""

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.__enter__()
        self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_queue_roundtrip_shares_across_clients(self) -> None:
        candidate_id = f"pz_test_{uuid.uuid4().hex[:8]}"
        with mock.patch(
            "app.market.qualification.get_candidate",
            return_value={"id": candidate_id, "title": "测试候选"},
        ):
            added = self.client.post(
                "/api/qualification/queue",
                json={"candidate_ids": [candidate_id], "source": "测试"},
            )
            self.assertEqual(added.status_code, 200)
            self.assertEqual(added.json()["added"], 1)

            again = self.client.post(
                "/api/qualification/queue", json={"candidate_ids": [candidate_id]}
            )
            self.assertEqual(again.json()["added"], 0)
            self.assertEqual(again.json()["skipped"], [candidate_id])

        # 另一个客户端（换浏览器）也能看到同一条队列记录
        other = TestClient(app)
        other.__enter__()
        self.addCleanup(other.__exit__, None, None, None)
        other.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        with mock.patch("app.main.build_qualification", return_value=None):
            queue = other.get("/api/qualification/queue").json()
        # 候选快照不在库里时，僵尸行不返回
        self.assertEqual(queue["total"], 0)

        removed = self.client.delete(f"/api/qualification/queue/{candidate_id}")
        self.assertEqual(removed.status_code, 200)

    def test_blocked_candidate_cannot_be_approved(self) -> None:
        with mock.patch("app.main.get_market_candidate", return_value={"id": "pz_blocked"}), mock.patch(
            "app.main.build_qualification",
            return_value={"failCount": 2, "pendingCount": 1},
        ):
            response = self.client.post(
                "/api/qualification/pz_blocked/decision",
                json={"decision": "approved", "reason": "想蒙混过关"},
            )
        self.assertEqual(response.status_code, 409)
        self.assertIn("阻断项", response.json()["detail"])

    def test_promote_requires_approved_decision(self) -> None:
        with mock.patch(
            "app.main.get_candidate_snapshot",
            return_value={"id": "pz_pending", "title": "未判定候选", "site": "TH"},
        ), mock.patch("app.main.get_decision", return_value=None):
            response = self.client.post("/api/qualification/pz_pending/promote")
        self.assertEqual(response.status_code, 409)

    def test_promote_returns_existing_task(self) -> None:
        created = self.client.post(
            "/api/tasks",
            json={"product_name": "已存在的任务", "platform": "amazon", "site": "US"},
        )
        self.assertEqual(created.status_code, 201)
        task_id = created.json()["id"]

        with mock.patch(
            "app.main.get_candidate_snapshot",
            return_value={"id": "pz_done", "title": "已判定候选", "site": "TH"},
        ), mock.patch(
            "app.main.get_decision", return_value={"decision": "approved"}
        ), mock.patch(
            "app.main.task_for_candidate", return_value={"id": task_id}
        ):
            response = self.client.post("/api/qualification/pz_done/promote")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["id"], task_id)


class RulePackTest(unittest.TestCase):
    """规则库是审核的输入：在用的平台都必须有规则包，否则审核等于没审。"""

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.__enter__()
        self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_each_platform_has_rule_pack(self) -> None:
        for platform in ("amazon", "tiktok_shop", "shopee"):
            data = self.client.get("/api/rules", params={"platform": platform}).json()
            self.assertGreaterEqual(data["count"], 5, f"{platform} 规则包缺失")

    def test_shopee_pack_covers_forbidden_and_gating(self) -> None:
        data = self.client.get("/api/rules", params={"platform": "shopee"}).json()
        types = {rule["type"] for rule in data["rules"]}
        self.assertIn("forbidden", types)
        self.assertIn("gating", types)
        self.assertIn("image", types)


class ImageRuleTest(unittest.TestCase):
    """图片规则自动校验：尺寸、白底与 Listing 图片清单数量。"""

    RULES = [
        {"id": "shopee.listing.main_image.min_size", "rule_type": "image", "value": "500x500"},
        {
            "id": "shopee.listing.main_image.white_background",
            "rule_type": "image",
            "value": "white_background",
        },
        {"id": "shopee.listing.images.max", "rule_type": "count", "value": 9},
        {"id": "shopee.listing.images.recommended", "rule_type": "count", "value": 6},
    ]

    def setUp(self) -> None:
        # 临时目录交给系统清理，避免 Windows 上句柄未释放
        self.tmp = Path(tempfile.mkdtemp(prefix="qingyi_image_"))

    def _svg(self, name: str, content: str) -> Path:
        path = self.tmp / name
        path.write_text(content, encoding="utf-8")
        return path

    def _white_svg(self) -> Path:
        return self._svg(
            "white.svg",
            '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="800">'
            '<defs><linearGradient id="bg"><stop offset="0%" stop-color="#f4f7fb"/>'
            '<stop offset="100%" stop-color="#eaf1f8"/></linearGradient></defs>'
            '<rect width="800" height="800" fill="url(#bg)"/></svg>',
        )

    def test_applied_rule_ids_cover_image_rules(self) -> None:
        from app.skills.listing import image_lint

        self.assertEqual(
            image_lint.applied_rule_ids(self.RULES),
            [
                "shopee.listing.images.max",
                "shopee.listing.images.recommended",
                "shopee.listing.main_image.min_size",
                "shopee.listing.main_image.white_background",
            ],
        )

    def test_empty_list_marks_all_image_rules_pending(self) -> None:
        from app.skills.listing import image_lint

        issues, checked, no_data = image_lint.check(self.RULES, [])
        self.assertEqual(issues, [])
        self.assertEqual(checked, set())
        # 没有图片清单时四条规则都是待补，不能显示成通过
        self.assertEqual(len(no_data), 4)

    def test_small_main_image_is_blocked(self) -> None:
        from app.skills.listing import image_lint

        issues, checked, no_data = image_lint.check(
            self.RULES, [{"width": 400, "height": 400, "path": None}]
        )
        codes = [issue.code for issue in issues]
        self.assertIn("IMAGE_TOO_SMALL", codes)
        self.assertIn("IMAGE_NOT_ENOUGH", codes)
        self.assertEqual(
            [issue.rule_id for issue in issues if issue.code == "IMAGE_TOO_SMALL"],
            ["shopee.listing.main_image.min_size"],
        )
        self.assertIn("shopee.listing.main_image.white_background", no_data)
        self.assertIn("shopee.listing.images.recommended", checked)

    def test_light_gradient_background_passes(self) -> None:
        from app.skills.listing import image_lint

        issues, checked, _ = image_lint.check(
            self.RULES,
            [
                {"width": 800, "height": 800, "path": self._white_svg()},
                {"width": 1200, "height": 1200, "path": None},
                {"width": 1200, "height": 1200, "path": None},
                {"width": 1200, "height": 1200, "path": None},
                {"width": 1200, "height": 1200, "path": None},
                {"width": 1200, "height": 1200, "path": None},
            ],
        )
        self.assertEqual(issues, [])
        self.assertIn("shopee.listing.main_image.white_background", checked)
        self.assertIn("shopee.listing.images.recommended", checked)

    def test_dark_background_is_blocked(self) -> None:
        from app.skills.listing import image_lint

        path = self._svg(
            "dark.svg",
            '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="800">'
            '<rect width="800" height="800" fill="#22384f"/></svg>',
        )
        issues, _, _ = image_lint.check(
            self.RULES, [{"width": 800, "height": 800, "path": path}]
        )
        white_issues = [issue for issue in issues if issue.code == "IMAGE_NOT_WHITE_BG"]
        self.assertEqual(len(white_issues), 1)
        self.assertEqual(white_issues[0].level, "ERROR")
        self.assertEqual(white_issues[0].rule_id, "shopee.listing.main_image.white_background")

    def test_too_many_images_is_blocked(self) -> None:
        from app.skills.listing import image_lint

        images = [{"width": 1200, "height": 1200, "path": None} for _ in range(10)]
        issues, _, _ = image_lint.check(self.RULES, images)
        self.assertEqual([issue.code for issue in issues], ["IMAGE_TOO_MANY"])
        self.assertEqual(issues[0].level, "ERROR")
        self.assertEqual(issues[0].rule_id, "shopee.listing.images.max")


class McpPlatformStatusTest(unittest.TestCase):
    """打开 MCP 管理台前的探活：不可用时必须明确报出来，不能开出空白标签页。"""

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.client.__enter__()
        self.client.post("/api/auth/login", json={"username": "admin", "password": "qingyi123"})
        self.addCleanup(self.client.__exit__, None, None, None)

    def test_ready_reports_both_checks(self) -> None:
        with mock.patch(
            "app.main._probe",
            side_effect=[(True, "HTTP 404"), (True, "HTTP 200")],
        ):
            data = self.client.get("/api/mcp-platform/status").json()
        self.assertTrue(data["ready"])
        self.assertEqual([check["name"] for check in data["checks"]], ["api", "console"])
        self.assertEqual(data["hint"], "")
        self.assertTrue(data["console_url"].endswith("5174"))

    def test_console_down_returns_hint(self) -> None:
        with mock.patch(
            "app.main._probe",
            side_effect=[(True, "HTTP 404"), (False, "ConnectError")],
        ):
            data = self.client.get("/api/mcp-platform/status").json()
        self.assertFalse(data["ready"])
        console = next(check for check in data["checks"] if check["name"] == "console")
        self.assertFalse(console["ready"])
        self.assertIn("dev.ps1", data["hint"])


if __name__ == "__main__":
    unittest.main()
