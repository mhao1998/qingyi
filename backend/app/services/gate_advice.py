"""G1 / G3 / G4 的 Gate 建议：规则生成，带可核对依据与可选 apply。"""

from __future__ import annotations

from typing import Any

MAX_ISSUES = 3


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


def advise(
    state: dict[str, Any],
    gate: str,
    pending_needs: list[str] | None = None,
    open_errors: int = 0,
) -> dict[str, Any]:
    if gate == "G1":
        items = advise_g1(state)
    elif gate == "G3":
        items = advise_g3(state, pending_needs)
    elif gate == "G4":
        items = advise_g4(state, open_errors)
    else:
        items = []
    return {"gate": gate, "source": "rule", "items": items}
