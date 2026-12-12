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


def _empty() -> upstream.UpstreamConfig:
    return upstream.UpstreamConfig(
        provider="model_x", base_url="", api_key="", source="env", synced_at=0.0, model=""
    )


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


class ProfileTest(unittest.TestCase):
    def _patch(self, configs: dict[str, upstream.UpstreamConfig]):
        return mock.patch.object(
            llm.upstream,
            "current",
            side_effect=lambda key, project=None, force=False: configs.get(key, _empty()),
        )

    def test_专属配置覆盖默认(self) -> None:
        configs = {
            "model": _platform(),
            "model_listing": _platform(base_url="https://listing.example/v1", model="deepseek-reasoner"),
        }
        with mock.patch.object(settings, "model_mode", "live"), self._patch(configs):
            status = llm.describe("listing")
            default = llm.describe()
        self.assertEqual(status["model"], "deepseek-reasoner")
        self.assertEqual(status["base_url"], "https://listing.example/v1")
        self.assertFalse(status["inherited"])
        self.assertEqual(default["model"], "qwen-plus")

    def test_地址为空时跟随默认(self) -> None:
        configs = {"model": _platform(), "model_advice": _empty()}
        with mock.patch.object(settings, "model_mode", "live"), self._patch(configs):
            status = llm.describe("advice")
        self.assertTrue(status["inherited"])
        self.assertEqual(status["model"], "qwen-plus")
        self.assertEqual(status["source"], "platform")

    def test_列出全部_profile(self) -> None:
        configs = {"model": _platform()}
        with mock.patch.object(settings, "model_mode", "live"), self._patch(configs):
            models = llm.describe_all()
        self.assertEqual(
            [row["profile"] for row in models],
            ["default", "listing", "material", "compliance", "advice"],
        )
        self.assertTrue(all(row["inherited"] for row in models[1:]))

    def test_长度截断且内容为空时放大预算重试(self) -> None:
        truncated = mock.Mock(status_code=200)
        truncated.json.return_value = {
            "choices": [{"message": {"content": ""}, "finish_reason": "length"}],
            "usage": {"total_tokens": 100},
        }
        ok = mock.Mock(status_code=200)
        ok.json.return_value = {
            "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            "usage": {"total_tokens": 200},
        }
        with mock.patch.object(settings, "model_mode", "live"), mock.patch.object(
            llm.upstream, "current", return_value=_platform()
        ), mock.patch.object(llm.httpx, "post", side_effect=[truncated, ok]) as post:
            text, usage = llm.chat([{"role": "user", "content": "hi"}], max_tokens=1400)
        self.assertEqual(text, "ok")
        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 2800)
        self.assertEqual(usage["total_tokens"], 200)

    def test_按项目读取配置(self) -> None:
        with mock.patch.object(settings, "model_mode", "live"), mock.patch.object(
            settings, "project", "demo2"
        ), mock.patch.object(llm.upstream, "current", return_value=_platform()) as current:
            llm.describe()
        self.assertEqual(current.call_args.args[0], "model")
        self.assertEqual(current.call_args.kwargs["project"], "demo2")

    def test_chat_按_profile_选模型与地址(self) -> None:
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": "pong"}}],
            "usage": {"total_tokens": 5},
        }
        configs = {
            "model": _platform(),
            "model_listing": _platform(base_url="https://listing.example/v1", model="deepseek-reasoner"),
        }
        with mock.patch.object(settings, "model_mode", "live"), self._patch(configs), mock.patch.object(
            llm.httpx, "post", return_value=response
        ) as post:
            llm.chat([{"role": "user", "content": "hi"}], profile="listing")
        self.assertEqual(post.call_args.args[0], "https://listing.example/v1/chat/completions")
        self.assertEqual(post.call_args.kwargs["json"]["model"], "deepseek-reasoner")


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

    def test_按项目读取并区分缓存(self) -> None:
        response = mock.Mock(status_code=200)
        response.json.return_value = {"baseUrl": "https://x/v1", "apiKey": "sk-x", "modelName": "m"}
        with mock.patch.object(upstream.httpx, "get", return_value=response) as get:
            upstream.current("model", project="demo2")
            upstream.current("model", project="demo2")
            upstream.current("model", project="demo3")
        self.assertEqual(get.call_count, 2)
        self.assertEqual(
            [call.kwargs["params"]["project"] for call in get.call_args_list],
            ["demo2", "demo3"],
        )


if __name__ == "__main__":
    unittest.main()
