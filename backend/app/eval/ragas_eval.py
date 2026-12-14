"""生成侧评测：RAGAS 口径的 Faithfulness 与 AnswerCorrectness。

数据在 `ragas_cases.jsonl`：user_input / reference / retrieved_contexts / response。
无 live 模型时 SKIP（与 `--upgrade` 一致），不影响离线流程。

用法（在 backend 目录）：
    py -3.11 -m app.eval.ragas_eval
    py -3.11 -m app.eval.ragas_eval --limit 5 --out data/logs/ragas_eval.json
    py -3.11 -m app.eval.ragas_eval --min-faithfulness 0.8
"""

from __future__ import annotations

import argparse
import difflib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..amazon import llm
from ..services.retrieval.embedding import build_embedding_provider, cosine

CASES_PATH = Path(__file__).with_name("ragas_cases.jsonl")


def _json_block(text: str) -> dict[str, Any]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型没有返回 JSON")
    return json.loads(text[start:end + 1])


def _judge_faithfulness(contexts: list[str], response: str) -> tuple[float, list[dict[str, Any]]]:
    numbered = "\n".join(f"[{index}] {text}" for index, text in enumerate(contexts, start=1))
    content, _ = llm.chat(
        [
            {
                "role": "system",
                "content": "你是严格的评测员。只输出 JSON，不要解释。",
            },
            {
                "role": "user",
                "content": (
                    "把回答拆成尽量少的独立陈述句，逐句判断能否由给定上下文支持。\n"
                    "判定标准：只要某一条上下文明确支持该陈述（同义改写、缩写也算），就标 supported=true，"
                    "并在 evidence 填该上下文的编号；需要上下文之外的常识或参数才能成立的，标 false，evidence=0。\n"
                    "输出 JSON：{\"statements\":[{\"text\":\"...\",\"supported\":true,\"evidence\":1}]}\n\n"
                    f"上下文：\n{numbered}\n\n回答：\n{response}"
                ),
            },
        ],
        temperature=0.0,
        max_tokens=800,
    )
    payload = _json_block(content)
    statements = payload.get("statements") or []
    if not statements:
        raise ValueError("没有拆出陈述句")
    supported = 0
    for item in statements:
        evidence = item.get("evidence")
        if item.get("supported") is True and isinstance(evidence, int) and 1 <= evidence <= len(contexts):
            supported += 1
    return supported / len(statements), statements


def _judge_facts(reference: str, response: str) -> dict[str, int]:
    content, _ = llm.chat(
        [
            {
                "role": "system",
                "content": "你是事实核对员。只输出 JSON，不要解释。",
            },
            {
                "role": "user",
                "content": (
                    "把回答与标准答案做事实对比，按陈述句计数：\n"
                    "TP=回答中与标准答案一致的正确事实；FP=回答中标准答案没有或说错的事实；"
                    "FN=标准答案有但回答漏掉的事实。\n"
                    "输出 JSON：{\"tp\":0,\"fp\":0,\"fn\":0}\n\n"
                    f"标准答案：\n{reference}\n\n回答：\n{response}"
                ),
            },
        ],
        temperature=0.0,
        max_tokens=300,
    )
    payload = _json_block(content)
    return {
        "tp": max(0, int(payload.get("tp") or 0)),
        "fp": max(0, int(payload.get("fp") or 0)),
        "fn": max(0, int(payload.get("fn") or 0)),
    }


def fact_f1(counts: dict[str, int]) -> float:
    tp, fp, fn = counts["tp"], counts["fp"], counts["fn"]
    denominator = 2 * tp + fp + fn
    return 1.0 if denominator == 0 else 2 * tp / denominator


def _semantic_similarity(reference: str, response: str) -> tuple[float, str]:
    provider = build_embedding_provider()
    if provider.available():
        vectors = provider.embed([reference, response])
        if vectors and len(vectors) == 2 and vectors[0] and vectors[1]:
            return max(0.0, cosine(vectors[0], vectors[1])), provider.id
    ratio = difflib.SequenceMatcher(None, reference, response).ratio()
    return ratio, "difflib"


def answer_correctness(reference: str, response: str) -> tuple[float, dict[str, Any]]:
    counts = _judge_facts(reference, response)
    f1 = fact_f1(counts)
    similarity, backend = _semantic_similarity(reference, response)
    score = 0.75 * f1 + 0.25 * similarity
    return score, {"fact_f1": round(f1, 4), "similarity": round(similarity, 4), "similarity_backend": backend, **counts}


def load_cases(path: Path = CASES_PATH) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="RAGAS 口径生成评测")
    parser.add_argument("--cases", default=str(CASES_PATH))
    parser.add_argument("--out", default=str(Path("data/logs/ragas_eval.json")))
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 条，0 表示全部")
    parser.add_argument("--only", default="", help="只跑指定 id，逗号分隔，例如 ragas_014")
    parser.add_argument("--min-faithfulness", type=float, default=None)
    args = parser.parse_args()

    if not llm.available():
        print("SKIP: 未启用 live 模型（YF_MODEL_MODE=mock 或缺少 Key），不跑 RAGAS")
        return 0

    cases = load_cases(Path(args.cases))
    if args.only:
        wanted = {item.strip() for item in args.only.split(",") if item.strip()}
        cases = [case for case in cases if case["id"] in wanted]
    if args.limit > 0:
        cases = cases[: args.limit]

    rows: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        try:
            faithfulness, statements = _judge_faithfulness(case["retrieved_contexts"], case["response"])
            correctness, detail = answer_correctness(case["reference"], case["response"])
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL\t{case['id']}\t{exc}")
            return 1
        rows.append(
            {
                "id": case["id"],
                "user_input": case["user_input"],
                "faithfulness": round(faithfulness, 4),
                "answer_correctness": round(correctness, 4),
                "detail": detail,
                "statements": statements,
            }
        )
        print(
            f"{index:02d}/{len(cases)}\t{case['id']}\t"
            f"faithfulness={faithfulness:.4f}\tcorrectness={correctness:.4f}"
        )

    summary = {
        "faithfulness": round(sum(row["faithfulness"] for row in rows) / len(rows), 4),
        "answer_correctness": round(sum(row["answer_correctness"] for row in rows) / len(rows), 4),
    }
    print("\n汇总（逐条平均）:", json.dumps(summary, ensure_ascii=False))
    output = {
        "dataset": f"ragas_cases: {len(rows)} rows",
        "model": llm.describe().get("model"),
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metrics": summary,
        "rows": rows,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"明细已写入 {out_path}")

    if args.min_faithfulness is not None and summary["faithfulness"] < args.min_faithfulness:
        print(f"GATE FAIL: faithfulness {summary['faithfulness']} < {args.min_faithfulness}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
