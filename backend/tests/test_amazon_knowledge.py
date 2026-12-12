"""Amazon 知识库检索的单元测试。"""

from __future__ import annotations

import unittest

from app.amazon.knowledge import build_query, search_knowledge
from app.amazon.pipeline import build_package
from app.amazon.sample import SAMPLE


class KnowledgeSearchTest(unittest.TestCase):
    def test_english_query(self) -> None:
        hits = search_knowledge("title requirements character limit")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["id"], "kb_title_001")

    def test_chinese_query(self) -> None:
        hits = search_knowledge("标题 字符 关键词")
        self.assertTrue(hits)
        self.assertIn("kb_title_001", [hit["id"] for hit in hits])

    def test_compliance_query(self) -> None:
        hits = search_knowledge("forbidden claims 100% waterproof")
        self.assertTrue(hits)
        self.assertIn("kb_claim_001", [hit["id"] for hit in hits])

    def test_package_has_citations(self) -> None:
        package = build_package(SAMPLE)
        self.assertTrue(package["knowledge"]["hits"])
        self.assertGreater(package["eval"]["knowledge_hits"], 0)
        self.assertIn("知识库引用", package["markdown"])

    def test_build_query(self) -> None:
        query = build_query("Storage Box", "Home", ["60L capacity"], ["closet organizer"])
        self.assertIn("Storage Box", query)
        self.assertIn("closet organizer", query)


if __name__ == "__main__":
    unittest.main()
