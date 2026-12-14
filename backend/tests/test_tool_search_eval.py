"""工具检索 qrels 校验：标注集合法性与指标口径复用。"""

from __future__ import annotations

import unittest

from app.eval.retrieval_eval import score_ranking
from app.eval.tool_search_eval import CATALOG_TOOLS, load_qrels


class ToolSearchQrelsTest(unittest.TestCase):
    def test_qrels_are_consistent_with_catalog(self) -> None:
        cases = load_qrels()

        self.assertGreaterEqual(len(cases), 30)
        self.assertLessEqual(len(cases), 60)
        queries = [case["query"].strip() for case in cases]
        self.assertEqual(len(queries), len(set(queries)), "query 不能重复")
        for case in cases:
            self.assertTrue(case["query"].strip())
            expected = set(case["expected"])
            self.assertTrue(expected <= CATALOG_TOOLS, f"未知工具: {expected - CATALOG_TOOLS}")
            # 负向样本约定 expected 为空，其余场景必须有期望工具
            if case.get("scenario") == "negative":
                self.assertEqual(expected, set())
            else:
                self.assertTrue(expected, "expected 不能为空")
            if case.get("domain"):
                self.assertIn(case["domain"], {"catalog", "sourcing", "compliance", "market", "platform"})

    def test_score_ranking_matches_retrieval_metrics(self) -> None:
        result = score_ranking(["a", "b", "c"], {"a"}, top_k=3)

        self.assertEqual(result["recall@3"], 1.0)
        self.assertEqual(result["precision@3"], 1 / 3)
        self.assertEqual(result["ndcg@3"], 1.0)
        self.assertEqual(result["mrr"], 1.0)
        self.assertEqual(result["hit_rate@3"], 1.0)

        miss = score_ranking(["b", "c"], {"a"}, top_k=2)
        self.assertEqual(miss["recall@2"], 0.0)
        self.assertEqual(miss["hit_rate@2"], 0.0)
        self.assertEqual(miss["mrr"], 0.0)


if __name__ == "__main__":
    unittest.main()
