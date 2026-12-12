"""可替换的精排层：DashScope 原生 /rerank。

精排只改排序与 `rerank_score`，不改融合分 `score`：
阈值 0.75 是按混合分配置的，精排分数量纲不同，混用会让“合格/不合格”漂移。
"""

from __future__ import annotations

import os
import time
from typing import Protocol, Sequence

import httpx

from ...config import settings


class Reranker(Protocol):
    id: str
    model: str

    def available(self) -> bool:
        ...

    def rerank(self, query: str, documents: Sequence[str], top_n: int) -> list[float] | None:
        ...


class NoneReranker:
    id = "none"
    model = ""

    def available(self) -> bool:
        return False

    def rerank(self, query: str, documents: Sequence[str], top_n: int) -> list[float] | None:
        return None


class DashScopeReranker:
    """阿里云百炼文本排序：/api/v1/services/rerank/text-rerank/text-rerank。"""

    id = "dashscope"

    def __init__(
        self,
        url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 8.0,
    ) -> None:
        self.url = url or ""
        self.api_key = (api_key or "").strip()
        self.model = model or "gte-rerank-v2"
        self.timeout_seconds = max(1.0, timeout_seconds)
        self._cooldown_until = 0.0

    def available(self) -> bool:
        return bool(self.url and self.api_key)

    def rerank(self, query: str, documents: Sequence[str], top_n: int) -> list[float] | None:
        if (
            not self.available()
            or time.monotonic() < self._cooldown_until
            or not (query or "").strip()
            or not documents
        ):
            return None
        payload = {
            "model": self.model,
            "input": {"query": query, "documents": list(documents)},
            "parameters": {
                "return_documents": False,
                "top_n": max(1, min(top_n, len(documents))),
            },
        }
        try:
            response = httpx.post(
                self.url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
                timeout=self.timeout_seconds,
            )
        except httpx.HTTPError:
            self._cooldown_until = time.monotonic() + 30
            return None
        if response.status_code != 200:
            self._cooldown_until = time.monotonic() + 30
            return None
        try:
            results = response.json()["output"]["results"]
            scores = [0.0] * len(documents)
            for item in results:
                index = int(item["index"])
                if 0 <= index < len(scores):
                    scores[index] = float(item.get("relevance_score") or 0.0)
            return scores
        except (KeyError, TypeError, ValueError):
            self._cooldown_until = time.monotonic() + 30
            return None


_reranker: Reranker | None = None


def _api_key() -> str:
    return (
        settings.rerank_api_key
        or settings.embedding_api_key
        or os.getenv("DASHSCOPE_API_KEY", "")
    )


def build_reranker() -> Reranker:
    provider = (settings.rerank_provider or "none").strip().lower()
    if provider == "dashscope":
        return DashScopeReranker(
            settings.rerank_url,
            _api_key(),
            settings.rerank_model,
            settings.rerank_timeout_seconds,
        )
    return NoneReranker()


def get_reranker() -> Reranker:
    global _reranker
    if _reranker is None:
        _reranker = build_reranker()
    return _reranker


def reset_reranker() -> None:
    global _reranker
    _reranker = None
