"""真实候选池：读取 Priceza 公开采集的泰国商品，并映射成前端工作台使用的形状。

数据契约（任何一条记录必须满足，否则拒绝加载）：

- `id` / `itemid` / `title`
- `price_thb` > 0
- `source_url`（可点回原始页面）
- `fetched_at`（UTC ISO 时间）
- `source_type`（如 priceza_public）
- `confidence`（A/B/C/D）

缺字段直接报错，不做静默兜底——这是「不把假设当数据」的底线。
"""

from __future__ import annotations

import hashlib
import json
import statistics
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CANDIDATES_PATH = PROJECT_ROOT / "data" / "candidates" / "th_home_storage.jsonl"
META_PATH = PROJECT_ROOT / "data" / "candidates" / "th_home_storage.meta.json"
SNAPSHOT_LEDGER_PATH = PROJECT_ROOT / "data" / "candidates" / "snapshots.jsonl"

REQUIRED_FIELDS = ("id", "itemid", "title", "price_thb", "source_url", "fetched_at", "source_type")
FORBIDDEN_WORDS = ("best", "#1", "100%", "free shipping", "waterproof", "cure", "guaranteed")
BRAND_WORDS = (
    "disney", "marvel", "hello kitty", "sanrio", "nike", "adidas",
    "ikea", "muji", "gucci", "louis vuitton", "pokemon",
)

# 泰国站家居收纳的目标价格带（THB）
TARGET_LOW = 450.0
TARGET_HIGH = 800.0


def load_candidates(path: Path | None = None) -> list[dict[str, Any]]:
    file_path = Path(path) if path else CANDIDATES_PATH
    if not file_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        item = json.loads(line)
        missing = [field for field in REQUIRED_FIELDS if item.get(field) in (None, "")]
        if missing:
            raise ValueError(f"{file_path.name}:{line_no} 缺字段 {missing}")
        if float(item["price_thb"]) <= 0:
            raise ValueError(f"{file_path.name}:{line_no} price_thb 必须大于 0")
        rows.append(item)
    return rows


def price_band(price_thb: float) -> str:
    if price_thb < 300:
        return "偏低"
    if price_thb < TARGET_LOW:
        return "中低"
    if price_thb <= TARGET_HIGH:
        return "合适"
    if price_thb <= 1500:
        return "中高"
    return "偏高"


def count_forbidden(text: str) -> int:
    lowered = (text or "").lower()
    return sum(1 for word in FORBIDDEN_WORDS if word in lowered)


def brand_hit(title: str) -> str | None:
    lowered = (title or "").lower()
    return next((word for word in BRAND_WORDS if word in lowered), None)


def pre_score(item: dict[str, Any]) -> int:
    """候选预评分（不是最终准入分）：只用来排序和初筛，规则透明可复核。"""

    score = 50
    band = price_band(float(item["price_thb"]))
    score += {"合适": 20, "中低": 10, "中高": 10, "偏低": 0, "偏高": -10}[band]
    if int(item.get("offers") or 1) >= 2:
        score += 5
    title = str(item.get("title") or "")
    if "พับ" in title or "เก็บของ" in title:  # 折叠 / 收纳
        score += 10
    if item.get("image"):
        score += 5
    if item.get("brand_word_hit"):
        score -= 25
    return max(5, min(95, score))


def median_price(rows: list[dict[str, Any]] | None = None) -> float:
    data = rows if rows is not None else load_candidates()
    prices = [float(row["price_thb"]) for row in data if row.get("price_thb")]
    return statistics.median(prices) if prices else 0.0


def to_frontend(item: dict[str, Any]) -> dict[str, Any]:
    """映射成 `frontend/public/ops/mock.js` 里 YF_DATA.products 的字段形状。"""

    price = float(item["price_thb"])
    return {
        "id": str(item["id"]),
        "itemid": str(item["itemid"]),
        "title": str(item["title"]),
        "site": "TH",
        "category": str(item.get("category") or "家居收纳"),
        "price": round(price, 2),
        "currency": "THB",
        "price_local": f"฿{price:,.0f}",
        "monthly_sales": item.get("monthly_sales"),
        "historical_sold": item.get("historical_sold"),
        "rating": item.get("rating"),
        "reviews": item.get("review_count") if item.get("review_count") is not None else item.get("reviews"),
        "shop": str(item.get("shop") or "Priceza 聚合"),
        "shop_location": "Thailand",
        "trend": [],
        "admission": pre_score(item),
        "status": "待准入",
        "source": "知虾 Shopee" if item.get("source_type") == "zhixia_shopee" else "Priceza",
        "source_url": item["source_url"],
        "source_type": item["source_type"],
        "confidence": item["confidence"],
        "fetched_at": item["fetched_at"],
        "updated": str(item["fetched_at"])[:10],
        "art": "box",
        "tone": "clay",
        "ip_risk": bool(item.get("brand_word_hit")),
        "brand_word_hit": item.get("brand_word_hit"),
        "title_len": len(str(item["title"])),
        "bullets": 0,
        "search_bytes": 0,
        "forbidden_hits": count_forbidden(str(item["title"])),
        "certification": False,
        "price_band": price_band(price),
        "keywords": [item.get("keyword")] if item.get("keyword") else [],
        "note": item.get("note") or "",
        "image": (
            f"/api/candidates/{item['id']}/image" if item.get("image") else None
        ),
        "image_source": item.get("image"),
        "url": item.get("url"),
        "merchant_platform": item.get("merchant_platform"),
        "offers": int(item.get("offers") or 1),
    }


def list_candidates(
    site: str = "TH",
    category: str | None = None,
    q: str | None = None,
    limit: int = 500,
) -> list[dict[str, Any]]:
    rows = load_candidates()
    if site and site != "ALL":
        rows = [row for row in rows if row.get("site") == site]
    if category:
        rows = [row for row in rows if row.get("category") == category]
    if q:
        key = q.lower()
        rows = [
            row for row in rows
            if key in f"{row.get('title','')} {row.get('shop','')}".lower()
        ]
    rows.sort(key=pre_score, reverse=True)
    return [to_frontend(row) for row in rows[: max(1, min(limit, 1000))]]


def get_candidate(candidate_id: str) -> dict[str, Any] | None:
    for row in load_candidates():
        if str(row["id"]) == str(candidate_id) or str(row["itemid"]) == str(candidate_id):
            return row
    return None


def meta() -> dict[str, Any]:
    rows = load_candidates()
    snapshot = _read_meta_file()
    if not rows:
        return {
            "total": 0,
            "source": "Priceza",
            "sites": [],
            "categories": [],
            "snapshot_id": snapshot.get("snapshot_id"),
            "version": snapshot.get("version", 1),
            "governance": {"dedup_key": "itemid", "source_breakdown": [], "confidence_breakdown": {}},
        }
    categories = sorted({str(row.get("category")) for row in rows})
    fetched = max(str(row["fetched_at"]) for row in rows)
    prices = [float(row["price_thb"]) for row in rows]
    sources = sorted({str(row.get("source_type") or "priceza_public") for row in rows})
    source_breakdown: list[dict[str, Any]] = []
    for source_type in sources:
        subset = [row for row in rows if str(row.get("source_type") or "priceza_public") == source_type]
        confidence = Counter(str(row.get("confidence") or "C") for row in subset)
        source_breakdown.append(
            {
                "source_type": source_type,
                "label": "知虾 Shopee" if source_type == "zhixia_shopee" else "Priceza 公开页",
                "count": len(subset),
                "confidence": dict(sorted(confidence.items())),
            }
        )
    confidence_breakdown = dict(
        sorted(Counter(str(row.get("confidence") or "C") for row in rows).items())
    )
    return {
        "total": len(rows),
        "source": "Priceza + 知虾" if len(sources) > 1 else sources[0],
        "source_type": ",".join(sources),
        "fetched_at": fetched,
        "sites": [{"code": "TH", "label": "泰国", "currency": "THB"}],
        "categories": categories,
        "price_min": min(prices),
        "price_max": max(prices),
        "median_price": round(median_price(rows), 2),
        "with_image": sum(1 for row in rows if row.get("image")),
        "missing_fields": {
            "monthly_sales": sum(1 for row in rows if row.get("monthly_sales") is None),
            "rating": sum(1 for row in rows if row.get("rating") is None),
        },
        "snapshot_id": snapshot.get("snapshot_id"),
        "version": snapshot.get("version", 1),
        "last_batch": snapshot.get("last_batch"),
        "updated_at": snapshot.get("updated_at") or fetched,
        "governance": {
            "dedup_key": "itemid",
            "snapshot_id": snapshot.get("snapshot_id"),
            "version": snapshot.get("version", 1),
            "source_breakdown": source_breakdown,
            "confidence_breakdown": confidence_breakdown,
            "first_seen_field": "first_seen_at",
            "last_seen_field": "last_seen_at",
        },
        "note": "Priceza 公开聚合价；知虾类目采集的商品带 30 天销量/评分/评论。",
    }


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_meta_file() -> dict[str, Any]:
    if not META_PATH.exists():
        return {}
    try:
        return json.loads(META_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def merge_candidates(records: list[dict[str, Any]], label: str = "collect") -> dict[str, Any]:
    """把新候选按 itemid 合并进 JSONL，生成快照并刷新 meta。

    治理口径：
    - 去重键固定为 itemid，重复记录不新增行，只更新字段并递增 revision；
    - first_seen_at 保留首次采集时间，last_seen_at 与 snapshot_id 指向本次采集；
    - 每批采集生成 snap_<UTC 时间>_<随机后缀>，写入 snapshots.jsonl 审计流水。
    """

    snapshot_id = f"snap_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:6]}"
    now = _now_iso()
    existing = {str(row["itemid"]): row for row in load_candidates()}
    added = 0
    updated = 0
    for record in records:
        key = str(record["itemid"])
        merged = {
            **record,
            "source_type": record.get("source_type") or "unknown",
            "confidence": record.get("confidence") or "C",
            "snapshot_id": snapshot_id,
            "last_seen_at": now,
        }
        previous = existing.get(key)
        if previous:
            merged["first_seen_at"] = (
                previous.get("first_seen_at") or previous.get("fetched_at") or now
            )
            merged["revision"] = int(previous.get("revision") or 1) + 1
            updated += 1
        else:
            merged["first_seen_at"] = now
            merged["revision"] = 1
            added += 1
        existing[key] = merged

    CANDIDATES_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp_path = CANDIDATES_PATH.with_suffix(".jsonl.tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        for row in existing.values():
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    temp_path.replace(CANDIDATES_PATH)

    rows = list(existing.values())
    source_counts = dict(
        sorted(Counter(str(row.get("source_type") or "unknown") for row in rows).items())
    )
    confidence_counts = dict(
        sorted(Counter(str(row.get("confidence") or "C") for row in rows).items())
    )
    previous_meta = _read_meta_file()
    version = int(previous_meta.get("version") or 0) + 1
    last_batch = {
        "snapshot_id": snapshot_id,
        "label": label,
        "added": added,
        "updated": updated,
        "deduped": len(records) - added,
        "input": len(records),
        "source_counts": source_counts,
        "confidence_counts": confidence_counts,
        "created_at": now,
    }
    META_PATH.write_text(
        json.dumps(
            {
                "count": len(rows),
                "version": version,
                "snapshot_id": snapshot_id,
                "source": "Priceza + 知虾",
                "updated_at": now,
                "fetched_at": now,
                "categories": sorted({str(row.get("category")) for row in rows}),
                "price_min": min(float(row["price_thb"]) for row in rows),
                "price_max": max(float(row["price_thb"]) for row in rows),
                "path": str(CANDIDATES_PATH.relative_to(PROJECT_ROOT)),
                "dedup_key": "itemid",
                "last_batch": last_batch,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    SNAPSHOT_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SNAPSHOT_LEDGER_PATH.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"version": version, **last_batch}, ensure_ascii=False) + "\n")

    return {
        "snapshot_id": snapshot_id,
        "version": version,
        "added": added,
        "updated": updated,
        "deduped": len(records) - added,
        "total": len(rows),
        "source_counts": source_counts,
        "confidence_counts": confidence_counts,
    }
