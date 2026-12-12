"""关键词研究 Skill：按搜索量、供需比和增长率分层。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class KeywordPlan:
    primary: list[dict[str, Any]]
    secondary: list[dict[str, Any]]
    long_tail: list[dict[str, Any]]
    all_keywords: list[dict[str, Any]]

    @property
    def search_term_pool(self) -> list[str]:
        return [item["keyword"] for item in self.long_tail]


def _score(item: dict[str, Any]) -> float:
    volume = float(item.get("search_volume") or 0)
    supply_demand = float(item.get("supply_demand") or 1) or 1.0
    growth = float(item.get("growth") or 0)
    return volume * (1 + growth) / supply_demand


def plan(keywords: list[dict[str, Any]]) -> KeywordPlan:
    """排序后分成主词、副词和长尾词。"""

    ranked = sorted(keywords, key=_score, reverse=True)
    return KeywordPlan(
        primary=ranked[:3],
        secondary=ranked[3:7],
        long_tail=ranked[7:],
        all_keywords=ranked,
    )
