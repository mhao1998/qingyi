"""通用工具编排：模型从给定工具里选下一个动作，执行结果作为观察再交回模型。

只负责「选工具 → 执行 → 写事件」，业务副作用都在各技能的工具实现里。
模型不可用、输出不合法或工具执行异常时直接结束循环，由调用方回退原流程，
保证没有模型也能跑完同一条链路。
"""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from ..amazon import llm
from ..graph import repository as repo

MAX_STEPS = 2
FINISH = "finish"

ToolBox = dict[str, dict[str, Any]]


def available(profile="default") -> bool:
    return llm.available(profile)


def _schemas(tools: ToolBox) -> list[dict[str, Any]]:
    return [tool["schema"] for tool in tools.values()]


def _prompt(goal: str, tools: ToolBox, observation: dict[str, Any]) -> str:
    names = ", ".join(tools)
    return (
        f"{goal}\n"
        f"可用工具：{names}；不需要继续调用时返回 {FINISH}。\n"
        "输出严格 JSON，不要解释："
        '{"tool":"工具名或 finish","arguments":{},"reason":"不超过60字"}\n'
        f"工具 schema：{json.dumps(_schemas(tools), ensure_ascii=False)}\n"
        f"当前观察：{json.dumps(observation, ensure_ascii=False)}"
    )


def choose(
    task_id: str,
    node: str,
    goal: str,
    tools: ToolBox,
    observation: dict[str, Any],
    profile: str = "default",
) -> dict[str, Any]:
    """让模型选下一个工具；返回 {tool, arguments, reason}，tool 为 finish 表示结束。"""

    text, _usage = llm.chat(
        [{"role": "user", "content": _prompt(goal, tools, observation)}],
        temperature=0.1,
        profile=profile,
    )
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {"tool": FINISH, "arguments": {}, "reason": "模型输出不是 JSON"}
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        return {"tool": FINISH, "arguments": {}, "reason": "模型输出格式不对"}
    tool = str(data.get("tool") or "").strip()
    reason = str(data.get("reason") or "").strip()[:120]
    if tool and tool != FINISH and tool not in tools:
        repo.record_event(
            task_id,
            node,
            "TOOL_DECISION",
            "RUNNING",
            output_summary=f"model chose unavailable tool: {tool} · {reason or '无理由'}",
        )
        return {"tool": FINISH, "arguments": {}, "reason": f"模型选了不存在的工具 {tool}"}
    summary = f"model chose: {tool or FINISH} · {reason or '无理由'}"
    repo.record_event(task_id, node, "TOOL_DECISION", "RUNNING", output_summary=summary)
    arguments = data.get("arguments")
    return {
        "tool": tool or FINISH,
        "arguments": arguments if isinstance(arguments, dict) else {},
        "reason": reason,
    }


def _observe(steps: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "step": len(steps),
        "results": [{"tool": step["tool"], "result": step["result"]} for step in steps],
    }


def run(
    task_id: str,
    node: str,
    goal: str,
    tools: ToolBox,
    max_steps: int = MAX_STEPS,
    decide: Callable[..., dict[str, Any]] = choose,
    profile: str = "default",
) -> dict[str, Any]:
    """按模型决策执行工具，最多 max_steps 步；任何异常都只结束循环，不向上抛。"""

    steps: list[dict[str, Any]] = []
    for _ in range(max_steps):
        try:
            decision = decide(task_id, node, goal, tools, _observe(steps), profile)
        except Exception as exc:
            repo.record_event(
                task_id,
                node,
                "TOOL_ERROR",
                "FAILED",
                error=f"tool_decision_failed: {exc}"[:500],
            )
            break
        tool = str(decision.get("tool") or FINISH)
        if tool == FINISH or tool not in tools:
            break
        spec = tools[tool]
        try:
            result = spec["run"](decision.get("arguments") or {})
        except Exception as exc:
            repo.record_event(
                task_id,
                node,
                "TOOL_CALL",
                "FAILED",
                output_summary=f"{tool}({json.dumps(decision.get('arguments') or {}, ensure_ascii=False)})",
                error=str(exc)[:500],
            )
            break
        summary = spec["summary"](result) if spec.get("summary") else str(result)[:200]
        repo.record_event(task_id, node, "TOOL_CALL", "SUCCESS", output_summary=f"{tool}: {summary}")
        steps.append(
            {
                "tool": tool,
                "arguments": decision.get("arguments") or {},
                "reason": decision.get("reason") or "",
                "result": result,
            }
        )
    return {"rounds": len(steps), "steps": steps, "tools": [step["tool"] for step in steps]}
