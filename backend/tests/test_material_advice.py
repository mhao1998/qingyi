"""素材选片建议的单元测试。"""

from __future__ import annotations

import unittest

from app.services.material_advice import advise


class MaterialAdviceTest(unittest.TestCase):
    def test_没有匹配结果时提示(self) -> None:
        items = advise({})
        self.assertEqual(items[0]["code"], "no_material")

    def test_兜底图给出警告(self) -> None:
        items = advise(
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
        items = advise(
            {
                "material_matches": [
                    {
                        "need_id": "need_hero",
                        "status": "MATCHED",
                        "candidates": [
                            {"material_id": "mat_1", "asset_type": "IMAGE_WHITE_BG", "score": 0.92, "tags": ["white", "front"]},
                            {"material_id": "mat_2", "asset_type": "IMAGE_WHITE_BG", "score": 0.81, "tags": ["white"]},
                        ],
                    }
                ]
            }
        )
        pick = next(item for item in items if item["code"] == "pick_need_hero")
        self.assertEqual(pick["level"], "info")
        self.assertIn("精排 0.92", pick["title"])
        self.assertIn("领先次选 0.11", pick["detail"])

    def test_低分选片升级为警告(self) -> None:
        items = advise(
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


if __name__ == "__main__":
    unittest.main()
