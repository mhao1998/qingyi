"""从 Priceza（泰国比价站）采集公开商品卡，落成可追溯的候选数据集。

边界：
- 只采公开搜索/类目页，不登录、不绕验证码、不做高频请求；
- 每次请求之间 sleep 1.5s，只采 4 个类目页；
- 原始 HTML 存 `data/raw/priceza/<日期>/`，JSONL 里带 source_url / fetched_at / content_hash。

用法（在 backend 目录）：

    py -3.11 scripts/collect_priceza.py
    py -3.11 scripts/collect_priceza.py --limit-pages 2
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "priceza"
OUT_PATH = PROJECT_ROOT / "data" / "candidates" / "th_home_storage.jsonl"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0 Safari/537.36"
)

# 关键词 -> 项目类目；全部是泰国站家居收纳/家具相关词
KEYWORDS: list[tuple[str, str]] = [
    ("กล่องเก็บของ", "家居收纳"),          # storage box
    ("ชั้นวางของ", "家居收纳"),            # shelf
    ("โต๊ะพับ", "家居家具"),               # folding table
    ("กล่องเก็บของใต้เตียง", "家居收纳"),  # under-bed storage
]

CARD_SPLIT = re.compile(r'<div class="pz-pdb-card[^"]*"\s+data-productid="(\d+)"', re.S)
TITLE_RE = re.compile(r'pz-pdb_name[^>]*title="([^"]+)"', re.S)
PRICE_RE = re.compile(r'pz-pdb-price.*?<span content="([\d.]+)"', re.S)
IMAGE_RE = re.compile(r'<img[^>]+src="(https://img\.priceza\.com/[^"]+)"', re.S)
URL_RE = re.compile(r'data-product-url="([^"]+)"')
SELLER_RE = re.compile(r'pd-group__sellers-name">\s*(?:จาก\s*)?([^<]+)</div>', re.S)
DESC_RE = re.compile(r'pz-pdb-desc.*?<span>(.*?)</span>', re.S)
OFFERS_RE = re.compile(r"เปรียบเทียบราคา\s*\((\d+)\)", re.S)
SHOP_RE = re.compile(r"ร้าน\s*([^:]+):", re.S)

BRAND_WORDS = (
    "disney",
    "marvel",
    "hello kitty",
    "sanrio",
    "nike",
    "adidas",
    "ikea",
    "muji",
    "gucci",
    "louis vuitton",
    "pokemon",
)


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    value = re.sub(r"\s+", " ", value).strip()
    return value


def build_url(keyword: str) -> str:
    return f"https://www.priceza.com/s/{quote('ราคา', safe='')}/{quote(keyword, safe='')}"


def parse_cards(page: str, keyword: str, category: str, source_url: str, fetched_at: str, raw_path: str, content_hash: str):
    matches = list(CARD_SPLIT.finditer(page))
    records = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else min(len(page), start + 12000)
        block = page[start:end]
        item_id = match.group(1)

        title_match = TITLE_RE.search(block)
        price_match = PRICE_RE.search(block)
        if not title_match or not price_match:
            continue
        title = clean_text(title_match.group(1))
        title = re.sub(r"^ราคา\s*", "", title)
        price = float(price_match.group(1))
        if price <= 0:
            continue

        desc_match = DESC_RE.search(block)
        desc = clean_text(desc_match.group(1)) if desc_match else ""
        shop_match = SHOP_RE.search(desc)
        shop = clean_text(shop_match.group(1)) if shop_match else ""
        seller_match = SELLER_RE.search(block)
        merchant = clean_text(seller_match.group(1)) if seller_match else ""
        image_match = IMAGE_RE.search(block)
        url_match = URL_RE.search(block)
        offers_match = OFFERS_RE.search(block)

        path = url_match.group(1) if url_match else f"/p/-{item_id}"
        title_lower = title.lower()
        records.append(
            {
                "id": f"pz_{item_id}",
                "itemid": item_id,
                "title": title,
                "site": "TH",
                "platform": "Priceza",
                "merchant_platform": merchant or "Priceza",
                "shop": shop or merchant or "Priceza 聚合",
                "category": category,
                "keyword": keyword,
                "price_thb": round(price, 2),
                "currency": "THB",
                "offers": int(offers_match.group(1)) if offers_match else 1,
                "monthly_sales": None,
                "rating": None,
                "review_count": None,
                "image": image_match.group(1) if image_match else None,
                "url": "https://www.priceza.com" + path,
                "source_url": source_url,
                "source_type": "priceza_public",
                "confidence": "C",
                "fetched_at": fetched_at,
                "raw_path": raw_path,
                "content_hash": content_hash,
                "brand_word_hit": next((word for word in BRAND_WORDS if word in title_lower), None),
                "note": "Priceza 公开聚合价；销量/评分未采集，标 null。",
            }
        )
    return records


def fetch(client: httpx.Client, keyword: str, category: str) -> list[dict]:
    url = build_url(keyword)
    response = client.get(url, headers={"User-Agent": UA, "Accept-Language": "th-TH,th;q=0.9"})
    response.raise_for_status()
    page = response.text
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    digest = hashlib.sha256(page.encode("utf-8")).hexdigest()
    stamp = datetime.now().strftime("%Y%m%d")
    raw_dir = RAW_DIR / stamp
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f"{quote(keyword, safe='')}.html"
    raw_path.write_text(page, encoding="utf-8")
    relative_raw = str(raw_path.relative_to(PROJECT_ROOT))
    print(f"{keyword}: {len(page)} chars, {len(CARD_SPLIT.findall(page))} cards -> {relative_raw}")
    return parse_cards(page, keyword, category, url, fetched_at, relative_raw, digest)


def main() -> int:
    parser = argparse.ArgumentParser(description="采集 Priceza 泰国公开商品卡")
    parser.add_argument("--limit-pages", type=int, default=0)
    parser.add_argument("--sleep", type=float, default=1.5)
    parser.add_argument("--keyword", action="append", default=[], help="自定义关键词，可重复；不传则用内置 KEYWORDS")
    parser.add_argument("--category", default="自定义采集", help="自定义关键词对应的类目")
    parser.add_argument("--merge", action="store_true", help="与现有 JSONL 合并，按 itemid 去重")
    args = parser.parse_args()

    pairs = [(keyword, args.category) for keyword in args.keyword] if args.keyword else KEYWORDS
    limit = args.limit_pages or len(pairs)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    rows: list[dict] = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        for index, (keyword, category) in enumerate(pairs[:limit]):
            try:
                records = fetch(client, keyword, category)
            except Exception as exc:  # 单个类目失败不影响其他类目
                print(f"{keyword}: FAILED {exc}")
                continue
            for record in records:
                if record["itemid"] in seen:
                    continue
                seen.add(record["itemid"])
                rows.append(record)
            if index < limit - 1:
                time.sleep(args.sleep)

    if not rows:
        print("没有采到任何记录")
        return 1

    if args.merge:
        if str(BACKEND_ROOT) not in sys.path:
            sys.path.insert(0, str(BACKEND_ROOT))
        from app.market.candidates import merge_candidates

        summary = merge_candidates(rows, label=f"priceza:{args.category}")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    with OUT_PATH.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {
        "count": len(rows),
        "source": "Priceza",
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "categories": sorted({row["category"] for row in rows}),
        "price_min": min(row["price_thb"] for row in rows),
        "price_max": max(row["price_thb"] for row in rows),
        "path": str(OUT_PATH.relative_to(PROJECT_ROOT)),
    }
    (OUT_PATH.parent / "th_home_storage.meta.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
