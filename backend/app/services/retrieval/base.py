"""检索后端接口。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class RetrievalHit:
    material_id: str
    asset_type: str
    score: float
    tags: list[str] = field(default_factory=list)
    object_key: str = ""
    product_id: str | None = None
    dense_score: float = 0.0
    sparse_score: float = 0.0
    dense_rank: int = 0
    sparse_rank: int = 0
    # 本次稠密分来自哪一层：tf-cosine / hashing / openai
    dense_backend: str = "tf-cosine"
    # 精排分与精排实现：不改 score，只用于重排与可观测性
    rerank_score: float = 0.0
    rerank_backend: str = ""


class RetrievalBackend(Protocol):
    def search(self, query: str, top_k: int = 20, product_id: str | None = None) -> list[RetrievalHit]:
        ...
