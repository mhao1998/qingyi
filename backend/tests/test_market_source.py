"""候选市场数据入口的单元测试：本地导入优先、异常回退试用样本。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.skills.selection import market_source, trial_data


class MarketSourceTest(unittest.TestCase):
    def test_reads_local_import(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            payload = {
                "competitors": [
                    {
                        "id": "c1",
                        "asin": "A1",
                        "price": 20.0,
                        "rating": 4.0,
                        "review_count": 10,
                        "bullets": ["Folds flat"],
                    }
                ],
                "reviews": [{"competitor_id": "c1", "rating": 2, "title": "Flimsy", "body": "wobbly"}],
            }
            (base / "cand_1.json").write_text(json.dumps(payload), encoding="utf-8")
            competitors, reviews, note = market_source.load_inputs({"id": "cand_1"}, base)
        self.assertEqual(len(competitors), 1)
        self.assertEqual(competitors[0]["bullets_json"], '["Folds flat"]')
        self.assertEqual(len(reviews), 1)
        self.assertIn("本地导入", note)

    def test_falls_back_to_trial_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            competitors, reviews, note = market_source.load_inputs({"id": "missing"}, Path(tmp))
        self.assertEqual(len(competitors), len(trial_data.COMPETITORS))
        self.assertEqual(len(reviews), len(trial_data.REVIEWS))
        self.assertEqual(note, trial_data.TRIAL_NOTE)

    def test_broken_json_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "cand_2.json").write_text("{not json", encoding="utf-8")
            competitors, _, note = market_source.load_inputs({"id": "cand_2"}, base)
        self.assertEqual(len(competitors), len(trial_data.COMPETITORS))
        self.assertIn("试用样本", note)

    def test_empty_import_falls_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "cand_3.json").write_text(
                json.dumps({"competitors": [], "reviews": []}), encoding="utf-8"
            )
            competitors, _, note = market_source.load_inputs({"id": "cand_3"}, base)
        self.assertEqual(len(competitors), len(trial_data.COMPETITORS))
        self.assertIn("试用样本", note)


if __name__ == "__main__":
    unittest.main()
