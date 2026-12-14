"""线上监控轻量版：任务侧统计 + MCP 审计指标（P95 / 错误率 / 调用量）+ bad case 回流。

MCP 指标来自中台内部接口 `/api/internal/audit-metrics`，使用 X-Internal-Token；
中台不可用时只返回任务侧数据，并把 mcp.available 置为 false。
"""

from __future__ import annotations

import csv
import io
import json
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

from ..config import settings
from ..db import get_conn


def _mcp_base_url() -> str:
    base = settings.mcp_platform_url.rstrip("/")
    return base[: -len("/mcp")] if base.endswith("/mcp") else base


def mcp_audit_metrics(days: int = 7) -> dict[str, Any]:
    url = f"{_mcp_base_url()}/api/internal/audit-metrics?days={days}"
    request = urllib.request.Request(url, headers={"X-Internal-Token": settings.mcp_admin_internal_token})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = json.loads(response.read() or b"{}")
            payload["available"] = True
            return payload
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}: {exc}"}


def _status_counts(rows) -> dict[str, int]:
    return {row["status"]: int(row["c"]) for row in rows}


def task_metrics(days: int = 7) -> dict[str, Any]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
    with get_conn() as conn:
        task_rows = conn.execute("SELECT status, COUNT(*) AS c FROM listing_task GROUP BY status").fetchall()
        recent = conn.execute(
            "SELECT COUNT(*) AS c FROM listing_task WHERE created_at >= ?", (cutoff,)
        ).fetchone()["c"]
        daily_rows = conn.execute(
            "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS c FROM listing_task "
            "WHERE created_at >= ? GROUP BY day ORDER BY day",
            (cutoff,),
        ).fetchall()
        gate_rows = conn.execute("SELECT status, COUNT(*) AS c FROM task_gate GROUP BY status").fetchall()
        review_row = conn.execute(
            "SELECT COUNT(*) AS c FROM review_issue WHERE status = 'OPEN'"
        ).fetchone()
    by_status = _status_counts(task_rows)
    total = sum(by_status.values())
    completed = by_status.get("COMPLETED", 0)
    failed = by_status.get("FAILED", 0)
    return {
        "tasks": {
            "total": total,
            "by_status": by_status,
            "completion_rate": round(completed / total, 4) if total else 0.0,
            "failure_rate": round(failed / total, 4) if total else 0.0,
            "created_in_window": int(recent),
            "daily_created": [{"date": row["day"], "count": int(row["c"])} for row in daily_rows],
        },
        "gates": {"by_status": _status_counts(gate_rows)},
        "review": {"open_issues": int(review_row["c"])},
    }


def build_online_summary(days: int = 7) -> dict[str, Any]:
    window = max(1, min(days, 30))
    tasks = task_metrics(window)
    return {
        "window_days": window,
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tasks": tasks["tasks"],
        "gates": tasks["gates"],
        "review": tasks["review"],
        "mcp": mcp_audit_metrics(window),
    }


def bad_cases(limit: int = 50) -> list[dict[str, Any]]:
    """人工改写、失败任务、未处理审核问题 → 候选评测样本。"""

    items: list[dict[str, Any]] = []
    with get_conn() as conn:
        revisions = conn.execute(
            "SELECT id, product_name, content_revision, updated_at FROM listing_task "
            "WHERE content_revision > 0 ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        failures = conn.execute(
            "SELECT id, product_name, current_node, updated_at FROM listing_task "
            "WHERE status = 'FAILED' ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        warnings = conn.execute(
            "SELECT i.task_id, i.message, i.created_at, t.product_name FROM review_issue i "
            "LEFT JOIN listing_task t ON t.id = i.task_id "
            "WHERE i.status = 'OPEN' ORDER BY i.created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()

    for row in revisions:
        items.append(
            {
                "candidate_type": "REVISION",
                "task_id": row["id"],
                "product_name": row["product_name"] or "",
                "reason": f"人工改写 {int(row['content_revision'])} 次",
                "detail": "可回流为生成侧评测样本，对比改写前后差异",
                "occurred_at": row["updated_at"],
            }
        )
    for row in failures:
        items.append(
            {
                "candidate_type": "FAILED_TASK",
                "task_id": row["id"],
                "product_name": row["product_name"] or "",
                "reason": f"任务失败于 {row['current_node'] or '未知节点'}",
                "detail": "补充进回归集，避免同类失败重发",
                "occurred_at": row["updated_at"],
            }
        )
    for row in warnings:
        items.append(
            {
                "candidate_type": "OPEN_ISSUE",
                "task_id": row["task_id"] or "",
                "product_name": row["product_name"] or "",
                "reason": row["message"] or "未处理审核问题",
                "detail": "确认是否误报；误报样本可用于校准审核规则",
                "occurred_at": row["created_at"],
            }
        )

    seen: set[tuple[str, str, str]] = set()
    unique: list[dict[str, Any]] = []
    for item in sorted(items, key=lambda row: row["occurred_at"] or "", reverse=True):
        key = (item["candidate_type"], item["task_id"], item["reason"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique[:limit]


def bad_cases_csv(rows: list[dict[str, Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["candidate_type", "task_id", "product_name", "reason", "detail", "occurred_at"])
    for row in rows:
        writer.writerow(
            [
                row["candidate_type"],
                row["task_id"],
                row["product_name"],
                row["reason"],
                row["detail"],
                row["occurred_at"],
            ]
        )
    # BOM 便于 Excel 直接打开中文
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")
