"""生成扩展检索评测集：200+ 素材、100+ 中文/英文 query。

语料来自仓库内的真实候选快照（苏宁宠物 24 条），每个商品生成 9 类素材；
query 同时覆盖标题词、属性词、中文句式与英文句式，用于观察词法/语义/精排差异。

用法（在 backend 目录）：
    py -3.11 scripts/build_retrieval_eval_set.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANDIDATES = ROOT / "data" / "candidates" / "cn_pet_suning.jsonl"
OUT_DIR = ROOT / "backend" / "app" / "eval"
CORPUS_PATH = OUT_DIR / "retrieval_corpus_ext.json"
CASES_PATH = OUT_DIR / "retrieval_cases_ext.json"

COLORS = ["白色", "灰色", "蓝色", "粉色"]
MATERIALS = ["塑料", "不锈钢", "布艺"]
SIZES = ["小型", "中型"]

COLOR_EN = {"白色": "white", "灰色": "gray", "蓝色": "blue", "粉色": "pink"}
MATERIAL_EN = {"塑料": "plastic", "不锈钢": "stainless steel", "布艺": "fabric"}
CATEGORY_EN = {
    "宠物清洁": "pet cleaning",
    "宠物美容": "pet grooming",
    "宠物玩具": "pet toys",
    "宠物服饰": "pet apparel",
    "宠物出行": "pet travel",
    "家居收纳": "home storage",
}

# 同义词查询：刻意避开标签里的词，用来观察语义层能否跨过词面差异
COLOR_SYN = {"白色": "米白", "灰色": "炭灰", "蓝色": "雾蓝", "粉色": "樱花粉"}
MATERIAL_SYN = {"塑料": "PP 树脂", "不锈钢": "钢制金属", "布艺": "织物面料"}
CATEGORY_SYN = {
    "宠物清洁": "宠物卫生",
    "宠物美容": "宠物护理",
    "宠物玩具": "逗宠用品",
    "宠物服饰": "宠物穿搭",
    "宠物出行": "携宠外出",
    "家居收纳": "居家整理",
}
TYPE_SYN = {
    "IMAGE_WHITE_BG": ("去背图", "white"),
    "IMAGE_SCENE": ("氛围图", "scene"),
    "IMAGE_DETAIL": ("微距局部", "detail"),
    "IMAGE_SIZE": ("参数表", "size"),
    "IMAGE_INFO": ("卖点长图", "info"),
    "IMAGE_PACKAGE": ("随箱清单", "package"),
    "IMAGE_COMPARISON": ("横评图", "comparison"),
    "VIDEO_SCENE": ("动态演示", "video scene"),
    "VIDEO_CLIP": ("上手实拍", "video clip"),
}

# (asset_type, 中文类型名, 英文类型名, 类型标签)
TYPES = [
    ("IMAGE_WHITE_BG", "白底图", "white background product photo",
     ["白底图", "产品主图", "主图", "white background", "product photo"]),
    ("IMAGE_SCENE", "场景图", "lifestyle scene photo",
     ["场景图", "使用场景", "lifestyle", "scene"]),
    ("IMAGE_DETAIL", "细节图", "detail close up photo",
     ["细节图", "特写", "detail", "close up"]),
    ("IMAGE_SIZE", "尺寸图", "size chart dimensions",
     ["尺寸图", "规格图", "size chart", "dimensions"]),
    ("IMAGE_INFO", "卖点图", "feature infographic",
     ["卖点图", "信息图", "infographic", "features"]),
    ("VIDEO_SCENE", "视频场景", "video scene clip",
     ["视频场景", "短视频", "video scene"]),
    ("VIDEO_CLIP", "开箱视频", "unboxing video clip",
     ["开箱视频", "视频片段", "unboxing", "video clip"]),
    ("IMAGE_PACKAGE", "包装图", "package contents photo",
     ["包装图", "包装清单", "package", "what's in the box"]),
    ("IMAGE_COMPARISON", "对比图", "comparison versus photo",
     ["对比图", "竞品对比", "comparison", "versus"]),
]


def load_products() -> list[dict]:
    products = []
    with CANDIDATES.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                products.append(json.loads(line))
    return products


def build() -> tuple[list[dict], list[dict]]:
    products = load_products()
    corpus: list[dict] = []
    cases: list[dict] = []
    seen_queries: set[str] = set()

    for index, product in enumerate(products):
        product_id = product["id"]
        title = (product.get("title") or "").strip()
        category = (product.get("category") or "宠物用品").strip()
        # 24 个商品拿到 24 个不重复的属性组合
        color = COLORS[index % len(COLORS)]
        material = MATERIALS[(index // len(COLORS)) % len(MATERIALS)]
        size = SIZES[(index // (len(COLORS) * len(MATERIALS))) % len(SIZES)]
        category_en = CATEGORY_EN.get(category, "pet supplies")
        base_tags = [
            title,
            category,
            category_en,
            color,
            COLOR_EN[color],
            material,
            MATERIAL_EN[material],
            size,
        ]

        type_ids: dict[str, str] = {}
        for asset_type, _, type_en, type_tags in TYPES:
            material_id = f"ext_{product_id}_{asset_type.lower()}"
            type_ids[asset_type] = material_id
            corpus.append(
                {
                    "id": material_id,
                    "asset_type": asset_type,
                    "object_key": f"assets/eval/{product_id}_{asset_type.lower()}.jpg",
                    "product_id": product_id,
                    "tags_json": json.dumps(base_tags + type_tags + [type_en], ensure_ascii=False),
                }
            )

        head = title[:14]
        hard_type = TYPES[index % 4][0]
        hard_type_syn = TYPE_SYN[hard_type][0]
        english_type = TYPES[(index + 1) % 4]
        raw_queries = [
            (f"{head} 白底图", "IMAGE_WHITE_BG"),
            (f"{color}{material}{category} 场景图", "IMAGE_SCENE"),
            (
                f"{COLOR_SYN[color]}{MATERIAL_SYN[material]}{CATEGORY_SYN.get(category, '宠物用品')}"
                f" {hard_type_syn}",
                hard_type,
            ),
            (f"{size}{color}{category} 尺寸图 {head[:8]}", "IMAGE_SIZE"),
            (
                f"{COLOR_EN[color]} {MATERIAL_EN[material]} {category_en} {english_type[2]}",
                english_type[0],
            ),
        ]
        for query, asset_type in raw_queries:
            query = " ".join(query.split())
            if query in seen_queries:
                query = f"{query} {product_id}"
            seen_queries.add(query)
            cases.append(
                {
                    "query": query,
                    "product_id": product_id,
                    "expected_ids": [type_ids[asset_type]],
                }
            )

    return corpus, cases


def main() -> None:
    corpus, cases = build()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    CORPUS_PATH.write_text(
        json.dumps(corpus, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    CASES_PATH.write_text(
        json.dumps(cases, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"corpus: {len(corpus)} materials -> {CORPUS_PATH}")
    print(f"cases:  {len(cases)} queries   -> {CASES_PATH}")


if __name__ == "__main__":
    main()
