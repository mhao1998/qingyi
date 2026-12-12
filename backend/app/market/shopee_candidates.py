"""把知虾 Shopee 榜单商品映射成候选池数据契约。"""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha1
from typing import Any

from .candidates import BRAND_WORDS


def map_shopee_items(
    rows: list[dict[str, Any]],
    site: str,
    category_name: str,
    source_tool: str = "queryshopeeitemranking",
) -> list[dict[str, Any]]:
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records: list[dict[str, Any]] = []
    for row in rows:
        item_id = row.get("itemId")
        title = str(row.get("itemName") or "").strip()
        try:
            price = float(row.get("price") or 0)
        except (TypeError, ValueError):
            price = 0.0
        if not item_id or not title or price <= 0:
            continue
        url = str(row.get("itemLocalPath") or "")
        title_lower = title.lower()
        records.append(
            {
                "id": f"zhixia_{item_id}",
                "itemid": str(item_id),
                "title": title,
                "site": site.upper(),
                "platform": "Shopee",
                "merchant_platform": "Shopee",
                "shop": str(row.get("shopName") or "Shopee"),
                "category": category_name,
                "keyword": category_name,
                "price_thb": round(price, 2),
                "currency": "THB",
                "offers": 1,
                "monthly_sales": row.get("sales30day"),
                "rating": row.get("ratingStar"),
                "review_count": row.get("commentCount"),
                "image": row.get("itemImg"),
                "url": url,
                "source_url": url or f"zhixia://shopee/{site}/{item_id}",
                "source_type": "zhixia_shopee",
                "source_tool": source_tool,
                "confidence": "B",
                "fetched_at": fetched_at,
                "raw_path": "",
                "content_hash": sha1(
                    f"{title}|{price}|{row.get('sales30day')}".encode("utf-8")
                ).hexdigest(),
                "brand_word_hit": next((word for word in BRAND_WORDS if word in title_lower), None),
                "note": "知虾 Shopee 类目榜采集；销量/评分为平台口径，T+1。",
            }
        )
    return records
