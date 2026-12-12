"""Normalize the two browser-collected Suning batches into the candidate pool."""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "candidates"
INPUTS = [OUT / "suning_pet_supplies_1.json", OUT / "suning_pet_supplies_2.json"]


def category_for(title: str) -> str:
    if re.search(r"梳|刷|指甲剪|推剪|剃毛", title):
        return "宠物美容"
    if re.search(r"窝|床|垫|睡袋|猫屋|狗屋|猫爬架", title):
        return "宠物窝垫"
    if re.search(r"厕所|尿盆|便盆|猫砂|清洁|粘毛|除毛", title):
        return "宠物清洁"
    if re.search(r"沐浴露|香波|洗发|喷雾|洗护", title):
        return "宠物洗护"
    if re.search(r"笼", title):
        return "宠物笼具"
    return "宠物用品"


def brand_for(title: str) -> str:
    match = re.match(r"^([^()（）\s]{1,20})[（(]([A-Za-z0-9\- ]{1,24})[)）]", title)
    if match:
        return match.group(2).strip()
    for brand in ("小佩", "PETKIT", "沐森堂", "艾窝", "富瑞白"):
        if brand in title:
            return brand
    return ""


def load_batch(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8")
    # Suning appends a tracking query string after the JSON array.
    raw = raw[: raw.rfind("]") + 1]
    return json.loads(raw)


def main() -> None:
    rows: list[dict] = []
    seen: set[str] = set()
    for path in INPUTS:
        for raw in load_batch(path):
            if raw["id"] in seen:
                continue
            price_match = re.search(r"([0-9]+(?:\.[0-9]+)?)", raw.get("price", ""))
            if not price_match:
                continue
            seen.add(raw["id"])
            title = raw["title"]
            rows.append(
                {
                    "id": f"sn_{raw['id']}",
                    "title": title,
                    "brand": brand_for(title),
                    "category": category_for(title),
                    "price_cny": float(price_match.group(1)),
                    "currency": "CNY",
                    "site": "CN",
                    "platform": "suning",
                    "shop": raw.get("shop", ""),
                    "reviews_text": raw.get("reviews", ""),
                    "url": raw.get("url", ""),
                    "image": raw.get("image", ""),
                    "source": "suning_public_search",
                    "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                }
            )
    rows.sort(key=lambda item: (item["category"], item["price_cny"]))
    (OUT / "cn_pet_suning.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )
    with (OUT / "cn_pet_suning.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"rows={len(rows)}")
    for row in rows:
        print(row["id"], row["category"], row["price_cny"], row["title"][:44])


if __name__ == "__main__":
    main()
