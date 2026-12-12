"""知虾（Shopee 市场数据）MCP 客户端。

与 MCP 治理平台不同，知虾是上游数据源：
业务服务直接通过 Streamable HTTP + 原始 Authorization 请求头调用，
再把自己的接口结果交给 MCP 平台做工具治理。
"""

from __future__ import annotations

import json
import threading
from typing import Any

import httpx

from ..config import settings


class ZhixiaError(RuntimeError):
    """知虾 MCP 调用失败，向上层暴露可读原因。"""


def _friendly_error(text: str) -> str:
    """把上游 JSON-RPC 错误压成一句人话，避免把整段 JSON 抛给前端和页面。

    知虾在额度不足时返回 ``{"error":{"message":"计费失败: 积分不足","code":-32002}}``，
    原文直接落库/上屏会很长且难读。
    """

    if not text:
        return ""
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text[:200]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        message = str(error.get("message") or "").strip()
        code = error.get("code")
        if "积分" in message:
            return "知虾额度不足（积分已用完），请在知虾后台充值或更换 API Key"
        if message:
            return f"{message}（code {code}）" if code is not None else message
    return text[:200]


class ZhixiaClient:
    """最小可用的知虾 MCP Streamable HTTP 客户端（无状态）。"""

    def __init__(
        self,
        url: str | None = None,
        token: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.url = url or settings.zhixia_mcp_url
        self.token = token or settings.zhixia_api_key
        self.timeout = timeout or settings.zhixia_timeout
        self._client = httpx.Client(timeout=self.timeout)
        self._initialized = False
        self._lock = threading.Lock()
        self._request_id = 0

    @property
    def configured(self) -> bool:
        return bool(self.url and self.token)

    def close(self) -> None:
        self._client.close()

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": self.token,
        }

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _post(self, payload: dict[str, Any], expected_id: int | None) -> dict[str, Any] | None:
        if not self.configured:
            raise ZhixiaError("未配置知虾 MCP，请在后端 .env 设置 YF_ZHIXIA_API_KEY")
        response = self._client.post(self.url, headers=self._headers(), json=payload)
        if response.status_code in (401, 403):
            raise ZhixiaError("知虾 MCP 鉴权失败，请检查 API Key 是否有效或已过期")
        if response.status_code >= 400:
            reason = _friendly_error(response.text)
            raise ZhixiaError(
                f"知虾 MCP 请求失败（HTTP {response.status_code}）：{reason}"
                if reason
                else f"知虾 MCP 请求失败（HTTP {response.status_code}）"
            )
        if response.status_code == 202 or not response.text.strip():
            return None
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
                raise ZhixiaError("知虾 MCP 返回了空的事件流")
            for event in events:
                if expected_id is not None and event.get("id") == expected_id:
                    return event
            return events[-1]
        try:
            return response.json()
        except json.JSONDecodeError as exc:
            raise ZhixiaError("知虾 MCP 返回内容不是合法 JSON") from exc

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        request_id = self._next_id()
        payload: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            payload["params"] = params
        data = self._post(payload, request_id)
        if data is None:
            raise ZhixiaError(f"{method} 未返回结果")
        if data.get("error"):
            error = data["error"]
            raise ZhixiaError(f"{method} 失败：{error.get('message') or error}")
        return data.get("result") or {}

    def initialize(self) -> dict[str, Any]:
        with self._lock:
            if self._initialized:
                return {}
            result = self._rpc(
                "initialize",
                {
                    "protocolVersion": settings.mcp_protocol_version,
                    "capabilities": {},
                    "clientInfo": {"name": "yf-listing-agent", "version": settings.app_version},
                },
            )
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, None)
            self._initialized = True
            return result

    def list_tools(self) -> list[dict[str, Any]]:
        self.initialize()
        result = self._rpc("tools/list", {})
        return list(result.get("tools") or [])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self.initialize()
        result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})

        text_parts = [
            item.get("text") or ""
            for item in result.get("content") or []
            if item.get("type") == "text"
        ]
        text = "\n".join(part for part in text_parts if part)
        if result.get("isError"):
            raise ZhixiaError(_friendly_error(text) or f"知虾工具 {name} 调用失败")
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return text


_client: ZhixiaClient | None = None
_client_signature: tuple[str, str] | None = None
_client_lock = threading.Lock()


def get_zhixia_client() -> ZhixiaClient:
    """懒加载单例；上游配置变化（管理台换 Key）时自动重建，无需重启。"""

    global _client, _client_signature
    from . import upstream

    config = upstream.current("zhixia")
    signature = (config.base_url, config.api_key)
    with _client_lock:
        if _client is None or _client_signature != signature:
            if _client is not None:
                _client.close()
            _client = ZhixiaClient(url=config.base_url, token=config.api_key)
            _client_signature = signature
        return _client
