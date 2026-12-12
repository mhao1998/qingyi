"""任务级互斥：单机用进程内锁，多实例用 Redis SET NX PX。

默认 memory，不依赖任何外部服务；多实例部署时设置 YF_LOCK_BACKEND=redis。
Redis 锁带 TTL，进程崩溃后会自动过期，避免死锁。
"""

from __future__ import annotations

import threading
import uuid
from contextlib import contextmanager
from typing import Iterator, Protocol

from fastapi import HTTPException

from .config import settings


class TaskBusy(HTTPException):
    def __init__(self, task_id: str, action: str) -> None:
        super().__init__(
            status_code=409,
            detail=f"任务 {task_id} 正在执行其他操作（{action}），请稍后重试",
        )


class LockBackend(Protocol):
    """任务锁后端：acquire 成功返回 token，失败返回 None。"""

    def acquire(self, key: str, ttl_seconds: float) -> str | None: ...

    def release(self, key: str, token: str) -> None: ...


class MemoryLockBackend:
    """单机实现：非阻塞 Lock，够用于本地与测试。"""

    def __init__(self) -> None:
        self._guard = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._tokens: dict[str, str] = {}

    def acquire(self, key: str, ttl_seconds: float) -> str | None:
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        if not lock.acquire(blocking=False):
            return None
        token = uuid.uuid4().hex
        with self._guard:
            self._tokens[key] = token
        return token

    def release(self, key: str, token: str) -> None:
        with self._guard:
            if self._tokens.get(key) != token:
                return
            self._tokens.pop(key, None)
            lock = self._locks.get(key)
        if lock is not None and lock.locked():
            lock.release()

    def reset(self) -> None:
        with self._guard:
            self._locks.clear()
            self._tokens.clear()


class RedisLockBackend:
    """多实例实现：SET key token NX PX ttl，释放时用 Lua 校验 token 再删。"""

    _UNLOCK_SCRIPT = (
        "if redis.call('get', KEYS[1]) == ARGV[1] "
        "then return redis.call('del', KEYS[1]) else return 0 end"
    )

    def __init__(self, url: str, prefix: str = "yf:lock:") -> None:
        import redis

        self._url = url
        self._prefix = prefix
        self._client = redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)

    def acquire(self, key: str, ttl_seconds: float) -> str | None:
        token = uuid.uuid4().hex
        try:
            acquired = self._client.set(
                self._prefix + key,
                token,
                nx=True,
                px=max(1, int(ttl_seconds * 1000)),
            )
        except Exception as exc:  # Redis 不可用时给出明确错误，而不是静默降级
            raise RuntimeError(f"Redis 锁不可用（{self._url}）：{exc}") from exc
        return token if acquired else None

    def release(self, key: str, token: str) -> None:
        try:
            self._client.eval(self._UNLOCK_SCRIPT, 1, self._prefix + key, token)
        except Exception:
            # 释放失败不影响主流程，锁会在 TTL 后自动过期
            pass


_backend: LockBackend | None = None
_backend_guard = threading.Lock()


def get_lock_backend() -> LockBackend:
    """按配置懒加载锁后端，避免单机环境强依赖 Redis。"""

    global _backend
    with _backend_guard:
        if _backend is None:
            if settings.lock_backend == "redis":
                _backend = RedisLockBackend(settings.redis_url)
            else:
                _backend = MemoryLockBackend()
        return _backend


@contextmanager
def task_lock(task_id: str, action: str) -> Iterator[None]:
    backend = get_lock_backend()
    key = f"task:{task_id}"
    token = backend.acquire(key, settings.task_lock_ttl_seconds)
    if token is None:
        raise TaskBusy(task_id, action)
    try:
        yield
    finally:
        backend.release(key, token)


def reset_locks() -> None:
    """测试用：清空内存锁并让后端按最新配置重建；Redis 锁靠 TTL 过期。"""

    global _backend
    with _backend_guard:
        if isinstance(_backend, MemoryLockBackend):
            _backend.reset()
        _backend = None
