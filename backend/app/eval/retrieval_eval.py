"""素材检索离线评测：Recall@K / Precision@K / NDCG@K / MRR / HitRate@K。

用法（在 backend 目录）：
    py -3.11 -m app.eval.retrieval_eval                     # 词法基线 + 离线 hashing
    py -3.11 -m app.eval.retrieval_eval --upgrade           # 额外跑配置中的 embedding / reranker
    py -3.11 -m app.eval.retrieval_eval --extended          # 扩展集：216 素材 / 120 条 query
    py -3.11 -m app.eval.retrieval_eval --extended --sweep  # 参数扫描：top_k × dense_weight（+ 精排候选数）
    py -3.11 -m app.eval.retrieval_eval --extended --gate   # 与基线比，超容差或低于红线时退出码 1
    py -3.11 -m app.eval.retrieval_eval --extended --export-mteb data/logs/mteb
    py -3.11 -m app.eval.retrieval_eval --extended --update-baseline
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
BASELINE_PATH = Path(__file__).with_name("retrieval_baseline.json")
LABELED_CASES_PATH = Path(__file__).with_name("retrieval_cases_labeled.json")
# 负向样本判定阈值：所有命中分数都低于它才算「正确拒答」
NEGATIVE_THRESHOLD = 0.1
TOP_K = 5
# 参数扫描网格：top_k 与 dense_weight 正交，精排候选数只在 --upgrade 且有 Key 时扫
SWEEP_TOP_KS = (3, 5, 10)
SWEEP_DENSE_WEIGHTS = (0.3, 0.5, 0.7, 0.9)
SWEEP_RERANK_CANDIDATES = (5, 10, 20)
# 门槛：允许相对基线下降 0.02（文档里的 ±2% 容差），同时保留绝对红线
DEFAULT_TOLERANCE = 0.02
DEFAULT_FLOOR = {"recall@5": 0.93}


def _ndcg(hits: list[str], expected: set[str], top_k: int = TOP_K) -> float:
    dcg = 0.0
    for index, material_id in enumerate(hits[:top_k]):
        if material_id in expected:
            dcg += 1 / math.log2(index + 2)
    ideal_hits = min(len(expected), top_k)
    idcg = sum(1 / math.log2(index + 2) for index in range(ideal_hits))
    return dcg / idcg if idcg else 0.0


def score_ranking(ids: list[str], expected: set[str], top_k: int = TOP_K) -> dict[str, float]:
    """对一条排名结果算五项指标，素材检索与工具检索共用同一套口径。"""

    relevant = len(expected & set(ids))
    recall = relevant / len(expected) if expected else 0.0
    # 分母用实际返回条数：语料不足 K 条时不按 K 虚增惩罚
    precision = relevant / len(ids) if ids else 0.0
    hit_rate = 1.0 if relevant else 0.0
    mrr = 0.0
    for rank, item in enumerate(ids, start=1):
        if item in expected:
            mrr = 1 / rank
            break
    return {
        f"recall@{top_k}": recall,
        f"precision@{top_k}": precision,
        f"ndcg@{top_k}": _ndcg(ids, expected, top_k),
        "mrr": mrr,
        f"hit_rate@{top_k}": hit_rate,
    }


def evaluate(
    fusion_mode: str,
    embedding_provider: EmbeddingProvider | None = None,
    reranker: Reranker | None = None,
    dense_weight: float | None = None,
    cases: list[dict] | None = None,
    materials: list[dict] | None = None,
    top_k: int = TOP_K,
    rerank_candidate_k: int | None = None,
) -> dict[str, float]:
    case_rows = cases if cases is not None else json.loads(CASES_PATH.read_text(encoding="utf-8"))
    # 显式传空实现：评测默认不依赖外部服务，结果可复现
    backend = LocalHybridBackend(
        fusion_mode=fusion_mode,
        dense_weight=dense_weight,
        embedding_provider=embedding_provider or NoneEmbeddingProvider(),
        reranker=reranker or NoneReranker(),
        materials=materials,
        rerank_candidate_k=rerank_candidate_k,
    )
    recalls: list[float] = []
    precisions: list[float] = []
    ndcgs: list[float] = []
    mrrs: list[float] = []
    hit_rates: list[float] = []

    for case in case_rows:
        expected = set(case["expected_ids"])
        hits = backend.search(case["query"], top_k=top_k, product_id=case["product_id"])
        ids = [hit.material_id for hit in hits]
        metrics = score_ranking(ids, expected, top_k)
        recalls.append(metrics[f"recall@{top_k}"])
        precisions.append(metrics[f"precision@{top_k}"])
        ndcgs.append(metrics[f"ndcg@{top_k}"])
        mrrs.append(metrics["mrr"])
        hit_rates.append(metrics[f"hit_rate@{top_k}"])

    return {
        f"recall@{top_k}": round(sum(recalls) / len(recalls), 4),
        f"precision@{top_k}": round(sum(precisions) / len(precisions), 4),
        f"ndcg@{top_k}": round(sum(ndcgs) / len(ndcgs), 4),
        "mrr": round(sum(mrrs) / len(mrrs), 4),
        f"hit_rate@{top_k}": round(sum(hit_rates) / len(hit_rates), 4),
    }


def evaluate_extended(
    fusion_mode: str,
    embedding_provider: EmbeddingProvider | None = None,
    reranker: Reranker | None = None,
    dense_weight: float | None = None,
    top_k: int = TOP_K,
    rerank_candidate_k: int | None = None,
) -> dict[str, float]:
    """扩展集：24 个真实候选 × 9 类素材 = 216 素材，120 条中英文 query。"""

    cases = json.loads(EXT_CASES_PATH.read_text(encoding="utf-8"))
    materials = json.loads(EXT_CORPUS_PATH.read_text(encoding="utf-8"))
    return evaluate(
        fusion_mode,
        embedding_provider,
        reranker,
        dense_weight,
        cases=cases,
        materials=materials,
        top_k=top_k,
        rerank_candidate_k=rerank_candidate_k,
    )


def _metric_values(result: dict[str, float], top_k: int) -> tuple[float, float, float, float, float]:
    return (
        result[f"recall@{top_k}"],
        result[f"precision@{top_k}"],
        result[f"ndcg@{top_k}"],
        result["mrr"],
        result[f"hit_rate@{top_k}"],
    )


def _print_row(backend_name: str, rerank_name: str, fusion: str, result: dict[str, float], top_k: int) -> None:
    recall, precision, ndcg, mrr, hit_rate = _metric_values(result, top_k)
    print(
        f"{fusion}/{backend_name}/{rerank_name}\t"
        f"{recall}\t{precision}\t{ndcg}\t{mrr}\t{hit_rate}"
    )


def export_mteb(directory: Path) -> int:
    """导出 MTEB 三件套：corpus / queries / qrels（qrels 只标相关性，不存答案）。"""

    if not EXT_CASES_PATH.exists() or not EXT_CORPUS_PATH.exists():
        print("# 缺少扩展集文件，无法导出 MTEB 三件套")
        return 1

    cases = json.loads(EXT_CASES_PATH.read_text(encoding="utf-8"))
    materials = json.loads(EXT_CORPUS_PATH.read_text(encoding="utf-8"))
    directory.mkdir(parents=True, exist_ok=True)

    with (directory / "corpus.jsonl").open("w", encoding="utf-8") as handle:
        for material in materials:
            try:
                tags = json.loads(material.get("tags_json") or "[]")
            except json.JSONDecodeError:
                tags = []
            text = " ".join(
                [material.get("asset_type") or "", material.get("object_key") or "", *[str(tag) for tag in tags]]
            ).strip()
            handle.write(
                json.dumps(
                    {"id": material["id"], "title": material.get("asset_type") or "", "text": text},
                    ensure_ascii=False,
                )
                + "\n"
            )

    with (directory / "queries.jsonl").open("w", encoding="utf-8") as handle:
        for index, case in enumerate(cases, start=1):
            handle.write(
                json.dumps({"id": f"q{index:03d}", "text": case["query"]}, ensure_ascii=False) + "\n"
            )

    with (directory / "qrels.jsonl").open("w", encoding="utf-8") as handle:
        for index, case in enumerate(cases, start=1):
            for material_id in case["expected_ids"]:
                handle.write(
                    json.dumps(
                        {"query-id": f"q{index:03d}", "corpus-id": material_id, "score": 1},
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    print(
        f"MTEB 三件套已导出到 {directory}："
        f"corpus {len(materials)} 条 / queries {len(cases)} 条 / qrels {sum(len(case['expected_ids']) for case in cases)} 条"
    )
    return 0


def run_sweep(upgrade: bool, csv_path: Path) -> int:
    """参数扫描：结构固定为 weighted，扫 top_k 与 dense_weight；有 Key 时再扫精排候选数。"""

    hashing = HashingEmbeddingProvider(settings.embedding_dimensions)
    rows: list[dict[str, Any]] = []

    for top_k in SWEEP_TOP_KS:
        for dense_weight in SWEEP_DENSE_WEIGHTS:
            result = evaluate_extended(
                "weighted", hashing, None, dense_weight=dense_weight, top_k=top_k
            )
            recall, precision, ndcg, mrr, hit_rate = _metric_values(result, top_k)
            rows.append(
                {
                    "group": "weighted+hashing",
                    "top_k": top_k,
                    "dense_weight": dense_weight,
                    "rerank_candidate_k": "",
                    "recall": recall,
                    "precision": precision,
                    "ndcg": ndcg,
                    "mrr": mrr,
                    "hit_rate": hit_rate,
                }
            )

    reranker = build_reranker()
    if upgrade and reranker.available():
        for candidate_k in SWEEP_RERANK_CANDIDATES:
            result = evaluate_extended(
                "weighted", hashing, reranker, top_k=TOP_K, rerank_candidate_k=candidate_k
            )
            recall, precision, ndcg, mrr, hit_rate = _metric_values(result, TOP_K)
            rows.append(
                {
                    "group": f"weighted+hashing+{reranker.id}",
                    "top_k": TOP_K,
                    "dense_weight": settings.fusion_dense_weight,
                    "rerank_candidate_k": candidate_k,
                    "recall": recall,
                    "precision": precision,
                    "ndcg": ndcg,
                    "mrr": mrr,
                    "hit_rate": hit_rate,
                }
            )
    else:
        print("# 精排未启用：加 --upgrade 且配置 YF_RERANK_* Key 才会扫 rerank_candidate_k")

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "group",
                "top_k",
                "dense_weight",
                "rerank_candidate_k",
                "recall",
                "precision",
                "ndcg",
                "mrr",
                "hit_rate",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"扫描结果已写入 {csv_path}")
    for top_k in SWEEP_TOP_KS:
        subset = [row for row in rows if row["top_k"] == top_k and row["group"] == "weighted+hashing"]
        best = max(subset, key=lambda row: (row["ndcg"], row["recall"]))
        print(
            f"top_k={top_k:<3} 最佳 dense_weight={best['dense_weight']}  "
            f"recall={best['recall']} precision={best['precision']} ndcg={best['ndcg']} mrr={best['mrr']}"
        )
    overall = max(rows, key=lambda row: (row["ndcg"], row["recall"]))
    print(
        "全局最佳（按 NDCG）："
        f"group={overall['group']} top_k={overall['top_k']} dense_weight={overall['dense_weight']} "
        f"rerank_candidate_k={overall['rerank_candidate_k'] or '-'} ndcg={overall['ndcg']}"
    )
    return 0


def evaluate_labeled(
    fusion_mode: str = "weighted",
    embedding_provider: EmbeddingProvider | None = None,
    reranker: Reranker | None = None,
    dense_weight: float | None = None,
    negative_threshold: float = NEGATIVE_THRESHOLD,
) -> dict[str, Any]:
    """带场景标签的样本集：每个场景各自算指标与通过率，负向样本单独看拒答。

    通过判定：正向样本 Recall@5 == 1.0（期望素材全部进前 5）；负向样本所有命中分数 < 阈值。
    """

    cases = json.loads(LABELED_CASES_PATH.read_text(encoding="utf-8"))
    materials = json.loads(EXT_CORPUS_PATH.read_text(encoding="utf-8"))
    backend = LocalHybridBackend(
        fusion_mode=fusion_mode,
        dense_weight=dense_weight,
        embedding_provider=embedding_provider or NoneEmbeddingProvider(),
        reranker=reranker or NoneReranker(),
        materials=materials,
    )

    rows: list[dict[str, Any]] = []
    per_scenario: dict[str, dict[str, list[float]]] = {}
    for case in cases:
        expected = set(case["expected_ids"])
        hits = backend.search(case["query"], top_k=TOP_K, product_id=case["product_id"])
        ids = [hit.material_id for hit in hits]
        scenario = case["scenario"]
        bucket = per_scenario.setdefault(scenario, {"recall": [], "ndcg": [], "mrr": [], "pass": []})
        if scenario == "negative":
            top_score = max((hit.score for hit in hits), default=0.0)
            passed = top_score < negative_threshold
            bucket["pass"].append(1.0 if passed else 0.0)
            rows.append(
                {
                    "id": case["id"],
                    "scenario": scenario,
                    "goal": case.get("goal", ""),
                    "query": case["query"],
                    "returned": ids[:3],
                    "top_score": round(top_score, 4),
                    "passed": passed,
                }
            )
            continue

        metrics = score_ranking(ids, expected, TOP_K)
        passed = metrics[f"recall@{TOP_K}"] >= 1.0
        bucket["recall"].append(metrics[f"recall@{TOP_K}"])
        bucket["ndcg"].append(metrics[f"ndcg@{TOP_K}"])
        bucket["mrr"].append(metrics["mrr"])
        bucket["pass"].append(1.0 if passed else 0.0)
        rows.append(
            {
                "id": case["id"],
                "scenario": scenario,
                "goal": case.get("goal", ""),
                "query": case["query"],
                "expected": sorted(expected),
                "returned": ids,
                "missing": sorted(expected - set(ids)),
                "passed": passed,
                "metrics": {key: round(value, 4) for key, value in metrics.items()},
            }
        )

    def mean(values: list[float]) -> float:
        return round(sum(values) / len(values), 4) if values else 0.0

    by_scenario = {
        scenario: {
            "cases": len(bucket["pass"]),
            "pass_rate": mean(bucket["pass"]),
            "recall@5": mean(bucket["recall"]) if bucket["recall"] else None,
            "ndcg@5": mean(bucket["ndcg"]) if bucket["ndcg"] else None,
            "mrr": mean(bucket["mrr"]) if bucket["mrr"] else None,
        }
        for scenario, bucket in per_scenario.items()
    }
    overall = {
        "cases": len(rows),
        "pass_rate": mean([1.0 if row["passed"] else 0.0 for row in rows]),
        "scenarios": sorted(by_scenario),
    }
    return {"dataset": f"labeled: {len(rows)} cases / {len(by_scenario)} scenarios",
            "by_scenario": by_scenario, "overall": overall, "rows": rows}


def run_labeled(upgrade: bool, negative_threshold: float, out: Path | None, persist: bool = False) -> int:
    hashing = HashingEmbeddingProvider(settings.embedding_dimensions)
    variants: list[tuple[str, EmbeddingProvider | None, Reranker | None]] = [
        ("lexical", None, None),
        ("hashing", hashing, None),
    ]
    if upgrade:
        configured = build_embedding_provider()
        reranker = build_reranker()
        if configured.available():
            variants.append((configured.id, configured, None))
        if reranker.available():
            variants.append(("lexical+rerank", None, reranker))
            if configured.available():
                variants.append((f"{configured.id}+rerank", configured, reranker))

    print("variant\tscenario\tcases\tpass_rate\trecall@5\tndcg@5\tmrr")
    reports: dict[str, Any] = {}
    for name, provider, reranker in variants:
        report = evaluate_labeled(
            "weighted", provider, reranker, negative_threshold=negative_threshold
        )
        reports[name] = report
        for scenario, item in report["by_scenario"].items():
            print(
                f"{name}\t{scenario}\t{item['cases']}\t{item['pass_rate']}\t"
                f"{item['recall@5']}\t{item['ndcg@5']}\t{item['mrr']}"
            )
        print(f"{name}\tALL\t{report['overall']['cases']}\t{report['overall']['pass_rate']}\t-\t-\t-")
        if persist:
            from .store import save_run

            saved = save_run(
                "labeled_retrieval",
                name,
                [
                    {
                        "id": row["id"],
                        "query": row["query"],
                        "scenario": row["scenario"],
                        "goal": row.get("goal", ""),
                        "expected": row.get("expected", []),
                        "passed": row["passed"],
                        "metrics": row.get("metrics", {"top_score": row.get("top_score")}),
                    }
                    for row in report["rows"]
                ],
            )
            print(f"{name}\t已落库 run_id={saved}")

    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"明细已写入 {out}")
    return 0


def update_baseline() -> int:
    result = evaluate_extended("weighted")
    payload = {
        "dataset": "extended: 216 materials / 120 queries",
        "config": "fusion=weighted, embedding=none(lexical), reranker=none, top_k=5",
        "metrics": result,
        "tolerance": DEFAULT_TOLERANCE,
        "floor": DEFAULT_FLOOR,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    BASELINE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"基线已写入 {BASELINE_PATH}")
    print("metrics:", json.dumps(result, ensure_ascii=False))
    return 0


def run_gate() -> int:
    """相对基线门槛：优化项不得下降超过容差，红线指标不得低于绝对下限。"""

    if not BASELINE_PATH.exists():
        print("# 缺少基线文件，先跑 --extended --update-baseline")
        return 1
    payload = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    baseline = payload.get("metrics") or {}
    tolerance = float(payload.get("tolerance", DEFAULT_TOLERANCE))
    floor = payload.get("floor") or DEFAULT_FLOOR

    current = evaluate_extended("weighted")
    failures: list[str] = []
    print(f"gate: {payload.get('dataset')} | {payload.get('config')}")
    print("metric\tcurrent\tbaseline\tdelta\tverdict")
    for key, base_value in baseline.items():
        current_value = float(current.get(key, 0.0))
        base_value = float(base_value)
        delta = round(current_value - base_value, 4)
        passed = current_value >= base_value - tolerance
        print(f"{key}\t{current_value}\t{base_value}\t{delta:+.4f}\t{'PASS' if passed else 'FAIL'}")
        if not passed:
            failures.append(f"{key} 下降 {abs(delta)} > 容差 {tolerance}")

    for key, minimum in floor.items():
        current_value = float(current.get(key, 0.0))
        passed = current_value >= float(minimum)
        print(f"floor {key}\t{current_value}\t>={minimum}\t-\t{'PASS' if passed else 'FAIL'}")
        if not passed:
            failures.append(f"{key} 低于红线 {minimum}")

    if failures:
        print("GATE FAIL: " + "; ".join(failures))
        return 1
    print("GATE PASS")
    return 0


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
    parser.add_argument("--sweep", action="store_true", help="参数扫描：top_k × dense_weight")
    parser.add_argument(
        "--sweep-csv",
        default=str(Path("data/logs/retrieval_sweep.csv")),
        help="扫描结果 CSV 路径，默认 data/logs/retrieval_sweep.csv",
    )
    parser.add_argument("--gate", action="store_true", help="与基线比对，失败退出码 1")
    parser.add_argument("--labeled", action="store_true", help="跑带场景标签的样本集（25 条 / 5 场景）")
    parser.add_argument(
        "--negative-threshold", type=float, default=NEGATIVE_THRESHOLD,
        help="负向样本判定阈值，命中分数都低于它才算正确拒答",
    )
    parser.add_argument("--labeled-out", default="", help="场景评测明细输出路径")
    parser.add_argument("--persist", action="store_true", help="把本次结果写入 eval_case / eval_result")
    parser.add_argument("--update-baseline", action="store_true", help="用当前扩展集结果更新基线 JSON")
    parser.add_argument("--export-mteb", metavar="DIR", help="导出 MTEB 三件套到目录")
    args = parser.parse_args()

    if args.labeled:
        out = Path(args.labeled_out) if args.labeled_out else None
        raise SystemExit(run_labeled(args.upgrade, args.negative_threshold, out, args.persist))
    if args.gate:
        raise SystemExit(run_gate())
    if args.update_baseline:
        raise SystemExit(update_baseline())
    if args.export_mteb:
        raise SystemExit(export_mteb(Path(args.export_mteb)))
    if args.sweep:
        raise SystemExit(run_sweep(args.upgrade, Path(args.sweep_csv)))

    runner = evaluate_extended if args.extended else evaluate
    prefix = "ext/" if args.extended else ""

    print("config\trecall\tprecision\tndcg\tmrr\thit_rate")
    for mode in ("weighted", "rrf", "wrrf"):
        _print_row("lexical", "none", prefix + mode, runner(mode), TOP_K)

    hashing = HashingEmbeddingProvider(settings.embedding_dimensions)
    _print_row("hashing", "none", prefix + "weighted", runner("weighted", hashing), TOP_K)

    if not args.upgrade:
        return

    configured = build_embedding_provider()
    if configured.available():
        _print_row(configured.id, "none", prefix + "weighted", runner("weighted", configured), TOP_K)
    else:
        print(f"# embedding provider {settings.embedding_provider} 未配置 Key，跳过在线向量")

    reranker = build_reranker()
    if reranker.available():
        # 同时看「纯词法 + 精排」和「向量 + 精排」，判断收益来自哪一层
        _print_row("lexical", reranker.id, prefix + "weighted", runner("weighted", reranker=reranker), TOP_K)
        if configured.available():
            _print_row(
                configured.id,
                reranker.id,
                prefix + "weighted",
                runner("weighted", configured, reranker),
                TOP_K,
            )
    else:
        print(f"# rerank provider {settings.rerank_provider} 未配置 Key，跳过精排")


if __name__ == "__main__":
    main()
