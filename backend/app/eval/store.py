"""评测结果落库：沿用 schema 里的 eval_case / eval_result 两张表。

用途：保留历史运行，支持「这次比上次好还是差」的对比；不写业务任务表。
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ..db import get_conn


def _run_id(dataset: str, variant: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{dataset}:{variant}:{stamp}"


def save_run(dataset: str, variant: str, rows: list[dict[str, Any]]) -> str:
    """rows: [{id, name, query, expected, scenario, passed, metrics}]，同一样本写入 eval_case 并追加一次结果。"""

    run_id = _run_id(dataset, variant)
    with get_conn() as conn:
        for row in rows:
            case_id = f"{dataset}:{row['id']}"
            conn.execute(
                "INSERT INTO eval_case (id, name, platform, category, input_json, expected_json, tags_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET input_json=excluded.input_json, "
                "expected_json=excluded.expected_json, tags_json=excluded.tags_json",
                (
                    case_id,
                    row.get("name") or row.get("query") or row["id"],
                    row.get("platform") or "",
                    dataset,
                    json.dumps({"query": row.get("query", "")}, ensure_ascii=False),
                    json.dumps(row.get("expected", []), ensure_ascii=False),
                    json.dumps({"scenario": row.get("scenario", ""), "goal": row.get("goal", "")}, ensure_ascii=False),
                ),
            )
            conn.execute(
                "INSERT INTO eval_result (case_id, run_id, passed, metrics_json) VALUES (?, ?, ?, ?)",
                (
                    case_id,
                    run_id,
                    1 if row.get("passed") else 0,
                    json.dumps(row.get("metrics") or {}, ensure_ascii=False),
                ),
            )
        conn.commit()
    return run_id


def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    """按 run_id 聚合：样本数、通过数、通过率、开始时间。"""

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT run_id, COUNT(*) AS cases, SUM(passed) AS passed, "
            "MIN(created_at) AS started_at, MAX(created_at) AS finished_at "
            "FROM eval_result GROUP BY run_id ORDER BY MAX(id) DESC LIMIT ?",
            (max(1, min(limit, 100)),),
        ).fetchall()

    runs: list[dict[str, Any]] = []
    for row in rows:
        cases = int(row["cases"] or 0)
        passed = int(row["passed"] or 0)
        dataset, _, variant = (row["run_id"].split(":") + ["", ""])[:3]
        runs.append(
            {
                "run_id": row["run_id"],
                "dataset": dataset,
                "variant": variant,
                "cases": cases,
                "passed": passed,
                "pass_rate": round(passed / cases, 4) if cases else 0.0,
                "started_at": row["started_at"],
                "finished_at": row["finished_at"],
            }
        )
    return runs


def latest_run(dataset: str) -> dict[str, Any] | None:
    runs = list_runs(50)
    return next((run for run in runs if run["dataset"] == dataset), None)
