"""可观测性：结构化访问日志、请求 ID 串联与轻量指标。

不引入 prometheus_client / structlog：一个进程内计数器足够覆盖
「请求量、错误率、P95 延迟」三类排障需求，也不增加部署依赖。
"""

from __future__ import annotations

import contextvars
import json
import logging
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from threading import Lock
from typing import Any

REQUEST_ID: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_STARTED_AT = time.time()


class JsonFormatter(logging.Formatter):
    """一行一个 JSON，便于被 Loki / ELK 直接采集。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": REQUEST_ID.get(),
        }
        for key in ("event", "method", "path", "status", "duration_ms", "user"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # uvicorn / httpx 自带的访问日志会与结构化日志重复，只保留告警以上
    for noisy in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(noisy).handlers = []
        logging.getLogger(noisy).propagate = False


logger = logging.getLogger("qingyi")


def new_request_id(incoming: str | None = None) -> str:
    """沿用上游传入的 X-Request-ID，便于网关与后端日志对齐。"""

    request_id = (incoming or "").strip() or uuid.uuid4().hex[:12]
    REQUEST_ID.set(request_id)
    return request_id


class Metrics:
    """进程内指标：按 (method, 路由模板, status) 计数并记录延迟。"""

    def __init__(self) -> None:
        self._lock = Lock()
        self._count = defaultdict(int)
        self._duration_sum = defaultdict(float)
        self._duration_max = defaultdict(float)
        self._durations: dict[tuple[str, str], list[float]] = defaultdict(list)

    def observe(self, method: str, path: str, status: int, duration_ms: float) -> None:
        key = (method, path, str(status))
        with self._lock:
            self._count[key] += 1
            self._duration_sum[key] += duration_ms
            self._duration_max[key] = max(self._duration_max[key], duration_ms)
            bucket = self._durations[(method, path)]
            bucket.append(duration_ms)
            if len(bucket) > 500:
                del bucket[:100]

    @staticmethod
    def _percentile(values: list[float], ratio: float) -> float:
        if not values:
            return 0.0
        ordered = sorted(values)
        index = min(len(ordered) - 1, max(0, int(round(ratio * (len(ordered) - 1)))))
        return ordered[index]

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            routes = []
            for (method, path), durations in sorted(self._durations.items()):
                total = sum(
                    count for (m, p, _), count in self._count.items() if m == method and p == path
                )
                errors = sum(
                    count
                    for (m, p, status), count in self._count.items()
                    if m == method and p == path and status.startswith("5")
                )
                routes.append(
                    {
                        "method": method,
                        "path": path,
                        "requests": total,
                        "errors_5xx": errors,
                        "p50_ms": round(self._percentile(durations, 0.5), 1),
                        "p95_ms": round(self._percentile(durations, 0.95), 1),
                        "max_ms": round(max(durations), 1),
                    }
                )
            total_requests = sum(self._count.values())
            total_errors = sum(
                count for (_, _, status), count in self._count.items() if status.startswith("5")
            )
            # 路由表长期增长会拖慢内存，超过阈值就整体丢弃重新统计
            if len(self._durations) > 300:
                self._durations.clear()
                self._count.clear()
                self._duration_sum.clear()
                self._duration_max.clear()
        return {
            "uptime_seconds": round(time.time() - _STARTED_AT, 1),
            "requests_total": total_requests,
            "errors_5xx_total": total_errors,
            "routes": routes,
        }

    def render_prometheus(self) -> str:
        lines = [
            "# HELP qingyi_up 服务存活（1 表示存活）",
            "# TYPE qingyi_up gauge",
            "qingyi_up 1",
        ]
        with self._lock:
            items = list(self._count.items())
        lines += [
            "# HELP qingyi_http_requests_total 按路由与状态码统计的请求数",
            "# TYPE qingyi_http_requests_total counter",
        ]
        for (method, path, status), count in sorted(items):
            lines.append(
                f'qingyi_http_requests_total{{method="{method}",path="{path}",status="{status}"}} {count}'
            )
        return "\n".join(lines) + "\n"


metrics = Metrics()
