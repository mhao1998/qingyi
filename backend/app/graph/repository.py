"""父图节点使用的业务库读写。

所有函数都用短连接，避免和 LangGraph Checkpointer 的长连接混用。
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any

from ..db import get_conn


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_task(task_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM listing_task WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def update_task(task_id: str, status: str, current_node: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE listing_task SET status = ?, current_node = ?, updated_at = ? WHERE id = ?",
            (status, current_node, now_iso(), task_id),
        )


def update_task_revision(task_id: str, content_revision: int) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE listing_task SET content_revision = ?, updated_at = ? WHERE id = ?",
            (content_revision, now_iso(), task_id),
        )


def cancel_task(task_id: str) -> dict[str, Any] | None:
    """取消任务：只允许非运行中、非已完成的任务。

    已取消的任务重复调用保持幂等，直接返回当前记录。
    """

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM listing_task WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return None
        task = dict(row)
        if task["status"] == "CANCELLED":
            return task
        if task["status"] == "RUNNING":
            raise ValueError("task_running")
        if task["status"] == "COMPLETED":
            raise ValueError("task_completed")
        conn.execute(
            "UPDATE listing_task SET status = 'CANCELLED', current_node = 'CANCELLED', updated_at = ? WHERE id = ?",
            (now_iso(), task_id),
        )
        row = conn.execute("SELECT * FROM listing_task WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def delete_task_cascade(task_id: str) -> bool:
    """删除任务及其明细；按外键依赖顺序清理，避免 FK 约束失败。"""

    with get_conn() as conn:
        row = conn.execute("SELECT id, status FROM listing_task WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return False
        if row["status"] == "RUNNING":
            raise ValueError("task_running")
        conn.execute(
            "DELETE FROM claim_evidence WHERE claim_id IN (SELECT id FROM claim WHERE task_id = ?)",
            (task_id,),
        )
        for table in (
            "claim",
            "staged_change",
            "evidence_item",
            "product_brief",
            "sampling_task",
            "listing_draft",
            "material_need",
            "material_match",
            "material_review",
            "review_issue",
            "review_run",
            "compliance_report",
            "ad_snapshot",
            "metric_snapshot",
            "iteration_suggestion",
            "run_event",
            "task_gate",
            "idempotency_key",
        ):
            conn.execute(f"DELETE FROM {table} WHERE task_id = ?", (task_id,))
        conn.execute("DELETE FROM listing_task WHERE id = ?", (task_id,))
    return True


def record_event(
    task_id: str,
    node: str,
    event_type: str,
    status: str,
    input_summary: str | None = None,
    output_summary: str | None = None,
    error: str | None = None,
    duration_ms: int | None = None,
) -> None:
    """节点级事件；日志失败不影响主流程。"""

    try:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO run_event (
                    task_id, node, event_type, status, input_summary,
                    output_summary, error, duration_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (task_id, node, event_type, status, input_summary, output_summary, error, duration_ms),
            )
    except Exception:
        return


def reserve_idempotency(key: str, task_id: str, action: str) -> bool:
    """抢占幂等键；返回 True 表示本次可以执行。"""

    try:
        with get_conn() as conn:
            conn.execute(
                "INSERT INTO idempotency_key (key, task_id, action) VALUES (?, ?, ?)",
                (key, task_id, action),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def release_idempotency(key: str) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM idempotency_key WHERE key = ?", (key,))


def record_event_once(
    key: str,
    task_id: str,
    node: str,
    event_type: str,
    status: str,
    output_summary: str | None = None,
) -> None:
    """Gate 节点恢复时会重跑，用幂等键避免重复事件。"""

    if reserve_idempotency(key, task_id, event_type):
        record_event(task_id, node, event_type, status, output_summary=output_summary)


def upsert_gate(
    task_id: str,
    gate_code: str,
    status: str,
    payload: dict | None = None,
    approved_by: str | None = None,
) -> None:
    approved_at = now_iso() if status != "WAITING" else None
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO task_gate (
                task_id, gate_code, status, resume_payload_json, approved_by, approved_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id, gate_code) DO UPDATE SET
                status = excluded.status,
                resume_payload_json = excluded.resume_payload_json,
                approved_by = excluded.approved_by,
                approved_at = excluded.approved_at
            """,
            (
                task_id,
                gate_code,
                status,
                json.dumps(payload or {}, ensure_ascii=False),
                approved_by,
                approved_at,
            ),
        )


def get_waiting_gate(task_id: str) -> str | None:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT gate_code FROM task_gate
            WHERE task_id = ? AND status = 'WAITING'
            ORDER BY id DESC LIMIT 1
            """,
            (task_id,),
        ).fetchone()
    return row["gate_code"] if row else None


def get_gate(task_id: str, gate_code: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM task_gate WHERE task_id = ? AND gate_code = ?",
            (task_id, gate_code),
        ).fetchone()
    return dict(row) if row else None


def has_current_final_approval(task_id: str, revision: int, review_run_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT g.resume_payload_json,
                   julianday(g.approved_at) >= julianday(r.created_at) AS legacy_approval
            FROM task_gate g
            JOIN review_run r ON r.task_id = g.task_id
            WHERE g.task_id = ? AND g.gate_code = 'G4'
              AND g.status IN ('APPROVED', 'IGNORED', 'MODIFIED')
              AND r.id = ? AND r.content_revision = ?
            """,
            (task_id, review_run_id, revision),
        ).fetchone()
    if row is None:
        return False
    approved_revision = json.loads(row["resume_payload_json"]).get("content_revision")
    if approved_revision is None:
        # Older decisions recorded an approval timestamp but no revision.
        return bool(row["legacy_approval"])
    return approved_revision == revision


def get_products() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM product ORDER BY id").fetchall()
    return [dict(row) for row in rows]


def get_product(product_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM product WHERE id = ?", (product_id,)).fetchone()
    return dict(row) if row else None


def get_competitors(product_id: str) -> list[dict[str, Any]]:
    """返回竞品及其最新快照。"""

    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT c.*, cs.price, cs.rating, cs.review_count, cs.bsr,
                   cs.bullets_json, cs.snapshot_date, cs.source AS snapshot_source
            FROM competitor c
            LEFT JOIN competitor_snapshot cs
              ON cs.competitor_id = c.id
             AND cs.snapshot_date = (
                 SELECT MAX(snapshot_date) FROM competitor_snapshot WHERE competitor_id = c.id
             )
            WHERE c.product_id = ?
            ORDER BY c.id
            """,
            (product_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_reviews_for_product(product_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT r.*, c.asin, c.brand
            FROM review_sample r
            JOIN competitor c ON c.id = r.competitor_id
            WHERE c.product_id = ?
            ORDER BY r.id
            """,
            (product_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_supplier_quotes_all() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT s.id AS supplier_id, s.name, s.verified, s.trust_score,
                   q.product_name, q.price, q.currency, q.moq,
                   q.lead_time_days, q.shipping_cost
            FROM supplier s
            JOIN supplier_quote q ON q.supplier_id = s.id
            ORDER BY q.price + q.shipping_cost ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def get_compliance_rules(platform: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM compliance_rule WHERE platform = ? ORDER BY id",
            (platform,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_compliance_rules(platform: str | None = None) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if platform:
            rows = conn.execute(
                "SELECT * FROM compliance_rule WHERE platform = ? ORDER BY id",
                (platform,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM compliance_rule ORDER BY platform, id").fetchall()
    return [dict(row) for row in rows]


def get_keywords(product_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT * FROM keyword_snapshot
            WHERE product_id = ?
            ORDER BY search_volume DESC
            """,
            (product_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_product_facts(product_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM product_fact WHERE product_id = ? ORDER BY id",
            (product_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_materials() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM material_asset ORDER BY id").fetchall()
    return [dict(row) for row in rows]


# Listing 图片清单：主图 → 场景 → 卖点 → 细节 → 其余，顺序即上架顺序
IMAGE_NEED_ORDER = {"need_hero": 0, "need_scene": 1, "need_spec": 2, "need_detail": 3}
IMAGE_ASSET_TYPES = (
    "IMAGE_WHITE_BG",
    "IMAGE_SCENE",
    "IMAGE_SPEC",
    "IMAGE_DETAIL",
    "GENERATED_IMAGE",
)


def list_task_images(task_id: str) -> list[dict[str, Any]]:
    """任务实际可上架的图片清单。

    只取图片类素材（排除视频），按 need 的角色排序；同一 need 多次匹配时取最新一条。
    """

    marks = ",".join("?" * len(IMAGE_ASSET_TYPES))
    with get_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT m.need_id, m.material_id, m.status, m.rerank_score,
                   a.asset_type, a.object_key, a.width, a.height
            FROM material_match m
            JOIN material_asset a ON a.id = m.material_id
            WHERE m.task_id = ? AND a.asset_type IN ({marks})
            """,
            (task_id, *IMAGE_ASSET_TYPES),
        ).fetchall()

    seen: dict[str, dict[str, Any]] = {}
    for row in rows:
        need_id = str(row["need_id"])
        if need_id in seen:
            continue
        seen[need_id] = {
            "need_id": need_id,
            "asset_id": row["material_id"],
            "asset_type": row["asset_type"],
            "width": row["width"],
            "height": row["height"],
            "object_key": row["object_key"],
            "status": row["status"],
            "role": {
                "need_hero": "主图",
                "need_scene": "场景图",
                "need_spec": "卖点图",
                "need_detail": "细节图",
            }.get(need_id, need_id),
        }

    def sort_key(image: dict[str, Any]) -> tuple[int, str]:
        return (IMAGE_NEED_ORDER.get(image["need_id"], 9), image["need_id"])

    return sorted(seen.values(), key=sort_key)


def get_material_asset(asset_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM material_asset WHERE id = ?", (asset_id,)).fetchone()
    return dict(row) if row else None


def update_material_index(asset_id: str, index_status: str, tags: list[str] | None = None) -> None:
    with get_conn() as conn:
        if tags is None:
            conn.execute(
                "UPDATE material_asset SET index_status = ? WHERE id = ?",
                (index_status, asset_id),
            )
        else:
            conn.execute(
                "UPDATE material_asset SET index_status = ?, tags_json = ? WHERE id = ?",
                (index_status, json.dumps(tags, ensure_ascii=False), asset_id),
            )


def create_media_task(task_id: str, asset_id: str, input_mode: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO media_process_task (id, asset_id, status, current_step, input_mode)
            VALUES (?, ?, 'PENDING', 'PREPARE_VIDEO', ?)
            ON CONFLICT(id) DO UPDATE SET
                asset_id = excluded.asset_id,
                input_mode = excluded.input_mode
            """,
            (task_id, asset_id, input_mode),
        )


def get_media_task(task_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM media_process_task WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def list_media_steps(task_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM media_process_step WHERE task_id = ? ORDER BY step_order",
            (task_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def upsert_media_step(
    task_id: str,
    step_code: str,
    step_order: int,
    status: str,
    artifact: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO media_process_step (
                task_id, step_code, step_order, status, artifact_json, error,
                started_at, finished_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id, step_code) DO UPDATE SET
                status = excluded.status,
                artifact_json = excluded.artifact_json,
                error = excluded.error,
                started_at = COALESCE(media_process_step.started_at, excluded.started_at),
                finished_at = excluded.finished_at
            """,
            (
                task_id,
                step_code,
                step_order,
                status,
                json.dumps(artifact or {}, ensure_ascii=False),
                error,
                now_iso() if status == "RUNNING" else None,
                now_iso() if status in ("COMPLETED", "FAILED") else None,
            ),
        )


def update_media_task(
    task_id: str,
    status: str,
    current_step: str | None = None,
    finished: bool = False,
    input_mode: str | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE media_process_task
            SET status = ?, current_step = COALESCE(?, current_step),
                input_mode = COALESCE(?, input_mode),
                finished_at = CASE WHEN ? THEN ? ELSE finished_at END
            WHERE id = ?
            """,
            (status, current_step, input_mode, 1 if finished else 0, now_iso(), task_id),
        )


def upsert_evidence(task_id: str, evidence: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO evidence_item (
                id, task_id, evidence_type, source_type, source_url,
                snapshot_date, locator, quote, confidence, version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                evidence_type = excluded.evidence_type,
                source_type = excluded.source_type,
                source_url = excluded.source_url,
                snapshot_date = excluded.snapshot_date,
                locator = excluded.locator,
                quote = excluded.quote,
                confidence = excluded.confidence,
                version = excluded.version
            """,
            (
                evidence["evidence_id"],
                task_id,
                evidence["evidence_type"],
                evidence["source_type"],
                evidence.get("source_url"),
                evidence.get("snapshot_date"),
                evidence.get("locator"),
                evidence["quote"],
                evidence.get("confidence", 1.0),
                evidence.get("version", 1),
            ),
        )


def upsert_listing_draft(draft: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO listing_draft (
                id, task_id, content_revision, platform, locale, draft_json, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                draft_json = excluded.draft_json,
                status = excluded.status
            """,
            (
                draft["draft_id"],
                draft["task_id"],
                draft["content_revision"],
                draft["platform"],
                draft["locale"],
                json.dumps(draft, ensure_ascii=False),
                draft.get("status", "DRAFT"),
            ),
        )


def upsert_material_need(need: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO material_need (
                id, task_id, content_revision, need_id, excerpt, query, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                excerpt = excluded.excerpt,
                query = excluded.query,
                status = excluded.status
            """,
            (
                need["id"],
                need["task_id"],
                need["content_revision"],
                need["need_id"],
                need["excerpt"],
                need["query"],
                need.get("status", "PENDING"),
            ),
        )


def upsert_material_asset(asset: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO material_asset (
                id, product_id, asset_type, object_key, width, height,
                duration_ms, tags_json, index_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                asset_type = excluded.asset_type,
                object_key = excluded.object_key,
                width = excluded.width,
                height = excluded.height,
                duration_ms = excluded.duration_ms,
                tags_json = excluded.tags_json,
                index_status = excluded.index_status
            """,
            (
                asset["id"],
                asset.get("product_id"),
                asset["asset_type"],
                asset["object_key"],
                asset.get("width"),
                asset.get("height"),
                asset.get("duration_ms"),
                json.dumps(asset.get("tags", []), ensure_ascii=False),
                asset.get("index_status", "PENDING"),
            ),
        )


def upsert_media_task(task_id: str, status: str, input_mode: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO media_process_task (id, status, input_mode)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                status = excluded.status,
                input_mode = excluded.input_mode
            """,
            (task_id, status, input_mode),
        )


def insert_material_match(match: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO material_match (
                id, task_id, need_id, asset_type, material_id,
                rerank_score, status, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                asset_type = excluded.asset_type,
                material_id = excluded.material_id,
                rerank_score = excluded.rerank_score,
                status = excluded.status,
                payload_json = excluded.payload_json
            """,
            (
                match["id"],
                match["task_id"],
                match["need_id"],
                match["asset_type"],
                match.get("material_id"),
                match.get("rerank_score"),
                match.get("status", "MATCHED"),
                json.dumps(match, ensure_ascii=False),
            ),
        )


def list_material_needs(task_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM material_need WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_material_matches(task_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM material_match WHERE task_id = ? ORDER BY need_id",
            (task_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def list_material_reviews(task_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM material_review WHERE task_id = ? ORDER BY need_id",
            (task_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def upsert_material_review(review: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO material_review (
                id, task_id, need_id, material_id, status, reviewer, note, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(task_id, need_id) DO UPDATE SET
                material_id = excluded.material_id,
                status = excluded.status,
                reviewer = excluded.reviewer,
                note = excluded.note,
                updated_at = excluded.updated_at
            """,
            (
                review["id"],
                review["task_id"],
                review["need_id"],
                review.get("material_id"),
                review["status"],
                review.get("reviewer") or "operator",
                review.get("note"),
                now_iso(),
            ),
        )


def delete_material_review(task_id: str, need_id: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM material_review WHERE task_id = ? AND need_id = ?",
            (task_id, need_id),
        )


def count_open_error_issues(task_id: str, review_run_id: str | None = None) -> int:
    query = "SELECT COUNT(*) AS c FROM review_issue WHERE task_id = ? AND level = 'ERROR' AND status = 'OPEN'"
    params = (task_id,)
    if review_run_id is not None:
        query += " AND review_run_id = ?"
        params = (task_id, review_run_id)
    with get_conn() as conn:
        row = conn.execute(query, params).fetchone()
    return int(row["c"]) if row else 0


def list_review_issues(task_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM review_issue WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_evidence_for_task(task_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM evidence_item WHERE task_id = ? ORDER BY id",
            (task_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def upsert_compliance_report(
    report_id: str,
    task_id: str,
    content_revision: int,
    report: dict[str, Any],
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO compliance_report (id, task_id, content_revision, report_json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET report_json = excluded.report_json
            """,
            (report_id, task_id, content_revision, json.dumps(report, ensure_ascii=False)),
        )


def upsert_review_run(run_id: str, task_id: str, content_revision: int, status: str) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO review_run (id, task_id, content_revision, status)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET status = excluded.status
            """,
            (run_id, task_id, content_revision, status),
        )


def upsert_review_issue(issue: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO review_issue (
                id, review_run_id, task_id, issue_type, level, target_field,
                target_need_id, responsible_node, message, suggestion,
                evidence_json, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                level = excluded.level,
                message = excluded.message,
                suggestion = excluded.suggestion,
                status = excluded.status
            """,
            (
                issue["issue_id"],
                issue["review_run_id"],
                issue["task_id"],
                issue["issue_type"],
                issue["level"],
                issue["target_field"],
                issue.get("target_need_id"),
                issue["responsible_node"],
                issue["message"],
                issue.get("suggestion"),
                json.dumps(issue.get("evidence_ids", []), ensure_ascii=False),
                issue.get("status", "OPEN"),
            ),
        )


def list_events(task_id: str, limit: int = 100) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 500))
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM run_event WHERE task_id = ? ORDER BY id DESC LIMIT ?",
            (task_id, limit),
        ).fetchall()
    return [dict(row) for row in rows]


def record_brief_history(
    task_id: str,
    version: int,
    before: dict[str, Any],
    after: dict[str, Any],
    changed_fields: list[str],
    operator: str,
    reason: str,
) -> None:
    """记录方案编辑前后快照；失败不影响主流程。"""

    try:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO product_brief_history (
                    task_id, version, before_json, after_json,
                    changed_fields_json, operator, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    version,
                    json.dumps(before, ensure_ascii=False),
                    json.dumps(after, ensure_ascii=False),
                    json.dumps(changed_fields, ensure_ascii=False),
                    operator,
                    reason,
                ),
            )
    except Exception:
        return


def list_brief_history(task_id: str, limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(limit, 100))
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM product_brief_history WHERE task_id = ? ORDER BY id DESC LIMIT ?",
            (task_id, limit),
        ).fetchall()
    history: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["before"] = json.loads(item.pop("before_json") or "{}")
        item["after"] = json.loads(item.pop("after_json") or "{}")
        item["changed_fields"] = json.loads(item.pop("changed_fields_json") or "[]")
        history.append(item)
    return history
