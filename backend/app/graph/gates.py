"""4 个业务 Gate 的恢复校验与状态更新。

Gate 节点内部统一用 ``interrupt`` 挂起；恢复时 LangGraph 会从头重跑该节点，
所以这里只做只读校验和幂等写库，不在这里创建外部写操作。
"""

from __future__ import annotations

from typing import Any, Literal

from langgraph.types import interrupt

from ..domain.schemas import GateResumePayload
from . import repository as repo
from .state import ListingTaskState

GATE_SEQUENCE: tuple[str, ...] = ("G1", "G2", "G3", "G4")


def current_review_run_id(state: ListingTaskState) -> str | None:
    report = state.get("compliance_report") or {}
    revision = state.get("content_revision")
    if state.get("review_status") == "STALE" or report.get("stale"):
        return None
    if revision is None or report.get("content_revision") != revision:
        return None
    return report.get("review_run_id")


def validate_gate_resume(
    gate_code: str,
    payload: GateResumePayload,
    state: ListingTaskState,
) -> None:
    """在真正恢复图之前做业务校验，避免把非法 ID 带进状态。"""

    if payload.gate_code != gate_code:
        raise ValueError(f"Gate 不匹配：请求 {gate_code}，载荷 {payload.gate_code}")

    if gate_code == "G1" and payload.action == "APPROVE":
        candidates = state.get("opportunity_candidates", [])
        ids = {item.get("opportunity_id") for item in candidates}
        opportunity_id = payload.payload.get("opportunity_id")
        if opportunity_id not in ids:
            raise ValueError("opportunity_id 不属于本轮候选")

    if gate_code == "G2" and payload.action == "APPROVE":
        brief = state.get("product_brief") or {}
        if payload.payload.get("brief_id") != brief.get("brief_id"):
            raise ValueError("brief_id 与当前产品方案不一致")

    if gate_code == "G3" and payload.action == "APPROVE":
        if payload.payload.get("material_task_id") != state.get("material_task_id"):
            raise ValueError("material_task_id 与当前素材任务不一致")
        reviews = {row["need_id"]: row.get("status") for row in repo.list_material_reviews(state["task_id"])}
        need_ids = [item.get("need_id") for item in state.get("material_matches") or [] if item.get("need_id")]
        pending = [need_id for need_id in need_ids if reviews.get(need_id) != "APPROVED"]
        if pending:
            raise ValueError(f"存在未确认合格的素材 need，请先在素材库确认：{', '.join(pending)}")

    if gate_code == "G4" and payload.action != "REJECT":
        run_id = current_review_run_id(state)
        if not run_id:
            raise ValueError("当前 Listing 版本需要重新审核")
        requested_revision = payload.payload.get("content_revision")
        if requested_revision is not None and requested_revision != state.get("content_revision"):
            raise ValueError("Listing 版本已更新，请刷新后重新确认")
        if payload.action == "APPROVE" and repo.count_open_error_issues(state["task_id"], run_id) > 0:
            raise ValueError("存在未解决的 ERROR 审核问题，不能批准")

    if gate_code != "G4" and payload.action == "IGNORE":
        raise ValueError("只有 G4 内容审核允许知情忽略")

    if gate_code == "G4" and payload.action == "IGNORE" and not payload.reason.strip():
        raise ValueError("知情忽略必须填写理由")


def execute_gate(
    state: ListingTaskState,
    gate_code: str,
    message: str,
) -> dict[str, Any]:
    """挂起等待人工确认，恢复后校验并更新 Gate 状态。"""

    task_id = state["task_id"]
    node_name = f"gate_{gate_code.lower()}"
    event_key = f"{task_id}:{gate_code}"
    if gate_code == "G4":
        event_key += f":r{state.get('content_revision')}"

    # 先落 WAITING；恢复时节点会重跑，upsert 保证不重复。
    repo.upsert_gate(task_id, gate_code, "WAITING")
    repo.record_event_once(
        f"{event_key}:WAITING",
        task_id,
        node_name,
        "GATE_WAITING",
        "WAITING",
        output_summary=message,
    )

    # 首次执行在这里暂停；恢复时返回前端提交的 payload。
    resume_value = interrupt({"gate_code": gate_code, "message": message})
    payload = GateResumePayload.model_validate(resume_value)
    validate_gate_resume(gate_code, payload, state)

    if payload.action == "APPROVE":
        gate_status = "APPROVED"
    elif payload.action == "REJECT":
        gate_status = "REJECTED"
    elif payload.action == "IGNORE":
        gate_status = "IGNORED"
    else:
        gate_status = "MODIFIED"

    recorded_payload = payload.model_dump(mode="json")
    if gate_code == "G4":
        recorded_payload["content_revision"] = state.get("content_revision")
    repo.upsert_gate(
        task_id,
        gate_code,
        gate_status,
        payload=recorded_payload,
        approved_by=payload.operator,
    )
    repo.record_event_once(
        f"{event_key}:RESUME:{gate_status}",
        task_id,
        node_name,
        "GATE_RESUMED",
        gate_status,
        output_summary=payload.reason or payload.action,
    )

    update: dict[str, Any] = {
        "gate_status": gate_status,
        "last_gate": gate_code,
        "status": "RUNNING",
    }

    if gate_code == "G1":
        candidates = state.get("opportunity_candidates", [])
        selected_id = payload.payload.get("opportunity_id")
        selected = next(
            (item for item in candidates if item.get("opportunity_id") == selected_id),
            candidates[0] if candidates else None,
        )
        update["selected_opportunity"] = selected
        update["product_id"] = (selected or {}).get("product_id")

    if payload.action == "REJECT":
        update["status"] = "REJECTED"
        update["error_summary"] = payload.reason or f"{gate_code} rejected"

    return update


def route_after_gate(state: ListingTaskState) -> Literal["continue", "end"]:
    """REJECT / FAILED 直接结束，其余继续。"""

    if state.get("status") in ("REJECTED", "FAILED"):
        return "end"
    return "continue"


def route_after_listing(state: ListingTaskState) -> Literal["continue", "end"]:
    """Listing lint 有 ERROR 时停下，等待人工修正，不进入素材与审核。"""

    draft = state.get("listing_draft") or {}
    if state.get("status") == "FAILED" or draft.get("status") == "LINT_FAILED":
        return "end"
    return "continue"
