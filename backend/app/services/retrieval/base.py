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


class RetrievalBackend(Protocol):
    def search(self, query: str, top_k: int = 20, product_id: str | None = None) -> list[RetrievalHit]:
        ...
