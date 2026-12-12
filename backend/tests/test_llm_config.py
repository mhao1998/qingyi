"""模型配置解析：MCP 管理台配置优先、.env 兜底、chat 使用当前配置。"""

from __future__ import annotations

import unittest
from unittest import mock

from app.amazon import llm
from app.config import settings
from app.services import upstream


def _platform(**overrides: object) -> upstream.UpstreamConfig:
    data = {
        "provider": "model",
        "base_url": "https://platform.example/v1",
        "api_key": "sk-platform",
        "source": "platform",
        "synced_at": 0.0,
        "model": "qwen-plus",
    }
    data.update(overrides)
    return upstream.UpstreamConfig(**data)


class DescribeTest(unittest.TestCase):
    def test_平台配置优先(self) -> None:
        with mock.patch.object(settings, "model_mode", "live"), mock.patch.object(
            llm.upstream, "current", return_value=_platform()
        ):
            status = llm.describe()
        self.assertTrue(status["available"])
        self.assertEqual(status["model"], "qwen-plus")
        self.assertEqual(status["base_url"], "https://platform.example/v1")
        self.assertEqual(status["source"], "platform")

    def test_平台为空时回退_env(self) -> None:
        empty = _platform(base_url="", api_key="", model="", source="env")
        with mock.patch.object(settings, "model_mode", "live"), mock.patch.object(
            llm.upstream, "current", return_value=empty
        ):
            status = llm.describe()
        self.assertEqual(status["source"], "env")
        self.assertEqual(status["model"], settings.model_name)
        self.assertEqual(status["base_url"], settings.model_base_url)

    def test_mock_模式不访问平台(self) -> None:
        with mock.patch.object(settings, "model_mode", "mock"), mock.patch.object(
            llm.upstream, "current", side_effect=AssertionError("不应该访问平台")
        ):
            self.assertFalse(llm.available())
            status = llm.describe()
        self.assertFalse(status["available"])
        self.assertEqual(status["model"], "")


class ChatTest(unittest.TestCase):
    def test_chat_使用平台地址与模型名(self) -> None:
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": "pong"}}],
            "usage": {"total_tokens": 5},
        }
        with mock.patch.object(settings, "model_mode", "live"), mock.patch.object(
            llm.upstream, "current", return_value=_platform()
        ), mock.patch.object(llm.httpx, "post", return_value=response) as post:
            text, usage = llm.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(text, "pong")
        self.assertEqual(usage["total_tokens"], 5)
        called = post.call_args
        self.assertEqual(called.args[0], "https://platform.example/v1/chat/completions")
        self.assertEqual(called.kwargs["headers"]["Authorization"], "Bearer sk-platform")
        self.assertEqual(called.kwargs["json"]["model"], "qwen-plus")


class UpstreamFetchTest(unittest.TestCase):
    def setUp(self) -> None:
        upstream.invalidate()
        self.addCleanup(upstream.invalidate)

    def test_解析模型名与平台来源(self) -> None:
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            "baseUrl": "https://api.deepseek.com/v1",
            "apiKey": "sk-x",
            "modelName": "deepseek-chat",
        }
        with mock.patch.object(upstream.httpx, "get", return_value=response):
            config = upstream.current("model", force=True)
        self.assertEqual(config.model, "deepseek-chat")
        self.assertEqual(config.source, "platform")
        self.assertEqual(config.api_key, "sk-x")

    def test_平台没有配置时回退_env(self) -> None:
        response = mock.Mock(status_code=404)
        with mock.patch.object(upstream.httpx, "get", return_value=response):
            config = upstream.current("model", force=True)
        self.assertEqual(config.source, "env")
        self.assertEqual(config.base_url, settings.model_base_url)
        self.assertEqual(config.model, settings.model_name)


if __name__ == "__main__":
    unittest.main()
