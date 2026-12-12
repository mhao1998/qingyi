"""方案建议的单元测试：规则兜底、模型输出校验与回退。"""

from __future__ import annotations

import unittest
from unittest import mock

from app.services import brief_advice

BRIEF = {
    "target_price": 40.0,
    "break_even_price": 30.0,
    "target_margin": 0.12,
    "pain_points": ["结构不稳"],
    "selling_point_basis": ["差评「结构不稳」6 次 → 副卖点：加强框架"],
}
COMPARISON = {
    "recommended_supplier_id": "s1",
    "quotes": [
        {"supplier_id": "s1", "name": "A", "price": 20, "shipping_cost": 3, "verified": True},
        {"supplier_id": "s2", "name": "B", "price": 18, "shipping_cost": 2, "verified": True},
    ],
}


class RuleAdviceTest(unittest.TestCase):
    def test_毛利低于安全线(self) -> None:
        items = brief_advice.rule_advice(BRIEF, COMPARISON)
        codes = [item["code"] for item in items]
        self.assertIn("margin_low", codes)
        margin = next(item for item in items if item["code"] == "margin_low")
        self.assertIn("37.50", margin["detail"])
        self.assertEqual(margin["apply"]["target_price"], 37.5)

    def test_更低到岸成本提示(self) -> None:
        items = brief_advice.rule_advice(BRIEF, COMPARISON)
        supplier = next(item for item in items if item["code"] == "supplier_better")
        self.assertIn("低 3.00", supplier["detail"])
        self.assertEqual(supplier["apply"]["supplier_id"], "s2")

    def test_全部正常时给出可直接确认(self) -> None:
        brief = {**BRIEF, "target_margin": 0.4}
        comparison = {"recommended_supplier_id": "s2", "quotes": [COMPARISON["quotes"][1]]}
        items = brief_advice.rule_advice(brief, comparison)
        self.assertEqual([item["code"] for item in items], ["no_action"])


class LlmAdviceTest(unittest.TestCase):
    def test_模型不可用时回退规则(self) -> None:
        with mock.patch.object(brief_advice.llm, "available", return_value=False):
            result = brief_advice.advise(BRIEF, COMPARISON)
        self.assertEqual(result["source"], "rule")
        self.assertTrue(result["items"])

    def test_模型输出合法时采用并合并遗漏的警告(self) -> None:
        generated = [
            {
                "code": "pain_gap",
                "level": "info",
                "title": "痛点已覆盖",
                "detail": "副卖点已包含结构不稳的应对。",
                "evidence": ["pain_points"],
            }
        ]
        with mock.patch.object(brief_advice.llm, "available", return_value=True), mock.patch.object(
            brief_advice, "_llm_suggestions", return_value=generated
        ):
            result = brief_advice.advise(BRIEF, COMPARISON)
        self.assertEqual(result["source"], "llm")
        codes = [item["code"] for item in result["items"]]
        self.assertIn("pain_gap", codes)
        self.assertIn("margin_low", codes)
        self.assertNotIn("no_action", codes)

    def test_模型已覆盖同类字段时以可执行的规则建议为准(self) -> None:
        generated = [
            {
                "code": "margin_buffer",
                "level": "warning",
                "title": "利润率缓冲有限",
                "detail": "目标价接近盈亏平衡价。",
                "evidence": ["target_margin"],
            }
        ]
        with mock.patch.object(brief_advice.llm, "available", return_value=True), mock.patch.object(
            brief_advice, "_llm_suggestions", return_value=generated
        ):
            result = brief_advice.advise(BRIEF, COMPARISON)
        codes = [item["code"] for item in result["items"]]
        self.assertIn("margin_low", codes)
        self.assertNotIn("margin_buffer", codes)
        margin = next(item for item in result["items"] if item["code"] == "margin_low")
        self.assertEqual(margin["apply"]["target_price"], 37.5)

    def test_模型输出不合法时回退(self) -> None:
        with mock.patch.object(brief_advice.llm, "available", return_value=True), mock.patch.object(
            brief_advice, "_llm_suggestions", return_value=[]
        ):
            result = brief_advice.advise(BRIEF, COMPARISON)
        self.assertEqual(result["source"], "rule")
        self.assertEqual(result["fallback"], "llm_invalid")

    def test_模型异常时回退(self) -> None:
        with mock.patch.object(brief_advice.llm, "available", return_value=True), mock.patch.object(
            brief_advice, "_llm_suggestions", side_effect=TimeoutError("timeout")
        ):
            result = brief_advice.advise(BRIEF, COMPARISON)
        self.assertEqual(result["source"], "rule")
        self.assertEqual(result["fallback"], "llm_error")

    def test_证据字段不合法的条目被丢弃(self) -> None:
        text = (
            '{"items":[{"code":"x","level":"info","title":"t","detail":"d",'
            '"evidence":["made_up_field"]}]}'
        )
        self.assertEqual(brief_advice._parse_items(text), [])


if __name__ == "__main__":
    unittest.main()
