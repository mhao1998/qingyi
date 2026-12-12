"""Shopee 市场数据业务封装。

统一封装知虾 MCP 的工具名、参数约束和默认账期，
供 HTTP 接口、MCP 平台业务工具和 Agent 节点复用。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .zhixia import ZhixiaError, get_zhixia_client

SHOPEE_SITES = {
    "tw": "台湾",
    "my": "马来西亚",
    "id": "印度尼西亚",
    "th": "泰国",
    "ph": "菲律宾",
    "sg": "新加坡",
    "vn": "越南",
    "br": "巴西",
    "mx": "墨西哥",
}

LANGUAGES = {"zh-CN", "zh-TW", "en-US", "th-TH", "id-ID", "vi-VN", "pt-BR"}


def _normalize_site(site: str) -> str:
    code = (site or "").strip().lower()
    if code not in SHOPEE_SITES:
        raise ZhixiaError(f"不支持的站点：{site}；可选 {', '.join(SHOPEE_SITES)}")
    return code


def latest_date() -> str:
    """知虾数据通常 T+1，默认取昨天。"""

    return (date.today() - timedelta(days=1)).isoformat()


def _unwrap(payload: Any, **meta: Any) -> dict[str, Any]:
    if isinstance(payload, dict):
        if payload.get("success") is False:
            raise ZhixiaError(
                str(payload.get("errorMessage") or payload.get("errorCode") or "知虾返回业务错误")
            )
        data = payload.get("data")
    else:
        data = payload
    return {**meta, "data": data if data is not None else []}


def list_level1_categories(site: str, language: str = "zh-CN") -> dict[str, Any]:
    code = _normalize_site(site)
    lang = language if language in LANGUAGES else "zh-CN"
    payload = get_zhixia_client().call_tool(
        "queryshopeelevel1categories", {"site": code, "language": lang}
    )
    return _unwrap(payload, site=code, language=lang)


def site_overview(site: str, days: int = 7, end_date: str | None = None) -> dict[str, Any]:
    code = _normalize_site(site)
    span = max(1, min(int(days or 7), 60))
    end = end_date or latest_date()
    start = (date.fromisoformat(end) - timedelta(days=span - 1)).isoformat()
    payload = get_zhixia_client().call_tool(
        "queryshopeesitedate",
        {
            "site": code,
            "startDate": start,
            "endDate": end,
            "pageNo": 1,
            "pageSize": max(span, 10),
        },
    )
    return _unwrap(payload, site=code, start_date=start, end_date=end)


def category_overview(
    site: str, level: int = 1, timest: str | None = None, page_size: int = 200
) -> dict[str, Any]:
    code = _normalize_site(site)
    day = timest or latest_date()
    payload = get_zhixia_client().call_tool(
        "queryshopeecatdata",
        {
            "site": code,
            "timest": day,
            "level": max(1, min(int(level or 1), 3)),
            "pageNo": 1,
            "pageSize": max(1, min(int(page_size or 200), 200)),
        },
    )
    return _unwrap(payload, site=code, date=day, level=level)


def category_trend(
    site: str,
    category_id: int,
    level: int = 1,
    start_date: str | None = None,
    end_date: str | None = None,
    granularity: int = 4,
) -> dict[str, Any]:
    code = _normalize_site(site)
    end = end_date or latest_date()
    start = start_date or (date.fromisoformat(end) - timedelta(days=29)).isoformat()
    payload = get_zhixia_client().call_tool(
        "queryshopeecategorytrendoverview",
        {
            "sites": [code],
            "catId": int(category_id),
            "level": max(1, min(int(level or 1), 3)),
            "granularity": max(1, min(int(granularity or 4), 4)),
            "startDate": start,
            "endDate": end,
        },
    )
    return _unwrap(
        payload, site=code, category_id=int(category_id), start_date=start, end_date=end
    )


def item_ranking(
    site: str,
    category_id: int,
    level: int = 1,
    timest: str | None = None,
    period: int = 3,
    sort_field: int = 1,
    page_no: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    code = _normalize_site(site)
    day = timest or latest_date()
    payload = get_zhixia_client().call_tool(
        "queryshopeeitemranking",
        {
            "site": code,
            "categoryId": int(category_id),
            "level": max(1, min(int(level or 1), 3)),
            "date": day,
            "period": max(1, min(int(period or 3), 3)),
            "sortField": 2 if int(sort_field or 1) == 2 else 1,
            "borderType": 0,
            "productType": 0,
            "pageNo": max(1, int(page_no or 1)),
            "pageSize": max(1, min(int(page_size or 10), 10)),
        },
    )
    return _unwrap(payload, site=code, date=day, category_id=int(category_id), period=period)


def word_ranking(
    site: str,
    category_id: int,
    level: int = 1,
    timest: str | None = None,
    period: int = 3,
    sort_field: int = 1,
    page_no: int = 1,
    page_size: int = 10,
) -> dict[str, Any]:
    code = _normalize_site(site)
    day = timest or latest_date()
    payload = get_zhixia_client().call_tool(
        "queryshopeewordranking",
        {
            "site": code,
            "categoryId": int(category_id),
            "level": max(1, min(int(level or 1), 3)),
            "date": day,
            "period": max(1, min(int(period or 3), 3)),
            "sortField": 2 if int(sort_field or 1) == 2 else 1,
            "borderType": 0,
            "pageNo": max(1, int(page_no or 1)),
            "pageSize": max(1, min(int(page_size or 10), 10)),
        },
    )
    return _unwrap(payload, site=code, date=day, category_id=int(category_id), period=period)


def market_snapshot(site: str, language: str = "zh-CN") -> dict[str, Any]:
    """Agent 节点用的轻量市场快照：站点大盘 + 一级类目 Top5。

    失败时由调用方决定是否忽略，不在此处兜底，避免掩盖真实问题。
    """

    code = _normalize_site(site)
    overview = site_overview(code, days=7)
    categories = category_overview(code, level=1)
    rows = list(categories.get("data") or [])
    rows.sort(key=lambda row: float(row.get("sales30day") or 0), reverse=True)
    top = [
        {
            "category_id": row.get("categoryId"),
            "category_name": row.get("categoryName"),
            "sales30day": row.get("sales30day"),
            "gmv30day": row.get("gmv30day"),
            "item_count": row.get("itemCount"),
            "shop_count": row.get("shopCount"),
        }
        for row in rows[:5]
    ]
    category_names = {
        row.get("categoryId"): row.get("categoryName")
        for row in (list_level1_categories(code, language).get("data") or [])
    }
    for row in top:
        row["category_name_cn"] = category_names.get(row["category_id"])
    return {
        "site": code,
        "date": categories.get("date"),
        "overview": (overview.get("data") or [])[-1:] or [],
        "top_categories": top,
    }
