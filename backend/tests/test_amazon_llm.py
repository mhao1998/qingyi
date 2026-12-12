"""LLM A/B 生成与 JSON 归一化的单元测试（不调用真实模型）。"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from app.amazon.llm import LLMError, normalize_listing
from app.amazon.pipeline import build_ab_package, build_listing
from app.amazon.sample import SAMPLE


class NormalizeListingTest(unittest.TestCase):
    def test_valid_payload(self) -> None:
        listing = normalize_listing(
            {
                "title": "A" * 220,
                "bullets": ["B1", "B2", "B3", "B4", "B5"],
                "description": "desc",
                "search_terms": "x" * 300,
                "a_plus_outline": ["m1", "m2", "m3"],
            }
        )
        self.assertEqual(len(listing["title"]), 200)
        self.assertLessEqual(listing["search_terms_bytes"], 250)
        self.assertEqual(len(listing["bullets"]), 5)

    def test_missing_bullets(self) -> None:
        with self.assertRaises(LLMError):
            normalize_listing(
                {"title": "t", "bullets": ["b1"], "description": "d", "search_terms": ""}
            )


class BuildAbTest(unittest.TestCase):
    def _listing(self, title: str) -> dict:
        listing = build_listing(SAMPLE)
        listing["title"] = title
        listing["title_length"] = len(title)
        return listing

    @patch("app.amazon.llm.generate_listing")
    def test_ab_comparison(self, generate) -> None:
        listing_a = self._listing("A Version " + SAMPLE.product_name)
        listing_b = self._listing("B Version " + SAMPLE.product_name)
        generate.side_effect = [
            {"listing": listing_a, "usage": {"total_tokens": 100}},
            {"listing": listing_b, "usage": {"total_tokens": 120}},
        ]
        result = build_ab_package(SAMPLE)
        self.assertEqual(result["a"]["generation"]["variant"], "A")
        self.assertEqual(result["b"]["generation"]["variant"], "B")
        self.assertEqual(result["a"]["eval"]["token_cost"], 100)
        self.assertEqual(result["b"]["eval"]["token_cost"], 120)
        self.assertIn(result["comparison"]["recommended"], ("A", "B"))
        self.assertEqual(len(result["comparison"]["rows"]), 4)


if __name__ == "__main__":
    unittest.main()
