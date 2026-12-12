"""SQLite 连接与初始化。"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .config import settings


def connect() -> sqlite3.Connection:
    """创建连接并设置 WAL / 外键。"""

    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.database_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_conn():
    """请求级连接：成功提交，异常回滚，最终关闭。"""

    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """执行 schema.sql；所有建表语句都是 IF NOT EXISTS。"""

    schema_path = Path(__file__).with_name("schema.sql")
    sql = schema_path.read_text(encoding="utf-8")
    conn = connect()
    try:
        conn.executescript(sql)
        # Existing demo databases predate candidate-backed tasks.
        try:
            conn.execute("ALTER TABLE listing_task ADD COLUMN candidate_json TEXT")
        except sqlite3.OperationalError:
            pass
        # 旧库没有数据来源标记，默认按手工任务处理，行为与之前一致。
        try:
            conn.execute("ALTER TABLE listing_task ADD COLUMN data_source TEXT NOT NULL DEFAULT 'MANUAL'")
        except sqlite3.OperationalError:
            pass
        conn.commit()
    finally:
        conn.close()


def table_count() -> int:
    """返回业务表数量，用于健康检查。"""

    conn = connect()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS c FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchone()
        return int(row["c"])
    finally:
        conn.close()
