"""Gate 建议的单元测试：G1 选机会、G3 素材阻塞、G4 审核阻塞、模型合并与回退。"""

from __future__ import annotations

import unittest
from unittest import mock

from app.services import gate_advice

STATE_G1 = {
    "opportunity_candidates": [
        {"opportunity_id": "o1", "product_name": "A", "score": {"overall": 7.2}, "recommended_action": "WATCH", "price_band": "$20-$30", "risks": ["r1"]},
        {"opportunity_id": "o2", "product_name": "B", "score": {"overall": 8.3}, "recommended_action": "GO", "price_band": "$30-$40", "risks": []},
    ]
}


class RuleAdviceTest(unittest.TestCase):
    """规则建议用例：统一关掉模型，保证可重复。"""

    def setUp(self) -> None:
        gate_advice._CACHE.clear()
        patcher = mock.patch.object(gate_advice.llm, "available", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(gate_advice._CACHE.clear)

    def test_g1_推荐综合分最高的机会并带_apply(self) -> None:
        result = gate_advice.advise(STATE_G1, "G1")
        pick = result["items"][0]
        self.assertIn("B", pick["title"])
        self.assertEqual(pick["apply"]["opportunity_id"], "o2")

    def test_g1_非_GO_给出警告(self) -> None:
        state = {
            "opportunity_candidates": [
                {"opportunity_id": "o1", "product_name": "A", "score": {"overall": 6.0}, "recommended_action": "WATCH", "risks": []}
            ]
        }
        codes = [item["code"] for item in gate_advice.advise(state, "G1")["items"]]
        self.assertIn("not_go", codes)

    def test_g3_未确认与兜底都提示(self) -> None:
        state = {"material_matches": [{"need_id": "need_hero", "status": "FALLBACK"}]}
        result = gate_advice.advise(state, "G3", pending_needs=["need_hero"])
        codes = [item["code"] for item in result["items"]]
        self.assertIn("pending_needs", codes)
        self.assertIn("fallback_assets", codes)

    def test_g3_全部就绪时给出可推进(self) -> None:
        state = {"material_matches": [{"need_id": "need_hero", "status": "MATCHED"}]}
        result = gate_advice.advise(state, "G3", pending_needs=[])
        self.assertEqual(result["items"][0]["code"], "ready")

    def test_g4_有_ERROR_时阻断(self) -> None:
        state = {
            "compliance_report": {"status": "ERROR"},
            "review_issues": [
                {"level": "ERROR", "issue_type": "FORBIDDEN_WORD", "target_field": "title", "message": "best 不允许"}
            ],
        }
        result = gate_advice.advise(state, "G4", open_errors=1)
        item = result["items"][0]
        self.assertEqual(item["code"], "open_errors")
        self.assertIn("best 不允许", item["detail"])

    def test_g4_通过时给出可放行(self) -> None:
        state = {"compliance_report": {"status": "PASSED", "warning_count": 2}, "review_issues": []}
        result = gate_advice.advise(state, "G4", open_errors=0)
        self.assertEqual(result["items"][0]["code"], "ready")

    def test_g4_模型升级人工时提示(self) -> None:
        state = {
            "compliance_report": {"status": "ERROR", "escalation_reason": "IP 风险需人工判断"},
            "review_issues": [],
            "review_escalated": True,
        }
        result = gate_advice.advise(state, "G4", open_errors=0)
        codes = [item["code"] for item in result["items"]]
        self.assertIn("review_escalated", codes)
        item = next(row for row in result["items"] if row["code"] == "review_escalated")
        self.assertIn("IP 风险", item["detail"])

    def test_其它_gate_不产出建议(self) -> None:
        self.assertEqual(gate_advice.advise({}, "G2")["items"], [])


class LlmGateAdviceTest(unittest.TestCase):
    def setUp(self) -> None:
        gate_advice._CACHE.clear()
        self.addCleanup(gate_advice._CACHE.clear)

    def test_模型不可用时回退规则且不带模型名(self) -> None:
        with mock.patch.object(gate_advice.llm, "available", return_value=False):
            result = gate_advice.advise(STATE_G1, "G1")
        self.assertEqual(result["source"], "rule")
        self.assertIsNone(result["model"])
        self.assertTrue(result["items"])

    def test_模型条目与规则合并且保留采用按钮(self) -> None:
        generated = [
            {
                "code": "risk_note",
                "level": "warning",
                "title": "候选风险偏高",
                "detail": "建议先小批量试单再放量。",
                "evidence": ["risks"],
            }
        ]
        with mock.patch.object(gate_advice.llm, "available", return_value=True), mock.patch.object(
            gate_advice, "_llm_items", return_value=generated
        ):
            result = gate_advice.advise(STATE_G1, "G1")
        self.assertEqual(result["source"], "llm")
        self.assertEqual(result["items"][0]["code"], "pick_opportunity")
        self.assertEqual(result["items"][0]["apply"]["opportunity_id"], "o2")
        self.assertIn("risk_note", [item["code"] for item in result["items"]])

    def test_g3_阻塞项排在模型建议之前且不被覆盖(self) -> None:
        generated = [
            {
                "code": "scene_ok",
                "level": "info",
                "title": "场景图可用",
                "detail": "精排分数达标，可直接使用。",
                "evidence": ["material_matches"],
            }
        ]
        state = {"material_matches": [{"need_id": "need_scene", "status": "FALLBACK"}]}
        with mock.patch.object(gate_advice.llm, "available", return_value=True), mock.patch.object(
            gate_advice, "_llm_items", return_value=generated
        ):
            result = gate_advice.advise(state, "G3", pending_needs=["need_scene"])
        codes = [item["code"] for item in result["items"]]
        self.assertEqual(codes[:2], ["pending_needs", "fallback_assets"])
        self.assertIn("scene_ok", codes)

    def test_模型输出不合法时回退(self) -> None:
        with mock.patch.object(gate_advice.llm, "available", return_value=True), mock.patch.object(
            gate_advice, "_llm_items", return_value=[]
        ):
            result = gate_advice.advise(STATE_G1, "G1")
        self.assertEqual(result["source"], "rule")
        self.assertEqual(result["fallback"], "llm_invalid")

    def test_模型异常时回退(self) -> None:
        with mock.patch.object(gate_advice.llm, "available", return_value=True), mock.patch.object(
            gate_advice, "_llm_items", side_effect=TimeoutError("timeout")
        ):
            result = gate_advice.advise(STATE_G1, "G1")
        self.assertEqual(result["source"], "rule")
        self.assertEqual(result["fallback"], "llm_error")

    def test_证据字段不在白名单时被丢弃(self) -> None:
        text = '{"items":[{"code":"x","level":"info","title":"t","detail":"d","evidence":["made_up"]}]}'
        self.assertEqual(gate_advice._parse_items(text, {"material_matches"}), [])

    def test_缓存命中后不再调用模型(self) -> None:
        generated = [
            {"code": "ok", "level": "info", "title": "可放行", "detail": "素材齐全。", "evidence": ["material_matches"]}
        ]
        state = {"material_matches": [{"need_id": "need_hero", "status": "MATCHED"}]}
        with mock.patch.object(gate_advice.llm, "available", return_value=True), mock.patch.object(
            gate_advice, "_llm_items", return_value=generated
        ) as mocked:
            gate_advice.advise(state, "G3", cache_key="task:g3")
            gate_advice.advise(state, "G3", cache_key="task:g3")
        self.assertEqual(mocked.call_count, 1)

    def test_G2_不产出建议也不调用模型(self) -> None:
        with mock.patch.object(gate_advice.llm, "available", return_value=True) as available:
            result = gate_advice.advise({}, "G2")
        self.assertEqual(result["items"], [])
        available.assert_not_called()


if __name__ == "__main__":
    unittest.main()
