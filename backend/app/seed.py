"""幂等导入离线 fixtures。

用法（在 backend 目录）：
    py -3.11 -m app.seed

重复执行不会翻倍：
- 主数据按 id upsert；
- 明细数据按自然键 upsert；
- 所有数据都是合成数据，不包含真实店铺/账号/买家信息。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .db import get_conn, init_db

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def load_json(name: str) -> Any:
    path = FIXTURE_DIR / name
    return json.loads(path.read_text(encoding="utf-8"))


# fixture 里「按平台写死限额」的字段 → 合规规则
LIMIT_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("default_title_limit", "listing.title.max_length", "max_length", "标题不超过 {value} 字符，建议 150 字符以内。"),
    ("title_limit", "listing.title.max_length", "max_length", "标题不超过 {value} 字符。"),
    ("bullet_limit", "listing.bullet.max_length", "max_length", "每条五点不超过 {value} 字符，建议 200-300 字符。"),
    ("description_limit", "listing.description.max_length", "max_length", "商品描述不超过 {value} 字符。"),
    ("search_terms_bytes", "listing.search_terms.max_bytes", "max_bytes", "后台 Search Terms 不超过 {value} 字节。"),
    ("recommended_images", "listing.images.recommended", "count", "建议上传 {value} 张图片。"),
    ("max_images", "listing.images.max", "count", "最多上传 {value} 张图片。"),
)

# 平台固定的图片规格要求（不随 fixture 变化）
IMAGE_RULES: dict[str, dict[str, str]] = {
    "amazon": {"min_size": "1000x1000", "background": "white_background"},
    "tiktok_shop": {"min_size": "800x800"},
    "shopee": {"min_size": "500x500"},
    "shopify": {"min_size": "800x800"},
}


def _rule(
    rule_id: str,
    rule_type: str,
    value: Any,
    statement: str,
) -> dict[str, Any]:
    return {
        "id": rule_id,
        "rule_type": rule_type,
        "value": value,
        "statement": statement,
        "source": "fixture:platform_rules.json",
        "verified_at": "2026-08",
        "version": 1,
    }


# 显式规则包：补 fixture 表达不了的禁词、类目门槛、披露与视频规范。
# 上线前应逐条对照平台官方帮助中心复核 verified_at。
EXPLICIT_RULE_PACKS: dict[str, list[dict[str, Any]]] = {
    "shopee": [
        _rule("shopee.listing.title.max_length", "max_length", 120, "标题不超过 120 字符；前 60 字符决定搜索展示。"),
        _rule(
            "shopee.listing.title.forbidden_words",
            "forbidden",
            "best,#1,100%,free gift,guaranteed,waterproof,cure,FDA",
            "标题与卖点中不得出现极限词、医疗功效词与未授权品牌词。",
        ),
        _rule("shopee.listing.description.max_length", "max_length", 3000, "商品描述不超过 3000 字符。"),
        _rule(
            "shopee.listing.search_terms.max_bytes",
            "max_bytes",
            250,
            "后台搜索关键词不超过 250 字节，避免与标题重复堆砌。",
        ),
        _rule("shopee.listing.bullets.count", "count", 5, "本项目文案模板固定 5 条卖点，与 Amazon / TikTok 对齐。"),
        _rule("shopee.listing.images.max", "count", 9, "最多上传 9 张图片。"),
        _rule("shopee.listing.images.recommended", "count", 6, "建议 6 张图，覆盖白底、场景、细节与卖点。"),
        _rule("shopee.listing.main_image.min_size", "image", "500x500", "主图短边不低于 500px。"),
        _rule(
            "shopee.listing.main_image.white_background",
            "image",
            "white_background",
            "主图必须纯色/白底，商品主体占画面 80% 以上。",
        ),
        _rule(
            "shopee.category.pet_supplies.gating",
            "gating",
            "资质备案",
            "宠物食品、驱虫与药用类目需提供进口许可或备案；普通宠物用品无需。",
        ),
        _rule(
            "shopee.listing.health_claims.disclosure",
            "disclosure",
            "检测报告",
            "涉及功效、材质安全等声明时必须提供第三方检测报告。",
        ),
    ],
    "tiktok_shop": [
        _rule("tiktok.us.listing.title.max_length", "max_length", 255, "标题不超过 255 字符。"),
        _rule("tiktok.us.listing.description.max_length", "max_length", 5000, "商品描述不超过 5000 字符。"),
        _rule(
            "tiktok.us.listing.forbidden_claims",
            "forbidden",
            "best,#1,cures,medical grade,100% safe",
            "不得出现绝对化用语、医疗功效与安全承诺。",
        ),
        _rule("tiktok.us.listing.main_image.min_size", "image", "800x800", "主图短边不低于 800px。"),
        _rule("tiktok.us.listing.video.duration", "video", "15-45s", "带货短视频时长 15-45 秒。"),
        _rule("tiktok.us.listing.video.ratio", "video", "9:16", "短视频必须竖版 9:16。"),
    ],
}


def normalize_rule_packs(raw: Any) -> list[dict[str, Any]]:
    """把两种 fixture 形态统一成 ``[{platform, rules: [...]}]``。

    旧形态是直接的规则包列表；新形态是「平台 → 限额字段」的字典，
    这里按限额派生等价规则，保证空库首次 seed 也能得到可用的规则库。
    """

    if isinstance(raw, list):
        return [pack for pack in raw if isinstance(pack, dict)]

    packs: list[dict[str, Any]] = []
    for platform, limits in (raw or {}).items():
        if not isinstance(limits, dict):
            continue
        rules: list[dict[str, Any]] = []
        for field, suffix, rule_type, template in LIMIT_RULES:
            value = limits.get(field)
            if value is None:
                continue
            rules.append(
                {
                    "id": f"{platform}.us.{suffix}",
                    "rule_type": rule_type,
                    "value": value,
                    "statement": template.format(value=value),
                    "source": "fixture:platform_rules.json",
                    "verified_at": "2026-08",
                    "version": 1,
                }
            )
        if platform == "amazon":
            rules.append(
                {
                    "id": "amazon.us.listing.bullets.count",
                    "rule_type": "count",
                    "value": 5,
                    "statement": "五点描述固定 5 条。",
                    "source": "fixture:platform_rules.json",
                    "verified_at": "2026-08",
                    "version": 1,
                }
            )
        image_spec = IMAGE_RULES.get(platform)
        if image_spec:
            rules.append(
                {
                    "id": f"{platform}.us.listing.main_image.min_size",
                    "rule_type": "image",
                    "value": image_spec["min_size"],
                    "statement": f"主图短边不低于 {image_spec['min_size']}。",
                    "source": "fixture:platform_rules.json",
                    "verified_at": "2026-08",
                    "version": 1,
                }
            )
            if image_spec.get("background"):
                rules.append(
                    {
                        "id": f"{platform}.us.listing.main_image.white_background",
                        "rule_type": "image",
                        "value": image_spec["background"],
                        "statement": "主图必须纯白底，商品主体占画面 85% 左右。",
                        "source": "fixture:platform_rules.json",
                        "verified_at": "2026-08",
                        "version": 1,
                    }
                )
        packs.append({"platform": platform, "rules": rules})
    return packs


def build_rule_packs(raw: Any) -> list[dict[str, Any]]:
    """fixture 派生的规则包 + 显式规则包。

    fixture 只写「限额字段」，派生的规则只覆盖字符/字节/张数；
    禁词、类目门槛、披露要求这些 fixture 表达不了，用显式规则包补齐。
    同一平台两边都定义时以显式规则包为准，避免同一份规则出现两套口径。
    """

    packs = [
        pack
        for pack in normalize_rule_packs(raw)
        if pack["platform"] not in EXPLICIT_RULE_PACKS
    ]
    packs.extend(
        {"platform": platform, "rules": rules}
        for platform, rules in EXPLICIT_RULE_PACKS.items()
    )
    return packs


def seed() -> dict[str, int]:
    """导入全部 fixtures，返回各表行数。"""

    init_db()
    products = load_json("products.json")
    competitors = load_json("competitors.json")
    reviews = load_json("reviews.json")
    platform_rules = load_json("platform_rules.json")
    suppliers = load_json("suppliers.json")
    materials = load_json("materials.json")
    keywords = load_json("keywords.json")

    with get_conn() as conn:
        # 1. 商品与商品事实
        for product in products:
            conn.execute(
                """
                INSERT INTO product (id, name, category, brand, platform, attributes_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    category = excluded.category,
                    brand = excluded.brand,
                    platform = excluded.platform,
                    attributes_json = excluded.attributes_json
                """,
                (
                    product["id"],
                    product["name"],
                    product.get("category"),
                    product.get("brand"),
                    product.get("platform"),
                    json.dumps(product.get("attributes", {}), ensure_ascii=False),
                ),
            )
            for fact in product.get("facts", []):
                conn.execute(
                    """
                    INSERT INTO product_fact (
                        product_id, fact_type, name, value, unit, source, version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(product_id, name, version) DO UPDATE SET
                        fact_type = excluded.fact_type,
                        value = excluded.value,
                        unit = excluded.unit,
                        source = excluded.source
                    """,
                    (
                        product["id"],
                        fact["fact_type"],
                        fact["name"],
                        fact["value"],
                        fact.get("unit"),
                        fact.get("source"),
                        int(fact.get("version", 1)),
                    ),
                )

        # 2. 竞品与竞品快照
        for competitor in competitors:
            conn.execute(
                """
                INSERT INTO competitor (id, product_id, platform, site, asin, brand, title, url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    product_id = excluded.product_id,
                    platform = excluded.platform,
                    site = excluded.site,
                    asin = excluded.asin,
                    brand = excluded.brand,
                    title = excluded.title,
                    url = excluded.url
                """,
                (
                    competitor["id"],
                    competitor.get("product_id"),
                    competitor["platform"],
                    competitor["site"],
                    competitor["asin"],
                    competitor.get("brand"),
                    competitor.get("title"),
                    competitor.get("url"),
                ),
            )
            for snapshot in competitor.get("snapshots", []):
                conn.execute(
                    """
                    INSERT INTO competitor_snapshot (
                        competitor_id, snapshot_date, price, rating, review_count,
                        bsr, bullets_json, source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(competitor_id, snapshot_date) DO UPDATE SET
                        price = excluded.price,
                        rating = excluded.rating,
                        review_count = excluded.review_count,
                        bsr = excluded.bsr,
                        bullets_json = excluded.bullets_json,
                        source = excluded.source
                    """,
                    (
                        competitor["id"],
                        snapshot["snapshot_date"],
                        snapshot.get("price"),
                        snapshot.get("rating"),
                        snapshot.get("review_count"),
                        snapshot.get("bsr"),
                        json.dumps(snapshot.get("bullets", []), ensure_ascii=False),
                        snapshot.get("source"),
                    ),
                )

        # 3. 评论样本
        for review in reviews:
            conn.execute(
                """
                INSERT INTO review_sample (
                    competitor_id, rating, title, body, review_date, verified, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(competitor_id, review_date, title) DO UPDATE SET
                    rating = excluded.rating,
                    body = excluded.body,
                    verified = excluded.verified,
                    source = excluded.source
                """,
                (
                    review["competitor_id"],
                    int(review["rating"]),
                    review.get("title"),
                    review["body"],
                    review.get("review_date"),
                    1 if review.get("verified") else 0,
                    review.get("source"),
                ),
            )

        # 4. 平台规则
        for pack in build_rule_packs(platform_rules):
            for rule in pack["rules"]:
                conn.execute(
                    """
                    INSERT INTO compliance_rule (
                        id, platform, rule_type, value, statement, source, verified_at, version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        platform = excluded.platform,
                        rule_type = excluded.rule_type,
                        value = excluded.value,
                        statement = excluded.statement,
                        source = excluded.source,
                        verified_at = excluded.verified_at,
                        version = excluded.version
                    """,
                    (
                        rule["id"],
                        pack["platform"],
                        rule["rule_type"],
                        str(rule["value"]),
                        rule["statement"],
                        rule.get("source"),
                        rule.get("verified_at"),
                        int(rule.get("version", 1)),
                    ),
                )

        # 5. 供应商与报价
        for supplier in suppliers:
            conn.execute(
                """
                INSERT INTO supplier (
                    id, name, platform, location, verified, trust_score, tags_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    platform = excluded.platform,
                    location = excluded.location,
                    verified = excluded.verified,
                    trust_score = excluded.trust_score,
                    tags_json = excluded.tags_json
                """,
                (
                    supplier["id"],
                    supplier["name"],
                    supplier.get("platform"),
                    supplier.get("location"),
                    1 if supplier.get("verified") else 0,
                    supplier.get("trust_score"),
                    json.dumps(supplier.get("tags", []), ensure_ascii=False),
                ),
            )
            for quote in supplier.get("quotes", []):
                conn.execute(
                    """
                    INSERT INTO supplier_quote (
                        supplier_id, product_name, price, currency, moq,
                        lead_time_days, shipping_cost
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(supplier_id, product_name, moq) DO UPDATE SET
                        price = excluded.price,
                        currency = excluded.currency,
                        lead_time_days = excluded.lead_time_days,
                        shipping_cost = excluded.shipping_cost
                    """,
                    (
                        supplier["id"],
                        quote["product_name"],
                        quote["price"],
                        quote.get("currency", "CNY"),
                        quote["moq"],
                        quote["lead_time_days"],
                        quote.get("shipping_cost", 0),
                    ),
                )

        # 6. 关键词快照
        for keyword in keywords:
            conn.execute(
                """
                INSERT INTO keyword_snapshot (
                    product_id, platform, site, keyword, search_volume, supply_demand,
                    growth, source, snapshot_date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(product_id, platform, site, keyword) DO UPDATE SET
                    search_volume = excluded.search_volume,
                    supply_demand = excluded.supply_demand,
                    growth = excluded.growth,
                    source = excluded.source,
                    snapshot_date = excluded.snapshot_date
                """,
                (
                    keyword.get("product_id"),
                    keyword["platform"],
                    keyword["site"],
                    keyword["keyword"],
                    keyword.get("search_volume"),
                    keyword.get("supply_demand"),
                    keyword.get("growth"),
                    keyword.get("source"),
                    keyword.get("snapshot_date"),
                ),
            )

        # 7. 素材元数据
        for material in materials:
            conn.execute(
                """
                INSERT INTO material_asset (
                    id, product_id, asset_type, object_key, width, height,
                    duration_ms, tags_json, index_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    product_id = excluded.product_id,
                    asset_type = excluded.asset_type,
                    object_key = excluded.object_key,
                    width = excluded.width,
                    height = excluded.height,
                    duration_ms = excluded.duration_ms,
                    tags_json = excluded.tags_json,
                    index_status = excluded.index_status
                """,
                (
                    material["id"],
                    material.get("product_id"),
                    material["asset_type"],
                    material["object_key"],
                    material.get("width"),
                    material.get("height"),
                    material.get("duration_ms"),
                    json.dumps(material.get("tags", []), ensure_ascii=False),
                    material.get("index_status", "PENDING"),
                ),
            )

        counts = {}
        for table in (
            "product",
            "product_fact",
            "competitor",
            "competitor_snapshot",
            "review_sample",
            "compliance_rule",
            "supplier",
            "supplier_quote",
            "keyword_snapshot",
            "material_asset",
        ):
            row = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()
            counts[table] = int(row["c"])
    return counts


if __name__ == "__main__":
    result = seed()
    print(json.dumps(result, ensure_ascii=False, indent=2))
