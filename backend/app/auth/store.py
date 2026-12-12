"""账号与登录相关的存储层。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from ..db import get_conn

ROLES = ("ADMIN", "OPERATOR", "REVIEWER")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_user(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"] or row["username"],
        "role": row["role"],
        "status": row["status"],
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
    }


def get_by_username(username: str) -> dict[str, Any] | None:
    """返回含 password_hash 的原始记录，仅供登录校验使用。"""

    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM app_user WHERE username = ?",
            (username,),
        ).fetchone()
    return dict(row) if row else None


def get_by_id(user_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM app_user WHERE id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def list_users() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM app_user ORDER BY created_at ASC"
        ).fetchall()
    return [_row_to_user(row) for row in rows]


def create_user(
    *,
    username: str,
    password_hash: str,
    role: str = "OPERATOR",
    display_name: str | None = None,
) -> dict[str, Any]:
    user_id = f"user_{uuid.uuid4().hex[:10]}"
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO app_user (id, username, display_name, role, password_hash, status)
            VALUES (?, ?, ?, ?, ?, 'ACTIVE')
            """,
            (user_id, username, display_name or username, role, password_hash),
        )
    record = get_by_id(user_id)
    assert record is not None
    return _row_to_user(record)


def touch_login(user_id: str) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE app_user SET last_login_at = ? WHERE id = ?", (_now(), user_id))


def count_users() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS c FROM app_user").fetchone()
    return int(row["c"])


def public_view(user: dict[str, Any]) -> dict[str, Any]:
    """去掉敏感字段，供接口返回。"""

    return {key: value for key, value in user.items() if key != "password_hash"}
