"""Collect a domestic pet-supply candidate pool from Suning public search pages.

The script only reads public search HTML and writes a normalized JSONL/CSV.  It is
meant for the demo candidate pool; production should replace it with a licensed
data feed or the operator's own supplier exports.
"""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "candidates"
JSONL_PATH = OUT_DIR / "cn_pet_suning.jsonl"
CSV_PATH = OUT_DIR / "cn_pet_suning.csv"

QUERIES = ["宠物梳子", "狗狗梳子", "猫梳子", "宠物用品", "宠物指甲剪", "宠物沐浴露"]
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}
PET_RE = re.compile(r"狗|猫|宠物|犬|兔|龙猫|荷兰猪|鹦鹉|仓鼠")
PRICE_RE = re.compile(r"¥\s*([0-9]+(?:\.[0-9]+)?)")
BRAND_RE = re.compile(r"^(?P<brand>[^()（）\s]{1,20})[（(](?P<en>[A-Za-z0-9\- ]{1,24})[)）]")
SKIP_RE = re.compile(r"净水器|风扇|牙膏|牙刷|漱口水|牙线|化妆镜|平板电脑|洗发水|粉扑|电推子|理发器")


def category_for(title: str) -> str:
    if re.search(r"梳|刷|指甲剪|推剪|剃毛", title):
        return "宠物美容"
    if re.search(r"窝|床|垫|睡袋|猫屋|狗屋|猫爬架", title):
        return "宠物窝垫"
    if re.search(r"厕所|尿盆|便盆|猫砂|清洁|粘毛|除毛", title):
        return "宠物清洁"
    if re.search(r"沐浴露|香波|洗发|喷雾|洗护", title):
        return "宠物洗护"
    if re.search(r"笼|笼子|鸟笼|猫笼", title):
        return "宠物笼具"
    return "宠物用品"


def brand_for(title: str) -> str:
    match = BRAND_RE.match(title)
    if match:
        return match.group("en").strip() or match.group("brand").strip()
    for brand in ("小佩", "PETKIT", "沐森堂", "艾窝", "富瑞白"):
        if brand in title:
            return brand
    return ""


def parse_page(html: str, query: str) -> list[dict]:
    soup = BeautifulSoup(html, "lxml")
    rows: list[dict] = []
    for box in soup.select(".product-box"):
        link = box.select_one(".title-selling-point a")
        if link is None:
            continue
        title = " ".join(link.get_text(" ", strip=True).split())
        href = link.get("href") or ""
        id_match = re.search(r"/(\d+)\.html", href)
        if not id_match or not title:
            continue
        price_el = box.select_one(".def-price")
        price_text = price_el.get_text(" ", strip=True) if price_el else ""
        price_match = PRICE_RE.search(price_text)
        if not price_match:
            continue
        price = float(price_match.group(1))
        if not (1 <= price <= 2000):
            continue
        if not PET_RE.search(title) or SKIP_RE.search(title):
            continue
        image_el = box.select_one(".res-img img")
        image = ""
        if image_el:
            image = image_el.get("src") or image_el.get("data-src") or ""
            if image.startswith("//"):
                image = "https:" + image
        shop_el = box.select_one(".store-name")
        shop = ""
        if shop_el:
            shop = shop_el.get("title") or shop_el.get_text(" ", strip=True)
        reviews_el = box.select_one(".info-evaluate a")
        reviews = reviews_el.get_text(" ", strip=True) if reviews_el else ""
        rows.append(
            {
                "id": f"sn_{id_match.group(1)}",
                "title": title,
                "brand": brand_for(title),
                "category": category_for(title),
                "price_cny": price,
                "currency": "CNY",
                "site": "CN",
                "platform": "suning",
                "shop": shop,
                "reviews_text": reviews,
                "url": href.split("?")[0],
                "image": image,
                "source": "suning_public_search",
                "source_query": query,
                "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
    return rows


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    seen: dict[str, dict] = {}
    with httpx.Client(headers=HEADERS, timeout=25, follow_redirects=True) as client:
        for query in QUERIES:
            url = f"https://search.suning.com/{query}/"
            try:
                response = client.get(url)
                response.raise_for_status()
            except Exception as error:  # noqa: BLE001 - demo collector keeps going
                print(f"[skip] {query}: {error}")
                continue
            rows = parse_page(response.text, query)
            new = 0
            for row in rows:
                if row["id"] in seen:
                    continue
                seen[row["id"]] = row
                new += 1
            print(f"[ok] {query}: {len(rows)} parsed, {new} new")

    rows = sorted(seen.values(), key=lambda item: (item["category"], item["price_cny"]))
    with JSONL_PATH.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()) if rows else [])
        if rows:
            writer.writeheader()
            writer.writerows(rows)
    print(f"wrote {len(rows)} rows -> {JSONL_PATH} / {CSV_PATH}")


if __name__ == "__main__":
    main()
