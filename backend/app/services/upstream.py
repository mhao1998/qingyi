"""上游 API 配置读取。

优先从 MCP 管理台的「上游 API」读取（换 Key 免重启），
读取失败或未配置 Key 时回退到后端 .env，保证本地离线可用。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass

import httpx

from ..config import settings


@dataclass(frozen=True)
class UpstreamConfig:
    """当前生效的上游配置。"""

    provider: str
    base_url: str
    api_key: str
    source: str
    synced_at: float
    # 仅 OPENAI 协议（Agent 模型）使用；其它上游为空
    model: str = ""


_lock = threading.Lock()
_cache: dict[str, tuple[float, UpstreamConfig]] = {}


def _env_config(provider: str) -> UpstreamConfig:
    if provider == "zhixia":
        return UpstreamConfig(
            provider=provider,
            base_url=settings.zhixia_mcp_url,
            api_key=settings.zhixia_api_key,
            source="env",
            synced_at=time.time(),
        )
    if provider == "model":
        return UpstreamConfig(
            provider=provider,
            base_url=settings.model_base_url,
            api_key=settings.model_api_key,
            source="env",
            synced_at=time.time(),
            model=settings.model_name,
        )
    return UpstreamConfig(provider=provider, base_url="", api_key="", source="env", synced_at=time.time())


def _env_api_key(provider: str) -> str:
    if provider == "zhixia":
        return settings.zhixia_api_key
    if provider == "model":
        return settings.model_api_key
    return ""


def _env_model(provider: str) -> str:
    return settings.model_name if provider == "model" else ""


def _fetch(provider: str, project: str = "default") -> UpstreamConfig:
    """从 MCP 管理台拉取；Key 为空时继续沿用 .env 的 Key。"""

    url = f"{settings.mcp_admin_url.rstrip('/')}/api/internal/upstream/{provider}"
    try:
        response = httpx.get(
            url,
            params={"project": project or "default"},
            headers={"X-Internal-Token": settings.mcp_admin_internal_token},
            timeout=3.0,
        )
        if response.status_code != 200:
            return _env_config(provider)
        payload = response.json() or {}
        base_url = str(payload.get("baseUrl") or "").strip()
        api_key = str(payload.get("apiKey") or "").strip()
        model = str(payload.get("modelName") or "").strip()
        if not base_url:
            return _env_config(provider)
        if not api_key:
            api_key = _env_api_key(provider)
        return UpstreamConfig(
            provider=provider,
            base_url=base_url,
            api_key=api_key,
            source="platform" if payload.get("apiKey") else "env",
            synced_at=time.time(),
            model=model or _env_model(provider),
        )
    except Exception:
        return _env_config(provider)


def current(provider: str = "zhixia", project: str | None = None, force: bool = False) -> UpstreamConfig:
    project_key = (project or "default").strip() or "default"
    cache_key = f"{project_key}:{provider}"
    now = time.time()
    with _lock:
        cached = _cache.get(cache_key)
        if not force and cached and now - cached[0] < settings.upstream_sync_seconds:
            return cached[1]
    config = _fetch(provider, project_key)
    with _lock:
        _cache[cache_key] = (config.synced_at, config)
    return config


def invalidate(provider: str | None = None) -> None:
    with _lock:
        if provider is None:
            _cache.clear()
        else:
            for key in [key for key in _cache if key.endswith(f":{provider}")]:
                _cache.pop(key, None)
