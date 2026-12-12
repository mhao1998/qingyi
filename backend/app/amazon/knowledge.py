"""Amazon 业务知识库：本地 BM25 检索 + 引用。

对应 JD 第 3 条：把平台政策、类目规则、禁词库、优质 Listing、客服/广告 SOP
做成可检索的知识库，生成和审核时带出处。

当前是本地词法检索（无需模型/向量库）；接口与 Milvus/Embedding 后端解耦，
后续替换 backend 不影响上层。
"""

from __future__ import annotations

import json
import math
import re
import statistics
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

KB_PATH = (
    Path(__file__).resolve().parents[3] / "data" / "knowledge" / "amazon" / "knowledge.jsonl"
)
LATIN_RE = re.compile(r"[a-z0-9]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def tokenize(text: str) -> list[str]:
    """英文按词，中文按字 + 二元组，保证中英文 query 都能召回。"""

    lower = (text or "").lower()
    latin = LATIN_RE.findall(lower)
    cjk = CJK_RE.findall(lower)
    bigrams = [cjk[index] + cjk[index + 1] for index in range(len(cjk) - 1)]
    return latin + cjk + bigrams


@lru_cache(maxsize=1)
def load_docs() -> tuple[dict[str, Any], ...]:
    if not KB_PATH.exists():
        return tuple()
    docs: list[dict[str, Any]] = []
    for line in KB_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            doc = json.loads(line)
        except json.JSONDecodeError:
            continue
        doc["tokens"] = tokenize(
            " ".join(
                [
                    str(doc.get("title", "")),
                    str(doc.get("category", "")),
                    " ".join(doc.get("tags", [])),
                    str(doc.get("text", "")),
                ]
            )
        )
        docs.append(doc)
    return tuple(docs)


def search_knowledge(
    query: str,
    top_k: int = 5,
    category: str | None = None,
) -> list[dict[str, Any]]:
    docs = list(load_docs())
    if category:
        docs = [doc for doc in docs if doc.get("category") == category]
    if not docs:
        return []

    query_tokens = tokenize(query)
    if not query_tokens:
        return []

    doc_tokens = [doc["tokens"] for doc in docs]
    avgdl = statistics.mean(len(tokens) for tokens in doc_tokens) or 1.0
    df = Counter()
    for tokens in doc_tokens:
        for token in set(tokens):
            df[token] += 1

    n_docs = len(docs)
    scores: list[float] = []
    for tokens in doc_tokens:
        tf = Counter(tokens)
        dl = len(tokens) or 1
        score = 0.0
        for token in query_tokens:
            if not tf[token]:
                continue
            idf = math.log((n_docs - df[token] + 0.5) / (df[token] + 0.5) + 1)
            score += idf * (tf[token] * 2.2) / (tf[token] + 1.2 * (0.25 + 0.75 * dl / avgdl))
        scores.append(score)

    high = max(scores) or 1.0
    hits: list[dict[str, Any]] = []
    for index, doc in enumerate(docs):
        if scores[index] <= 0:
            continue
        hits.append(
            {
                "id": doc.get("id", ""),
                "title": doc.get("title", ""),
                "category": doc.get("category", ""),
                "source": doc.get("source", ""),
                "source_type": doc.get("source_type", ""),
                "tags": doc.get("tags", []),
                "text": doc.get("text", ""),
                "score": round(scores[index] / high, 3),
            }
        )
    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[: max(1, min(top_k, 20))]


def build_query(product_name: str, category: str, selling_points: list[str], keywords: list[str]) -> str:
    """把「商品 + Listing/合规意图」拼成检索 query。

    只拼商品词会把评论/广告 SOP 排到前面；加固定的 Listing/合规意图词，
    保证召回标题、五点、禁词、主图这些上架前真正要看的规则。
    """

    intent = "amazon listing title bullets search terms compliance forbidden claims main image"
    parts = [intent, product_name, category, *selling_points[:2], *keywords[:3]]
    return " ".join(part for part in parts if part)
