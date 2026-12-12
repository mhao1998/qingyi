"""Gate 建议的单元测试：G1 选机会、G3 素材阻塞、G4 审核阻塞。"""

from __future__ import annotations

import unittest

from app.services import gate_advice


class GateAdviceTest(unittest.TestCase):
    def test_g1_推荐综合分最高的机会并带_apply(self) -> None:
        state = {
            "opportunity_candidates": [
                {"opportunity_id": "o1", "product_name": "A", "score": {"overall": 7.2}, "recommended_action": "WATCH", "price_band": "$20-$30", "risks": ["r1"]},
                {"opportunity_id": "o2", "product_name": "B", "score": {"overall": 8.3}, "recommended_action": "GO", "price_band": "$30-$40", "risks": []},
            ]
        }
        result = gate_advice.advise(state, "G1")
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

    def test_其它_gate_不产出建议(self) -> None:
        self.assertEqual(gate_advice.advise({}, "G2")["items"], [])


if __name__ == "__main__":
    unittest.main()
