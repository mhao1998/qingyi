"""素材检索离线评测：Recall@5 / NDCG@5 / MRR。

用法（在 backend 目录）：
    py -3.11 -m app.eval.retrieval_eval
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from ..services.retrieval.local import LocalHybridBackend

CASES_PATH = Path(__file__).with_name("retrieval_cases.json")
TOP_K = 5


def _ndcg(hits: list[str], expected: set[str]) -> float:
    dcg = 0.0
    for index, material_id in enumerate(hits[:TOP_K]):
        if material_id in expected:
            dcg += 1 / math.log2(index + 2)
    ideal_hits = min(len(expected), TOP_K)
    idcg = sum(1 / math.log2(index + 2) for index in range(ideal_hits))
    return dcg / idcg if idcg else 0.0


def evaluate(fusion_mode: str) -> dict[str, float]:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    backend = LocalHybridBackend(fusion_mode=fusion_mode)
    recalls: list[float] = []
    ndcgs: list[float] = []
    mrrs: list[float] = []

    for case in cases:
        expected = set(case["expected_ids"])
        hits = backend.search(case["query"], top_k=TOP_K, product_id=case["product_id"])
        ids = [hit.material_id for hit in hits]
        recalls.append(len(expected & set(ids)) / len(expected))
        ndcgs.append(_ndcg(ids, expected))
        mrr = 0.0
        for rank, material_id in enumerate(ids, start=1):
            if material_id in expected:
                mrr = 1 / rank
                break
        mrrs.append(mrr)

    return {
        "recall@5": round(sum(recalls) / len(recalls), 4),
        "ndcg@5": round(sum(ndcgs) / len(ndcgs), 4),
        "mrr": round(sum(mrrs) / len(mrrs), 4),
    }


def main() -> None:
    print("fusion\trecall@5\tndcg@5\tmrr")
    for mode in ("weighted", "rrf", "wrrf"):
        result = evaluate(mode)
        print(f"{mode}\t{result['recall@5']}\t{result['ndcg@5']}\t{result['mrr']}")


if __name__ == "__main__":
    main()
