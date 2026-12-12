"""评论洞察 Skill：差评归因、赞美点、可差异化空间。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .common import PAIN_PATTERNS, PRAISE_PATTERNS, classify_text, make_evidence, round2


@dataclass
class ReviewInsightResult:
    total_reviews: int
    negative_count: int
    negative_rate: float
    pain_counts: dict[str, int]
    praise_counts: dict[str, int]
    top_pain: str
    top_praise: str
    differentiation_score: float
    summary: str
    risks: list[str]
    evidence: dict[str, Any]

    @property
    def evidence_id(self) -> str:
        return self.evidence["evidence_id"]


def analyze(task_id: str, product: dict[str, Any], reviews: list[dict[str, Any]]) -> ReviewInsightResult:
    negative = [r for r in reviews if int(r["rating"]) <= 2]
    positive = [r for r in reviews if int(r["rating"]) >= 4]

    pain_counts: dict[str, int] = {}
    for review in negative:
        text = f"{review.get('title') or ''} {review.get('body') or ''}"
        for label in classify_text(text, PAIN_PATTERNS):
            pain_counts[label] = pain_counts.get(label, 0) + 1

    praise_counts: dict[str, int] = {}
    for review in positive:
        text = f"{review.get('title') or ''} {review.get('body') or ''}"
        for label in classify_text(text, PRAISE_PATTERNS):
            praise_counts[label] = praise_counts.get(label, 0) + 1

    top_pain = max(pain_counts, key=pain_counts.get) if pain_counts else "无明显集中差评"
    top_praise = max(praise_counts, key=praise_counts.get) if praise_counts else "无明显集中好评"
    negative_rate = round2(len(negative) / len(reviews)) if reviews else 0.0

    examples = []
    for review in negative:
        text = f"{review.get('title') or ''} {review.get('body') or ''}"
        if classify_text(text, PAIN_PATTERNS) and top_pain in classify_text(text, PAIN_PATTERNS):
            examples.append(review.get("body", "")[:160])
        if len(examples) >= 2:
            break

    differentiation_score = min(10.0, 5.0 + len(pain_counts) * 0.8)
    summary = (
        f"共 {len(reviews)} 条评论，差评 {len(negative)} 条（{negative_rate * 100:.1f}%）；"
        f"最大痛点：{top_pain}（{pain_counts.get(top_pain, 0)} 次）；"
        f"最大赞美点：{top_praise}（{praise_counts.get(top_praise, 0)} 次）。"
    )
    quote = summary
    if examples:
        quote += " 差评原文示例：" + " / ".join(examples)

    evidence = make_evidence(
        task_id,
        f"review_{product['id']}",
        "CUSTOMER_FEEDBACK",
        f"fixture://reviews/{product['id']}",
        "2026-11-30",
        "negative review cluster",
        quote,
        confidence=0.85,
    )

    return ReviewInsightResult(
        total_reviews=len(reviews),
        negative_count=len(negative),
        negative_rate=negative_rate,
        pain_counts=dict(sorted(pain_counts.items(), key=lambda kv: -kv[1])),
        praise_counts=dict(sorted(praise_counts.items(), key=lambda kv: -kv[1])),
        top_pain=top_pain,
        top_praise=top_praise,
        differentiation_score=round(differentiation_score, 2),
        summary=summary,
        risks=list(pain_counts.keys())[:3],
        evidence=evidence,
    )
