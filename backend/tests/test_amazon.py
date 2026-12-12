"""Amazon 单品上架包的单元测试。"""

from __future__ import annotations

import unittest
from dataclasses import replace

from app.amazon.pipeline import build_package
from app.amazon.sample import SAMPLE


class AmazonPackageTest(unittest.TestCase):
    def test_listing_structure(self) -> None:
        package = build_package(SAMPLE)
        listing = package["listing"]
        self.assertLessEqual(len(listing["title"]), 200)
        self.assertEqual(len(listing["bullets"]), 5)
        self.assertLessEqual(listing["search_terms_bytes"], 250)
        self.assertGreater(package["keyword_coverage"]["coverage"], 0.5)

    def test_forbidden_word_blocks(self) -> None:
        data = replace(SAMPLE, selling_points=["BEST storage box: holds blankets and clothes"])
        package = build_package(data)
        self.assertEqual(package["compliance"]["status"], "FAIL")
        self.assertGreaterEqual(package["compliance"]["error_count"], 1)

    def test_spec_mismatch_warns(self) -> None:
        points = list(SAMPLE.selling_points)
        points[4] = "EXTRA SIZE: fits a 99cm shelf"
        data = replace(SAMPLE, selling_points=points)
        package = build_package(data)
        codes = [issue["code"] for issue in package["compliance"]["issues"]]
        self.assertIn("SPEC_MISMATCH", codes)

    def test_free_up_space_is_not_blocked(self) -> None:
        points = list(SAMPLE.selling_points)
        points[4] = "FREE UP SPACE: stacks flat to free up closet space"
        package = build_package(replace(SAMPLE, selling_points=points))
        forbidden = [issue for issue in package["compliance"]["issues"] if issue["code"] == "FORBIDDEN_WORD"]
        self.assertEqual(forbidden, [])

    def test_review_pain_points(self) -> None:
        package = build_package(SAMPLE)
        reviews = package["reviews"]
        self.assertEqual(reviews["status"], "ok")
        self.assertGreater(reviews["negative_rate"], 0)
        labels = [point["label"] for point in reviews["pain_points"]]
        self.assertIn("结构/质量", labels)

    def test_ads_diagnosis(self) -> None:
        package = build_package(SAMPLE)
        ads = package["ads"]
        self.assertEqual(ads["status"], "ok")
        self.assertAlmostEqual(ads["acos"], 0.1667, places=3)
        self.assertTrue(ads["actions"])

    def test_markdown_has_sections(self) -> None:
        markdown = build_package(SAMPLE)["markdown"]
        for section in ("Listing", "合规", "关键词覆盖", "评论归因", "广告诊断", "评测"):
            self.assertIn(section, markdown)


if __name__ == "__main__":
    unittest.main()
