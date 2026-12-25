"""模型驱动检索决策：首轮检索失败后，让模型基于工具 schema 选下一次查询。

执行仍在 tools 层完成，这里只负责「选什么查询、为什么」并写 TOOL_DECISION 事件；
模型不可用或输出不合法时由调用方回退固定查询变体。
"""

from __future__ import annotations

import json
import re
from typing import Any

from ...amazon import llm
from ...domain.schemas import MaterialNeed
from ...graph import repository as repo

MAX_QUERIES = 2


def available() -> bool:
    return llm.available("material")


def _prompt(need: MaterialNeed, observation: dict[str, Any]) -> str:
    action_schema = {
        "type": "object",
        "properties": {
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "enum": ["search_materials", "generate_placeholder"]},
                        "arguments": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string"},
                                "asset_type": {"type": "string"},
                                "top_k": {"type": "integer"},
                            },
                            "required": ["query"],
                        },
                        "reason": {"type": "string"},
                    },
                    "required": ["tool", "arguments"],
                },
            }
        },
        "required": ["actions"],
    }
    payload = {
        "need": {
            "need_id": need.need_id,
            "query": need.query,
            "excerpt": need.excerpt[:200],
            "preferred_asset_types": need.preferred_asset_types,
        },
        "observation": observation,
    }
    return (
        "你是素材检索 Agent。上一轮检索没有命中足够好的素材，需要你决定下一步。"
        "可以继续调用 search_materials 换查询，也可以调用 generate_placeholder 直接生成占位图。"
        "最多给 2 个动作，查询词用英文、不要加引号。输出严格 JSON，不要解释："
        f"{json.dumps(action_schema, ensure_ascii=False)}\n"
        f"输入：{json.dumps(payload, ensure_ascii=False)}"
    )


def plan(
    task_id: str,
    need: MaterialNeed,
    observation: dict[str, Any],
    limit: int = MAX_QUERIES,
) -> dict[str, Any]:
    """让模型决定后续动作：继续检索（查什么）还是直接生成占位图。"""

    text, _usage = llm.chat(
        [{"role": "user", "content": _prompt(need, observation)}],
        temperature=0.2,
        profile="material",
    )
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return {"queries": [], "use_placeholder": False}
    data = json.loads(match.group(0))
    queries: list[str] = []
    use_placeholder = False
    for action in (data.get("actions") if isinstance(data, dict) else None) or []:
        if not isinstance(action, dict):
            continue
        tool = action.get("tool")
        reason = str(action.get("reason") or "").strip()[:120]
        if tool == "generate_placeholder":
            use_placeholder = True
            repo.record_event(
                task_id,
                "material_retrieval",
                "TOOL_DECISION",
                "RUNNING",
                output_summary=f"model chose: generate_placeholder · {reason or '无理由'}",
            )
            break
        if tool != "search_materials":
            continue
        query = str((action.get("arguments") or {}).get("query") or "").strip()
        if not query or len(query) > 120 or query in queries:
            continue
        queries.append(query)
        repo.record_event(
            task_id,
            "material_retrieval",
            "TOOL_DECISION",
            "RUNNING",
            output_summary=f"model chose: {query} · {reason or '无理由'}",
        )
        if len(queries) >= limit:
            break
    return {"queries": queries, "use_placeholder": use_placeholder}


def next_queries(
    task_id: str,
    need: MaterialNeed,
    observation: dict[str, Any],
    limit: int = MAX_QUERIES,
) -> list[str]:
    """兼容旧调用：只取查询词。"""

    return list(plan(task_id, need, observation, limit).get("queries") or [])
