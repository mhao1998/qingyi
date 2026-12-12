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
    return llm.available()


def _prompt(need: MaterialNeed, observation: dict[str, Any]) -> str:
    action_schema = {
        "type": "object",
        "properties": {
            "actions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "tool": {"type": "string", "enum": ["search_materials"]},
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
        "你是素材检索 Agent。上一轮检索没有命中足够好的素材，需要你调整查询词。"
        "只能调用 search_materials，最多给 2 个动作，查询词用英文、不要加引号。"
        "输出严格 JSON，不要解释："
        f"{json.dumps(action_schema, ensure_ascii=False)}\n"
        f"输入：{json.dumps(payload, ensure_ascii=False)}"
    )


def next_queries(
    task_id: str,
    need: MaterialNeed,
    observation: dict[str, Any],
    limit: int = MAX_QUERIES,
) -> list[str]:
    """返回模型选择的查询词；同时把「选了什么、为什么」写进事件表。"""

    text, _usage = llm.chat(
        [{"role": "user", "content": _prompt(need, observation)}], temperature=0.2
    )
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return []
    data = json.loads(match.group(0))
    queries: list[str] = []
    for action in (data.get("actions") if isinstance(data, dict) else None) or []:
        if not isinstance(action, dict) or action.get("tool") != "search_materials":
            continue
        query = str((action.get("arguments") or {}).get("query") or "").strip()
        if not query or len(query) > 120 or query in queries:
            continue
        reason = str(action.get("reason") or "").strip()[:120]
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
    return queries
