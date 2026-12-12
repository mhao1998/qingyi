"""MCP 会话失效后的自动重建。"""

from __future__ import annotations

import json
import unittest

import httpx

from app.services.mcp_client import McpClientError, McpHttpClient


class McpSessionRecoveryTest(unittest.TestCase):
    def test_list_tools_reinitializes_after_session_expired(self) -> None:
        calls: list[tuple[str, str | None]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            payload = json.loads(request.content or b"{}")
            method = payload.get("method")
            session = request.headers.get("mcp-session-id")
            calls.append((method, session))
            if method == "tools/list" and session == "stale":
                return httpx.Response(404, json={"message": "Session not found: stale"})
            if method == "initialize":
                return httpx.Response(
                    200,
                    headers={"mcp-session-id": "fresh"},
                    json={
                        "jsonrpc": "2.0",
                        "id": payload["id"],
                        "result": {
                            "protocolVersion": "2025-06-18",
                            "capabilities": {},
                            "serverInfo": {"name": "test", "version": "1"},
                        },
                    },
                )
            if method == "notifications/initialized":
                return httpx.Response(202)
            if method == "tools/list":
                return httpx.Response(
                    200,
                    json={
                        "jsonrpc": "2.0",
                        "id": payload["id"],
                        "result": {"tools": [{"name": "hello", "inputSchema": {}}]},
                    },
                )
            raise AssertionError(f"unexpected method: {method}")

        client = McpHttpClient(url="http://mcp.test/mcp", token="token", timeout=5)
        client._session_id = "stale"
        client._initialized = True
        client._client = httpx.Client(transport=httpx.MockTransport(handler))
        try:
            tools = client.list_tools()
        finally:
            client.close()

        self.assertEqual([tool["name"] for tool in tools], ["hello"])
        self.assertEqual(client._session_id, "fresh")
        self.assertIn(("initialize", None), calls)
        self.assertEqual(
            [call for call in calls if call[0] == "tools/list"],
            [("tools/list", "stale"), ("tools/list", "fresh")],
        )

    def test_non_session_errors_are_not_retried(self) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            payload = json.loads(request.content or b"{}")
            method = payload.get("method")
            calls.append(method)
            if method == "initialize":
                return httpx.Response(
                    200,
                    headers={"mcp-session-id": "fresh"},
                    json={
                        "jsonrpc": "2.0",
                        "id": payload["id"],
                        "result": {
                            "protocolVersion": "2025-06-18",
                            "capabilities": {},
                            "serverInfo": {"name": "test", "version": "1"},
                        },
                    },
                )
            if method == "notifications/initialized":
                return httpx.Response(202)
            return httpx.Response(500, text="boom")

        client = McpHttpClient(url="http://mcp.test/mcp", token="token", timeout=5)
        client._client = httpx.Client(transport=httpx.MockTransport(handler))
        try:
            with self.assertRaises(McpClientError):
                client.list_tools()
        finally:
            client.close()

        self.assertEqual(calls.count("tools/list"), 1, "非会话错误不应重试")


if __name__ == "__main__":
    unittest.main()
