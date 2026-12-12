"""Normalize a selection candidate into the task pipeline input.

The task graph originally reads Amazon fixtures.  A candidate-backed task carries
this snapshot in state so selection/brief/listing can use the selected product
instead of repeating the same fixture.
"""

from __future__ import annotations

import re
from typing import Any

from .candidates import get_candidate
from .cn_candidates import get_cn_candidate

CATEGORY_MAP = {
    "家居收纳": "Home & Kitchen > Storage & Organization",
    "家居家具": "Home & Kitchen > Furniture",
    "厨房用品": "Home & Kitchen > Kitchen & Dining",
    "消费电子": "Electronics > Accessories & Supplies",
    "宠物用品": "Pet Supplies",
    "宠物美容": "Pet Supplies > Grooming",
    "宠物窝垫": "Pet Supplies > Beds & Furniture",
    "宠物清洁": "Pet Supplies > Cleaning & Potty",
    "宠物笼具": "Pet Supplies > Crates & Houses",
    "宠物洗护": "Pet Supplies > Grooming",
}


def _keyword_rows(title: str, category: str, source: str) -> list[dict[str, Any]]:
    parts = [title, category, source, "pet supplies", "amazon"]
    parts.extend(re.split(r"[\s,;:/|()（）\[\]【】]+", title))
    seen: list[str] = []
    for part in parts:
        text = str(part or "").strip()
        if not text or text in seen:
            continue
        seen.append(text)
    rows: list[dict[str, Any]] = []
    for index, keyword in enumerate(seen[:12]):
        rows.append(
            {
                "keyword": keyword,
                "search_volume": max(120, 1200 - index * 90),
                "supply_demand": 1.0,
                "growth": 0.0,
            }
        )
    return rows


def _from_cn(row: dict[str, Any]) -> dict[str, Any]:
    title = str(row.get("title") or "")
    category = CATEGORY_MAP.get(str(row.get("category") or ""), "Pet Supplies")
    return {
        "id": row.get("id"),
        "title": title,
        "brand": row.get("brand") or "",
        "category": category,
        "category_original": row.get("category") or "",
        "price": float(row.get("price_cny") or row.get("price") or 0),
        "currency": "CNY",
        "site": "CN",
        "platform": "suning",
        "shop": row.get("shop") or "",
        "image": row.get("image") or "",
        "url": row.get("source_url") or "",
        "source": "suning_public_search",
        "keywords": _keyword_rows(title, category, "pet supplies"),
    }


def _from_priceza(row: dict[str, Any]) -> dict[str, Any]:
    title = str(row.get("title") or "")
    raw_category = str(row.get("category") or "")
    category = CATEGORY_MAP.get(raw_category, raw_category or "General")
    return {
        "id": row.get("id"),
        "title": title,
        "brand": row.get("brand_word_hit") or "",
        "category": category,
        "category_original": raw_category,
        "price": float(row.get("price_thb") or 0),
        "currency": row.get("currency") or "THB",
        "site": row.get("site") or "TH",
        "platform": row.get("platform") or "priceza",
        "shop": row.get("shop") or "",
        "image": row.get("image") or "",
        "url": row.get("source_url") or row.get("url") or "",
        "source": row.get("source_type") or "priceza_public",
        "keywords": _keyword_rows(title, category, "marketplace"),
    }


def get_candidate_snapshot(candidate_id: str) -> dict[str, Any] | None:
    if candidate_id.startswith("sn_"):
        row = get_cn_candidate(candidate_id)
        return _from_cn(row) if row else None
    row = get_candidate(candidate_id)
    return _from_priceza(row) if row else None
