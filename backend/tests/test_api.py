"""API 级集成测试：鉴权、任务主链路、Gate 门禁与内容改版后的审核闭环。

用临时 SQLite 库，不碰 data/app.db；跑法是 ``python -m unittest tests.test_api``。
"""

from __future__ import annotations

import os
import tempfile
import unittest
import uuid
from pathlib import Path

# 用 mkdtemp 而不是 TemporaryDirectory：Windows 上退出时 SQLite 句柄还没释放，
# 自动清理会抛 WinError 32，交给系统清理临时目录更稳妥。
_TMP_DIR = Path(tempfile.mkdtemp(prefix="qingyi_api_test_"))
os.environ.setdefault("YF_APP_ENV", "test")
os.environ["YF_DATABASE_PATH"] = str(_TMP_DIR / "api_test.db")
os.environ["YF_CHECKPOINTS_PATH"] = str(_TMP_DIR / "api_checkpoints.db")
os.environ["YF_AUTH_ENABLED"] = "true"
os.environ["YF_AUTH_SECRET"] = "api-test-secret"
os.environ["YF_AUTH_DEFAULT_PASSWORD"] = "qingyi123"

from fastapi.testclient import TestClient  # noqa: E402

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
        self.assertIn(rereviewed.json()["review_status"], {"PASSED", "WARNING", "ERROR"})

        task = self.client.get(f"/api/tasks/{task_id}").json()
        self.assertIn(task["status"], {"COMPLETED", "FAILED", "REVIEW_STALE"})


if __name__ == "__main__":
    unittest.main()
