"""竞品分析 Skill：价格、评分、卖点与弱点。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .common import PAIN_PATTERNS, classify_text, make_evidence, round2, safe_div


@dataclass
class CompetitorAnalysisResult:
    competitors: list[dict[str, Any]]
    weakness_counts: dict[str, int]
    strengths: list[str]
    differentiation_score: float
    summary: str
    risks: list[str]
    evidence: dict[str, Any]

    @property
    def evidence_id(self) -> str:
        return self.evidence["evidence_id"]


def analyze(
    task_id: str,
    product: dict[str, Any],
    competitors: list[dict[str, Any]],
    reviews: list[dict[str, Any]],
) -> CompetitorAnalysisResult:
    reviews_by_comp: dict[str, list[dict[str, Any]]] = {}
    for review in reviews:
        reviews_by_comp.setdefault(review["competitor_id"], []).append(review)

    weakness_counts: dict[str, int] = {}
    strengths: list[str] = []
    rows: list[dict[str, Any]] = []

    for comp in competitors:
        comp_reviews = reviews_by_comp.get(comp["id"], [])
        comp_weaknesses: dict[str, int] = {}
        for review in comp_reviews:
            if int(review["rating"]) > 2:
                continue
            text = f"{review.get('title') or ''} {review.get('body') or ''}"
            for label in classify_text(text, PAIN_PATTERNS):
                comp_weaknesses[label] = comp_weaknesses.get(label, 0) + 1
                weakness_counts[label] = weakness_counts.get(label, 0) + 1

        bullets = []
        try:
            bullets = json.loads(comp.get("bullets_json") or "[]")
        except Exception:
            bullets = []
        for bullet in bullets:
            if bullet not in strengths:
                strengths.append(bullet)

        rows.append(
            {
                "competitor_id": comp["id"],
                "asin": comp["asin"],
                "brand": comp.get("brand"),
                "title": comp.get("title"),
                "price": round2(float(comp["price"])) if comp.get("price") is not None else None,
                "rating": round2(float(comp["rating"])) if comp.get("rating") is not None else None,
                "review_count": int(comp.get("review_count") or 0),
                "bsr": comp.get("bsr"),
                "bullets": bullets,
                "negative_count": sum(1 for r in comp_reviews if int(r["rating"]) <= 2),
                "weakness_counts": dict(sorted(comp_weaknesses.items(), key=lambda kv: -kv[1])),
            }
        )

    weakness_counts = dict(sorted(weakness_counts.items(), key=lambda kv: -kv[1]))
    total_reviews = sum(r["review_count"] for r in rows)
    top_three_share = safe_div(sum(sorted((r["review_count"] for r in rows), reverse=True)[:3]), total_reviews)
    # 弱点类别越多，可差异化空间越大；小样本不额外惩罚。
    differentiation_score = min(10.0, 5.5 + len(weakness_counts) * 0.8)

    top_weak = "、".join(f"{k} {v} 次" for k, v in list(weakness_counts.items())[:3]) or "暂无集中弱点"
    summary = (
        f"{len(rows)} 个竞品，评论数合计 {total_reviews}，CR3 {top_three_share * 100:.1f}%；"
        f"竞品卖点集中在：{'、'.join(strengths[:4]) or '暂无'}；主要弱点：{top_weak}。"
    )

    evidence = make_evidence(
        task_id,
        f"competitor_{product['id']}",
        "COMPETITOR_FACT",
        f"fixture://competitor/{product['id']}",
        "2026-11-30",
        "competitor latest snapshots + negative reviews",
        summary,
        confidence=0.9,
    )

    return CompetitorAnalysisResult(
        competitors=rows,
        weakness_counts=weakness_counts,
        strengths=strengths,
        differentiation_score=round(differentiation_score, 2),
        summary=summary,
        risks=list(weakness_counts.keys())[:3],
        evidence=evidence,
    )
