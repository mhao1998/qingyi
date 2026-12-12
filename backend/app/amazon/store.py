"""Amazon 上架包的运行记录与人工审核历史。"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from ..db import get_conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save_run(product_name: str, package: dict[str, Any]) -> dict[str, Any]:
    run_id = f"ar_{uuid.uuid4().hex[:12]}"
    created_at = _now()
    compliance = (package.get("compliance") or {}).get("status", "")
    coverage = (package.get("keyword_coverage") or {}).get("coverage", 0.0)
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO amazon_run
                (id, product_name, status, created_at, compliance_status, keyword_coverage, payload_json)
            VALUES (?, ?, 'draft', ?, ?, ?, ?)
            """,
            (
                run_id,
                product_name,
                created_at,
                compliance,
                float(coverage or 0),
                json.dumps(package, ensure_ascii=False),
            ),
        )
    return {
        "id": run_id,
        "product_name": product_name,
        "status": "draft",
        "created_at": created_at,
        "operator": None,
        "reviewed_at": None,
    }


def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, product_name, status, operator, created_at, reviewed_at,
                   compliance_status, keyword_coverage
            FROM amazon_run
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_run(run_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM amazon_run WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        return None
    data = dict(row)
    package = json.loads(data.pop("payload_json"))
    return {"run": data, "package": package}


def review_run(
    run_id: str,
    decision: str,
    operator: str,
    note: str = "",
) -> dict[str, Any] | None:
    if decision not in {"approved", "rejected"}:
        raise ValueError("decision 必须是 approved 或 rejected")
    with get_conn() as conn:
        cursor = conn.execute(
            """
            UPDATE amazon_run
            SET status = ?, operator = ?, reviewed_at = ?, review_note = ?
            WHERE id = ?
            """,
            (decision, operator, _now(), note, run_id),
        )
        if cursor.rowcount == 0:
            return None
    return get_run(run_id)
