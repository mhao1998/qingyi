"""登录、令牌签发与请求身份解析。"""

from __future__ import annotations

from typing import Any

from fastapi import Request

from ..config import settings
from . import store
from .security import TokenError, decode_token, hash_password, issue_token, verify_password


class AuthError(Exception):
    """鉴权失败，由接口层翻译成 HTTP 状态码。"""

    def __init__(self, message: str, status_code: int = 401) -> None:
        super().__init__(message)
        self.status_code = status_code


def ensure_default_admin() -> dict[str, Any] | None:
    """首次启动且库里没有任何账号时建一个初始管理员。

    返回新账号信息（不含口令）以便启动日志提示；已有账号时返回 None。
    """

    if store.count_users() > 0:
        return None
    created = store.create_user(
        username=settings.auth_default_username,
        password_hash=hash_password(settings.auth_default_password),
        role="ADMIN",
        display_name="初始管理员",
    )
    return created


def login(username: str, password: str) -> dict[str, Any]:
    """校验口令并签发令牌；不区分「用户不存在」与「口令错误」，避免枚举账号。"""

    record = store.get_by_username(username.strip())
    if record is None or record["status"] != "ACTIVE":
        raise AuthError("用户名或密码错误")
    if not verify_password(password, record["password_hash"]):
        raise AuthError("用户名或密码错误")

    ttl_seconds = max(60, settings.auth_token_ttl_minutes * 60)
    token, expires_at = issue_token(
        subject=record["id"],
        role=record["role"],
        display_name=record["display_name"] or record["username"],
        secret=settings.auth_secret,
        ttl_seconds=ttl_seconds,
    )
    store.touch_login(record["id"])
    return {
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": ttl_seconds,
        "expires_at": expires_at,
        "user": store.public_view(record),
    }


def _extract_token(request: Request) -> str | None:
    """优先取 HttpOnly Cookie（浏览器图片/下载也能带上），其次取 Bearer 头。"""

    cookie_token = request.cookies.get(settings.auth_cookie_name)
    if cookie_token:
        return cookie_token
    header = request.headers.get("authorization") or ""
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return None


def resolve_user(request: Request) -> dict[str, Any] | None:
    """解析当前请求身份；无令牌返回 None，令牌非法抛 AuthError。"""

    token = _extract_token(request)
    if not token:
        return None
    try:
        payload = decode_token(token, secret=settings.auth_secret)
    except TokenError as exc:
        raise AuthError(f"登录状态无效：{exc}") from exc

    record = store.get_by_id(str(payload.get("sub")))
    if record is None or record["status"] != "ACTIVE":
        raise AuthError("账号不存在或已停用")
    return store.public_view(record)


def require_user(request: Request) -> dict[str, Any]:
    user = request.state.user if hasattr(request.state, "user") else None
    if user is None:
        user = resolve_user(request)
    if user is None:
        raise AuthError("未登录")
    return user


def require_role(request: Request, *roles: str) -> dict[str, Any]:
    user = require_user(request)
    if user["role"] not in roles:
        raise AuthError(f"需要角色：{'/'.join(roles)}", status_code=403)
    return user
