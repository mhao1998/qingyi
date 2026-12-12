"""把单位经济模型跑成一份可看的报告：Markdown + JSON + SVG 成本瀑布图。

用法（在 backend 目录）：

    py -3.11 scripts/cost_report.py

产物写到 `data/reports/`，同时 `build_report()` 也可以被 FastAPI 直接返回。
"""

from __future__ import annotations

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .landed_cost import CostBreakdown, MarketProfile, estimate, sensitivity
from .profile import load_profile, load_profile_document, profile_sources

PROJECT_ROOT = Path(__file__).resolve().parents[3]
REPORTS_DIR = PROJECT_ROOT / "data" / "reports"

# 三个候选品：价格带 450–800 THB，全部非带电、非液体、非认证敏感。
DEMO_PRODUCTS: list[dict[str, Any]] = [
    {
        "name": "五层折叠收纳柜",
        "price_thb": 790.0,
        "product_cost_cny": 48.0,
        "weight_g": 2800.0,
        "volume_cm3": 50 * 40 * 10,
        "duty_rate": 0.10,
        "note": "免安装、可折叠；折叠后 50×40×10cm，体积重 3.33kg > 实重 2.8kg。",
    },
    {
        "name": "免安装折叠床边桌",
        "price_thb": 650.0,
        "product_cost_cny": 38.0,
        "weight_g": 2200.0,
        "volume_cm3": 60 * 40 * 6,
        "duty_rate": 0.10,
        "note": "折叠后 60×40×6cm，体积重 2.4kg > 实重 2.2kg；卖点是承重。",
    },
    {
        "name": "折叠布艺收纳盒",
        "price_thb": 490.0,
        "product_cost_cny": 22.0,
        "weight_g": 900.0,
        "volume_cm3": 40 * 30 * 8,
        "duty_rate": 0.10,
        "note": "低客单引流款；40×30×8cm，体积重 1.6kg。",
    },
]

SENSITIVITY_SPECS: dict[str, list[float]] = {
    "selling_price_local": [590, 690, 790, 890, 990],
    "return_rate": [0.04, 0.06, 0.08, 0.10, 0.12, 0.15],
    "product_cost_cny": [40, 44, 48, 52, 56],
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _breakdown_row(product: dict[str, Any], breakdown: CostBreakdown) -> dict[str, Any]:
    return {
        "name": product["name"],
        "note": product.get("note"),
        "selling_price_local": round(breakdown.selling_price_local, 2),
        "breakdown": breakdown.as_dict(),
        "cost_lines": [
            {"label": label, "value": round(value, 2)} for label, value in breakdown.cost_lines
        ],
    }


def build_report(country: str = "TH", platform: str = "tiktok_shop") -> dict[str, Any]:
    """跑三款候选，返回可直接 JSON 序列化的报告。"""

    document = load_profile_document(country)
    profile: MarketProfile = load_profile(country, platform)
    products = []
    for product in DEMO_PRODUCTS:
        breakdown = estimate(
            profile,
            product_cost_cny=product["product_cost_cny"],
            weight_g=product["weight_g"],
            volume_cm3=product["volume_cm3"],
            selling_price_local=product["price_thb"],
            duty_rate=product.get("duty_rate"),
        )
        products.append(_breakdown_row(product, breakdown))

    base = DEMO_PRODUCTS[0]
    platform_rows = []
    for platform_name, platform_cfg in document["platforms"].items():
        platform_breakdown = estimate(
            load_profile(country, platform_name),
            product_cost_cny=base["product_cost_cny"],
            weight_g=base["weight_g"],
            volume_cm3=base["volume_cm3"],
            selling_price_local=base["price_thb"],
            duty_rate=base.get("duty_rate"),
        )
        platform_rows.append(
            {
                "platform": platform_name,
                "seller_type": platform_cfg.get("seller_type"),
                "commission_rate": platform_cfg["commission_rate"],
                "payment_fee_rate": platform_cfg["payment_fee_rate"],
                "other_fee_rate": platform_cfg.get("other_fee_rate", 0.0),
                "profit_local": round(platform_breakdown.profit_local, 2),
                "margin": round(platform_breakdown.margin, 4),
                "break_even_local": (
                    round(platform_breakdown.break_even_local, 2)
                    if platform_breakdown.break_even_local is not None
                    else None
                ),
                "confidence": platform_cfg.get("confidence"),
            }
        )

    sensitivities = {}
    for variable, values in SENSITIVITY_SPECS.items():
        sensitivities[variable] = sensitivity(
            profile,
            product_cost_cny=base["product_cost_cny"],
            weight_g=base["weight_g"],
            volume_cm3=base["volume_cm3"],
            selling_price_local=base["price_thb"],
            variable=variable,
            values=values,
            duty_rate=base.get("duty_rate"),
        )

    return {
        "generated_at": _now(),
        "country": document["country"],
        "currency": document["currency"],
        "platform": platform,
        "seller_type": document["platforms"][platform].get("seller_type"),
        "profile_checked_at": document.get("checked_at"),
        "profile": {
            "fx_local_per_cny": profile.fx_local_per_cny,
            "commission_rate": profile.commission_rate,
            "payment_fee_rate": profile.payment_fee_rate,
            "other_fee_rate": profile.other_fee_rate,
            "vat_rate": profile.vat_rate,
            "duty_rate": profile.duty_rate,
            "ads_rate": profile.ads_rate,
            "return_rate": profile.return_rate,
            "return_loss_factor": profile.return_loss_factor,
            "freight_cny_per_kg": profile.freight_cny_per_kg,
            "freight_min_cny": profile.freight_min_cny,
            "billing_divisor": profile.billing_divisor,
            "price_includes_vat": profile.price_includes_vat,
        },
        "products": products,
        "platforms": platform_rows,
        "sensitivity": sensitivities,
        "sources": profile_sources(document, platform),
    }


def _money(value: float | None) -> str:
    if value is None:
        return "无法盈亏平衡"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    if abs(value) < 0.0005:
        return "≈0.0%"
    return f"{value * 100:.1f}%"


def render_markdown(report: dict[str, Any], svg_name: str = "cost_waterfall.svg") -> str:
    profile = report["profile"]
    products = report["products"]
    lines: list[str] = []
    lines.append(f"# 单位经济报告：{report['country']} / {report['platform']}")
    lines.append("")
    lines.append(f"> 生成时间：{report['generated_at']}")
    lines.append(f"> 画像：{report['country']} / {report['currency']} / {report['platform']} / {report.get('seller_type')}")
    lines.append(f"> 画像核查日期：{report.get('profile_checked_at')}")
    lines.append("> 声明：费率/税率有来源；广告、退货、汇率是假设。每个数字的出处见第 5 节。")
    lines.append("")
    lines.append("## 1. 结论")
    lines.append("")

    best = max(products, key=lambda row: row["breakdown"]["margin"])
    for row in products:
        b = row["breakdown"]
        status = "可做" if b["margin"] >= 0.15 else ("勉强" if b["margin"] >= 0.05 else "不做")
        lines.append(
            f"- **{row['name']}**：售价 {b['selling_price_local']:.0f} {report['currency']}，"
            f"毛利 {b['profit_local']:.2f}（{_pct(b['margin'])}），"
            f"盈亏价 {_money(b['break_even_local'])} → **{status}**"
        )
    lines.append("")
    lines.append(
        f"三款里毛利率最高的是 **{best['name']}**（{_pct(best['breakdown']['margin'])}）。"
        "如果毛利率低于 15%，优先改定价或采购价，不要先加广告。"
    )
    lines.append("")
    lines.append("## 2. 三款候选对比")
    lines.append("")
    lines.append(
        "| 产品 | 售价 | 净收入 | 采购 | 头程 | 关税 | 佣金 | 支付 | 广告 | 履约 | 退货 | 总成本 | 毛利 | 毛利率 | 盈亏价 |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in products:
        b = row["breakdown"]
        lines.append(
            "| {name} | {price:.0f} | {net:.1f} | {prod:.1f} | {frt:.1f} | {duty:.1f} | "
            "{com:.1f} | {pay:.1f} | {ads:.1f} | {ful:.1f} | {ret:.1f} | {total:.1f} | "
            "{profit:.1f} | {margin} | {be} |".format(
                name=row["name"],
                price=b["selling_price_local"],
                net=b["net_revenue_local"],
                prod=b["product_cost_local"],
                frt=b["freight_local"],
                duty=b["duty_local"],
                com=b["commission_local"],
                pay=b["payment_fee_local"],
                ads=b["ads_local"],
                ful=b["fulfillment_local"],
                ret=b["returns_local"],
                total=b["total_cost_local"],
                profit=b["profit_local"],
                margin=_pct(b["margin"]),
                be=_money(b["break_even_local"]),
            )
        )
    lines.append("")
    lines.append("> 单位：本地货币（THB）。净收入 = 售价 / (1 + VAT)，VAT 是价内税，不再单独扣一次。")
    lines.append("")
    lines.append("### 2.1 同一个品，换平台")
    lines.append("")
    lines.append("| 平台 | 卖家类型 | 佣金 | 支付 | 其他平台费 | 毛利 | 毛利率 | 盈亏价 | 置信度 |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---|")
    for row in report["platforms"]:
        lines.append(
            "| {platform} | {seller} | {com} | {pay} | {other} | {profit:.2f} | {margin} | {be} | {conf} |".format(
                platform=row["platform"],
                seller=row.get("seller_type") or "—",
                com=_pct(row["commission_rate"]),
                pay=_pct(row["payment_fee_rate"]),
                other=_pct(row["other_fee_rate"]),
                profit=row["profit_local"],
                margin=_pct(row["margin"]),
                be=_money(row["break_even_local"]),
                conf=row.get("confidence") or "—",
            )
        )
    lines.append("")
    lines.append("> Shopee 的费率是第三方口径（置信度 D），只用于对比，不作为定价依据；TikTok 的费率也需以卖家中心为准。")
    lines.append("")
    lines.append("## 3. 成本瀑布（第一个候选）")
    lines.append("")
    lines.append(f"![成本瀑布](./{svg_name})")
    lines.append("")
    first = products[0]["breakdown"]
    lines.append(
        f"计费重 **{first['chargeable_weight_kg']:.2f} kg**"
        f"（实重 {first['actual_weight_kg']:.2f} / 体积重 {first['volumetric_weight_kg']:.2f}），"
        f"关税按 CIF 的 {_pct(first['duty_rate'])}，VAT {_pct(profile['vat_rate'])} 价内。"
    )
    lines.append("")
    lines.append("## 4. 敏感性（第一个候选）")
    lines.append("")
    labels = {
        "selling_price_local": "售价（THB）",
        "return_rate": "退货率",
        "product_cost_cny": "采购价（CNY）",
    }
    for variable, points in report["sensitivity"].items():
        lines.append(f"### 4.{list(report['sensitivity']).index(variable) + 1} {labels.get(variable, variable)}")
        lines.append("")
        lines.append(f"| {labels.get(variable, variable)} | 毛利 | 毛利率 | 盈亏价 |")
        lines.append("|---:|---:|---:|---:|")
        for point in points:
            value = point["value"]
            display = _pct(value) if variable == "return_rate" else f"{value:g}"
            lines.append(
                f"| {display} | {point['profit_local']:,.2f} | {_pct(point['margin'])} | {_money(point['break_even_local'])} |"
            )
        lines.append("")

    lines.append("## 5. 数据来源与假设")
    lines.append("")
    lines.append("| 字段 | 来源 | 类型 | 置信度 | 备注 |")
    lines.append("|---|---|---|---|---|")
    for source in report["sources"]:
        url = source.get("source_url") or "—"
        lines.append(
            f"| {source['field']} | {url} | {source.get('source_type') or '—'} | "
            f"{source.get('confidence') or '—'} | {(source.get('note') or '').replace('|', '/')} |"
        )
    lines.append("")
    lines.append("## 6. 口径说明")
    lines.append("")
    lines.append("- **VAT**：售价含 VAT 时，净收入 = 售价 / (1 + VAT)；售价不含 VAT 时，净收入 = 售价。")
    lines.append("- **关税**：按 CIF（采购 + 头程）计征；不同 HS 编码税率不同，可在单品的 `duty_rate` 覆盖。")
    lines.append("- **计费重**：实重与体积重（cm³ / 6000）取大；折叠后尺寸决定抛重。")
    lines.append(f"- **退货损耗**：退货率 ×（头程 + 履约 + 采购 × {profile['return_loss_factor']}）。")
    lines.append("- **广告**：按售价比例，不是实际投放数据；上线后要用真实 ACOS 替换。")
    lines.append("- **汇率**：示例值，接实时汇率接口后替换；汇率变动会同时影响采购和头程。")
    lines.append("")
    return "\n".join(lines)


def render_waterfall_svg(title: str, breakdown: CostBreakdown, subtitle: str = "") -> str:
    """生成一张不依赖第三方库的 SVG 成本瀑布图。"""

    steps: list[tuple[str, float, str]] = [("售价", breakdown.selling_price_local, "revenue")]
    steps.append(("VAT", -breakdown.vat_local, "tax"))
    for label, value in breakdown.cost_lines:
        if abs(value) < 0.005:
            continue
        steps.append((label, -value, "cost"))
    steps.append(("毛利", breakdown.profit_local, "profit" if breakdown.profit_local >= 0 else "loss"))

    width, height = 980, 560
    left, right, top, bottom = 130, 40, 92, 76
    plot_w = width - left - right
    plot_h = height - top - bottom

    tops: list[float] = []
    bottoms: list[float] = []
    cursor = 0.0
    for index, (_, value, kind) in enumerate(steps):
        if index == 0:
            tops.append(0.0)
            bottoms.append(value)
            cursor = value
        elif kind in {"profit", "loss"}:
            tops.append(0.0)
            bottoms.append(cursor)
            cursor = cursor
        else:
            tops.append(cursor + value)  # value 为负
            bottoms.append(cursor)
            cursor += value

    values = [t for t in tops] + [b for b in bottoms] + [0.0]
    vmax = max(values)
    vmin = min(values)
    if vmax <= vmin:
        vmax = vmin + 1
    span = vmax - vmin

    def y_of(value: float) -> float:
        return top + (vmax - value) / span * plot_h

    step_w = plot_w / len(steps)
    bar_w = step_w * 0.58
    colors = {
        "revenue": "#2f855a",
        "tax": "#718096",
        "cost": "#c05621",
        "profit": "#2b6cb0",
        "loss": "#c53030",
    }

    parts: list[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Microsoft YaHei, PingFang SC, sans-serif">'
    )
    parts.append(f'<rect width="{width}" height="{height}" fill="#ffffff"/>')
    parts.append(
        f'<text x="{left}" y="40" font-size="22" font-weight="700" fill="#1a202c">{html.escape(title)}</text>'
    )
    if subtitle:
        parts.append(
            f'<text x="{left}" y="66" font-size="13" fill="#4a5568">{html.escape(subtitle)}</text>'
        )

    ticks = 5
    for i in range(ticks + 1):
        value = vmin + span * i / ticks
        y = y_of(value)
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
            f'stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 12}" y="{y + 4:.1f}" font-size="12" fill="#718096" '
            f'text-anchor="end">{value:,.0f}</text>'
        )

    zero_y = y_of(0)
    parts.append(
        f'<line x1="{left}" y1="{zero_y:.1f}" x2="{width - right}" y2="{zero_y:.1f}" '
        f'stroke="#a0aec0" stroke-width="1.5"/>'
    )

    for index, (label, value, kind) in enumerate(steps):
        x = left + index * step_w + (step_w - bar_w) / 2
        y_top = y_of(max(tops[index], bottoms[index]))
        y_bottom = y_of(min(tops[index], bottoms[index]))
        bar_h = max(2.0, y_bottom - y_top)
        color = colors[kind]
        parts.append(
            f'<rect x="{x:.1f}" y="{y_top:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" '
            f'rx="3" fill="{color}" opacity="0.9"/>'
        )
        label_value = value if kind in {"revenue", "profit", "loss"} else -value
        label_y = y_top - 8 if kind in {"revenue", "profit"} else y_top - 8
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{label_y:.1f}" font-size="12" fill="#2d3748" '
            f'text-anchor="middle">{label_value:,.0f}</text>'
        )
        parts.append(
            f'<text x="{x + bar_w / 2:.1f}" y="{height - bottom + 26}" font-size="12" '
            f'fill="#4a5568" text-anchor="middle">{html.escape(label)}</text>'
        )

    # 连接线：让瀑布的累计关系一眼可见
    for index in range(len(steps) - 1):
        x1 = left + index * step_w + (step_w + bar_w) / 2
        x2 = left + (index + 1) * step_w + (step_w - bar_w) / 2
        level = bottoms[index] if steps[index][2] == "revenue" else tops[index]
        y = y_of(level)
        parts.append(
            f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
            f'stroke="#cbd5e0" stroke-width="1" stroke-dasharray="3 3"/>'
        )

    parts.append(
        f'<text x="{width - right}" y="{height - 18}" font-size="12" fill="#718096" '
        f'text-anchor="end">毛利率 {_pct(breakdown.margin)} · 盈亏价 '
        f'{_money(breakdown.break_even_local)} {breakdown.currency}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def write_report(out_dir: Path | None = None, platform: str = "tiktok_shop") -> dict[str, Path]:
    """跑报告并落盘：Markdown + JSON + SVG。返回产物路径。"""

    report = build_report(platform=platform)
    target = Path(out_dir) if out_dir else REPORTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d")
    svg_name = f"cost_waterfall_{stamp}.svg"
    svg_path = target / svg_name
    md_path = target / f"cost_report_{stamp}.md"
    json_path = target / f"cost_report_{stamp}.json"

    first = report["products"][0]
    breakdown = estimate(
        load_profile(report["country"], report["platform"]),
        product_cost_cny=DEMO_PRODUCTS[0]["product_cost_cny"],
        weight_g=DEMO_PRODUCTS[0]["weight_g"],
        volume_cm3=DEMO_PRODUCTS[0]["volume_cm3"],
        selling_price_local=DEMO_PRODUCTS[0]["price_thb"],
        duty_rate=DEMO_PRODUCTS[0].get("duty_rate"),
    )
    svg = render_waterfall_svg(
        title=f"{first['name']} · {report['country']} / {report['platform']}",
        breakdown=breakdown,
        subtitle=(
            f"售价 {breakdown.selling_price_local:.0f} {breakdown.currency} · "
            f"计费重 {breakdown.chargeable_weight_kg:.2f}kg · "
            f"毛利 {breakdown.profit_local:.0f}（{_pct(breakdown.margin)}）"
        ),
    )
    svg_path.write_text(svg, encoding="utf-8")
    md_path.write_text(render_markdown(report, svg_name), encoding="utf-8")
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"markdown": md_path, "json": json_path, "svg": svg_path}
