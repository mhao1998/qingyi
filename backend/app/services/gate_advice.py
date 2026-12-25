"""G1 / G3 / G4 的 Gate 建议：规则兜底 + 可选 LLM 生成，条目要带可核对依据。

原则与 G2 建议一致：
- 规则建议先算一遍，作为安全网，带 apply 的条目始终保留；
- 配置了模型时，让模型只在给定数据内给建议，输出必须带 evidence 字段名；
- 模型不可用、超时或输出不合法时，回退规则建议，不影响人工确认。
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..amazon import llm

MAX_ISSUES = 3
MAX_LLM_ITEMS = 3
MAX_MERGED = 4

ALLOWED_EVIDENCE = {
    "opportunity_candidates",
    "score",
    "recommended_action",
    "price_band",
    "risks",
    "material_matches",
    "need_id",
    "status",
    "asset_type",
    "compliance_report",
    "review_issues",
    "issue_type",
    "target_field",
}

LEVELS = {"info", "warning"}
_CACHE: dict[str, dict[str, Any]] = {}


def advise_g1(state: dict[str, Any]) -> list[dict[str, Any]]:
    candidates = state.get("opportunity_candidates") or []
    if not candidates:
        return [
            {
                "code": "no_candidate",
                "level": "warning",
                "title": "还没有机会卡",
                "detail": "先启动 AI 链路跑出机会卡，再处理 G1。",
                "evidence": ["opportunity_candidates"],
            }
        ]
    ranked = sorted(
        candidates,
        key=lambda item: float((item.get("score") or {}).get("overall") or 0),
        reverse=True,
    )
    top = ranked[0]
    score = float((top.get("score") or {}).get("overall") or 0)
    items = [
        {
            "code": "pick_opportunity",
            "level": "info",
            "title": f"建议选 {top.get('product_name')}（综合分 {score:.2f}）",
            "detail": (
                f"推荐动作 {top.get('recommended_action')}，价格带 {top.get('price_band')}，"
                f"风险 {len(top.get('risks') or [])} 条。"
            ),
            "evidence": ["opportunity_candidates"],
            "apply": {"opportunity_id": top.get("opportunity_id")},
        }
    ]
    if top.get("recommended_action") != "GO":
        items.append(
            {
                "code": "not_go",
                "level": "warning",
                "title": f"候选建议动作是 {top.get('recommended_action')}，不是 GO",
                "detail": "通过前建议人工确认风险清单；也可以先看其他机会卡。",
                "evidence": ["opportunity_candidates"],
            }
        )
    return items


def advise_g3(state: dict[str, Any], pending_needs: list[str] | None = None) -> list[dict[str, Any]]:
    matches = state.get("material_matches") or []
    pending = pending_needs or []
    items: list[dict[str, Any]] = []
    if pending:
        items.append(
            {
                "code": "pending_needs",
                "level": "warning",
                "title": f"还有 {len(pending)} 个 need 未确认合格",
                "detail": "G3 需要全部素材确认后才能通过：" + "、".join(pending[:4]),
                "evidence": ["material_matches"],
            }
        )
    fallback = [match for match in matches if match.get("status") != "MATCHED"]
    if fallback:
        items.append(
            {
                "code": "fallback_assets",
                "level": "warning",
                "title": f"{len(fallback)} 个 need 用的是兜底图",
                "detail": "兜底图只是占位，建议先在素材库换真实素材再确认 G3。",
                "evidence": ["material_matches"],
            }
        )
    if not items:
        items.append(
            {
                "code": "ready",
                "level": "info",
                "title": "素材已全部确认，可以推进 G3",
                "detail": "如需换图可先去素材库重做单个 need。",
                "evidence": ["material_matches"],
            }
        )
    return items


def advise_g4(state: dict[str, Any], open_errors: int = 0) -> list[dict[str, Any]]:
    report = state.get("compliance_report") or {}
    issues = state.get("review_issues") or []
    items: list[dict[str, Any]] = []
    if open_errors > 0:
        errors = [issue for issue in issues if issue.get("level") == "ERROR"][:MAX_ISSUES]
        detail = "；".join(
            f"{issue.get('issue_type')} {issue.get('target_field')}：{issue.get('message')}"
            for issue in errors
        ) or "存在未解决的 ERROR 问题。"
        items.append(
            {
                "code": "open_errors",
                "level": "warning",
                "title": f"还有 {open_errors} 条 ERROR 未解决",
                "detail": f"G4 不能通过。{detail}",
                "evidence": ["review_issues"],
            }
        )
    if report.get("stale"):
        items.append(
            {
                "code": "report_stale",
                "level": "warning",
                "title": "审核报告已过期",
                "detail": "内容改过之后需要重新审核，再处理 G4。",
                "evidence": ["compliance_report"],
            }
        )
    if state.get("review_escalated"):
        reason = (report.get("escalation_reason") or "").strip()
        items.append(
            {
                "code": "review_escalated",
                "level": "warning",
                "title": "模型建议人工复核",
                "detail": f"自动改写没能消除阻塞项：{reason or '请人工确认剩余问题'}",
                "evidence": ["review_issues"],
            }
        )
    if not items:
        items.append(
            {
                "code": "ready",
                "level": "info",
                "title": "没有阻塞项，可以完成 G4",
                "detail": f"当前结论 {report.get('status') or '未运行'}，ERROR 0，WARNING {report.get('warning_count', 0)}。",
                "evidence": ["compliance_report"],
            }
        )
    return items


def _payload(
    state: dict[str, Any],
    gate: str,
    pending_needs: list[str] | None,
    open_errors: int,
) -> tuple[dict[str, Any], list[str]]:
    """裁剪给模型看的输入，同时返回该 Gate 允许引用的证据字段。"""

    if gate == "G1":
        candidates = [
            {
                "opportunity_id": item.get("opportunity_id"),
                "product_name": item.get("product_name"),
                "score": item.get("score"),
                "recommended_action": item.get("recommended_action"),
                "price_band": item.get("price_band"),
                "risks": (item.get("risks") or [])[:3],
            }
            for item in (state.get("opportunity_candidates") or [])[:3]
        ]
        return {"opportunity_candidates": candidates}, [
            "opportunity_candidates",
            "score",
            "recommended_action",
            "price_band",
            "risks",
        ]

    if gate == "G3":
        matches = [
            {
                "need_id": match.get("need_id"),
                "status": match.get("status"),
                "asset_type": match.get("asset_type"),
            }
            for match in (state.get("material_matches") or [])[:8]
        ]
        return {"material_matches": matches, "pending_needs": pending_needs or []}, [
            "material_matches",
            "need_id",
            "status",
            "asset_type",
        ]

    report = state.get("compliance_report") or {}
    issues = [
        {
            "level": issue.get("level"),
            "issue_type": issue.get("issue_type"),
            "target_field": issue.get("target_field"),
        }
        for issue in (state.get("review_issues") or [])[:6]
    ]
    return {
        "compliance_report": {
            "status": report.get("status"),
            "warning_count": report.get("warning_count"),
            "stale": bool(report.get("stale")),
        },
        "review_issues": issues,
        "open_errors": open_errors,
    }, ["compliance_report", "review_issues", "issue_type", "target_field"]


def _prompt(
    state: dict[str, Any],
    gate: str,
    pending_needs: list[str] | None,
    open_errors: int,
) -> str:
    payload, allowed = _payload(state, gate, pending_needs, open_errors)
    role = {
        "G1": "你是跨境选品评审助手，帮运营判断该选哪张机会卡。",
        "G3": "你是跨境上架素材评审助手，帮运营判断素材是否够格放行。",
        "G4": "你是跨境上架合规评审助手，帮运营判断能否完成终审。",
    }[gate]
    return (
        f"{role}只根据输入 JSON 给 1-3 条建议，不要编造机会、素材、分数或问题。\n"
        "输出严格 JSON：{\"items\":[{\"code\":\"...\",\"level\":\"info|warning\","
        "\"title\":\"不超过40字\",\"detail\":\"不超过120字\",\"evidence\":[\"字段名\"]}]}\n"
        f"evidence 只能取：{', '.join(allowed)}。\n"
        f"输入：{json.dumps(payload, ensure_ascii=False)}"
    )


def _parse_items(text: str, allowed: set[str] | None = None) -> list[dict[str, Any]]:
    whitelist = allowed or ALLOWED_EVIDENCE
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
        evidence = [str(field) for field in (row.get("evidence") or []) if str(field) in whitelist]
        if not code or not title or not detail or level not in LEVELS or not evidence:
            continue
        items.append(
            {"code": code, "level": level, "title": title, "detail": detail, "evidence": evidence}
        )
        if len(items) >= MAX_LLM_ITEMS:
            break
    return items


def _llm_items(
    state: dict[str, Any],
    gate: str,
    pending_needs: list[str] | None,
    open_errors: int,
) -> list[dict[str, Any]]:
    _payload_data, allowed = _payload(state, gate, pending_needs, open_errors)
    text, _usage = llm.chat(
        [{"role": "user", "content": _prompt(state, gate, pending_needs, open_errors)}],
        temperature=0.2,
        profile="advice",
    )
    return _parse_items(text, set(allowed))


def _merge(rules: list[dict[str, Any]], generated: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """规则里的阻塞项与可执行项固定排在前面，剩余位置给模型建议，避免模型盖掉 Gate 阻塞。"""

    primary = [item for item in rules if item.get("apply") or item["level"] == "warning"]
    seen = {item["code"] for item in primary}
    return (primary + [item for item in generated if item["code"] not in seen])[:MAX_MERGED]


def advise(
    state: dict[str, Any],
    gate: str,
    pending_needs: list[str] | None = None,
    open_errors: int = 0,
    cache_key: str | None = None,
) -> dict[str, Any]:
    """返回 {gate, source, model, items}；模型不可用时回退规则建议。"""

    if gate not in {"G1", "G3", "G4"}:
        return {"gate": gate, "source": "rule", "model": None, "items": []}

    if cache_key and cache_key in _CACHE:
        return _CACHE[cache_key]

    if gate == "G1":
        rules = advise_g1(state)
    elif gate == "G3":
        rules = advise_g3(state, pending_needs)
    else:
        rules = advise_g4(state, open_errors)

    if not llm.available("advice"):
        result: dict[str, Any] = {"gate": gate, "source": "rule", "model": None, "items": rules}
    else:
        try:
            generated = _llm_items(state, gate, pending_needs, open_errors)
        except Exception:
            result = {
                "gate": gate,
                "source": "rule",
                "model": llm.model_name("advice"),
                "items": rules,
                "fallback": "llm_error",
            }
        else:
            if generated:
                result = {
                    "gate": gate,
                    "source": "llm",
                    "model": llm.model_name("advice"),
                    "items": _merge(rules, generated),
                }
            else:
                result = {
                    "gate": gate,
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
