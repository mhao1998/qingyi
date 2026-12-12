"""评论归因：差评分类、可修复点、Listing 修补建议。

数据源：
- fixture 商品：读取 SQLite 的 review_sample 原始评论，置信度 A；
- 真实候选：知虾候选有评分/评论数，按评分模型 + 类目模板归因，置信度 B；
- Priceza 候选无评论原文，按类目模板生成演示数据，置信度 C。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...graph import repository as repo
from ...market.candidates import get_candidate
from ..selection.review_insight import analyze as analyze_reviews

TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "ops_templates.json"


def _load_templates() -> dict[str, Any]:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _template_for(category: str) -> dict[str, Any]:
    text = (category or "").lower()
    review_template = _load_templates()["review"]["by_category"]
    if "宠物" in text or "pet" in text:
        return review_template["pet"]
    if "保健" in text or "health" in text:
        return review_template["health"]
    if "家居" in text or "居家" in text or "home" in text or "storage" in text:
        return review_template["home"]
    return review_template["default"]


def _allocate(total: int, weights: dict[str, float]) -> dict[str, int]:
    """按权重把总数拆成整数，保证加总等于 total。"""

    if total <= 0:
        return {}
    counts: dict[str, int] = {}
    remaining = total
    items = list(weights.items())
    for index, (label, weight) in enumerate(items):
        count = remaining if index == len(items) - 1 else round(total * float(weight))
        count = max(0, min(remaining, count))
        remaining -= count
        if count:
            counts[label] = count
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def _recommendations(negative_rate: float, top_pain: str, top_praise: str) -> list[str]:
    recommendations: list[str] = []
    if top_pain != "无明显集中差评":
        recommendations.append(f"在详情页注意事项提前说明「{top_pain}」，降低预期落差。")
    if negative_rate > 0.2:
        recommendations.append("差评率超过 20%，优先排查质量/包装/尺寸描述问题。")
    if top_praise != "无明显集中好评":
        recommendations.append(f"把「{top_praise}」放到五点第一条和主图卖点。")
    return recommendations


def _fixture_analysis(product_id: str, product: dict[str, Any], reviews: list[dict[str, Any]]) -> dict[str, Any]:
    insight = analyze_reviews("ops", product, reviews)
    return {
        "product_id": product_id,
        "product_name": product.get("name"),
        "total_reviews": insight.total_reviews,
        "negative_count": insight.negative_count,
        "negative_rate": insight.negative_rate,
        "top_pain": insight.top_pain,
        "top_praise": insight.top_praise,
        "pain_counts": insight.pain_counts,
        "praise_counts": insight.praise_counts,
        "summary": insight.summary,
        "recommendations": _recommendations(
            insight.negative_rate, insight.top_pain, insight.top_praise
        ),
        "source": "fixture_reviews",
        "confidence": "A",
        "data_note": "来自 fixture 评论样本的原始文本归因。",
    }


def _candidate_analysis(candidate: dict[str, Any]) -> dict[str, Any]:
    model = _load_templates()["review"]["negative_rate_model"]
    category = str(candidate.get("category") or "")
    template = _template_for(category)
    rating = candidate.get("rating")
    review_count = candidate.get("review_count")
    if review_count is None:
        review_count = candidate.get("reviews")
    monthly_sales = candidate.get("monthly_sales")

    if review_count is not None:
        total_reviews = int(float(review_count))
        confidence = "B" if rating is not None else "C"
    elif monthly_sales:
        total_reviews = max(30, min(400, int(float(monthly_sales) * 0.01)))
        confidence = "C"
    else:
        total_reviews = 80
        confidence = "C"

    if rating is not None:
        negative_rate = _clamp(
            float(model["base"]) + (5 - float(rating)) * float(model["per_rating_point"]),
            float(model["min"]),
            float(model["max"]),
        )
    else:
        negative_rate = float(model["fallback"])

    negative_count = round(total_reviews * negative_rate)
    pain_counts = _allocate(negative_count, template["pains"])
    praise_counts = _allocate(total_reviews - negative_count, template["praises"])
    top_pain = max(pain_counts, key=pain_counts.get) if pain_counts else "无明显集中差评"
    top_praise = max(praise_counts, key=praise_counts.get) if praise_counts else "无明显集中好评"

    summary = (
        f"共 {total_reviews} 条评论推断，差评 {negative_count} 条（{negative_rate * 100:.1f}%）；"
        f"最大痛点：{top_pain}；最大赞美点：{top_praise}。"
    )
    data_note = (
        f"知虾候选：评分 {rating}、评论 {review_count} 条，差评结构按类目模板推算，原文未采集。"
        if confidence == "B"
        else "候选未提供评论原文/评论数，按类目模板与价格带生成演示数据。"
    )
    return {
        "product_id": candidate["id"],
        "product_name": candidate.get("title"),
        "total_reviews": total_reviews,
        "negative_count": negative_count,
        "negative_rate": round(negative_rate, 4),
        "top_pain": top_pain,
        "top_praise": top_praise,
        "pain_counts": pain_counts,
        "praise_counts": praise_counts,
        "summary": summary,
        "recommendations": _recommendations(negative_rate, top_pain, top_praise),
        "source": "candidate_derived",
        "confidence": confidence,
        "data_note": data_note,
        "raw": {
            "rating": rating,
            "review_count": review_count,
            "monthly_sales": monthly_sales,
            "source_type": candidate.get("source_type"),
            "category": category,
        },
    }


def analyze(product_id: str) -> dict[str, Any]:
    product = repo.get_product(product_id)
    if product is not None:
        return _fixture_analysis(product_id, product, repo.get_reviews_for_product(product_id))
    candidate = get_candidate(product_id)
    if candidate is not None:
        return _candidate_analysis(candidate)
    raise KeyError("product_not_found")
