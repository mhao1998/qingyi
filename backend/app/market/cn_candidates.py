"""Read the domestic pet candidate pool collected from Suning public search."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DATA_PATH = ROOT / "data" / "candidates" / "cn_pet_suning.jsonl"


def _load() -> list[dict[str, Any]]:
    if not DATA_PATH.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in DATA_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def list_cn_candidates() -> list[dict[str, Any]]:
    products: list[dict[str, Any]] = []
    for row in _load():
        price = float(row.get("price_cny") or 0)
        title = str(row.get("title") or "")
        products.append(
            {
                "id": row.get("id"),
                "title": title,
                "brand": row.get("brand") or "—",
                "category": row.get("category") or "宠物用品",
                "price": price,
                "price_local": f"¥{price:.2f}",
                "currency": "CNY",
                "site": "CN",
                "shop": row.get("shop") or "—",
                "reviews_text": row.get("reviews_text") or "—",
                "source": "苏宁公开搜索",
                "source_url": row.get("url") or "",
                "image": row.get("image") or "",
                "keywords": [row.get("category") or "宠物用品", title[:20]],
                "monthly_sales": None,
                "rating": None,
                "admission": None,
                "confidence": "public-page",
                "fetched_at": row.get("fetched_at"),
            }
        )
    return products


def get_cn_candidate(candidate_id: str) -> dict[str, Any] | None:
    return next((row for row in _load() if row.get("id") == candidate_id), None)


def cn_candidate_meta() -> dict[str, Any]:
    rows = _load()
    categories = sorted({str(row.get("category") or "宠物用品") for row in rows})
    prices = [float(row.get("price_cny") or 0) for row in rows]
    return {
        "source": "suning_public_search",
        "count": len(rows),
        "categories": categories,
        "price_min": min(prices) if prices else 0,
        "price_max": max(prices) if prices else 0,
        "note": "苏宁公开搜索页；价格/标题/店铺/图片为页面公开信息，月销与评分为评论数文本，未做购买验证。",
    }
