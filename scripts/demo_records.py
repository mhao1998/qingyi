"""演示记录导出 / 恢复。

开发机导出（把当前演示数据固化进仓库）：
    py -3.11 scripts/demo_records.py export --latest 20
    → data/demo/app.db          默认最近 20 条任务及关联数据（Gate / Listing / 审核 / 证据）
    → data/demo/checkpoints.db  这些任务对应的 LangGraph 断点，支持继续执行

演示用精选任务（避免测试任务混进列表）：
    py -3.11 scripts/demo_records.py export --keep-ids "task_dcc624dcefe1,task_f2b356a1ff12"

clone 后恢复（dev.ps1 首次启动也会自动执行）：
    py -3.11 scripts/demo_records.py restore
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DEMO = DATA / "demo"
APP_DB = DATA / "app.db"
CHECKPOINTS_DB = DATA / "checkpoints.db"
DEMO_APP_DB = DEMO / "app.db"
DEMO_CHECKPOINTS_DB = DEMO / "checkpoints.db"


def _backup(source_path: Path, target_path: Path) -> None:
    """用 SQLite backup API 复制，运行中的库也能安全导出。"""

    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.exists():
        target_path.unlink()
    source = sqlite3.connect(source_path)
    target = sqlite3.connect(target_path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [
        row["name"]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row["name"] for row in conn.execute(f"PRAGMA table_info('{table}')")]


def _placeholders(values: list[str]) -> str:
    return ",".join("?" for _ in values)


def _size_mb(path: Path) -> str:
    return f"{path.stat().st_size / 1024 / 1024:.2f} MB"


def export(latest: int, keep_ids: list[str] | None = None,
           exclude_status: set[str] | None = None) -> None:
    if not APP_DB.exists():
        raise SystemExit(f"未找到 {APP_DB}，请先启动后端并生成演示数据")
    if keep_ids:
        _validate_keep_ids(keep_ids)

    _backup(APP_DB, DEMO_APP_DB)
    conn = sqlite3.connect(DEMO_APP_DB)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        if keep_ids:
            keep = list(keep_ids)
        else:
            where = ""
            params: list[object] = []
            if exclude_status:
                marks = ",".join("?" for _ in exclude_status)
                where = f"WHERE status NOT IN ({marks})"
                params.extend(sorted(exclude_status))
            params.append(latest)
            keep = [
                row["id"]
                for row in conn.execute(
                    f"SELECT id FROM listing_task {where} "
                    "ORDER BY COALESCE(updated_at, created_at) DESC LIMIT ?",
                    params,
                )
            ]
        if not keep:
            raise SystemExit("没有符合条件的任务，无法导出演示记录")
        marks = _placeholders(keep)
        for table in _tables(conn):
            if "task_id" in _columns(conn, table):
                conn.execute(f"DELETE FROM {table} WHERE task_id NOT IN ({marks})", keep)
        conn.execute(f"DELETE FROM listing_task WHERE id NOT IN ({marks})", keep)
        conn.commit()
        conn.execute("VACUUM")
        conn.commit()
        count = conn.execute("SELECT COUNT(*) AS c FROM listing_task").fetchone()["c"]
    finally:
        conn.close()
    print(f"任务快照 {DEMO_APP_DB.relative_to(ROOT)}：{count} 条任务，{_size_mb(DEMO_APP_DB)}")

    if CHECKPOINTS_DB.exists():
        _backup(CHECKPOINTS_DB, DEMO_CHECKPOINTS_DB)
        conn = sqlite3.connect(DEMO_CHECKPOINTS_DB)
        conn.row_factory = sqlite3.Row
        try:
            marks = _placeholders(keep)
            checkpoint_tables = _tables(conn)
            for table in ("checkpoints", "writes"):
                if table in checkpoint_tables and "thread_id" in _columns(conn, table):
                    conn.execute(f"DELETE FROM {table} WHERE thread_id NOT IN ({marks})", keep)
            conn.commit()
            conn.execute("VACUUM")
            conn.commit()
        finally:
            conn.close()
        print(f"断点快照 {DEMO_CHECKPOINTS_DB.relative_to(ROOT)}：{_size_mb(DEMO_CHECKPOINTS_DB)}")


def _validate_keep_ids(keep_ids: list[str]) -> None:
    source = sqlite3.connect(APP_DB)
    try:
        existing = {row[0] for row in source.execute("SELECT id FROM listing_task")}
    finally:
        source.close()
    missing = [task_id for task_id in keep_ids if task_id not in existing]
    if missing:
        raise SystemExit("任务不存在：" + ", ".join(missing))


def restore(force: bool = False) -> None:
    restored: list[str] = []
    for demo_path, target_path in ((DEMO_APP_DB, APP_DB), (DEMO_CHECKPOINTS_DB, CHECKPOINTS_DB)):
        if not demo_path.exists():
            continue
        if target_path.exists() and not force:
            continue
        for suffix in ("-wal", "-shm"):
            sidecar = Path(str(target_path) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        shutil.copy2(demo_path, target_path)
        restored.append(target_path.name)
    if restored:
        print("已恢复演示记录：" + "、".join(restored) + "（重启后端后生效）")
    else:
        print("本地已有数据库，跳过恢复；如需覆盖请加 --force")


def main() -> int:
    parser = argparse.ArgumentParser(description="导出 / 恢复演示记录")
    sub = parser.add_subparsers(dest="command", required=True)
    export_parser = sub.add_parser("export", help="把当前数据导出到 data/demo")
    export_parser.add_argument("--latest", type=int, default=20, help="保留最近 N 条任务，默认 20")
    export_parser.add_argument("--keep-ids", help="逗号分隔的任务 ID；指定后忽略 --latest")
    export_parser.add_argument("--exclude-status", help="逗号分隔的状态，例如 CANCELLED,FAILED")
    restore_parser = sub.add_parser("restore", help="从 data/demo 恢复到 data")
    restore_parser.add_argument("--force", action="store_true", help="覆盖已有数据库")
    args = parser.parse_args()

    if args.command == "export":
        keep_ids = [item.strip() for item in (args.keep_ids or "").split(",") if item.strip()]
        exclude_status = {
            item.strip().upper() for item in (args.exclude_status or "").split(",") if item.strip()
        }
        export(max(1, args.latest), keep_ids or None, exclude_status or None)
    else:
        restore(args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
