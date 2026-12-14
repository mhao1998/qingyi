"""RAGAS 生成评测数据集与公式校验（不触发模型调用）。"""

from __future__ import annotations

import unittest

from app.eval.ragas_eval import fact_f1, load_cases


class RagasCasesTest(unittest.TestCase):
    def test_cases_have_four_fields(self) -> None:
        cases = load_cases()

        self.assertEqual(len(cases), 20)
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)), "id 不能重复")
        for case in cases:
            self.assertTrue(case["user_input"].strip())
            self.assertTrue(case["reference"].strip())
            self.assertTrue(case["response"].strip())
            self.assertGreaterEqual(len(case["retrieved_contexts"]), 2)
            self.assertTrue(all(item.strip() for item in case["retrieved_contexts"]))

    def test_fact_f1(self) -> None:
        self.assertEqual(fact_f1({"tp": 3, "fp": 0, "fn": 0}), 1.0)
        self.assertEqual(fact_f1({"tp": 0, "fp": 2, "fn": 1}), 0.0)
        self.assertAlmostEqual(fact_f1({"tp": 2, "fp": 1, "fn": 1}), 4 / 6, places=6)
        self.assertEqual(fact_f1({"tp": 0, "fp": 0, "fn": 0}), 1.0)


if __name__ == "__main__":
    unittest.main()
