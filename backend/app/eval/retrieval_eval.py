"""素材检索离线评测：Recall@5 / NDCG@5 / MRR。

用法（在 backend 目录）：
    py -3.11 -m app.eval.retrieval_eval            # 词法基线 + 离线 hashing
    py -3.11 -m app.eval.retrieval_eval --upgrade  # 额外跑配置中的 embedding / reranker
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from ..config import settings
from ..services.retrieval.embedding import (
    EmbeddingProvider,
    HashingEmbeddingProvider,
    NoneEmbeddingProvider,
    build_embedding_provider,
)
from ..services.retrieval.local import LocalHybridBackend
from ..services.retrieval.rerank import NoneReranker, Reranker, build_reranker

CASES_PATH = Path(__file__).with_name("retrieval_cases.json")
EXT_CASES_PATH = Path(__file__).with_name("retrieval_cases_ext.json")
EXT_CORPUS_PATH = Path(__file__).with_name("retrieval_corpus_ext.json")
TOP_K = 5


def _ndcg(hits: list[str], expected: set[str]) -> float:
    dcg = 0.0
    for index, material_id in enumerate(hits[:TOP_K]):
        if material_id in expected:
            dcg += 1 / math.log2(index + 2)
    ideal_hits = min(len(expected), TOP_K)
    idcg = sum(1 / math.log2(index + 2) for index in range(ideal_hits))
    return dcg / idcg if idcg else 0.0


def evaluate(
    fusion_mode: str,
    embedding_provider: EmbeddingProvider | None = None,
    reranker: Reranker | None = None,
    dense_weight: float | None = None,
    cases: list[dict] | None = None,
    materials: list[dict] | None = None,
) -> dict[str, float]:
    case_rows = cases if cases is not None else json.loads(CASES_PATH.read_text(encoding="utf-8"))
    # 显式传空实现：评测默认不依赖外部服务，结果可复现
    backend = LocalHybridBackend(
        fusion_mode=fusion_mode,
        dense_weight=dense_weight,
        embedding_provider=embedding_provider or NoneEmbeddingProvider(),
        reranker=reranker or NoneReranker(),
        materials=materials,
    )
    recalls: list[float] = []
    ndcgs: list[float] = []
    mrrs: list[float] = []

    for case in case_rows:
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


def evaluate_extended(
    fusion_mode: str,
    embedding_provider: EmbeddingProvider | None = None,
    reranker: Reranker | None = None,
    dense_weight: float | None = None,
) -> dict[str, float]:
    """扩展集：24 个真实候选 × 9 类素材 = 216 素材，120 条中英文 query。"""

    cases = json.loads(EXT_CASES_PATH.read_text(encoding="utf-8"))
    materials = json.loads(EXT_CORPUS_PATH.read_text(encoding="utf-8"))
    return evaluate(
        fusion_mode,
        embedding_provider=embedding_provider,
        reranker=reranker,
        dense_weight=dense_weight,
        cases=cases,
        materials=materials,
    )


def _print_row(backend_name: str, rerank_name: str, fusion: str, result: dict[str, float]) -> None:
    print(
        f"{fusion}/{backend_name}/{rerank_name}\t"
        f"{result['recall@5']}\t{result['ndcg@5']}\t{result['mrr']}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="素材检索离线评测")
    parser.add_argument(
        "--upgrade",
        action="store_true",
        help="额外跑 YF_EMBEDDING_* / YF_RERANK_* 配置的在线服务",
    )
    parser.add_argument(
        "--extended",
        action="store_true",
        help="使用扩展集：216 素材 / 120 条中英文 query",
    )
    args = parser.parse_args()
    runner = evaluate_extended if args.extended else evaluate
    prefix = "ext/" if args.extended else ""

    print("config\trecall@5\tndcg@5\tmrr")
    for mode in ("weighted", "rrf", "wrrf"):
        _print_row("lexical", "none", prefix + mode, runner(mode))

    hashing = HashingEmbeddingProvider(settings.embedding_dimensions)
    _print_row("hashing", "none", prefix + "weighted", runner("weighted", hashing))

    if not args.upgrade:
        return

    configured = build_embedding_provider()
    if configured.available():
        _print_row(configured.id, "none", prefix + "weighted", runner("weighted", configured))
    else:
        print(f"# embedding provider {settings.embedding_provider} 未配置 Key，跳过在线向量")

    reranker = build_reranker()
    if reranker.available():
        # 同时看「纯词法 + 精排」和「向量 + 精排」，判断收益来自哪一层
        _print_row("lexical", reranker.id, prefix + "weighted", runner("weighted", reranker=reranker))
        if configured.available():
            _print_row(
                configured.id,
                reranker.id,
                prefix + "weighted",
                runner("weighted", configured, reranker),
            )
    else:
        print(f"# rerank provider {settings.rerank_provider} 未配置 Key，跳过精排")


if __name__ == "__main__":
    main()
