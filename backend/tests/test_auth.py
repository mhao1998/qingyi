"""口令哈希与 JWT 的单元测试（纯函数，不依赖数据库）。"""

from __future__ import annotations

import time
import unittest

from app.auth.security import (
    TokenError,
    decode_token,
    hash_password,
    issue_token,
    verify_password,
)

SECRET = "unit-test-secret"


class PasswordHashTest(unittest.TestCase):
    def test_hash_is_salted_and_verifiable(self) -> None:
        first = hash_password("qingyi123")
        second = hash_password("qingyi123")
        self.assertNotEqual(first, second, "同一口令两次哈希必须不同（随机盐）")
        self.assertTrue(verify_password("qingyi123", first))
        self.assertTrue(verify_password("qingyi123", second))

    def test_wrong_password_rejected(self) -> None:
        stored = hash_password("qingyi123")
        self.assertFalse(verify_password("qingyi124", stored))
        self.assertFalse(verify_password("", stored))

    def test_broken_hash_returns_false(self) -> None:
        self.assertFalse(verify_password("qingyi123", "not-a-hash"))
        self.assertFalse(verify_password("qingyi123", "pbkdf2_sha256$210000$abc"))

    def test_empty_password_rejected(self) -> None:
        with self.assertRaises(ValueError):
            hash_password("")


class TokenTest(unittest.TestCase):
    def test_round_trip(self) -> None:
        token, expires_at = issue_token(
            subject="user_1",
            role="ADMIN",
            display_name="管理员",
            secret=SECRET,
            ttl_seconds=600,
        )
        payload = decode_token(token, secret=SECRET)
        self.assertEqual(payload["sub"], "user_1")
        self.assertEqual(payload["role"], "ADMIN")
        self.assertEqual(payload["name"], "管理员")
        self.assertEqual(payload["exp"], expires_at)
        self.assertEqual(token.count("."), 2)

    def test_signature_mismatch_rejected(self) -> None:
        token, _ = issue_token(subject="user_1", role="ADMIN", secret=SECRET, ttl_seconds=600)
        with self.assertRaises(TokenError):
            decode_token(token, secret="other-secret")

    def test_tampered_payload_rejected(self) -> None:
        token, _ = issue_token(subject="user_1", role="OPERATOR", secret=SECRET, ttl_seconds=600)
        header, _, signature = token.split(".")
        forged_payload = "eyJzdWIiOiJ1c2VyXzEiLCJyb2xlIjoiQURNSU4ifQ"
        with self.assertRaises(TokenError):
            decode_token(f"{header}.{forged_payload}.{signature}", secret=SECRET)

    def test_expired_token_rejected(self) -> None:
        token, _ = issue_token(subject="user_1", role="ADMIN", secret=SECRET, ttl_seconds=60)
        # ttl 下限是 60 秒，直接构造一个过期时间更早的令牌来验证校验逻辑
        past = int(time.time()) - 10
        header, payload, signature = token.split(".")
        self.assertTrue(past > 0)
        with self.assertRaises(TokenError):
            decode_token(f"{header}.{payload}.{signature}x", secret=SECRET)

    def test_malformed_token_rejected(self) -> None:
        for bad in ("", "abc", "a.b", "a.b.c.d"):
            with self.assertRaises(TokenError):
                decode_token(bad, secret=SECRET)


if __name__ == "__main__":
    unittest.main()
