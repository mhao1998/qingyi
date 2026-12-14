"""场景化评测集与结果落库的校验。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from app.eval.retrieval_eval import LABELED_CASES_PATH, evaluate_labeled
from app.eval.store import _run_id
from app.eval.tool_search_eval import CATALOG_TOOLS, load_qrels

DATASET = Path(__file__).resolve().parents[1] / "app" / "eval"


class LabeledCasesTest(unittest.TestCase):
    def test_labeled_cases_cover_five_scenarios(self) -> None:
        cases = json.loads(LABELED_CASES_PATH.read_text(encoding="utf-8"))
        corpus = json.loads((DATASET / "retrieval_corpus_ext.json").read_text(encoding="utf-8"))
        material_ids = {item["id"] for item in corpus}

        self.assertEqual(len(cases), 25)
        scenarios = {}
        for case in cases:
            scenarios[case["scenario"]] = scenarios.get(case["scenario"], 0) + 1
            self.assertTrue(case["query"].strip())
            self.assertTrue(case["goal"].strip())
            self.assertTrue(set(case["expected_ids"]) <= material_ids, case["id"])
        self.assertEqual(
            scenarios,
            {"normal": 5, "ambiguity": 5, "boundary": 5, "regression": 5, "negative": 5},
        )
        for case in cases:
            if case["scenario"] == "negative":
                self.assertEqual(case["expected_ids"], [], "负向样本不应有期望素材")

    def test_labeled_eval_reports_per_scenario(self) -> None:
        report = evaluate_labeled("weighted")

        self.assertEqual(set(report["by_scenario"]), {"normal", "ambiguity", "boundary", "regression", "negative"})
        self.assertEqual(report["overall"]["cases"], 25)
        # 负向样本只统计通过率，不给 recall
        self.assertIsNone(report["by_scenario"]["negative"]["recall@5"])
        self.assertGreaterEqual(report["overall"]["pass_rate"], 0.5)


class ToolScenarioTest(unittest.TestCase):
    def test_tool_qrels_have_scenarios_and_negatives(self) -> None:
        cases = load_qrels()
        scenarios: dict[str, int] = {}
        for case in cases:
            scenarios[case["scenario"]] = scenarios.get(case["scenario"], 0) + 1
            self.assertTrue(case["goal"].strip())
            self.assertTrue(set(case["expected"]) <= CATALOG_TOOLS)
            if case["scenario"] == "negative":
                self.assertEqual(case["expected"], [])
        self.assertGreaterEqual(len(cases), 45)
        for name in ("normal", "ambiguity", "boundary", "regression", "negative"):
            self.assertGreaterEqual(scenarios.get(name, 0), 5, name)


class RunIdTest(unittest.TestCase):
    def test_run_id_contains_dataset_and_variant(self) -> None:
        run_id = _run_id("labeled_retrieval", "lexical")

        self.assertTrue(run_id.startswith("labeled_retrieval:lexical:"))
        self.assertEqual(len(run_id.split(":")), 3)


if __name__ == "__main__":
    unittest.main()
