"""素材选片建议的单元测试：规则、模型合并与回退。"""

from __future__ import annotations

import unittest
from unittest import mock

from app.services import material_advice

STATE = {
    "material_matches": [
        {
            "need_id": "need_hero",
            "status": "MATCHED",
            "candidates": [
                {
                    "material_id": "mat_1",
                    "asset_type": "IMAGE_WHITE_BG",
                    "score": 0.92,
                    "tags": ["white", "front"],
                },
                {"material_id": "mat_2", "asset_type": "IMAGE_WHITE_BG", "score": 0.81, "tags": ["white"]},
            ],
        }
    ]
}


class RuleAdviceTest(unittest.TestCase):
    def test_没有匹配结果时提示(self) -> None:
        items = material_advice.rule_advice({})
        self.assertEqual(items[0]["code"], "no_material")

    def test_兜底图给出警告(self) -> None:
        items = material_advice.rule_advice(
            {
                "material_matches": [
                    {"need_id": "need_hero", "status": "FALLBACK", "candidates": []},
                    {"need_id": "need_scene", "status": "MATCHED", "candidates": []},
                ]
            }
        )
        fallback = next(item for item in items if item["code"] == "fallback_used")
        self.assertIn("need_hero", fallback["detail"])

    def test_高分选片解释依据(self) -> None:
        items = material_advice.rule_advice(STATE)
        pick = next(item for item in items if item["code"] == "pick_need_hero")
        self.assertEqual(pick["level"], "info")
        self.assertIn("精排 0.92", pick["title"])
        self.assertIn("领先次选 0.11", pick["detail"])

    def test_低分选片升级为警告(self) -> None:
        items = material_advice.rule_advice(
            {
                "material_matches": [
                    {
                        "need_id": "need_detail",
                        "status": "MATCHED",
                        "candidates": [
                            {"material_id": "mat_3", "asset_type": "IMAGE_DETAIL", "score": 0.76, "tags": []}
                        ],
                    }
                ]
            }
        )
        pick = next(item for item in items if item["code"] == "pick_need_detail")
        self.assertEqual(pick["level"], "warning")
        self.assertIn("建议人工确认", pick["detail"])


class LlmAdviceTest(unittest.TestCase):
    def test_模型不可用时回退规则(self) -> None:
        with mock.patch.object(material_advice.llm, "available", return_value=False):
            result = material_advice.advise(STATE)
        self.assertEqual(result["source"], "rule")
        self.assertTrue(result["items"])

    def test_模型条目与规则警告合并(self) -> None:
        generated = [
            {
                "code": "hero_ok",
                "level": "info",
                "title": "主图匹配度高",
                "detail": "精排 0.92，可直接使用。",
                "evidence": ["rerank_score"],
            }
        ]
        state = {
            "material_matches": [
                {"need_id": "need_hero", "status": "FALLBACK", "candidates": []},
            ]
        }
        with mock.patch.object(material_advice.llm, "available", return_value=True), mock.patch.object(
            material_advice, "_llm_items", return_value=generated
        ):
            result = material_advice.advise(state)
        codes = [item["code"] for item in result["items"]]
        self.assertEqual(result["source"], "llm")
        self.assertIn("hero_ok", codes)
        self.assertIn("fallback_used", codes)

    def test_模型输出不合法时回退(self) -> None:
        with mock.patch.object(material_advice.llm, "available", return_value=True), mock.patch.object(
            material_advice, "_llm_items", return_value=[]
        ):
            result = material_advice.advise(STATE)
        self.assertEqual(result["source"], "rule")
        self.assertEqual(result["fallback"], "llm_invalid")

    def test_模型异常时回退(self) -> None:
        with mock.patch.object(material_advice.llm, "available", return_value=True), mock.patch.object(
            material_advice, "_llm_items", side_effect=TimeoutError("timeout")
        ):
            result = material_advice.advise(STATE)
        self.assertEqual(result["source"], "rule")
        self.assertEqual(result["fallback"], "llm_error")

    def test_证据字段不合法的条目被丢弃(self) -> None:
        text = '{"items":[{"code":"x","level":"info","title":"t","detail":"d","evidence":["made_up"]}]}'
        self.assertEqual(material_advice._parse_items(text), [])


if __name__ == "__main__":
    unittest.main()
