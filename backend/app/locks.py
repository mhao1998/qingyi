"""任务级互斥：同一任务同一时刻只允许一个写操作在跑。

用进程内非阻塞锁而不是全局锁，是为了既防止用户连点造成状态错乱，
又不会让不同任务之间互相排队（演示时开多个任务是常态）。
多进程部署时应换成 Redis 锁，接口保持不变。
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator

from fastapi import HTTPException

_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}


class TaskBusy(HTTPException):
    def __init__(self, task_id: str, action: str) -> None:
        super().__init__(
            status_code=409,
            detail=f"任务 {task_id} 正在执行其他操作（{action}），请稍后重试",
        )


@contextmanager
def task_lock(task_id: str, action: str) -> Iterator[None]:
    with _guard:
        lock = _locks.setdefault(task_id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise TaskBusy(task_id, action)
    try:
        yield
    finally:
        lock.release()


def reset_locks() -> None:
    """测试用：清空锁表，避免用例之间互相影响。"""

    with _guard:
        _locks.clear()
