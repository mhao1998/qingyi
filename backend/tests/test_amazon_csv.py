"""CSV 导入解析的单元测试。"""

from __future__ import annotations

import unittest

from app.amazon.csv_import import parse_ads_csv, parse_reviews_csv


class ReviewCsvTest(unittest.TestCase):
    def test_english_headers(self) -> None:
        csv_text = (
            "rating,title,body\n"
            "5,Great,Holds all my blankets\n"
            "2,Flimsy,The sides cave in\n"
            "1,Damaged,Corner was cracked\n"
        )
        result = parse_reviews_csv(csv_text)
        self.assertEqual(result["count"], 3)
        self.assertEqual(result["rows"][0]["rating"], 5)
        self.assertEqual(result["rows"][1]["title"], "Flimsy")

    def test_chinese_headers_and_bom(self) -> None:
        csv_text = "\ufeff星级,标题,内容\n4,好用,容量很大\n2,太薄,侧面塌陷\n"
        result = parse_reviews_csv(csv_text)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["rows"][1]["body"], "侧面塌陷")

    def test_missing_columns(self) -> None:
        with self.assertRaises(ValueError):
            parse_reviews_csv("foo,bar\n1,2\n")

    def test_skip_invalid_rating(self) -> None:
        csv_text = "rating,body\n9,out of range\n3,valid body\n"
        result = parse_reviews_csv(csv_text)
        self.assertEqual(result["count"], 1)
        self.assertTrue(result["warnings"])


class AdsCsvTest(unittest.TestCase):
    def test_multiple_rows_are_summed(self) -> None:
        csv_text = (
            "impressions,clicks,orders,spend,sales\n"
            "60000,480,24,120,719.76\n"
            "60000,480,24,120,719.76\n"
        )
        result = parse_ads_csv(csv_text)
        self.assertEqual(result["ads"]["impressions"], 120000)
        self.assertEqual(result["ads"]["clicks"], 960)
        self.assertAlmostEqual(result["ads"]["spend"], 240)

    def test_missing_required_column(self) -> None:
        with self.assertRaises(ValueError):
            parse_ads_csv("impressions,sales\n1000,100\n")


if __name__ == "__main__":
    unittest.main()
