"""MCP 平台客户端与 Agent ToolProvider。

Agent 通过 Streamable HTTP + Bearer Token 调用 MCP 平台，
平台再回源到本服务的 ``/api/mcp/*`` 业务数据接口，
形成 Agent -> MCP 平台 -> 业务数据的完整链路。
"""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx

from ..config import settings


BUSINESS_TOOLS = (
    "product_search",
    "competitor_snapshot",
    "review_sample",
    "supplier_quote",
    "platform_rule_search",
    "listing_validate",
    "shopee_category_list",
    "shopee_market_overview",
    "shopee_item_ranking",
    "shopee_keyword_ranking",
    "amazon_product_search",
)

# Tool Discovery 元数据：domain / scopes / tags / risk_level。
# 与 MCP 平台 ToolCatalogTools 保持一致；MCP 的 search_tools 不可用时用于本地兜底。
TOOL_META: dict[str, dict[str, Any]] = {
    "product_search": {
        "domain": "catalog",
        "scopes": ["catalog:read"],
        "tags": ["商品", "选品", "shopee", "搜索", "product", "search"],
        "risk_level": "LOW",
    },
    "competitor_snapshot": {
        "domain": "catalog",
        "scopes": ["catalog:read"],
        "tags": ["竞品", "价格", "评分", "评论", "competitor", "snapshot"],
        "risk_level": "LOW",
    },
    "review_sample": {
        "domain": "catalog",
        "scopes": ["catalog:read"],
        "tags": ["评论", "差评", "review", "sample"],
        "risk_level": "LOW",
    },
    "supplier_quote": {
        "domain": "sourcing",
        "scopes": ["sourcing:read"],
        "tags": ["供应商", "报价", "MOQ", "交期", "supplier", "quote"],
        "risk_level": "MEDIUM",
    },
    "platform_rule_search": {
        "domain": "compliance",
        "scopes": ["compliance:read"],
        "tags": ["平台规则", "禁词", "认证", "类目", "rule", "policy"],
        "risk_level": "LOW",
    },
    "listing_validate": {
        "domain": "compliance",
        "scopes": ["compliance:read"],
        "tags": ["Listing", "校验", "禁词", "标题", "validate", "lint"],
        "risk_level": "LOW",
    },
    "shopee_category_list": {
        "domain": "market",
        "scopes": ["market:read"],
        "tags": ["Shopee", "类目", "市场", "选品", "category", "market"],
        "risk_level": "LOW",
    },
    "shopee_market_overview": {
        "domain": "market",
        "scopes": ["market:read"],
        "tags": ["Shopee", "大盘", "类目规模", "GMV", "销量", "overview"],
        "risk_level": "LOW",
    },
    "shopee_item_ranking": {
        "domain": "market",
        "scopes": ["market:read"],
        "tags": ["Shopee", "商品榜", "热销", "飙升", "item", "ranking"],
        "risk_level": "LOW",
    },
    "shopee_keyword_ranking": {
        "domain": "market",
        "scopes": ["market:read"],
        "tags": ["Shopee", "热搜词", "关键词", "趋势", "keyword", "word"],
        "risk_level": "LOW",
    },
    "amazon_product_search": {
        "domain": "market",
        "scopes": ["market:read"],
        "tags": ["Amazon", "ASIN", "商品", "搜索", "amazon", "product"],
        "risk_level": "LOW",
    },
}


class McpClientError(RuntimeError):
    """MCP 调用失败，向上层暴露可读原因。"""


class McpSessionExpired(McpClientError):
    """MCP 实例重启后旧 session 失效，需要重新 initialize 再重试。"""


class McpHttpClient:
    """最小可用的 MCP Streamable HTTP 客户端。"""

    def __init__(
        self,
        url: str | None = None,
        token: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.url = url or settings.mcp_platform_url
        self.token = token or settings.mcp_platform_token
        self.timeout = timeout or settings.mcp_platform_timeout
        self._client = httpx.Client(timeout=self.timeout)
        self._session_id: str | None = None
        self._initialized = False
        self._lock = threading.Lock()
        self._request_id = 0

    def close(self) -> None:
        self._client.close()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": f"Bearer {self.token}",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        return headers

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _post(self, payload: dict[str, Any], expected_id: int | None) -> dict[str, Any] | None:
        response = self._client.post(self.url, headers=self._headers(), json=payload)
        session_id = response.headers.get("mcp-session-id")
        if session_id:
            self._session_id = session_id

        if response.status_code == 202 or not response.text.strip():
            return None
        if response.status_code == 404 and "session not found" in response.text.lower():
            # 平台重启/扩缩容后旧会话失效：清掉本地缓存，由 _run 重建一次
            self._session_id = None
            self._initialized = False
            raise McpSessionExpired("MCP 会话已失效，正在重建会话")
        if response.status_code in (401, 403):
            raise McpClientError(
                f"MCP 鉴权失败（HTTP {response.status_code}），请检查 Token 是否已授权该工具"
            )
        if response.status_code >= 400:
            raise McpClientError(
                f"MCP 请求失败（HTTP {response.status_code}）：{response.text[:300]}"
            )
        return self._parse(response, expected_id)

    @staticmethod
    def _parse(response: httpx.Response, expected_id: int | None) -> dict[str, Any]:
        content_type = response.headers.get("content-type", "")
        if "text/event-stream" in content_type:
            events: list[dict[str, Any]] = []
            for line in response.text.splitlines():
                if not line.startswith("data:"):
                    continue
                raw = line[5:].strip()
                if not raw:
                    continue
                try:
                    events.append(json.loads(raw))
                except json.JSONDecodeError:
                    continue
            if not events:
                raise McpClientError("MCP 返回了空的事件流")
            for event in events:
                if expected_id is not None and event.get("id") == expected_id:
                    return event
            return events[-1]
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise McpClientError("MCP 返回内容不是合法 JSON") from exc

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self._next_id()
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        data = self._post(payload, request_id)
        if data is None:
            raise McpClientError(f"{method} 未返回结果")
        if data.get("error"):
            error = data["error"]
            raise McpClientError(f"{method} 失败：{error.get('message') or error}")
        return data.get("result") or {}

    def initialize(self) -> dict[str, Any]:
        with self._lock:
            if self._initialized:
                return {"session_id": self._session_id}
            result = self._rpc(
                "initialize",
                {
                    "protocolVersion": settings.mcp_protocol_version,
                    "capabilities": {},
                    "clientInfo": {
                        "name": "yf-listing-agent",
                        "version": settings.app_version,
                    },
                },
            )
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, None)
            self._initialized = True
            return result

    def list_tools(self) -> list[dict[str, Any]]:
        def operation() -> list[dict[str, Any]]:
            self.initialize()
            result = self._rpc("tools/list", {})
            return list(result.get("tools") or [])

        return self._run_with_session_retry(operation)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        def operation() -> dict[str, Any]:
            self.initialize()
            result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})

            text_parts = [
                item.get("text") or ""
                for item in result.get("content") or []
                if item.get("type") == "text"
            ]
            text = "\n".join(part for part in text_parts if part)
            if result.get("isError"):
                raise McpClientError(text or f"工具 {name} 调用失败")

            data: Any = text
            if text:
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    data = text
            return {"tool": name, "is_error": False, "data": data}

        return self._run_with_session_retry(operation)

    def _run_with_session_retry(self, operation):
        """会话失效时重建一次；其他错误原样抛出，避免掩盖真实故障。"""

        try:
            return operation()
        except McpSessionExpired:
            with self._lock:
                self._session_id = None
                self._initialized = False
            self.initialize()
            return operation()


class McpToolProvider:
    """Agent 侧统一工具目录：把 MCP 平台授权工具转换成可调用契约。"""

    def __init__(self, client: McpHttpClient | None = None) -> None:
        self._client = client or McpHttpClient()

    def list_tools(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for tool in self._client.list_tools():
            name = tool.get("name")
            meta = TOOL_META.get(name, {})
            rows.append(
                {
                    "name": name,
                    "description": tool.get("description") or "",
                    "input_schema": tool.get("inputSchema") or {},
                    "business": name in BUSINESS_TOOLS,
                    "domain": meta.get("domain", "platform"),
                    "scopes": meta.get("scopes", ["mcp:tools:call"]),
                    "tags": meta.get("tags", []),
                    "risk_level": meta.get("risk_level", "LOW"),
                }
            )
        return rows

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._client.call_tool(name, arguments or {})

    def search_tools(self, query: str, limit: int = 5) -> dict[str, Any]:
        """优先走 MCP 平台的 search_tools；不可用时用本地元数据兜底。"""

        size = max(1, min(int(limit or 5), 10))
        try:
            result = self.call("search_tools", {"query": query, "limit": size})
            data = result.get("data")
            if isinstance(data, dict) and data.get("tools"):
                data["source"] = "mcp_tool"
                return data
        except McpClientError:
            pass
        return self._local_search(query, size)

    def _local_search(self, query: str, limit: int) -> dict[str, Any]:
        tools = self.list_tools()
        normalized = (query or "").strip().lower()
        tokens = [token for token in normalized.split() if token]
        rows: list[dict[str, Any]] = []
        for tool in tools:
            if not tool.get("business"):
                continue
            name = str(tool.get("name") or "").lower()
            description = str(tool.get("description") or "").lower()
            tags = " ".join(tool.get("tags") or []).lower()
            score = 0.0
            for token in tokens:
                if token in name:
                    score += 3
                if token in tags:
                    score += 2
                else:
                    # 中文查询通常没有空格，例如“竞品价格”，按标签做子串匹配。
                    for tag in tool.get("tags") or []:
                        normalized_tag = str(tag).lower()
                        if len(normalized_tag) >= 2 and (normalized_tag in token or token in normalized_tag):
                            score += 2
                if token in description:
                    score += 1
                if token in str(tool.get("domain") or "").lower():
                    score += 1
            if not tokens:
                score = 1.0
            if score <= 0:
                continue
            rows.append(
                {
                    "name": tool.get("name"),
                    "domain": tool.get("domain"),
                    "scopes": tool.get("scopes"),
                    "tags": tool.get("tags"),
                    "risk_level": tool.get("risk_level"),
                    "description": tool.get("description"),
                    "score": round(score, 2),
                }
            )
        rows.sort(key=lambda item: item["score"], reverse=True)
        top = rows[:limit]
        return {
            "query": query,
            "count": len(top),
            "tools": top,
            "source": "local_fallback",
            "note": "MCP search_tools 不可用，使用本地元数据兜底。",
        }


_provider: McpToolProvider | None = None
_provider_lock = threading.Lock()


def get_tool_provider() -> McpToolProvider:
    """懒加载单例，避免每次请求都重新握手。"""

    global _provider
    if _provider is None:
        with _provider_lock:
            if _provider is None:
                _provider = McpToolProvider()
    return _provider
