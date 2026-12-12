"""本地混合检索：BM25 + 词频余弦 + Weighted / RRF / Weighted RRF。

P0 只有 8 个素材，本地检索足够；
Milvus 版本在 Phase 11 作为可选后端接入。
"""

from __future__ import annotations

import json
import math
import re
import statistics
from collections import Counter

from ...config import settings
from ...graph import repository as repo
from .base import RetrievalHit

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = {"the", "a", "an", "and", "or", "for", "with", "to", "of", "in", "on", "by", "is", "are"}


def _tokens(text: str) -> list[str]:
    return [token for token in TOKEN_RE.findall((text or "").lower()) if token not in STOPWORDS]


def _maxnorm(values: list[float]) -> list[float]:
    """Dense 余弦本身已在 0-1，Sparse 用 max 归一化。

    不用 Min-Max：小语料下会把 Top1 强行拉到 1.0，
    导致 0.75 阈值失真。
    """

    if not values:
        return []
    high = max(values)
    if high <= 0:
        return [0.0 for _ in values]
    return [value / high for value in values]


class LocalHybridBackend:
    """BM25 稀疏 + 词频余弦，支持三种融合策略。"""

    def __init__(
        self,
        fusion_mode: str | None = None,
        dense_weight: float | None = None,
        rrf_k: int | None = None,
    ) -> None:
        self.fusion_mode = fusion_mode or settings.fusion_mode
        self.dense_weight = settings.fusion_dense_weight if dense_weight is None else dense_weight
        self.rrf_k = settings.fusion_rrf_k if rrf_k is None else rrf_k

    def _documents(self, product_id: str | None) -> list[dict]:
        materials = repo.get_materials()
        if product_id:
            materials = [m for m in materials if m.get("product_id") == product_id]
        docs = []
        for material in materials:
            try:
                tags = json.loads(material.get("tags_json") or "[]")
            except Exception:
                tags = []
            text = " ".join(
                [
                    material.get("asset_type") or "",
                    material.get("object_key") or "",
                    " ".join(tags),
                ]
            )
            docs.append({"material": material, "tags": tags, "tokens": _tokens(text)})
        return docs

    def search(self, query: str, top_k: int = 20, product_id: str | None = None) -> list[RetrievalHit]:
        docs = self._documents(product_id)
        if not docs:
            return []

        query_tokens = _tokens(query)
        if not query_tokens:
            return []

        doc_tokens = [doc["tokens"] for doc in docs]
        avgdl = statistics.mean(len(tokens) for tokens in doc_tokens) or 1.0
        df = Counter()
        for tokens in doc_tokens:
            for token in set(tokens):
                df[token] += 1
        n_docs = len(docs)
        q_count = Counter(query_tokens)

        raw: list[dict] = []
        for doc, tokens in zip(docs, doc_tokens):
            tf = Counter(tokens)
            dl = len(tokens) or 1
            sparse = 0.0
            for token in query_tokens:
                if not tf[token]:
                    continue
                idf = math.log((n_docs - df[token] + 0.5) / (df[token] + 0.5) + 1)
                sparse += idf * (tf[token] * 2.2) / (tf[token] + 1.2 * (0.25 + 0.75 * dl / avgdl))

            dot = sum(q_count[token] * tf[token] for token in q_count)
            q_norm = math.sqrt(sum(value * value for value in q_count.values())) or 1.0
            d_norm = math.sqrt(sum(value * value for value in tf.values())) or 1.0
            dense = dot / (q_norm * d_norm)

            raw.append({"doc": doc, "dense": dense, "sparse": sparse})

        dense_scores = [item["dense"] for item in raw]
        sparse_scores = _maxnorm([item["sparse"] for item in raw])

        dense_order = sorted(range(n_docs), key=lambda index: raw[index]["dense"], reverse=True)
        sparse_order = sorted(range(n_docs), key=lambda index: raw[index]["sparse"], reverse=True)
        dense_rank = {index: rank + 1 for rank, index in enumerate(dense_order)}
        sparse_rank = {index: rank + 1 for rank, index in enumerate(sparse_order)}

        scores: list[float] = []
        for index, item in enumerate(raw):
            if self.fusion_mode == "weighted":
                score = self.dense_weight * dense_scores[index] + (1 - self.dense_weight) * sparse_scores[index]
            elif self.fusion_mode == "rrf":
                score = 1 / (self.rrf_k + dense_rank[index]) + 1 / (self.rrf_k + sparse_rank[index])
            else:  # wrrf
                score = self.dense_weight / (self.rrf_k + dense_rank[index]) + (
                    1 - self.dense_weight
                ) / (self.rrf_k + sparse_rank[index])
            scores.append(score)

        if self.fusion_mode in ("rrf", "wrrf"):
            max_score = max(scores) or 1.0
            scores = [score / max_score for score in scores]

        hits = [
            RetrievalHit(
                material_id=item["doc"]["material"]["id"],
                asset_type=item["doc"]["material"]["asset_type"],
                score=round(scores[index], 4),
                tags=item["doc"]["tags"],
                object_key=item["doc"]["material"].get("object_key", ""),
                product_id=item["doc"]["material"].get("product_id"),
                dense_score=round(dense_scores[index], 4),
                sparse_score=round(sparse_scores[index], 4),
                dense_rank=dense_rank[index],
                sparse_rank=sparse_rank[index],
            )
            for index, item in enumerate(raw)
        ]
        hits.sort(key=lambda hit: hit.score, reverse=True)
        return hits[:top_k]
