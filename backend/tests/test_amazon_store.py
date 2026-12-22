"""Amazon 运行记录与审核历史的单元测试。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.amazon.store import get_run, list_runs, review_run, save_run
from app.config import settings
from app.db import init_db


class AmazonStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.old_path = settings.database_path
        settings.database_path = Path(self.tmp.name) / "test.db"
        init_db()
        self.package = {
            "compliance": {"status": "PASS"},
            "keyword_coverage": {"coverage": 0.8},
            "listing": {"title": "Test title"},
        }

    def tearDown(self) -> None:
        settings.database_path = self.old_path
        self.tmp.cleanup()

    def test_save_and_get(self) -> None:
        run = save_run("Test Product", self.package)
        self.assertTrue(run["id"].startswith("ar_"))
        loaded = get_run(run["id"])
        self.assertIsNotNone(loaded)
        assert loaded is not None
        self.assertEqual(loaded["run"]["status"], "draft")
        self.assertEqual(loaded["package"]["listing"]["title"], "Test title")

    def test_list_runs(self) -> None:
        save_run("A", self.package)
        save_run("B", self.package)
        runs = list_runs(10)
        self.assertEqual(len(runs), 2)

    def test_review_run(self) -> None:
        run = save_run("Test Product", self.package)
        reviewed = review_run(run["id"], "approved", "运营", "ok")
        assert reviewed is not None
        self.assertEqual(reviewed["run"]["status"], "approved")
        self.assertEqual(reviewed["run"]["operator"], "运营")

    def test_invalid_decision(self) -> None:
        run = save_run("Test Product", self.package)
        with self.assertRaises(ValueError):
            review_run(run["id"], "maybe", "运营")


if __name__ == "__main__":
    unittest.main()
