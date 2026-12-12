"""通用工具编排的单元测试：模型选工具、执行、事件与异常兜底。"""

from __future__ import annotations

import json
import unittest
from typing import Any, Callable
from unittest import mock

from app.services import tool_runner


def _tool(calls: list[str], name: str = "lint_listing") -> dict:
    return {
        "schema": {"name": name, "description": "自查", "parameters": {"type": "object", "properties": {}}},
        "run": lambda arguments: calls.append(name) or {"ok": True},
        "summary": lambda result: "ok",
    }


def _capture(events: list[tuple]) -> Callable[..., None]:
    def record(*args: Any, **kwargs: Any) -> None:
        events.append(args + (kwargs,))

    return record


def _dump(rows: list) -> str:
    return json.dumps(rows, ensure_ascii=False)


class ChooseTest(unittest.TestCase):
    def test_模型选中已知工具(self) -> None:
        text = '{"tool":"lint_listing","arguments":{},"reason":"先看 lint"}'
        events: list[tuple] = []
        with mock.patch.object(tool_runner.llm, "chat", return_value=(text, {})), mock.patch.object(
            tool_runner.repo, "record_event", side_effect=_capture(events)
        ):
            decision = tool_runner.choose("t1", "listing_creation", "goal", {"lint_listing": _tool([])}, {})
        self.assertEqual(decision["tool"], "lint_listing")
        self.assertEqual(events[0][2], "TOOL_DECISION")
        self.assertIn("lint_listing", _dump(events[0]))

    def test_模型选不存在的工具时结束(self) -> None:
        text = '{"tool":"drop_database","arguments":{},"reason":"随便"}'
        events: list[tuple] = []
        with mock.patch.object(tool_runner.llm, "chat", return_value=(text, {})), mock.patch.object(
            tool_runner.repo, "record_event", side_effect=_capture(events)
        ):
            decision = tool_runner.choose("t1", "listing_creation", "goal", {"lint_listing": _tool([])}, {})
        self.assertEqual(decision["tool"], tool_runner.FINISH)
        self.assertIn("unavailable tool", _dump(events))

    def test_模型输出不是_JSON_时结束(self) -> None:
        with mock.patch.object(tool_runner.llm, "chat", return_value=("好的我看看", {})):
            decision = tool_runner.choose("t1", "listing_creation", "goal", {"lint_listing": _tool([])}, {})
        self.assertEqual(decision["tool"], tool_runner.FINISH)


class RunTest(unittest.TestCase):
    def test_按模型选择执行工具并记录事件(self) -> None:
        calls: list[str] = []
        decisions = iter(
            [
                {"tool": "lint_listing", "arguments": {}, "reason": "先自查"},
                {"tool": tool_runner.FINISH, "arguments": {}, "reason": "没问题"},
            ]
        )
        events: list[tuple] = []
        with mock.patch.object(tool_runner.repo, "record_event", side_effect=_capture(events)):
            result = tool_runner.run(
                "t1",
                "listing_creation",
                "goal",
                {"lint_listing": _tool(calls)},
                decide=lambda *args: next(decisions),
            )
        self.assertEqual(result["rounds"], 1)
        self.assertEqual(result["tools"], ["lint_listing"])
        self.assertEqual(calls, ["lint_listing"])
        self.assertEqual([row[2] for row in events], ["TOOL_CALL"])
        self.assertIn("SUCCESS", _dump(events))

    def test_直接_finish_时不执行工具(self) -> None:
        calls: list[str] = []
        result = tool_runner.run(
            "t1",
            "listing_creation",
            "goal",
            {"lint_listing": _tool(calls)},
            decide=lambda *args: {"tool": tool_runner.FINISH, "arguments": {}, "reason": "够好了"},
        )
        self.assertEqual(result["rounds"], 0)
        self.assertEqual(calls, [])

    def test_工具异常只结束循环不向上抛(self) -> None:
        def boom(arguments: dict) -> dict:
            raise RuntimeError("lint exploded")

        events: list[tuple] = []
        with mock.patch.object(tool_runner.repo, "record_event", side_effect=_capture(events)):
            result = tool_runner.run(
                "t1",
                "listing_creation",
                "goal",
                {"lint_listing": {"schema": {"name": "lint_listing"}, "run": boom}},
                decide=lambda *args: {"tool": "lint_listing", "arguments": {}, "reason": "试一下"},
            )
        self.assertEqual(result["rounds"], 0)
        self.assertEqual(events[-1][2], "TOOL_CALL")
        self.assertIn("FAILED", _dump(events[-1]))

    def test_最多执行_max_steps_步(self) -> None:
        calls: list[str] = []
        with mock.patch.object(tool_runner.repo, "record_event"):
            result = tool_runner.run(
                "t1",
                "listing_creation",
                "goal",
                {"lint_listing": _tool(calls)},
                max_steps=2,
                decide=lambda *args: {"tool": "lint_listing", "arguments": {}, "reason": "再看一次"},
            )
        self.assertEqual(result["rounds"], 2)
        self.assertEqual(len(calls), 2)

    def test_决策异常时记录_TOOL_ERROR_并结束(self) -> None:
        events: list[tuple] = []
        with mock.patch.object(tool_runner.repo, "record_event", side_effect=_capture(events)):
            result = tool_runner.run(
                "t1",
                "listing_creation",
                "goal",
                {"lint_listing": _tool([])},
                decide=mock.Mock(side_effect=TimeoutError("timeout")),
            )
        self.assertEqual(result["rounds"], 0)
        self.assertEqual(events[-1][2], "TOOL_ERROR")
        self.assertIn("timeout", _dump(events[-1]))


if __name__ == "__main__":
    unittest.main()
