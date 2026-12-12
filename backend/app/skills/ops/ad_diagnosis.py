"""广告诊断：四类漏斗 + 盈亏线 + P0/P1/P2 动作。

数据源：
- fixture 商品：读取 ad_snapshots.json 的广告报表，置信度 A；
- 真实候选：按候选月销与价格推算广告漏斗，置信度 C，并提示用小预算校准。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ...market.candidates import get_candidate

AD_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "ad_snapshots.json"
TEMPLATE_PATH = Path(__file__).resolve().parents[2] / "fixtures" / "ops_templates.json"


def _ratio(numerator: float, denominator: float) -> float:
    return round(numerator / denominator, 4) if denominator else 0.0


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _load_ads_template() -> dict[str, Any]:
    return json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))["ads"]


def _build_actions(ctr: float, cvr: float, acos: float, break_even: float, modeled: bool) -> list[dict[str, str]]:
    actions: list[dict[str, str]] = []
    if acos > break_even * 1.2:
        actions.append(
            {
                "priority": "P0",
                "action": "止血：降预算或否定高花费词，必要时小幅提价",
                "reason": f"ACoS {acos * 100:.1f}% 高于盈亏线 {break_even * 100:.1f}%",
            }
        )
    elif acos > break_even:
        actions.append(
            {
                "priority": "P1",
                "action": "ACoS 略高于盈亏线：检查高花费词，小幅提价或降预算",
                "reason": f"ACoS {acos * 100:.1f}% 高于盈亏线 {break_even * 100:.1f}%",
            }
        )
    if ctr < 0.005:
        actions.append(
            {
                "priority": "P1",
                "action": "优化主图/标题，提高点击率",
                "reason": f"CTR {ctr * 100:.2f}% 低于 0.5%",
            }
        )
    if cvr < 0.08:
        actions.append(
            {
                "priority": "P1",
                "action": "检查价格、评论和详情页，提升转化率",
                "reason": f"CVR {cvr * 100:.1f}% 低于 8%",
            }
        )
    if acos < break_even * 0.7:
        actions.append(
            {
                "priority": "P2",
                "action": "放量：提高预算或扩相似词",
                "reason": f"ACoS {acos * 100:.1f}% 明显低于盈亏线，有放量空间",
            }
        )
    if modeled:
        actions.append(
            {
                "priority": "P2",
                "action": "先用小预算测 3 天，校准 CPC / CVR 后再放量",
                "reason": "当前漏斗为按候选月销与价格推算的模型值，需真实广告报表校准",
            }
        )
    return actions


def _fixture_analysis(product_id: str, row: dict[str, Any]) -> dict[str, Any]:
    ctr = _ratio(row["clicks"], row["impressions"])
    cvr = _ratio(row["orders"], row["clicks"])
    cpc = _ratio(row["spend"], row["clicks"])
    acos = _ratio(row["spend"], row["sales"])
    roas = _ratio(row["sales"], row["spend"])
    cpa = _ratio(row["spend"], row["orders"])
    break_even = float(row.get("break_even_acos") or 0.3)
    return {
        "product_id": product_id,
        "snapshot_date": row["snapshot_date"],
        "metrics": {
            "impressions": row["impressions"],
            "clicks": row["clicks"],
            "orders": row["orders"],
            "spend": row["spend"],
            "sales": row["sales"],
            "ctr": ctr,
            "cvr": cvr,
            "cpc": cpc,
            "cpa": cpa,
            "acos": acos,
            "roas": roas,
            "break_even_acos": break_even,
        },
        "actions": _build_actions(ctr, cvr, acos, break_even, modeled=False),
        "source": "fixture_ad_report",
        "confidence": "A",
        "data_note": "来自 fixture 广告报表。",
    }


def _candidate_analysis(candidate: dict[str, Any]) -> dict[str, Any]:
    model = _load_ads_template()
    price = float(candidate.get("price_thb") or 0) or 1
    monthly_sales = candidate.get("monthly_sales")
    modeled = monthly_sales is None
    base_sales = min(
        float(monthly_sales or model["baseline_monthly_sales"]),
        float(model["max_monthly_sales"]),
    )
    orders = max(int(model["min_orders"]), round(base_sales * float(model["ad_order_share"])))
    cvr = float(model["cvr"])
    ctr = float(model["ctr"])
    clicks = max(orders, round(orders / cvr))
    impressions = round(clicks / ctr)
    cpc = _clamp(
        price * float(model["cpc_price_ratio"]),
        float(model["cpc_min"]),
        float(model["cpc_max"]),
    )
    spend = round(clicks * cpc, 2)
    sales = round(orders * price, 2)
    break_even = float(model["break_even_acos"])
    acos = _ratio(spend, sales)
    snapshot_date = str(candidate.get("fetched_at") or "")[:10] or datetime.now(
        timezone.utc
    ).date().isoformat()
    data_note = (
        "按候选近 30 天销量与价格推算广告漏斗，用于演示。"
        if not modeled
        else "候选未提供销量，按类目基线销量与价格推算广告漏斗，用于演示。"
    )
    return {
        "product_id": candidate["id"],
        "snapshot_date": snapshot_date,
        "metrics": {
            "impressions": impressions,
            "clicks": clicks,
            "orders": orders,
            "spend": spend,
            "sales": sales,
            "ctr": ctr,
            "cvr": cvr,
            "cpc": round(cpc, 2),
            "cpa": _ratio(spend, orders),
            "acos": acos,
            "roas": _ratio(sales, spend),
            "break_even_acos": break_even,
        },
        "actions": _build_actions(ctr, cvr, acos, break_even, modeled=True),
        "source": "candidate_modeled",
        "confidence": "C",
        "data_note": data_note,
        "raw": {
            "monthly_sales": monthly_sales,
            "price_thb": price,
            "source_type": candidate.get("source_type"),
        },
    }


def analyze(product_id: str) -> dict[str, Any]:
    records = json.loads(AD_PATH.read_text(encoding="utf-8"))
    rows = [row for row in records if row.get("product_id") == product_id]
    if rows:
        row = sorted(rows, key=lambda item: item["snapshot_date"])[-1]
        return _fixture_analysis(product_id, row)
    candidate = get_candidate(product_id)
    if candidate is not None:
        return _candidate_analysis(candidate)
    raise KeyError("ad_snapshot_not_found")
