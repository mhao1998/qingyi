"""Amazon 商品数据业务封装。

上游走 Canopy REST（免费 100 次/月），地址与 Key 由 MCP 管理台的「上游 API」维护，
换 Key 后无需重启，最长 30 秒自动生效。
"""

from __future__ import annotations

from typing import Any

import httpx

from . import upstream


class AmazonError(RuntimeError):
    """Amazon 上游调用失败，向上层暴露可读原因。"""


def _config() -> upstream.UpstreamConfig:
    config = upstream.current("amazon")
    if not config.base_url:
        raise AmazonError("未配置 Amazon 上游地址，请在 MCP 管理台 → 上游 API 维护")
    if not config.api_key:
        raise AmazonError("未配置 Amazon 上游 Key，请在 MCP 管理台 → 上游 API 填写 Canopy API Key")
    return config


def _headers(api_key: str) -> dict[str, str]:
    return {"API-KEY": api_key, "Accept": "application/json"}


def _request(path: str, params: dict[str, Any]) -> dict[str, Any]:
    config = _config()
    root = config.base_url.rstrip("/")
    url = f"{root}{path}"
    try:
        response = httpx.get(url, params=params, headers=_headers(config.api_key), timeout=25.0)
    except httpx.HTTPError as exc:
        raise AmazonError(f"Amazon 上游连接失败：{exc}") from exc

    status = response.status_code
    if status in (401, 403):
        raise AmazonError("Amazon 上游鉴权失败（HTTP %s），请检查 Canopy API Key" % status)
    if status == 402:
        raise AmazonError("Amazon 上游额度不足（HTTP 402）")
    if status == 429:
        raise AmazonError("Amazon 上游限流（HTTP 429），请稍后再试")
    if status >= 400:
        raise AmazonError(f"Amazon 上游请求失败（HTTP {status}）：{response.text[:200]}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise AmazonError("Amazon 上游返回内容不是合法 JSON") from exc
    if not isinstance(payload, dict):
        raise AmazonError("Amazon 上游返回结构异常")
    return payload


def _results(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if isinstance(data, dict):
        search = data.get("amazonProductSearchResults")
        if isinstance(search, dict):
            products = search.get("productResults")
            if isinstance(products, dict) and isinstance(products.get("results"), list):
                return products["results"]
            if isinstance(search.get("results"), list):
                return search["results"]
    if isinstance(payload.get("results"), list):
        return payload["results"]
    return []


def _normalize(item: dict[str, Any], rank: int) -> dict[str, Any]:
    raw_price = item.get("price")
    display = raw_price.get("display") if isinstance(raw_price, dict) else raw_price
    value = raw_price.get("value") if isinstance(raw_price, dict) else None
    asin = item.get("asin")
    return {
        "rank": rank,
        "asin": asin,
        "title": item.get("title"),
        "brand": item.get("brand"),
        "price": display,
        "price_value": value,
        "rating": item.get("rating"),
        "ratings_total": item.get("ratingsTotal") or item.get("ratings_total"),
        "image": item.get("image") or item.get("imageUrl") or item.get("mainImage"),
        "url": item.get("url") or (f"https://www.amazon.com/dp/{asin}" if asin else None),
        "sponsored": bool(item.get("sponsored")),
        "in_stock": item.get("inStock"),
    }


def search(keyword: str, limit: int = 5, domain: str = "amazon.com") -> dict[str, Any]:
    """关键词搜索 Amazon 商品。"""

    term = (keyword or "").strip()
    if not term:
        raise AmazonError("搜索关键词不能为空")
    size = max(1, min(int(limit or 5), 10))
    payload = _request(
        "/api/amazon/search",
        {"searchTerm": term, "limit": size, "domain": domain},
    )
    items = [_normalize(item, index + 1) for index, item in enumerate(_results(payload)[:size])]
    config = _config()
    return {
        "keyword": term,
        "domain": domain,
        "count": len(items),
        "source": config.source,
        "items": items,
    }


def product(asin: str) -> dict[str, Any]:
    """按 ASIN 查询商品详情。"""

    code = (asin or "").strip()
    if not code:
        raise AmazonError("ASIN 不能为空")
    payload = _request("/api/amazon/product", {"asin": code})
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    config = _config()
    normalized = _normalize(data, 1)
    normalized["asin"] = normalized["asin"] or code
    return {
        "source": config.source,
        "item": normalized,
    }
