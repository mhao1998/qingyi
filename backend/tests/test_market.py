"""真实候选池与合格判定的单元测试。

在 backend 目录运行：

    py -3.11 -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.market.candidates import load_candidates, pre_score, price_band, to_frontend
from app.market.qualification import (
    build_qualification,
    delete_decision,
    get_decision,
    save_decision,
)


class CandidateDatasetTest(unittest.TestCase):
    def test_real_dataset_has_provenance(self) -> None:
        rows = load_candidates()
        self.assertGreater(len(rows), 30)
        for row in rows[:10]:
            self.assertTrue(str(row["source_url"]).startswith("https://www.priceza.com"))
            self.assertTrue(row["fetched_at"])
            self.assertEqual(row["site"], "TH")
            self.assertEqual(row["source_type"], "priceza_public")

    def test_to_frontend_shape(self) -> None:
        product = to_frontend(load_candidates()[0])
        self.assertEqual(product["currency"], "THB")
        self.assertEqual(product["site"], "TH")
        self.assertIn("฿", product["price_local"])
        self.assertIsNone(product["monthly_sales"])
        self.assertIsInstance(product["admission"], int)

    def test_missing_provenance_is_rejected(self) -> None:
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as handle:
            handle.write(json.dumps({"id": "x", "itemid": "1", "title": "t", "price_thb": 100}) + "\n")
            path = Path(handle.name)
        try:
            with self.assertRaises(ValueError):
                load_candidates(path)
        finally:
            path.unlink(missing_ok=True)

    def test_price_band_and_pre_score(self) -> None:
        self.assertEqual(price_band(600), "合适")
        self.assertEqual(price_band(200), "偏低")
        row = next(item for item in load_candidates() if 450 <= item["price_thb"] <= 800)
        score = pre_score(row)
        self.assertGreaterEqual(score, 5)
        self.assertLessEqual(score, 95)


class QualificationTest(unittest.TestCase):
    def test_qualification_has_three_stages(self) -> None:
        row = next(item for item in load_candidates() if 450 <= item["price_thb"] <= 800)
        result = build_qualification(row["id"])
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(len(result["stages"]), 3)
        self.assertIn(result["overall"], {"pass", "pending", "fail"})
        self.assertGreaterEqual(result["pendingCount"], 1)  # 月销/评分未采集
        self.assertIn("margin", result["economics"])

    def test_decision_roundtrip(self) -> None:
        candidate_id = load_candidates()[0]["id"]
        save_decision(candidate_id, "rejected", "测试驳回", "tester")
        decision = get_decision(candidate_id)
        self.assertIsNotNone(decision)
        assert decision is not None
        self.assertEqual(decision["decision"], "rejected")
        self.assertEqual(decision["reason"], "测试驳回")
        delete_decision(candidate_id)
        self.assertIsNone(get_decision(candidate_id))


if __name__ == "__main__":
    unittest.main()
