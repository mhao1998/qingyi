"""可替换的稠密检索层：hashing（离线） / OpenAI 兼容 embedding。

设计约束：
- 任何外部失败都返回 None，让调用方回退到词频余弦，检索不因 Key/网络失效而不可用；
- 同一段文本只请求一次（进程内缓存），20 条评测不会重复计费；
- 默认实现（none）保持旧行为，配置开关即可切换。
"""

from __future__ import annotations

import hashlib
import math
import os
import re
import time
from typing import Protocol, Sequence

import httpx

from ...config import settings

LATIN_RE = re.compile(r"[a-z0-9_]+")
CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


def _features(text: str) -> list[str]:
    """英文按词、中文按二元组切特征；和 BM25 的分词口径保持独立，避免相互绑死。"""

    lower = (text or "").lower()
    features = [match.group() for match in LATIN_RE.finditer(lower) if len(match.group()) >= 2]
    for match in CJK_RE.finditer(lower):
        run = match.group()
        if len(run) == 1:
            features.append(run)
            continue
        features.extend(run[index:index + 2] for index in range(len(run) - 1))
    return features


def normalize(vector: Sequence[float]) -> list[float] | None:
    norm = math.sqrt(sum(value * value for value in vector))
    if norm <= 0:
        return None
    return [value / norm for value in vector]


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if dot <= 0 or left_norm <= 0 or right_norm <= 0:
        return 0.0
    return max(0.0, dot / (left_norm * right_norm))


class EmbeddingProvider(Protocol):
    id: str
    model: str

    def available(self) -> bool:
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]] | None:
        ...


class NoneEmbeddingProvider:
    """关闭稠密层：调用方走词频余弦。"""

    id = "none"
    model = ""

    def available(self) -> bool:
        return False

    def embed(self, texts: Sequence[str]) -> list[list[float]] | None:
        return None


class HashingEmbeddingProvider:
    """feature hashing：稳定、离线、可比较；仍是词法特征，不做语义泛化。"""

    id = "hashing"

    def __init__(self, dimensions: int = 256) -> None:
        self.dimensions = max(32, dimensions)
        self.model = f"hashing-{self.dimensions}d"

    def available(self) -> bool:
        return True

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            features = _features(text)
            if not features:
                vectors.append([])
                continue
            vector = [0.0] * self.dimensions
            for feature in features:
                digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
                hashed = int.from_bytes(digest, "big")
                bucket = hashed % self.dimensions
                sign = 1.0 if (hashed >> 63) & 1 == 0 else -1.0
                vector[bucket] += sign
            vectors.append(normalize(vector) or [])
        return vectors


class OpenAIEmbeddingProvider:
    """OpenAI 兼容 /embeddings，默认指向 DashScope 兼容模式。"""

    id = "openai"

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 8.0,
        batch_size: int = 10,
    ) -> None:
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model = model or "text-embedding-v3"
        self.timeout_seconds = max(1.0, timeout_seconds)
        self.batch_size = max(1, batch_size)
        self._cache: dict[str, list[float]] = {}
        # 外部服务刚失败时短暂熔断，避免一次检索里每条素材都等超时
        self._cooldown_until = 0.0

    def available(self) -> bool:
        return bool(self.base_url and self.api_key)

    def embed(self, texts: Sequence[str]) -> list[list[float]] | None:
        if not self.available() or time.monotonic() < self._cooldown_until:
            return None
        missing = list(dict.fromkeys(text for text in texts if text and text not in self._cache))
        for start in range(0, len(missing), self.batch_size):
            batch = missing[start:start + self.batch_size]
            try:
                response = httpx.post(
                    f"{self.base_url}/embeddings",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={"model": self.model, "input": batch},
                    timeout=self.timeout_seconds,
                )
            except httpx.HTTPError:
                self._cooldown_until = time.monotonic() + 30
                return None
            if response.status_code != 200:
                self._cooldown_until = time.monotonic() + 30
                return None
            try:
                rows = sorted(response.json()["data"], key=lambda row: row.get("index", 0))
                vectors = [normalize(row.get("embedding") or []) or [] for row in rows]
            except (KeyError, TypeError, ValueError):
                self._cooldown_until = time.monotonic() + 30
                return None
            if len(vectors) != len(batch):
                return None
            for text, vector in zip(batch, vectors):
                self._cache[text] = vector
        return [self._cache.get(text, []) for text in texts]


_provider: EmbeddingProvider | None = None


def _api_key() -> str:
    """按 显式配置 → DASHSCOPE_API_KEY → rerank Key 的顺序取，方便一套 Key 复用。"""

    return (
        settings.embedding_api_key
        or os.getenv("DASHSCOPE_API_KEY", "")
        or settings.rerank_api_key
    )


def build_embedding_provider() -> EmbeddingProvider:
    provider = (settings.embedding_provider or "none").strip().lower()
    if provider == "hashing":
        return HashingEmbeddingProvider(settings.embedding_dimensions)
    if provider == "openai":
        return OpenAIEmbeddingProvider(
            settings.embedding_base_url,
            _api_key(),
            settings.embedding_model,
            settings.embedding_timeout_seconds,
            settings.embedding_batch_size,
        )
    return NoneEmbeddingProvider()


def get_embedding_provider() -> EmbeddingProvider:
    global _provider
    if _provider is None:
        _provider = build_embedding_provider()
    return _provider


def reset_embedding_provider() -> None:
    """配置热切换或单测用：丢弃缓存，下次取用重新构建。"""

    global _provider
    _provider = None
