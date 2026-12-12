"""市场研究 Skill：从竞品快照计算容量、价格带、集中度和需求/竞争评分。

原则：数字由程序算，Agent 只做解读。
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any

from .common import make_evidence, round2, safe_div


@dataclass
class MarketResearchResult:
    item_count: int
    avg_price: float
    median_price: float
    price_min: float
    price_max: float
    total_review_count: int
    cr3: float
    hhi: float
    demand_score: float
    competition_score: float
    price_band: str
    summary: str
    evidence: dict[str, Any]

    @property
    def evidence_id(self) -> str:
        return self.evidence["evidence_id"]


def analyze(task_id: str, product: dict[str, Any], competitors: list[dict[str, Any]]) -> MarketResearchResult:
    """用最新竞品快照算市场指标。"""

    prices = [float(c["price"]) for c in competitors if c.get("price") is not None]
    review_counts = [int(c.get("review_count") or 0) for c in competitors]
    total_reviews = sum(review_counts)
    avg_price = statistics.mean(prices) if prices else 0.0
    median_price = statistics.median(prices) if prices else 0.0
    price_min = min(prices) if prices else 0.0
    price_max = max(prices) if prices else 0.0

    ranked_reviews = sorted(review_counts, reverse=True)
    cr3 = safe_div(sum(ranked_reviews[:3]), total_reviews)
    hhi = round(sum((safe_div(v, total_reviews) ** 2) for v in ranked_reviews) * 10000, 1)

    demand_score = min(10.0, 5.5 + math.log10(total_reviews + 1) / 1.5)
    competition_score = max(0.0, 10.0 - cr3 * 2.0 - hhi / 6000.0 * 2.0)

    price_band = f"${price_min:.0f}-${price_max:.0f}"
    sample_note = ""
    if len(competitors) < 5:
        sample_note = f"；样本仅 {len(competitors)} 个竞品，CR3 参考意义有限"
    summary = (
        f"{len(competitors)} 个竞品，均价 ${avg_price:.2f}，中位价 ${median_price:.2f}，"
        f"价格带 {price_band}；CR3 {cr3 * 100:.1f}%，HHI {hhi}；"
        f"需求指数 {demand_score:.1f}，竞争指数 {competition_score:.1f}{sample_note}。"
    )

    snapshot_date = max((c.get("snapshot_date") or "2026-11-30") for c in competitors) if competitors else "2026-11-30"
    evidence = make_evidence(
        task_id,
        f"market_{product['id']}",
        "MARKET_DATA",
        f"fixture://market/{product['id']}/latest",
        snapshot_date,
        "competitor latest snapshots",
        summary,
        confidence=0.9,
    )

    return MarketResearchResult(
        item_count=len(competitors),
        avg_price=round2(avg_price),
        median_price=round2(median_price),
        price_min=round2(price_min),
        price_max=round2(price_max),
        total_review_count=total_reviews,
        cr3=round(cr3, 4),
        hhi=hhi,
        demand_score=round(demand_score, 2),
        competition_score=round(competition_score, 2),
        price_band=price_band,
        summary=summary,
        evidence=evidence,
    )
