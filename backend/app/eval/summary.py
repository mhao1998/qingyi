"""评测总览：检索指标 + 任务/审核/数据统计。"""

from __future__ import annotations

from typing import Any

from ..db import get_conn
from .retrieval_eval import evaluate


def _status_counts(rows) -> dict[str, int]:
    return {row["status"]: int(row["c"]) for row in rows}


def build_summary() -> dict[str, Any]:
    with get_conn() as conn:
        task_rows = conn.execute(
            "SELECT status, COUNT(*) AS c FROM listing_task GROUP BY status"
        ).fetchall()
        gate_rows = conn.execute(
            "SELECT status, COUNT(*) AS c FROM task_gate GROUP BY status"
        ).fetchall()
        issue_rows = conn.execute(
            "SELECT level, status, COUNT(*) AS c FROM review_issue GROUP BY level, status"
        ).fetchall()
        evidence_row = conn.execute("SELECT COUNT(*) AS c FROM evidence_item").fetchone()
        revision_row = conn.execute("SELECT AVG(content_revision) AS v FROM listing_task").fetchone()
        data_counts = {
            "products": conn.execute("SELECT COUNT(*) AS c FROM product").fetchone()["c"],
            "competitors": conn.execute("SELECT COUNT(*) AS c FROM competitor").fetchone()["c"],
            "reviews": conn.execute("SELECT COUNT(*) AS c FROM review_sample").fetchone()["c"],
            "materials": conn.execute("SELECT COUNT(*) AS c FROM material_asset").fetchone()["c"],
            "suppliers": conn.execute("SELECT COUNT(*) AS c FROM supplier").fetchone()["c"],
        }

    open_errors = 0
    open_warnings = 0
    for row in issue_rows:
        if row["status"] == "OPEN" and row["level"] == "ERROR":
            open_errors += int(row["c"])
        if row["status"] == "OPEN" and row["level"] == "WARNING":
            open_warnings += int(row["c"])

    retrieval = {mode: evaluate(mode) for mode in ("weighted", "rrf", "wrrf")}
    return {
        "retrieval": retrieval,
        "tasks": {
            "total": sum(_status_counts(task_rows).values()),
            "by_status": _status_counts(task_rows),
        },
        "gates": {"by_status": _status_counts(gate_rows)},
        "review": {
            "open_errors": open_errors,
            "open_warnings": open_warnings,
            "by_level_status": [
                {"level": row["level"], "status": row["status"], "count": int(row["c"])}
                for row in issue_rows
            ],
        },
        "quality": {
            "evidence_count": int(evidence_row["c"]),
            "avg_content_revision": round(float(revision_row["v"] or 0), 2),
        },
        "data": data_counts,
    }
