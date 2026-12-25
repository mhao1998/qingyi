"""G2 方案建议：规则兜底 + 可选 LLM 生成，所有建议都要带可核对的依据字段。

原则：
- 规则建议永远先算一遍，作为安全网；
- 配置了模型时，让模型在给定数据内给建议，输出必须带 evidence 字段名；
- 模型输出不合法、超时或不可用时，直接回退规则建议，不影响人工确认。
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..amazon import llm

MARGIN_FLOOR = 0.2
MAX_ITEMS = 3
MAX_MERGED = 4

ALLOWED_EVIDENCE = {
    "target_price",
    "break_even_price",
    "target_margin",
    "cost_breakdown",
    "pain_points",
    "selling_point_basis",
    "secondary_points",
    "supplier_comparison",
    "moq",
}

LEVELS = {"info", "warning"}

_CACHE: dict[str, dict[str, Any]] = {}


def _quote_landed(quote: dict[str, Any]) -> float:
    return float(quote.get("price") or 0) + float(quote.get("shipping_cost") or 0)


def rule_advice(brief: dict[str, Any], comparison: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """确定性建议：毛利安全线、更低到岸成本、痛点覆盖。"""

    items: list[dict[str, Any]] = []
    margin = brief.get("target_margin")
    break_even = float(brief.get("break_even_price") or 0)
    if margin is not None and float(margin) < MARGIN_FLOOR:
        suggested = break_even / (1 - MARGIN_FLOOR) if break_even > 0 else float(brief.get("target_price") or 0)
        items.append(
            {
                "code": "margin_low",
                "level": "warning",
                "title": f"毛利率 {float(margin) * 100:.1f}%，低于 {MARGIN_FLOOR * 100:.0f}% 安全线",
                "detail": f"建议提价到约 {suggested:.2f}，或换到岸成本更低的供应商后重新折算毛利。",
                "evidence": ["target_margin", "break_even_price"],
                "apply": {"target_price": round(suggested, 2)},
            }
        )

    quotes = (comparison or {}).get("quotes") or []
    recommended = (comparison or {}).get("recommended_supplier_id")
    current = next((quote for quote in quotes if quote.get("supplier_id") == recommended), None)
    viable = sorted(
        [quote for quote in quotes if quote.get("verified") and float(quote.get("price") or 0) > 0],
        key=_quote_landed,
    )
    best = viable[0] if viable else None
    if best and best.get("supplier_id") != recommended:
        current_landed = _quote_landed(current) if current else None
        detail = (
            f"报价+运费 {_quote_landed(best):.2f}，当前采用项未标记已验证，建议核对后再切换。"
            if current_landed is None
            else f"报价+运费 {_quote_landed(best):.2f}，比当前采用低 {current_landed - _quote_landed(best):.2f}；切换后会重算成本表、MOQ 与交期。"
        )
        items.append(
            {
                "code": "supplier_better",
                "level": "info",
                "title": f"有更低的已验证到岸成本：{best.get('name') or best.get('supplier_id')}",
                "detail": detail,
                "evidence": ["supplier_comparison"],
                "apply": {"supplier_id": best.get("supplier_id")},
            }
        )

    pains = brief.get("pain_points") or []
    basis = brief.get("selling_point_basis") or []
    uncovered = [pain for pain in pains if not any(pain in line for line in basis)]
    if uncovered:
        items.append(
            {
                "code": "pain_uncovered",
                "level": "warning",
                "title": f"差评痛点「{uncovered[0]}」还没落到卖点",
                "detail": "建议在 G2 编辑方案，把对应的应对卖点补进副卖点后再确认。",
                "evidence": ["pain_points", "selling_point_basis"],
            }
        )

    if not items:
        items.append(
            {
                "code": "no_action",
                "level": "info",
                "title": "暂无调整建议",
                "detail": "毛利、供应商与卖点覆盖都在安全范围内，可直接确认方案。",
                "evidence": ["target_margin", "supplier_comparison", "selling_point_basis"],
            }
        )
    return items


def _prompt(brief: dict[str, Any], comparison: dict[str, Any] | None) -> str:
    payload = {
        "brief": {
            "target_price": brief.get("target_price"),
            "break_even_price": brief.get("break_even_price"),
            "target_margin": brief.get("target_margin"),
            "moq": brief.get("moq"),
            "cost_breakdown": brief.get("cost_breakdown"),
            "core_selling_point": brief.get("core_selling_point"),
            "secondary_points": brief.get("secondary_points"),
            "pain_points": brief.get("pain_points"),
            "selling_point_basis": brief.get("selling_point_basis"),
        },
        "supplier_comparison": comparison or {},
    }
    return (
        "你是跨境电商的上架评审助手。只根据输入 JSON 给 1-3 条可执行建议，"
        "不要编造竞品、评论或新数字；数字必须来自输入或由输入直接计算。\n"
        "输出严格 JSON：{\"items\":[{\"code\":\"...\",\"level\":\"info|warning\","
        "\"title\":\"不超过40字\",\"detail\":\"不超过120字\",\"evidence\":[\"字段名\"]}]}\n"
        "evidence 只能取：target_price, break_even_price, target_margin, cost_breakdown, "
        "pain_points, selling_point_basis, secondary_points, supplier_comparison, moq。\n"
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
        if len(items) >= MAX_ITEMS:
            break
    return items


def _llm_suggestions(brief: dict[str, Any], comparison: dict[str, Any] | None) -> list[dict[str, Any]]:
    text, _usage = llm.chat(
        [{"role": "user", "content": _prompt(brief, comparison)}],
        temperature=0.2,
        profile="advice",
    )
    return _parse_items(text)


def advise(
    brief: dict[str, Any],
    comparison: dict[str, Any] | None = None,
    cache_key: str | None = None,
) -> dict[str, Any]:
    """返回 {source, model, items}；模型不可用或输出不合法时回退规则建议。

    cache_key 一般用 task_id + brief.version，避免每次刷新页面都调一次模型。
    """

    if cache_key and cache_key in _CACHE:
        return _CACHE[cache_key]

    rules = rule_advice(brief, comparison)
    if not llm.available("advice"):
        result = {"source": "rule", "model": None, "items": rules}
    else:
        try:
            generated = _llm_suggestions(brief, comparison)
        except Exception:
            result = {
                "source": "rule",
                "model": llm.model_name("advice"),
                "items": rules,
                "fallback": "llm_error",
            }
        else:
            if generated:
                # 有可直接执行的规则建议（带 apply）时以它为准，避免模型同主题条目抢掉按钮
                actionable = [item for item in rules if item.get("apply")]
                actionable_fields = {
                    field for item in actionable for field in item.get("evidence") or []
                }
                generated = [
                    item
                    for item in generated
                    if not (set(item.get("evidence") or []) & actionable_fields)
                ]
                covered = {field for item in generated for field in item.get("evidence") or []}
                seen = {item["code"] for item in generated}
                merged = generated + [
                    item
                    for item in rules
                    if item["code"] not in seen
                    and (
                        item.get("apply")
                        or (
                            item["level"] == "warning"
                            and not (set(item.get("evidence") or []) & covered)
                        )
                    )
                ]
                result = {
                    "source": "llm",
                    "model": llm.model_name("advice"),
                    "items": merged[:MAX_MERGED],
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
