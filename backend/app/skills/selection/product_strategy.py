"""产品策略 Skill：成本、定价、供应商比价和 ProductBrief。

公式是确定性的，模型只负责解读；定价决策仍由人在 G2 确认。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...domain.schemas import (
    CostBreakdown,
    IpStatus,
    ProductBrief,
    SupplierComparison,
    SupplierQuote,
)
from .common import format_fact, make_evidence, round2
from .competitor_analysis import CompetitorAnalysisResult
from .market_research import MarketResearchResult
from .review_insight import ReviewInsightResult
from . import selling_points

USD_CNY = 7.2
COMMISSION_PCT = 0.15
ADS_PCT = 0.10
RETURNS_PCT = 0.02
FBA_FEE = 5.1


@dataclass
class StrategyEvaluation:
    quotes: list[SupplierQuote]
    recommended_supplier_id: str
    target_price: float
    break_even_price: float
    net_margin: float
    profit_score: float
    supply_score: float
    ip_risk_score: float
    cost_breakdown: CostBreakdown
    supplier_evidence: dict[str, Any]
    supplier_note: str

    @property
    def supplier_evidence_id(self) -> str:
        return self.supplier_evidence["evidence_id"]


def _facts_map(facts: list[dict[str, Any]]) -> dict[str, str]:
    return {
        row["name"]: format_fact(str(row["value"]), row.get("unit"))
        for row in facts
    }


def _select_quotes(product: dict[str, Any], quotes: list[dict[str, Any]]) -> tuple[list[SupplierQuote], str]:
    product_name = (product.get("name") or "").lower()
    if "organizer" in product_name:
        match_key = "organizer"
    elif "box" in product_name:
        match_key = "box"
    else:
        match_key = product_name.split()[0] if product_name else ""
    matched = [
        q for q in quotes
        if match_key and match_key in (q.get("product_name") or "").lower()
    ]
    note = ""
    if not matched:
        matched = quotes
        note = "没有完全匹配的供应商报价，暂用同类报价，需在 G2 补充确认。"
    result = [
        SupplierQuote(
            supplier_id=q["supplier_id"],
            name=q["name"],
            price=float(q["price"]),
            currency=q["currency"],
            moq=int(q["moq"]),
            lead_time_days=int(q["lead_time_days"]),
            shipping_cost=float(q["shipping_cost"]),
            trust_score=float(q["trust_score"] or 0),
            verified=bool(q.get("verified")),
        )
        for q in matched
    ]
    if not any(q.verified for q in result):
        note = (note + " 未找到已验证供应商，暂用未验证报价，G2 需人工确认。").strip()
    return result, note


def evaluate(
    task_id: str,
    product: dict[str, Any],
    facts: list[dict[str, Any]],
    market: MarketResearchResult,
    competitor: CompetitorAnalysisResult,
    review: ReviewInsightResult,
    quotes_raw: list[dict[str, Any]],
) -> StrategyEvaluation:
    quotes, note = _select_quotes(product, quotes_raw)
    if not quotes:
        raise ValueError("没有供应商报价，无法生成产品方案")
    verified = [q for q in quotes if q.verified]
    candidates = verified or quotes
    best = min(candidates, key=lambda q: (q.price + q.shipping_cost, -q.trust_score))

    product_cost = best.price / USD_CNY
    shipping_cost = best.shipping_cost / USD_CNY
    base_price = market.median_price or market.avg_price or 29.99
    target_price = max(round2(base_price + 2.0), round2((product_cost + shipping_cost) * 2.5))

    commission = target_price * COMMISSION_PCT
    ads = target_price * ADS_PCT
    returns = target_price * RETURNS_PCT
    tax = 0.0
    total_cost = product_cost + shipping_cost + commission + FBA_FEE + ads + returns + tax
    net_margin = (target_price - total_cost) / target_price
    break_even = (product_cost + shipping_cost + FBA_FEE) / (1 - COMMISSION_PCT - RETURNS_PCT)
    break_even = min(round2(break_even), target_price)

    profit_score = min(10.0, max(0.0, 3.0 + net_margin * 20.0))
    supply_score = min(
        10.0,
        max(0.0, 10.0 - min(4.0, best.moq / 100.0) - min(3.0, best.lead_time_days / 10.0) + best.trust_score * 3.0),
    )
    # P0 用 fixture 判断；出现医疗/功效词时降低分数。
    fact_text = " ".join(_facts_map(facts).values())
    ip_risk_score = 6.0 if any(w in fact_text.lower() for w in ("medical", "fda", "cure")) else 8.5

    cost_breakdown = CostBreakdown(
        product=round2(product_cost),
        shipping=round2(shipping_cost),
        commission=round2(commission),
        fba=FBA_FEE,
        ads=round2(ads),
        returns=round2(returns),
        tax=tax,
    )

    supplier_evidence = make_evidence(
        task_id,
        f"supplier_{product['id']}",
        "OWN_FACT",
        f"fixture://supplier/{best.supplier_id}",
        "2026-11-30",
        "supplier quote",
        (
            f"{best.name}：报价 {best.price:.2f} {best.currency}，运费 {best.shipping_cost:.2f}，"
            f"MOQ {best.moq}，交期 {best.lead_time_days} 天，信任分 {best.trust_score:.2f}。"
        ),
        confidence=0.85,
    )

    return StrategyEvaluation(
        quotes=quotes,
        recommended_supplier_id=best.supplier_id,
        target_price=target_price,
        break_even_price=break_even,
        net_margin=round(net_margin, 4),
        profit_score=round(profit_score, 2),
        supply_score=round(supply_score, 2),
        ip_risk_score=ip_risk_score,
        cost_breakdown=cost_breakdown,
        supplier_evidence=supplier_evidence,
        supplier_note=note,
    )


def build_brief(
    task_id: str,
    product: dict[str, Any],
    facts: list[dict[str, Any]],
    market: MarketResearchResult,
    competitor: CompetitorAnalysisResult,
    review: ReviewInsightResult,
    evaluation: StrategyEvaluation,
    rules: list[dict[str, Any]],
    platform: str,
    site: str,
    locale: str,
) -> tuple[ProductBrief, SupplierComparison]:
    fact_map = _facts_map(facts)
    name_lower = (product.get("name") or "").lower()

    if "box" in name_lower:
        target_user = "小户型租房人群、学生宿舍、换季收纳人群"
        scenarios = ["衣柜顶部", "床底", "宿舍储物"]
        core = "免安装可折叠，3 秒展开，60L 大容量"
        secondary = [
            "600D 牛津布加厚，耐磨不易破",
            "可叠放设计，透明视窗方便找物",
            "可折叠收纳，不用时收起不占空间",
        ]
        spec_table = {
            "容量": fact_map.get("capacity", "60L"),
            "材质": fact_map.get("material", "600D Oxford fabric"),
            "尺寸": fact_map.get("dimensions", "50 x 40 x 30cm"),
            "重量": fact_map.get("weight", "0.9kg"),
            "折叠时间": fact_map.get("fold_time", "3 seconds"),
            "折叠厚度": fact_map.get("folded_thickness", "5cm"),
        }
        package_content = ["收纳盒 x1", "说明书 x1"]
    elif "organizer" in name_lower:
        target_user = "小户型家庭、租房人群、衣柜收纳需求"
        scenarios = ["衣柜", "玄关", "储物间"]
        core = "免工具组装，三层分区，小空间扩容"
        secondary = [
            "三层分区，单层承重 5kg",
            "竹材与金属框架，兼顾外观与稳固",
            "免工具组装，适合租房和宿舍",
        ]
        spec_table = {
            "层数": fact_map.get("tiers", "3"),
            "单层承重": fact_map.get("load_per_tier", "5kg"),
            "材质": fact_map.get("material", "Bamboo and steel"),
            "尺寸": fact_map.get("dimensions", "60 x 30 x 90cm"),
            "组装时间": fact_map.get("assembly_time", "15 minutes"),
        }
        package_content = ["置物架 x1", "螺丝包 x1", "说明书 x1"]
    else:
        target_user = "跨境卖家目标市场用户"
        scenarios = ["家庭", "礼物", "替换场景"]
        core = "高性价比 + 可验证的差异化卖点"
        secondary = ["核心规格可追溯", "包装清单完整", "适合目标市场使用场景"]
        spec_table = fact_map or {"规格": "待补充"}
        package_content = ["产品 x1", "说明书 x1"]

    forbidden = []
    for rule in rules:
        if rule.get("rule_type") == "forbidden":
            forbidden.extend(part.strip() for part in str(rule.get("value", "")).split(",") if part.strip())
    if not forbidden:
        forbidden = ["best", "#1", "free shipping", "guaranteed"]

    recommended = next(
        q for q in evaluation.quotes if q.supplier_id == evaluation.recommended_supplier_id
    )
    # 基线卖点 + 差评痛点/竞品弱点 → 副卖点，依据一并写进 brief
    plan = selling_points.build(core, secondary, review, competitor)
    brief = ProductBrief(
        brief_id=f"brief_{task_id}_v1",
        task_id=task_id,
        version=1,
        product_name=f"{product.get('brand') or ''} {product['name']}".strip(),
        category=product.get("category") or "home",
        platform=platform,
        target_market=site,
        target_locale=locale,
        target_user=target_user,
        usage_scenarios=scenarios,
        core_selling_point=plan.core,
        secondary_points=plan.secondary,
        selling_point_basis=plan.basis,
        pain_points=plan.pains,
        spec_table=spec_table,
        package_content=package_content,
        warranty=fact_map.get("warranty", "12 months"),
        certifications=[],
        forbidden_words=forbidden,
        usage_scope_confirmed=scenarios,
        cost_breakdown=evaluation.cost_breakdown,
        target_price=evaluation.target_price,
        break_even_price=evaluation.break_even_price,
        target_margin=max(0.0, min(1.0, evaluation.net_margin)),
        moq=recommended.moq,
        lead_time_days=recommended.lead_time_days,
        ip_status=IpStatus(
            trademark="CLEAR", patent="CLEAR", copyright="CLEAR",
            design="CLEAR", risk_level="LOW", notes="P0 fixture 初筛，P2 接真实商标/专利检索",
        ),
        evidence_ids=[
            market.evidence_id,
            competitor.evidence_id,
            review.evidence_id,
            evaluation.supplier_evidence_id,
        ],
    )
    brief.ensure_ready_for_listing()

    comparison = SupplierComparison(
        quotes=evaluation.quotes,
        recommended_supplier_id=evaluation.recommended_supplier_id,
        reason=(
            f"到岸成本最低：{recommended.price + recommended.shipping_cost:.2f} "
            f"{recommended.currency}，MOQ {recommended.moq}，"
            f"交期 {recommended.lead_time_days} 天。{evaluation.supplier_note}"
        ),
    )
    return brief, comparison


def reprice_target(brief: dict[str, Any], target_price: float) -> dict[str, Any]:
    """只改目标价：固定成本不动，佣金/广告/退货按新价重算，避免用旧价折算毛利。"""

    cost = brief.get("cost_breakdown") or {}
    product_cost = float(cost.get("product") or 0)
    shipping_cost = float(cost.get("shipping") or 0)
    fba = float(cost.get("fba") or 0)
    tax = float(cost.get("tax") or 0)
    commission = target_price * COMMISSION_PCT
    ads = target_price * ADS_PCT
    returns = target_price * RETURNS_PCT
    total_cost = product_cost + shipping_cost + commission + fba + ads + returns + tax
    margin = (target_price - total_cost) / target_price if target_price > 0 else 0.0
    break_even = (product_cost + shipping_cost + fba + tax) / (
        1 - COMMISSION_PCT - ADS_PCT - RETURNS_PCT
    )
    if target_price < break_even:
        raise ValueError(f"目标价 {target_price:.2f} 低于盈亏平衡价 {break_even:.2f}")
    return {
        "cost_breakdown": CostBreakdown(
            product=round2(product_cost),
            shipping=round2(shipping_cost),
            commission=round2(commission),
            fba=fba,
            ads=round2(ads),
            returns=round2(returns),
            tax=tax,
        ).model_dump(),
        "target_margin": round(max(0.0, min(1.0, margin)), 4),
        "break_even_price": round2(break_even),
    }


def reprice_with_supplier(brief: dict[str, Any], quote: dict[str, Any]) -> dict[str, Any]:
    """换供应商后按同一套公式重算成本表、盈亏平衡价、毛利、MOQ 与交期。

    目标价保持人工设定值；成本高于目标价时抛错，让调用方提示先调价。
    """

    target_price = float(brief.get("target_price") or 0)
    if target_price <= 0:
        raise ValueError("缺少目标价，无法重算成本")

    product_cost = float(quote["price"]) / USD_CNY
    shipping_cost = float(quote["shipping_cost"]) / USD_CNY
    commission = target_price * COMMISSION_PCT
    ads = target_price * ADS_PCT
    returns = target_price * RETURNS_PCT
    total_cost = product_cost + shipping_cost + commission + FBA_FEE + ads + returns
    margin = (target_price - total_cost) / target_price
    if margin < 0:
        raise ValueError("该供应商成本高于当前目标价，请先调整目标价")

    break_even = (product_cost + shipping_cost + FBA_FEE) / (1 - COMMISSION_PCT - RETURNS_PCT)
    return {
        "cost_breakdown": CostBreakdown(
            product=round2(product_cost),
            shipping=round2(shipping_cost),
            commission=round2(commission),
            fba=FBA_FEE,
            ads=round2(ads),
            returns=round2(returns),
            tax=0.0,
        ).model_dump(),
        "break_even_price": min(round2(break_even), target_price),
        "target_margin": round(margin, 4),
        "moq": int(quote["moq"]),
        "lead_time_days": int(quote["lead_time_days"]),
    }
