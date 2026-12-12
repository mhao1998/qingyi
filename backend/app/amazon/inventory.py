"""库存补货：把库存 CSV 算成覆盖天数、补货点、建议补货量和断货日期。

对应 JD 里的「补货靠经验估、覆盖天数靠手算、断货和压货靠人盯」。
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from .csv_import import _number, _pick, _read_rows

INVENTORY_ALIASES = {
    "sku": ("sku", "seller_sku", "商品编码", "商品sku"),
    "on_hand": ("on_hand", "available", "可售库存", "库存", "fba可售"),
    "inbound": ("inbound", "in_transit", "在途", "在途库存"),
    "units_sold_30d": ("units_sold_30d", "sales_30d", "30天销量", "月销量", "销量"),
    "lead_time_days": ("lead_time_days", "lead_time", "备货天数", "采购天数"),
    "safety_days": ("safety_days", "安全天数", "安全库存天数"),
    "moq": ("moq", "起订量", "最小起订量"),
    "pack_size": ("pack_size", "箱规", "每箱数量", "装箱数"),
}


def _int(value: Any, default: int = 0) -> int:
    return int(round(_number(value))) if str(value or "").strip() else default


def parse_inventory_csv(text: str, today: date | None = None) -> dict[str, Any]:
    rows, columns = _read_rows(text)
    selected = {key: _pick(columns, aliases) for key, aliases in INVENTORY_ALIASES.items()}
    missing = [
        key for key in ("sku", "on_hand", "units_sold_30d", "lead_time_days") if not selected[key]
    ]
    if missing:
        raise ValueError(f"库存 CSV 缺少必需列：{', '.join(missing)}")

    today = today or date.today()
    result: list[dict[str, Any]] = []
    warnings: list[str] = []

    for row in rows:
        sku = (row.get(selected["sku"]) or "").strip() if selected["sku"] else ""
        if not sku:
            continue
        on_hand = _int(row.get(selected["on_hand"]))
        inbound = _int(row.get(selected["inbound"])) if selected["inbound"] else 0
        sold = _int(row.get(selected["units_sold_30d"]))
        lead = _int(row.get(selected["lead_time_days"]))
        safety = _int(row.get(selected["safety_days"]), 14) if selected["safety_days"] else 14
        moq = max(_int(row.get(selected["moq"]), 1), 1) if selected["moq"] else 1
        pack = max(_int(row.get(selected["pack_size"]), 1), 1) if selected["pack_size"] else 1

        daily = round(sold / 30, 2)
        supply = on_hand + inbound
        cover = round(supply / daily, 1) if daily > 0 else None
        reorder_point = round(daily * (lead + safety), 1)

        suggested = 0
        if daily > 0 and (cover is None or cover <= 90):
            gap = max(0.0, reorder_point - supply)
            if gap > 0:
                suggested = math.ceil(gap / pack) * pack
                suggested = max(suggested, moq)

        if daily <= 0:
            status = "无销量"
        elif cover is not None and cover < lead + safety:
            status = "断货风险"
        elif cover is not None and cover > 90:
            status = "库存偏高"
        else:
            status = "健康"

        stockout_date = None
        if cover is not None:
            stockout_date = (today + timedelta(days=int(cover))).isoformat()

        result.append(
            {
                "sku": sku,
                "on_hand": on_hand,
                "inbound": inbound,
                "units_sold_30d": sold,
                "daily_sales": daily,
                "cover_days": cover,
                "reorder_point": reorder_point,
                "suggested_qty": suggested,
                "status": status,
                "stockout_date": stockout_date,
                "lead_time_days": lead,
                "safety_days": safety,
            }
        )

    if not result:
        raise ValueError("没有解析到有效库存行：检查 sku 是否为空")

    if not selected["on_hand"]:
        warnings.append("缺少可售库存列，按 0 处理")
    if not selected["inbound"]:
        warnings.append("缺少在途库存列，按 0 处理")

    return {
        "rows": result,
        "count": len(result),
        "columns": columns,
        "warnings": warnings,
    }
