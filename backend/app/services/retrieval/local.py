"""本地混合检索：BM25 + 稠密层 + Weighted / RRF / Weighted RRF。

三段可替换：
- 稀疏：BM25（语料内统计，始终可用）
- 稠密：EmbeddingProvider（none → 词频余弦；hashing 离线；openai 语义）
- 精排：Reranker（none → 融合分；dashscope → /rerank）

外部依赖失败时逐级回退，检索本身不报错。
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
from .embedding import EmbeddingProvider, cosine, get_embedding_provider
from .rerank import Reranker, get_reranker

TOKEN_RE = re.compile(r"[a-z0-9]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
STOPWORDS = {"the", "a", "an", "and", "or", "for", "with", "to", "of", "in", "on", "by", "is", "are"}
# 精排时保留的融合分先验权重，防止纯 rerank 覆盖强词法证据
RERANK_PRIOR_WEIGHT = 0.3


def _tokens(text: str) -> list[str]:
    lower = (text or "").lower()
    tokens = [token for token in TOKEN_RE.findall(lower) if token not in STOPWORDS]
    # 中文按二元组切分，否则中文 query 在 BM25 / 词频余弦里召回为 0
    for match in CJK_RE.finditer(lower):
        run = match.group()
        if len(run) == 1:
            tokens.append(run)
            continue
        tokens.extend(run[index:index + 2] for index in range(len(run) - 1))
    return tokens


def material_text(material: dict, tags: list[str]) -> str:
    """素材的可检索文本：类型 + 对象 key + 标签，检索与精排共用一份，避免两套口径。"""

    return " ".join(
        [
            material.get("asset_type") or "",
            material.get("object_key") or "",
            " ".join(tags),
        ]
    ).strip()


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
    """BM25 稀疏 + 可替换稠密 + 可替换精排，支持三种融合策略。"""

    def __init__(
        self,
        fusion_mode: str | None = None,
        dense_weight: float | None = None,
        rrf_k: int | None = None,
        embedding_provider: EmbeddingProvider | None = None,
        reranker: Reranker | None = None,
        materials: list[dict] | None = None,
        rerank_candidate_k: int | None = None,
    ) -> None:
        self.fusion_mode = fusion_mode or settings.fusion_mode
        self.dense_weight = settings.fusion_dense_weight if dense_weight is None else dense_weight
        self.rrf_k = settings.fusion_rrf_k if rrf_k is None else rrf_k
        self.rerank_candidate_k = (
            settings.rerank_candidate_k if rerank_candidate_k is None else rerank_candidate_k
        )
        self.embedding_provider = (
            embedding_provider if embedding_provider is not None else get_embedding_provider()
        )
        self.reranker = reranker if reranker is not None else get_reranker()
        # 评测可以传入独立语料，避免依赖演示库
        self.materials = materials

    def _documents(self, product_id: str | None) -> list[dict]:
        materials = self.materials if self.materials is not None else repo.get_materials()
        if product_id:
            materials = [m for m in materials if m.get("product_id") == product_id]
        docs = []
        for material in materials:
            try:
                tags = json.loads(material.get("tags_json") or "[]")
            except Exception:
                tags = []
            text = material_text(material, tags)
            docs.append(
                {"material": material, "tags": tags, "text": text, "tokens": _tokens(text)}
            )
        return docs

    def _dense_scores(
        self, query: str, docs: list[dict], query_tokens: list[str]
    ) -> tuple[list[float], str]:
        """优先 embedding；不可用或失败时回到词频余弦。"""

        lexical: list[float] = []
        q_count = Counter(query_tokens)
        q_norm = math.sqrt(sum(value * value for value in q_count.values())) or 1.0
        for doc in docs:
            tf = Counter(doc["tokens"])
            if not q_count or not tf:
                lexical.append(0.0)
                continue
            dot = sum(q_count[token] * tf[token] for token in q_count)
            d_norm = math.sqrt(sum(value * value for value in tf.values())) or 1.0
            lexical.append(dot / (q_norm * d_norm))

        provider = self.embedding_provider
        if provider is None or not provider.available():
            return lexical, "tf-cosine"

        texts = [doc["text"] for doc in docs]
        try:
            vectors = provider.embed([query] + texts)
        except Exception:
            return lexical, "tf-cosine"
        if not vectors or len(vectors) != len(docs) + 1 or not vectors[0]:
            return lexical, "tf-cosine"
        query_vector = vectors[0]
        embedded = [cosine(query_vector, vector) for vector in vectors[1:]]
        # 全 0 说明查询没有可用特征（例如纯符号），别用 0 覆盖词法结果
        if not any(score > 0 for score in embedded):
            return lexical, "tf-cosine"
        return embedded, provider.id

    def _rerank(self, query: str, hits: list[RetrievalHit], doc_text: dict[str, str]) -> list[RetrievalHit]:
        reranker = self.reranker
        if reranker is None or not reranker.available() or not hits:
            return hits
        candidate_k = max(1, min(self.rerank_candidate_k, len(hits)))
        candidates = hits[:candidate_k]
        documents = [doc_text.get(hit.material_id, "") for hit in candidates]
        try:
            scores = reranker.rerank(query, documents, top_n=len(candidates))
        except Exception:
            return hits
        if not scores or len(scores) != len(candidates):
            return hits
        # 精排分做主序，融合分留 30% 先验：避免纯 rerank 把强词法命中的素材挤下去
        def blended(index: int) -> float:
            return (1 - RERANK_PRIOR_WEIGHT) * scores[index] + RERANK_PRIOR_WEIGHT * candidates[index].score

        order = sorted(range(len(candidates)), key=blended, reverse=True)
        reranked: list[RetrievalHit] = []
        for index in order:
            hit = candidates[index]
            hit.rerank_score = round(scores[index], 4)
            hit.rerank_backend = reranker.id
            reranked.append(hit)
        return reranked + hits[candidate_k:]

    def search(self, query: str, top_k: int = 20, product_id: str | None = None) -> list[RetrievalHit]:
        if not (query or "").strip():
            return []
        docs = self._documents(product_id)
        if not docs:
            return []

        query_tokens = _tokens(query)
        if not query_tokens and not self.embedding_provider.available():
            return []

        doc_tokens = [doc["tokens"] for doc in docs]
        avgdl = statistics.mean(len(tokens) for tokens in doc_tokens) or 1.0
        df = Counter()
        for tokens in doc_tokens:
            for token in set(tokens):
                df[token] += 1
        n_docs = len(docs)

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
            raw.append({"doc": doc, "sparse": sparse})

        dense_scores, dense_backend = self._dense_scores(query, docs, query_tokens)
        sparse_scores = _maxnorm([item["sparse"] for item in raw])

        dense_order = sorted(range(n_docs), key=lambda index: dense_scores[index], reverse=True)
        sparse_order = sorted(range(n_docs), key=lambda index: raw[index]["sparse"], reverse=True)
        dense_rank = {index: rank + 1 for rank, index in enumerate(dense_order)}
        sparse_rank = {index: rank + 1 for rank, index in enumerate(sparse_order)}

        scores: list[float] = []
        for index in range(n_docs):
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
                dense_backend=dense_backend,
            )
            for index, item in enumerate(raw)
        ]
        hits.sort(key=lambda hit: hit.score, reverse=True)

        doc_text = {doc["material"]["id"]: doc["text"] for doc in docs}
        hits = self._rerank(query, hits, doc_text)
        return hits[:top_k]
