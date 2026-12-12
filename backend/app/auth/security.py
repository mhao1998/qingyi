"""口令哈希与 JWT 签发/校验。

不引入 PyJWT / passlib：JWT 只用到 HS256，口令只用到 PBKDF2-SHA256，
两者标准库都能覆盖，少一个依赖就少一处供应链风险。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Any

PBKDF2_ITERATIONS = 210_000
HASH_ALGORITHM = "pbkdf2_sha256"
JWT_ALGORITHM = "HS256"


class TokenError(Exception):
    """令牌非法、过期或签名不匹配。"""


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(segment + padding)


def hash_password(password: str, *, iterations: int = PBKDF2_ITERATIONS) -> str:
    """返回 ``pbkdf2_sha256$迭代次数$salt$digest``，便于日后平滑调参。"""

    if not password:
        raise ValueError("password_must_not_be_empty")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{HASH_ALGORITHM}${iterations}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, stored: str) -> bool:
    """常量时间比较；哈希串损坏时返回 False 而不是抛异常。"""

    try:
        algorithm, iterations, salt, digest = stored.split("$")
        if algorithm != HASH_ALGORITHM:
            return False
        expected = _b64url_decode(digest)
        actual = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            _b64url_decode(salt),
            int(iterations),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def _sign(signing_input: str, secret: str) -> str:
    signature = hmac.new(secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256)
    return _b64url_encode(signature.digest())


def issue_token(
    *,
    subject: str,
    role: str,
    display_name: str = "",
    secret: str,
    ttl_seconds: int,
) -> tuple[str, int]:
    """签发 HS256 JWT，返回 (token, 过期时间戳)。"""

    now = int(time.time())
    expires_at = now + max(60, ttl_seconds)
    header = {"alg": JWT_ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "name": display_name,
        "iat": now,
        "exp": expires_at,
        "jti": uuid.uuid4().hex[:16],
    }
    segments = [
        _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8")),
        _b64url_encode(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")),
    ]
    signing_input = ".".join(segments)
    return f"{signing_input}.{_sign(signing_input, secret)}", expires_at


def decode_token(token: str, *, secret: str) -> dict[str, Any]:
    """校验签名与有效期，返回 payload；任何异常统一转成 TokenError。"""

    if not token or token.count(".") != 2:
        raise TokenError("token_malformed")
    header_segment, payload_segment, signature = token.split(".")
    signing_input = f"{header_segment}.{payload_segment}"
    if not hmac.compare_digest(_sign(signing_input, secret), signature):
        raise TokenError("token_signature_invalid")
    try:
        header = json.loads(_b64url_decode(header_segment))
        payload = json.loads(_b64url_decode(payload_segment))
    except (ValueError, json.JSONDecodeError) as exc:
        raise TokenError("token_malformed") from exc
    if header.get("alg") != JWT_ALGORITHM:
        raise TokenError("token_alg_not_allowed")
    if int(payload.get("exp") or 0) <= int(time.time()):
        raise TokenError("token_expired")
    if not payload.get("sub"):
        raise TokenError("token_subject_missing")
    return payload
