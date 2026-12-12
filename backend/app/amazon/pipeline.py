"""Amazon 单品上架包：输入商品/关键词/评论/广告数据，输出可审核的 Listing 与诊断。

这是「选品之后」的最小闭环，对应 JD 里的：
- Listing 标题 / 五点 / A+ 大纲 / Search Terms
- 关键词覆盖
- 合规校验（禁词、绝对化、规格一致性）
- 差评归因
- 广告诊断（CTR / CVR / ACOS / ROAS）
- 评测指标（关键词覆盖、合规通过、Listing 结构）

所有输出都基于输入，不编造数字；没有输入的数据直接标 insufficient_data。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from .knowledge import build_query, search_knowledge

FORBIDDEN_WORDS = {
    "best": "绝对化用语",
    "best seller": "绝对化用语",
    "#1": "排名断言",
    "no.1": "排名断言",
    "100%": "绝对化承诺",
    "free shipping": "可能构成误导",
    "free gift": "可能构成误导",
    "buy 1 get 1 free": "促销误导",
    "waterproof": "需要检测报告支撑",
    "cure": "医疗功效断言",
    "fda": "需要认证编号",
    "guaranteed": "绝对化承诺",
}

PAIN_PATTERNS: dict[str, tuple[str, ...]] = {
    "结构/质量": ("flimsy", "broke", "broken", "cheap", "collapse", "crack", "wobble", "thin"),
    "尺寸不符": ("smaller", "too small", "size", "doesn't fit", "does not fit", "dimension"),
    "气味": ("smell", "odor", "chemical"),
    "安装/说明": ("instructions", "assemble", "assembly", "confusing"),
    "密封/漏水": ("leak", "seal", "spill"),
    "包装/配件": ("missing", "parts", "screws", "damaged"),
    "物流/退货": ("return", "refund", "arrived", "shipping"),
}

DEFAULT_SPEC_KEYS = ("容量", "材质", "尺寸", "重量", "折叠时间")


@dataclass
class AmazonInput:
    product_name: str
    category: str = "Home & Kitchen"
    brand: str = ""
    target_price: float = 0.0
    target_user: str = ""
    usage_scenarios: list[str] = field(default_factory=list)
    selling_points: list[str] = field(default_factory=list)
    specs: dict[str, str] = field(default_factory=dict)
    keywords: list[str] = field(default_factory=list)
    competitor_titles: list[str] = field(default_factory=list)
    reviews: list[dict[str, Any]] = field(default_factory=list)
    ads: dict[str, float] = field(default_factory=dict)
    forbidden_words: list[str] = field(default_factory=list)
    gtin: str = ""
    manufacturer: str = ""
    country_of_origin: str = ""
    certification: str = ""

    def validate(self) -> None:
        if not self.product_name.strip():
            raise ValueError("product_name 不能为空")
        if self.target_price <= 0:
            raise ValueError("target_price 必须大于 0")
        if not self.selling_points:
            raise ValueError("至少提供 1 个 selling_point")
        if not self.specs:
            raise ValueError("至少提供 1 个 spec")


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _short(text: str, limit: int) -> str:
    text = _clean(text)
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(", ")


def _spec_summary(specs: dict[str, str], count: int = 2) -> str:
    items = list(specs.items())[:count]
    return ", ".join(f"{key} {value}" for key, value in items)


def build_listing(data: AmazonInput) -> dict[str, Any]:
    """用输入生成标题、五点、描述、Search Terms 和 A+ 大纲。"""

    core = _clean(data.selling_points[0])
    core_short = core.split(":", 1)[0].strip().title()
    parts = [data.brand, data.product_name, core_short]
    if data.specs:
        parts.append(_spec_summary(data.specs, 1))
    if data.target_user:
        parts.append(f"for {data.target_user}")
    title = ", ".join(part for part in parts if part)
    if len(title) > 200:  # 先去掉受众，再去掉规格，最后按词截断
        title = ", ".join(part for part in parts[:-1] if part)
    if len(title) > 200:
        title = ", ".join(part for part in parts[:3] if part)
    title = _short(title, 200)

    bullets: list[str] = []
    for point in data.selling_points[:5]:
        point = _clean(point)
        if ":" in point:
            label, detail = point.split(":", 1)
            bullets.append(f"{label.strip().upper()}: {detail.strip()}")
        else:
            bullets.append(point)
    index = 0
    while len(bullets) < 5 and index < len(data.specs):
        key, value = list(data.specs.items())[index]
        bullets.append(f"{key.upper()}: {value} — built for everyday use.")
        index += 1
    while len(bullets) < 5:
        keyword = data.keywords[len(bullets) % max(len(data.keywords), 1)] if data.keywords else data.product_name
        bullets.append(f"{keyword.title()}: designed for {data.target_user or 'everyday use'}.")

    description = (
        f"{data.brand + ' ' if data.brand else ''}{data.product_name} is built for "
        f"{data.target_user or 'everyday use'}. {core}. "
        f"Key specs: {_spec_summary(data.specs, 3)}. "
        f"Use it in {', '.join(data.usage_scenarios) if data.usage_scenarios else 'the home, closet, or dorm'}."
    )

    used = " ".join([title, *bullets, description]).lower()
    search_terms: list[str] = []
    total = 0
    for keyword in data.keywords:
        keyword = _clean(keyword)
        if not keyword or keyword.lower() in used:
            continue
        cost = len(keyword.encode("utf-8")) + (2 if search_terms else 0)
        if total + cost > 250:
            break
        search_terms.append(keyword)
        total += cost

    a_plus = [
        f"Brand story: {data.brand or data.product_name} makes everyday storage simple",
        f"Comparison chart: {data.product_name} vs alternatives ({_spec_summary(data.specs, 1)})",
        f"Lifestyle: {', '.join(data.usage_scenarios[:2]) or 'home and closet'} in real use",
    ]

    return {
        "title": title,
        "bullets": bullets,
        "description": description,
        "search_terms": ", ".join(search_terms),
        "a_plus_outline": a_plus,
        "title_length": len(title),
        "search_terms_bytes": len(", ".join(search_terms).encode("utf-8")),
    }


def check_compliance(data: AmazonInput, listing: dict[str, Any]) -> dict[str, Any]:
    """规则校验：禁词、字符、五点数量、Search Terms、规格一致性。"""

    text = " ".join([listing["title"], *listing["bullets"], listing["description"]]).lower()
    issues: list[dict[str, str]] = []

    for word, reason in FORBIDDEN_WORDS.items():
        if word in text:
            issues.append(
                {
                    "level": "ERROR",
                    "code": "FORBIDDEN_WORD",
                    "field": "title/bullets/description",
                    "message": f"命中「{word}」：{reason}",
                }
            )
    if listing["title_length"] > 200:
        issues.append({"level": "ERROR", "code": "TITLE_LENGTH", "field": "title", "message": "标题超过 200 字符"})
    elif listing["title_length"] > 150:
        issues.append({"level": "WARNING", "code": "TITLE_LENGTH", "field": "title", "message": "标题建议控制在 150 字符内"})
    if len(listing["bullets"]) != 5:
        issues.append({"level": "ERROR", "code": "BULLET_COUNT", "field": "bullet_points", "message": "五点必须为 5 条"})
    if listing["search_terms_bytes"] > 250:
        issues.append({"level": "ERROR", "code": "SEARCH_TERMS_BYTES", "field": "search_terms", "message": "Search Terms 超过 250 字节"})

    spec_values = " ".join(str(value) for value in data.specs.values()).lower()
    for match in re.findall(r"\d+(?:\.\d+)?\s?(?:cm|mm|kg|g|l|inch|in|oz|lb)", text):
        if match not in spec_values:
            issues.append(
                {
                    "level": "WARNING",
                    "code": "SPEC_MISMATCH",
                    "field": "title/bullets/description",
                    "message": f"数字「{match}」不在 spec_table 中，需核对",
                }
            )

    has_error = any(issue["level"] == "ERROR" for issue in issues)
    has_warning = any(issue["level"] == "WARNING" for issue in issues)
    return {
        "status": "FAIL" if has_error else ("WARN" if has_warning else "PASS"),
        "issues": issues,
        "error_count": sum(1 for issue in issues if issue["level"] == "ERROR"),
        "warning_count": sum(1 for issue in issues if issue["level"] == "WARNING"),
    }


def keyword_coverage(data: AmazonInput, listing: dict[str, Any]) -> dict[str, Any]:
    corpus = " ".join(
        [listing["title"], *listing["bullets"], listing["description"], listing["search_terms"]]
    ).lower()
    rows = []
    for keyword in data.keywords:
        key = _clean(keyword)
        if not key:
            continue
        rows.append({"keyword": key, "covered": key.lower() in corpus})
    covered = sum(1 for row in rows if row["covered"])
    return {
        "total": len(rows),
        "covered": covered,
        "coverage": round(covered / len(rows), 2) if rows else 0.0,
        "missing": [row["keyword"] for row in rows if not row["covered"]],
    }


def analyze_reviews(data: AmazonInput) -> dict[str, Any]:
    if not data.reviews:
        return {"status": "insufficient_data", "message": "没有评论样本", "negative_rate": None, "pain_points": []}

    counts: dict[str, int] = {}
    negative = 0
    samples: list[str] = []
    for review in data.reviews:
        rating = int(review.get("rating") or 0)
        body = f"{review.get('title', '')} {review.get('body', '')}".lower()
        if rating <= 3:
            negative += 1
            for label, patterns in PAIN_PATTERNS.items():
                if any(pattern in body for pattern in patterns):
                    counts[label] = counts.get(label, 0) + 1
                    if len(samples) < 3:
                        samples.append(f"{rating}星：{_short(review.get('body', ''), 80)}")

    total = len(data.reviews)
    pain_points = [
        {"label": label, "count": count, "share": round(count / max(negative, 1), 2)}
        for label, count in sorted(counts.items(), key=lambda item: item[1], reverse=True)
    ]
    actions = []
    for point in pain_points[:3]:
        actions.append(f"针对「{point['label']}」：在五点/图片/包装说明中前置处理，并在 QA 中准备话术")

    return {
        "status": "ok",
        "total": total,
        "negative": negative,
        "negative_rate": round(negative / total, 2),
        "pain_points": pain_points,
        "samples": samples,
        "actions": actions,
    }


def diagnose_ads(data: AmazonInput) -> dict[str, Any]:
    ads = data.ads or {}
    required = ("impressions", "clicks", "orders", "spend", "sales")
    if not all(ads.get(key) for key in required):
        return {"status": "insufficient_data", "message": "缺少 impressions/clicks/orders/spend/sales"}

    impressions = float(ads["impressions"])
    clicks = float(ads["clicks"])
    orders = float(ads["orders"])
    spend = float(ads["spend"])
    sales = float(ads["sales"])

    ctr = clicks / impressions if impressions else 0
    cvr = orders / clicks if clicks else 0
    acos = spend / sales if sales else 0
    roas = sales / spend if spend else 0
    cpa = spend / orders if orders else 0

    actions = []
    if acos > 0.30:
        actions.append("ACOS 高于 30%：先否词/降 bid，再检查转化率")
    if ctr < 0.004:
        actions.append("CTR 低于 0.4%：优先换主图/标题，再调价")
    if cvr < 0.08:
        actions.append("CVR 低于 8%：检查价格、评论、A+ 和五点")
    if roas < 3:
        actions.append("ROAS 低于 3：收缩预算，保留高转化词")
    if not actions:
        actions.append("指标健康：保持预算，继续监控 ACOS 与 CVR")

    return {
        "status": "ok",
        "ctr": round(ctr, 4),
        "cvr": round(cvr, 4),
        "acos": round(acos, 4),
        "roas": round(roas, 2),
        "cpa": round(cpa, 2),
        "actions": actions,
    }


def build_package(
    data: AmazonInput,
    listing_override: dict[str, Any] | None = None,
    generation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    data.validate()
    listing = listing_override or build_listing(data)
    compliance = check_compliance(data, listing)
    coverage = keyword_coverage(data, listing)
    reviews = analyze_reviews(data)
    ads = diagnose_ads(data)
    knowledge_query = build_query(data.product_name, data.category, data.selling_points, data.keywords)
    knowledge_hits = search_knowledge(knowledge_query, top_k=5)
    usage = (generation or {}).get("usage") or {}
    eval_metrics = {
        "keyword_coverage": coverage["coverage"],
        "listing_structure_pass": compliance["error_count"] == 0,
        "compliance_pass": compliance["status"] != "FAIL",
        "warning_count": compliance["warning_count"],
        "knowledge_hits": len(knowledge_hits),
        "token_cost": int(usage.get("total_tokens") or 0),
        "note": (
            "模板生成，未调用大模型"
            if not generation or generation.get("mode") != "llm"
            else f"大模型生成（{generation.get('variant')} 版），Token 由接口用量回填"
        ),
    }
    package = {
        "input": {
            "product_name": data.product_name,
            "category": data.category,
            "brand": data.brand,
            "target_price": data.target_price,
            "target_user": data.target_user,
            "specs": data.specs,
            "keywords": data.keywords,
            "gtin": data.gtin,
            "manufacturer": data.manufacturer,
            "country_of_origin": data.country_of_origin,
            "certification": data.certification,
        },
        "brief": {
            "product_name": data.product_name,
            "category": data.category,
            "target_user": data.target_user,
            "usage_scenarios": data.usage_scenarios,
            "core_selling_point": data.selling_points[0],
            "secondary_points": data.selling_points[1:5],
            "spec_table": data.specs,
            "target_price": data.target_price,
        },
        "listing": listing,
        "compliance": compliance,
        "keyword_coverage": coverage,
        "reviews": reviews,
        "ads": ads,
        "knowledge": {"query": knowledge_query, "hits": knowledge_hits},
        "generation": generation or {"mode": "template", "variant": "template", "usage": {}},
        "eval": eval_metrics,
    }
    package["markdown"] = render_markdown(package)
    return package


def _score_package(package: dict[str, Any]) -> float:
    compliance = package["compliance"]
    score = package["keyword_coverage"]["coverage"]
    score += 0.5 if compliance["status"] != "FAIL" else 0
    score -= 0.2 * compliance["error_count"]
    score -= 0.02 * compliance["warning_count"]
    return round(score, 4)


def build_ab_package(data: AmazonInput) -> dict[str, Any]:
    """同一商品让模型生成 A/B 两版，再各自跑合规、关键词、评测。"""

    from .llm import generate_listing

    variant_a = generate_listing(data, "A")
    variant_b = generate_listing(data, "B")
    package_a = build_package(
        data,
        variant_a["listing"],
        {"mode": "llm", "variant": "A", "usage": variant_a["usage"]},
    )
    package_b = build_package(
        data,
        variant_b["listing"],
        {"mode": "llm", "variant": "B", "usage": variant_b["usage"]},
    )
    score_a = _score_package(package_a)
    score_b = _score_package(package_b)
    recommended = "A" if score_a >= score_b else "B"
    comparison = {
        "recommended": recommended,
        "score_a": score_a,
        "score_b": score_b,
        "reason": (
            f"A 版综合分 {score_a}，B 版综合分 {score_b}；"
            "评分 = 关键词覆盖 + 合规通过 - 错误/警告惩罚。"
        ),
        "rows": [
            {
                "metric": "合规",
                "a": package_a["compliance"]["status"],
                "b": package_b["compliance"]["status"],
            },
            {
                "metric": "关键词覆盖",
                "a": f"{package_a['eval']['keyword_coverage']:.0%}",
                "b": f"{package_b['eval']['keyword_coverage']:.0%}",
            },
            {
                "metric": "标题长度",
                "a": package_a["listing"]["title_length"],
                "b": package_b["listing"]["title_length"],
            },
            {
                "metric": "Token",
                "a": package_a["eval"]["token_cost"],
                "b": package_b["eval"]["token_cost"],
            },
        ],
    }
    return {"a": package_a, "b": package_b, "comparison": comparison}


def render_markdown(package: dict[str, Any]) -> str:
    listing = package["listing"]
    compliance = package["compliance"]
    coverage = package["keyword_coverage"]
    reviews = package["reviews"]
    ads = package["ads"]
    lines = [
        f"# Amazon 上架包：{package['input']['product_name']}",
        "",
        f"> 类目：{package['input']['category']} · 目标价：${package['input']['target_price']:.2f}",
        "",
        "## 1. Listing",
        "",
        f"**标题**（{listing['title_length']} 字符）",
        "",
        listing["title"],
        "",
        "**五点**",
        "",
        *[f"{index + 1}. {bullet}" for index, bullet in enumerate(listing["bullets"])],
        "",
        "**描述**",
        "",
        listing["description"],
        "",
        f"**Search Terms**（{listing['search_terms_bytes']} 字节）",
        "",
        listing["search_terms"] or "—",
        "",
        "**A+ 大纲**",
        "",
        *[f"- {item}" for item in listing["a_plus_outline"]],
        "",
        "## 2. 合规",
        "",
        f"结论：**{compliance['status']}**（ERROR {compliance['error_count']} / WARNING {compliance['warning_count']}）",
        "",
    ]
    if compliance["issues"]:
        lines.extend(f"- [{issue['level']}] {issue['message']}" for issue in compliance["issues"])
    else:
        lines.append("- 无阻断项")
    knowledge = package.get("knowledge") or {}
    knowledge_hits = knowledge.get("hits") or []
    lines.extend(["", "## 3. 知识库引用（RAG）", ""])
    if knowledge_hits:
        lines.extend(
            f"- **{hit['title']}** — {hit['source']}（score {hit['score']}）"
            for hit in knowledge_hits
        )
    else:
        lines.append("- 未命中知识库")
    lines.extend(
        [
            "",
            "## 4. 关键词覆盖",
            "",
            f"覆盖 {coverage['covered']}/{coverage['total']}（{coverage['coverage']:.0%}）",
            "",
            f"未覆盖：{', '.join(coverage['missing']) or '—'}",
            "",
            "## 5. 评论归因",
            "",
        ]
    )
    if reviews.get("status") == "ok":
        lines.append(f"差评率 {reviews['negative_rate']:.0%}，主要痛点：")
        lines.extend(f"- {point['label']}：{point['count']} 次" for point in reviews["pain_points"])
    else:
        lines.append(reviews.get("message", "无数据"))
    lines.extend(["", "## 6. 广告诊断", ""])
    if ads.get("status") == "ok":
        lines.append(
            f"CTR {ads['ctr']:.2%} · CVR {ads['cvr']:.2%} · ACOS {ads['acos']:.1%} · "
            f"ROAS {ads['roas']} · CPA ${ads['cpa']}"
        )
        lines.extend(f"- {action}" for action in ads["actions"])
    else:
        lines.append(ads.get("message", "无数据"))
    lines.extend(
        [
            "",
            "## 7. 评测",
            "",
            f"- 关键词覆盖：{package['eval']['keyword_coverage']:.0%}",
            f"- Listing 结构：{'通过' if package['eval']['listing_structure_pass'] else '不通过'}",
            f"- 合规：{'通过' if package['eval']['compliance_pass'] else '不通过'}",
            f"- Token 成本：{package['eval']['token_cost']}",
            "",
        ]
    )
    return "\n".join(lines)


def dump(package: dict[str, Any]) -> str:
    return json.dumps(package, ensure_ascii=False, indent=2)
