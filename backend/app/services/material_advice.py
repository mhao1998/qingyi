"""素材选片建议：规则兜底 + 可选 LLM 解释，所有条目都要带可核对依据。"""

from __future__ import annotations

import json
import re
from typing import Any

from ..amazon import llm
from ..skills.material.tools import TOOL_SCHEMAS

MIN_COMFORT_SCORE = 0.8
MAX_ITEMS = 6
MAX_LLM_ITEMS = 3

ALLOWED_EVIDENCE = {
    "material_matches",
    "review_summary",
    "need_id",
    "rerank_score",
    "asset_type",
    "status",
}

LEVELS = {"info", "warning"}
_CACHE: dict[str, dict[str, Any]] = {}


def rule_advice(state: dict[str, Any]) -> list[dict[str, Any]]:
    matches = state.get("material_matches") or []
    if not matches:
        return [
            {
                "code": "no_material",
                "level": "info",
                "title": "还没有素材匹配结果",
                "detail": "Listing 生成后会自动跑素材匹配；也可以先去素材库手动选图。",
                "evidence": ["material_matches"],
            }
        ]

    items: list[dict[str, Any]] = []
    fallback = [match for match in matches if match.get("status") != "MATCHED"]
    if fallback:
        items.append(
            {
                "code": "fallback_used",
                "level": "warning",
                "title": f"{len(fallback)} 个 need 用了兜底图",
                "detail": "兜底图是示意占位，G3 通过前建议重做或换成真实素材："
                + "、".join(str(item.get("need_id")) for item in fallback[:4]),
                "evidence": ["material_matches", "status"],
            }
        )

    for match in matches[:MAX_ITEMS]:
        candidates = match.get("candidates") or []
        top = candidates[0] if candidates else None
        if not top:
            continue
        score = float(top.get("score") or 0)
        runner_up = float(candidates[1].get("score") or 0) if len(candidates) > 1 else None
        gap = f"，领先次选 {score - runner_up:.2f}" if runner_up is not None else "，无备选"
        items.append(
            {
                "code": f"pick_{match.get('need_id')}",
                "level": "warning" if score < MIN_COMFORT_SCORE else "info",
                "title": f"{match.get('need_id')}：选 {top.get('material_id')}（精排 {score:.2f}）",
                "detail": (
                    f"类型 {top.get('asset_type')}，标签 {'/'.join(top.get('tags') or []) or '—'}{gap}。"
                    + (" 分数偏低，建议人工确认是否换图。" if score < MIN_COMFORT_SCORE else "")
                ),
                "evidence": ["need_id", "rerank_score", "asset_type"],
            }
        )

    if len(matches) > MAX_ITEMS:
        items.append(
            {
                "code": "truncated",
                "level": "info",
                "title": f"其余 {len(matches) - MAX_ITEMS} 个 need 未展开",
                "detail": "完整候选可在素材库逐条查看。",
                "evidence": ["material_matches"],
            }
        )
    return items


def _prompt(state: dict[str, Any]) -> str:
    matches = [
        {
            "need_id": match.get("need_id"),
            "status": match.get("status"),
            "rerank_score": match.get("rerank_score"),
            "asset_type": match.get("asset_type"),
            "candidates": [
                {
                    "material_id": item.get("material_id"),
                    "asset_type": item.get("asset_type"),
                    "score": item.get("score"),
                    "tags": item.get("tags"),
                }
                for item in (match.get("candidates") or [])[:2]
            ],
        }
        for match in (state.get("material_matches") or [])[:8]
    ]
    payload = {"material_matches": matches, "review_summary": state.get("review_summary") or {}}
    tools_desc = json.dumps(
        [{"name": tool["name"], "description": tool["description"]} for tool in TOOL_SCHEMAS],
        ensure_ascii=False,
    )
    return (
        "你是跨境上架素材评审助手。可用工具（仅供参考，不需要调用）："
        f"{tools_desc}。只根据输入 JSON 给 1-3 条选片建议，不要编造素材或分数。\n"
        "输出严格 JSON：{\"items\":[{\"code\":\"...\",\"level\":\"info|warning\","
        "\"title\":\"不超过40字\",\"detail\":\"不超过120字\",\"evidence\":[\"字段名\"]}]}\n"
        "evidence 只能取：material_matches, review_summary, need_id, rerank_score, asset_type, status。\n"
        f"输入：{json.dumps(payload, ensure_ascii=False)}"
    )


def _parse_items(text: str) -> list[dict[str, Any]]:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return []
    data = json.loads(match.group(0))
    rows = data.get("items") if isinstance(data, dict) else None
    items: list[dict[str, Any]] = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        code = str(row.get("code") or "").strip()[:40]
        level = str(row.get("level") or "info").strip()
        title = str(row.get("title") or "").strip()[:80]
        detail = str(row.get("detail") or "").strip()[:300]
        evidence = [str(field) for field in (row.get("evidence") or []) if str(field) in ALLOWED_EVIDENCE]
        if not code or not title or not detail or level not in LEVELS or not evidence:
            continue
        items.append(
            {"code": code, "level": level, "title": title, "detail": detail, "evidence": evidence}
        )
        if len(items) >= MAX_LLM_ITEMS:
            break
    return items


def _llm_items(state: dict[str, Any]) -> list[dict[str, Any]]:
    text, _usage = llm.chat(
        [{"role": "user", "content": _prompt(state)}], temperature=0.2, profile="advice"
    )
    return _parse_items(text)


def advise(state: dict[str, Any], cache_key: str | None = None) -> dict[str, Any]:
    """返回 {source, model, items}；模型不可用或输出不合法时回退规则建议。"""

    if cache_key and cache_key in _CACHE:
        return _CACHE[cache_key]

    rules = rule_advice(state)
    if not llm.available("advice"):
        result: dict[str, Any] = {"source": "rule", "model": None, "items": rules}
    else:
        try:
            generated = _llm_items(state)
        except Exception:
            result = {
                "source": "rule",
                "model": llm.model_name("advice"),
                "items": rules,
                "fallback": "llm_error",
            }
        else:
            if generated:
                seen = {item["code"] for item in generated}
                warnings = [item for item in rules if item["level"] == "warning" and item["code"] not in seen]
                result = {
                    "source": "llm",
                    "model": llm.model_name("advice"),
                    "items": (generated + warnings)[:MAX_ITEMS],
                }
            else:
                result = {
                    "source": "rule",
                    "model": llm.model_name("advice"),
                    "items": rules,
                    "fallback": "llm_invalid",
                }

    if cache_key:
        if len(_CACHE) >= 200:
            _CACHE.clear()
        _CACHE[cache_key] = result
    return result
