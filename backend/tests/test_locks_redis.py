"""任务锁后端：内存互斥与 Redis 多实例互斥。"""

from __future__ import annotations

import time
import unittest
import uuid

from app.config import settings
from app.locks import MemoryLockBackend, RedisLockBackend, TaskBusy, reset_locks, task_lock


class MemoryLockBackendTest(unittest.TestCase):
    def test_lock_is_exclusive_and_release_checks_token(self) -> None:
        backend = MemoryLockBackend()

        token = backend.acquire("task:demo", 30)

        self.assertIsNotNone(token)
        self.assertIsNone(backend.acquire("task:demo", 30))
        backend.release("task:demo", "wrong-token")
        self.assertIsNone(backend.acquire("task:demo", 30), "错误 token 不应释放锁")
        backend.release("task:demo", token or "")
        self.assertIsNotNone(backend.acquire("task:demo", 30))


class TaskLockConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self.original = (
            settings.lock_backend,
            settings.redis_url,
            settings.task_lock_ttl_seconds,
        )
        settings.lock_backend = "memory"
        reset_locks()

    def tearDown(self) -> None:
        (
            settings.lock_backend,
            settings.redis_url,
            settings.task_lock_ttl_seconds,
        ) = self.original
        reset_locks()

    def test_task_lock_raises_busy_for_same_task(self) -> None:
        with task_lock("task_unit", "test"):
            with self.assertRaises(TaskBusy):
                with task_lock("task_unit", "test-2"):
                    pass
        with task_lock("task_unit", "test-3"):
            pass


class RedisLockBackendTest(unittest.TestCase):
    def setUp(self) -> None:
        try:
            import redis
        except ImportError as exc:  # pragma: no cover - 依赖缺失时跳过
            self.skipTest(f"redis-py 未安装：{exc}")
        self.url = settings.redis_url
        try:
            self.client = redis.Redis.from_url(self.url, socket_connect_timeout=1, socket_timeout=1)
            self.client.ping()
        except Exception as exc:  # pragma: no cover - 本机没起 Redis 时跳过
            self.skipTest(f"Redis 不可用：{exc}")
        self.key = f"test:{uuid.uuid4().hex}"

    def tearDown(self) -> None:
        self.client.delete(f"yf:lock:{self.key}")

    def test_two_instances_are_mutually_exclusive(self) -> None:
        first = RedisLockBackend(self.url)
        second = RedisLockBackend(self.url)

        token = first.acquire(self.key, 30)
        self.assertIsNotNone(token)
        self.assertIsNone(second.acquire(self.key, 30), "另一个实例必须拿不到同一把锁")

        second.release(self.key, "wrong-token")
        self.assertIsNone(second.acquire(self.key, 30), "错误 token 不应释放锁")

        first.release(self.key, token or "")
        self.assertIsNotNone(second.acquire(self.key, 30))
        second.release(self.key, "cleanup")

    def test_lock_expires_after_ttl(self) -> None:
        backend = RedisLockBackend(self.url)

        self.assertIsNotNone(backend.acquire(self.key, 0.2))
        time.sleep(0.4)

        self.assertIsNotNone(backend.acquire(self.key, 5), "TTL 到期后应允许重新加锁")
