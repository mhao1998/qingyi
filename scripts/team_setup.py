"""MCP 团队治理初始化：角色、模块账号与 Token 一键对齐（可重复执行）。

用法：
    py -3.11 scripts/team_setup.py                # 真正写入
    py -3.11 scripts/team_setup.py --dry-run      # 只打印计划，不改平台

做的事：
1. 补齐角色 MODULE_OWNER / VIEWER，并按白名单重设工具权限（ADMIN 不动）；
2. 为四个业务模块建账号（已存在则跳过），统一挂 MODULE_OWNER；
3. 每个模块建一把 Token（已存在则复用），工具选择收敛到本模块；
4. 打印新建 Token 的明文（只出现一次，不落盘）。

环境变量：
    YF_TEAM_ADMIN_USER / YF_TEAM_ADMIN_PASSWORD  管理台账号，默认 demo-admin / admin123
    YF_TEAM_BASE                                  管理台地址，默认 http://127.0.0.1:8190
    YF_TEAM_PASSWORD                              模块账号初始密码，默认 yf-team-2026
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from typing import Any

import httpx

BASE = os.environ.get("YF_TEAM_BASE", "http://127.0.0.1:8190")
ADMIN_USER = os.environ.get("YF_TEAM_ADMIN_USER", "demo-admin")
ADMIN_PASSWORD = os.environ.get("YF_TEAM_ADMIN_PASSWORD", "admin123")
TEAM_PASSWORD = os.environ.get("YF_TEAM_PASSWORD", "yf-team-2026")

READ_ONLY_TOOLS = [
    "call_tool",
    "hello",
    "current_time",
    "system_info",
    "search_tools",
    "list_mcp_prompts",
    "list_mcp_resources",
    "read_mcp_resource",
    "get_skill",
    "list_dynamic_tools",
    "list_request_configs",
    "list_data_sources",
    "product_search",
    "competitor_snapshot",
    "review_sample",
    "supplier_quote",
    "platform_rule_search",
    "listing_validate",
    "shopee_category_list",
    "shopee_market_overview",
    "shopee_item_ranking",
    "shopee_keyword_ranking",
    "text_stats",
]

# 模块 → (账号, 展示名, Token 名, 本模块可用工具, Token 业务域 scope)
MODULES: dict[str, dict[str, Any]] = {
    "selection": {
        "username": "module-selection",
        "display": "选品洞察 · 模块账号",
        "token": "token-selection",
        "domains": ["catalog", "market", "sourcing", "platform"],
        "tools": [
            "call_tool",
            "product_search",
            "competitor_snapshot",
            "review_sample",
            "supplier_quote",
            "shopee_category_list",
            "shopee_market_overview",
            "shopee_item_ranking",
            "shopee_keyword_ranking",
            "search_tools",
            "text_stats",
        ],
    },
    "listing": {
        "username": "module-listing",
        "display": "Listing 创作 · 模块账号",
        "token": "token-listing",
        "domains": ["compliance", "platform"],
        "tools": ["call_tool", "listing_validate", "platform_rule_search", "text_stats", "search_tools"],
    },
    "material": {
        "username": "module-material",
        "display": "素材匹配 · 模块账号",
        "token": "token-material",
        "domains": ["catalog", "compliance", "platform"],
        "tools": ["call_tool", "search_tools", "platform_rule_search", "review_sample", "text_stats"],
    },
    "compliance": {
        "username": "module-compliance",
        "display": "合规审核 · 模块账号",
        "token": "token-compliance",
        "domains": ["compliance", "platform"],
        "tools": ["call_tool", "platform_rule_search", "listing_validate", "text_stats", "search_tools"],
    },
}

MODULE_OWNER_TOOLS = sorted({tool for module in MODULES.values() for tool in module["tools"]})
ROLES = [
    ("MODULE_OWNER", "模块负责人", "业务模块开发：跨境选品/Listing/素材/合规工具，可按 Token 再收敛", MODULE_OWNER_TOOLS),
    ("VIEWER", "只读观察", "只读查询与调试：不能改配置、不能建工具", READ_ONLY_TOOLS),
]
TOKEN_PERMISSIONS = '["mcp:tools:read","mcp:tools:call"]'


def token_permissions(domains: list[str]) -> str:
    """Token 权限 = 读写级别 + 业务域 scope（domain:*）。"""

    entries = ["mcp:tools:read", "mcp:tools:call", *[f"domain:{domain}" for domain in domains]]
    return "[" + ",".join(f'"{entry}"' for entry in entries) + "]"


class SetupError(RuntimeError):
    pass


class Admin:
    def __init__(self, dry_run: bool) -> None:
        self.client = httpx.Client(base_url=BASE, timeout=20)
        self.dry_run = dry_run
        self.created_tokens: list[tuple[str, str]] = []

    def login(self) -> None:
        response = self.client.post(
            "/api/admin/auth/login", json={"username": ADMIN_USER, "password": ADMIN_PASSWORD}
        )
        if response.status_code != 200:
            raise SetupError(f"管理台登录失败 {response.status_code}: {response.text[:200]}")
        self.headers = {"Authorization": f"Bearer {response.json()['data']['token']}"}

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        response = self.client.request(method, path, json=body, headers=self.headers)
        payload = response.json() if response.content else {}
        if response.status_code != 200 or payload.get("code") != 200:
            raise SetupError(f"{method} {path} -> {response.status_code}: {payload.get('message') or response.text[:200]}")
        return payload.get("data")

    def get(self, path: str) -> Any:
        return self._request("GET", path)

    def put(self, path: str, body: dict) -> Any:
        return None if self.dry_run else self._request("PUT", path, body)

    def post(self, path: str, body: dict) -> Any:
        return None if self.dry_run else self._request("POST", path, body)


def ensure_roles(admin: Admin) -> None:
    existing = {row["roleCode"]: row for row in admin.get("/api/admin/roles")}
    for code, name, description, tools in ROLES:
        if code not in existing:
            print(f"  + 角色 {code}（{name}）")
            admin.post("/api/admin/roles", {"roleCode": code, "roleName": name, "description": description, "isEnabled": 1})
        else:
            print(f"  = 角色 {code} 已存在")
        admin.put(f"/api/admin/roles/{code}/tools", {"codes": tools})
        print(f"    工具权限：{len(tools)} 个")


def ensure_users(admin: Admin) -> dict[str, int]:
    existing = {row["username"]: row for row in admin.get("/api/admin/users")}
    user_ids: dict[str, int] = {}
    for module, spec in MODULES.items():
        username = spec["username"]
        if username in existing:
            user = existing[username]
            print(f"  = 账号 {username} 已存在（id={user['id']}）")
        else:
            print(f"  + 账号 {username}（{spec['display']}）")
            user = admin.post(
                "/api/admin/users",
                {
                    "username": username,
                    "displayName": spec["display"],
                    "password": TEAM_PASSWORD,
                    "isEnabled": 1,
                },
            )
            user = user or {"id": -1, "username": username}
        user_ids[module] = user["id"]
        admin.put(f"/api/admin/users/{user['id']}/roles", {"codes": ["MODULE_OWNER"]})
    return user_ids


def _deactivate(admin: Admin, row: dict[str, Any]) -> None:
    body = {
        "userId": row["userId"],
        "tokenName": row["tokenName"],
        "permissions": row.get("permissions") or TOKEN_PERMISSIONS,
        "isActive": 0,
    }
    if row.get("expireTime"):
        body["expireTime"] = row["expireTime"]
    admin.put(f"/api/admin/tokens/{row['id']}", body)


def ensure_tokens(admin: Admin, user_ids: dict[str, int], rotate: bool = False) -> dict[str, int]:
    tokens = admin.get("/api/admin/tokens") or []
    token_ids: dict[str, int] = {}
    for module, spec in MODULES.items():
        user_id = user_ids[module]
        desired_permissions = token_permissions(spec["domains"])
        existing = [
            row
            for row in tokens
            if row.get("userId") == user_id
            and str(row.get("tokenName") or "").startswith(spec["token"])
            and int(row.get("isActive") or 0) == 1
        ]
        if existing and not rotate:
            current = existing[-1]
            if (current.get("permissions") or "") != desired_permissions:
                print(f"  ~ 收敛 Token {current['tokenName']} 业务域：{', '.join(spec['domains'])}")
                body = {
                    "userId": user_id,
                    "projectKey": current.get("projectKey") or "default",
                    "tokenName": current["tokenName"],
                    "permissions": desired_permissions,
                    "isActive": 1,
                }
                if current.get("expireTime"):
                    body["expireTime"] = current["expireTime"]
                admin.put(f"/api/admin/tokens/{current['id']}", body)
            print(f"  = Token {current['tokenName']} 已存在（id={current['id']}，明文不再展示）")
            token_ids[module] = current["id"]
            continue
        if existing:
            for row in existing:
                _deactivate(admin, row)
                print(f"  - 停用旧 Token {row['tokenName']}（id={row['id']}）")
        name = spec["token"] if not rotate else f"{spec['token']}-r{datetime.now():%Y%m%d%H%M}"
        print(f"  + Token {name}（域：{', '.join(spec['domains'])}）")
        created = admin.post(
            "/api/admin/tokens",
            {
                "userId": user_id,
                "tokenName": name,
                "permissions": desired_permissions,
                "isActive": 1,
            },
        )
        if created:
            token_ids[module] = created["token"]["id"]
            admin.created_tokens.append((spec["username"], created["rawToken"]))
        else:
            token_ids[module] = -1
    return token_ids


def apply_tool_selections(admin: Admin, token_ids: dict[str, int]) -> None:
    for module, spec in MODULES.items():
        token_id = token_ids[module]
        if token_id < 0:
            continue
        body = {
            "tools": [
                {"toolName": name, "toolType": "BUILTIN", "enabled": 1} for name in spec["tools"]
            ]
        }
        admin.put(f"/api/admin/tokens/{token_id}/selections", body)
        print(f"  · {spec['token']} 工具选择：{len(spec['tools'])} 个")


def main() -> int:
    parser = argparse.ArgumentParser(description="MCP 团队治理初始化")
    parser.add_argument("--dry-run", action="store_true", help="只打印计划，不写入")
    parser.add_argument("--rotate", action="store_true", help="停用旧 Token 并重新签发（明文只打印一次）")
    args = parser.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    admin = Admin(dry_run=args.dry_run)
    admin.login()
    print(f"{'[dry-run] ' if args.dry_run else ''}管理台 {BASE}")

    print("\n1) 角色与工具权限")
    ensure_roles(admin)

    print("\n2) 模块账号")
    user_ids = ensure_users(admin)

    print("\n3) 模块 Token")
    token_ids = ensure_tokens(admin, user_ids, rotate=args.rotate)

    print("\n4) Token 工具选择")
    apply_tool_selections(admin, token_ids)

    print("\n=== 完成 ===")
    print(f"模块账号初始密码：{TEAM_PASSWORD}（登录后请各自修改）")
    if admin.created_tokens:
        print("新建 Token 明文（仅此一次，请立即分发）：")
        for username, raw in admin.created_tokens:
            print(f"  {username}: {raw}")
    else:
        print("没有新建 Token，existing Token 明文不可再取；如需重发请在管理台新建。")
    print("\n角色：ADMIN（不动） / MODULE_OWNER / VIEWER")
    print("模块：selection / listing / material / compliance")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SetupError as exc:
        print(f"✗ 初始化失败：{exc}")
        raise SystemExit(1)
