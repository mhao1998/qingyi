"""把 ERP / SP-API 导出的 CSV 解析成 Amazon 上架包需要的结构化数据。

前端只负责读文件文本，解析和校验放在后端，避免「导入成功但字段错了」。
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

REVIEW_ALIASES = {
    "rating": ("rating", "stars", "star", "星级", "评分"),
    "title": ("title", "summary", "标题", "评论标题"),
    "body": ("body", "review", "content", "text", "内容", "评论", "评论内容"),
}

ADS_ALIASES = {
    "impressions": ("impressions", "impression", "曝光", "展现", "曝光量"),
    "clicks": ("clicks", "click", "点击", "点击量"),
    "orders": ("orders", "order", "订单", "订单量", "转化"),
    "spend": ("spend", "cost", "花费", "广告花费", "spend_usd"),
    "sales": ("sales", "revenue", "销售额", "广告销售额", "sales_usd"),
}


def _normalize(header: str) -> str:
    return re.sub(r"[\s_\-]+", "", (header or "").strip().lower())


def _read_rows(text: str) -> tuple[list[dict[str, str]], list[str]]:
    text = text.lstrip("\ufeff")
    if not text.strip():
        raise ValueError("CSV 内容为空")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    rows = list(reader)
    columns = list(reader.fieldnames or [])
    if not columns:
        raise ValueError("CSV 没有表头")
    return rows, columns


def _pick(columns: list[str], aliases: tuple[str, ...]) -> str | None:
    mapping = {_normalize(column): column for column in columns}
    for alias in aliases:
        if _normalize(alias) in mapping:
            return mapping[_normalize(alias)]
    return None


def _number(value: Any) -> float:
    text = str(value or "").strip().replace(",", "").replace("$", "").replace("¥", "")
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_reviews_csv(text: str) -> dict[str, Any]:
    rows, columns = _read_rows(text)
    rating_col = _pick(columns, REVIEW_ALIASES["rating"])
    body_col = _pick(columns, REVIEW_ALIASES["body"])
    title_col = _pick(columns, REVIEW_ALIASES["title"])
    if not rating_col or not body_col:
        raise ValueError("评论 CSV 至少需要 rating 和 body 两列（支持中英文表头）")

    reviews: list[dict[str, Any]] = []
    warnings: list[str] = []
    for row in rows:
        body = (row.get(body_col) or "").strip()
        if not body:
            continue
        rating = _number(row.get(rating_col))
        if rating < 1 or rating > 5:
            warnings.append(f"跳过评分不在 1-5 的行：{body[:30]}")
            continue
        reviews.append(
            {
                "rating": int(rating),
                "title": (row.get(title_col) or "").strip() if title_col else "",
                "body": body,
            }
        )

    if not reviews:
        raise ValueError("没有解析到有效评论：检查 rating 是否为 1-5、body 是否为空")
    if len(reviews) > 500:
        warnings.append(f"评论超过 500 条，只保留前 500 条（原始 {len(reviews)} 条）")
        reviews = reviews[:500]

    return {
        "rows": reviews,
        "count": len(reviews),
        "columns": columns,
        "warnings": warnings,
    }


def parse_ads_csv(text: str) -> dict[str, Any]:
    rows, columns = _read_rows(text)
    selected = {key: _pick(columns, aliases) for key, aliases in ADS_ALIASES.items()}
    missing = [key for key in ("impressions", "clicks") if not selected[key]]
    if missing:
        raise ValueError(f"广告 CSV 缺少必需列：{', '.join(missing)}")

    totals = {key: 0.0 for key in ADS_ALIASES}
    for row in rows:
        for key, column in selected.items():
            if column:
                totals[key] += _number(row.get(column))

    if totals["impressions"] <= 0 or totals["clicks"] <= 0:
        raise ValueError("广告 CSV 的 impressions/clicks 必须大于 0")

    warnings = [f"缺少可选列：{key}" for key in ("orders", "spend", "sales") if not selected[key]]
    return {
        "ads": {key: round(value, 2) for key, value in totals.items()},
        "rows": len(rows),
        "columns": columns,
        "warnings": warnings,
    }
