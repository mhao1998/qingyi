"""导出 MCP 管理台的演示记录。

用法（开发机，MCP 平台已连上 MySQL）：
    py -3.11 scripts/export_mcp_records.py
    → mcp-platform/docs/mysql-demo-records.sql

导入（clone 后，在 mysql-init.sql 之后执行）：
    mysql -uroot -p --default-character-set=utf8mb4 yf_listing_mcp < mcp-platform/docs/mysql-demo-records.sql

导出内容：模块角色/账号、demo2 项目模型配置（不含 Key）、配置变更历史、工具调用审计、
社区演示内容（Prompt / Resource / API 能力 / 动态工具）。
不导出：Token（明文和密文都不进仓库）、上游 API Key、请求配置里的鉴权 Header。
"""

from __future__ import annotations

import argparse
import os
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "mcp-platform" / "docs" / "mysql-demo-records.sql"
MODULE_ROLES = ("MODULE_OWNER", "VIEWER")
# 配置历史里只保留“是否设置过 Key”，把 ****a363 这类尾号也脱敏掉
API_KEY_HINT_RE = re.compile(r'"apiKeyHint":"\*+[^"]*"')


def sanitize_snapshot(text: object) -> object:
    if text is None:
        return None
    return API_KEY_HINT_RE.sub('"apiKeyHint":"****"', str(text))


def sql_value(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (float, Decimal)):
        return str(value)
    if isinstance(value, datetime):
        return "'" + value.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(value, date):
        return "'" + value.strftime("%Y-%m-%d") + "'"
    text = (
        str(value)
        .replace("\\", "\\\\")
        .replace("\0", "")
        .replace("'", "\\'")
        .replace("\r", "\\r")
        .replace("\n", "\\n")
    )
    return "'" + text + "'"


def values_sql(rows: list[list[object]]) -> str:
    return ",\n".join("(" + ", ".join(sql_value(value) for value in row) + ")" for row in rows)


def sanitize_headers(raw: object) -> str:
    """请求配置的 headers 只导出无鉴权信息的版本。"""

    text = "{}" if raw is None else str(raw)
    lower = text.lower()
    if any(token in lower for token in ("authorization", "api_key", "apikey", "token", "secret")):
        return "{}"
    return text


def export(args: argparse.Namespace) -> None:
    connection = pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.database,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )
    lines: list[str] = [
        "-- 由 scripts/export_mcp_records.py 生成，请勿手改。",
        "-- 用法：先执行 mcp-platform/docs/mysql-init.sql，再导入本文件：",
        "--   mysql -uroot -p --default-character-set=utf8mb4 yf_listing_mcp < mcp-platform/docs/mysql-demo-records.sql",
        "-- 不含 Token 与上游 API Key。",
        "SET NAMES utf8mb4;",
        "START TRANSACTION;",
        "",
    ]
    counts: dict[str, int] = {}
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT role_code, role_name, description, is_enabled FROM mcp_role "
                f"WHERE role_code IN ({','.join(['%s'] * len(MODULE_ROLES))}) ORDER BY role_code",
                MODULE_ROLES,
            )
            roles = cursor.fetchall()
            if roles:
                lines.append("-- 模块角色")
                lines.append(
                    "INSERT IGNORE INTO mcp_role (role_code, role_name, description, is_enabled) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["role_code"], row["role_name"], row["description"], row["is_enabled"]]
                            for row in roles
                        ]
                    )
                    + ";",
                )
                lines.append("")

            cursor.execute(
                f"SELECT role_code, tool_name FROM mcp_role_tool "
                f"WHERE role_code IN ({','.join(['%s'] * len(MODULE_ROLES))}) "
                f"ORDER BY role_code, tool_name",
                MODULE_ROLES,
            )
            role_tools = cursor.fetchall()
            if role_tools:
                lines.append("-- 模块角色工具权限")
                lines.append("INSERT IGNORE INTO mcp_role_tool (role_code, tool_name) VALUES")
                lines.append(
                    values_sql([[row["role_code"], row["tool_name"]] for row in role_tools]) + ";",
                )
                lines.append("")

            cursor.execute(
                "SELECT id, username, password_hash, display_name, is_enabled FROM mcp_user "
                "WHERE id <> 10001 ORDER BY id"
            )
            users = cursor.fetchall()
            if users:
                lines.append("-- 模块账号（初始口令见 docs/11，登录后请修改）")
                lines.append(
                    "INSERT IGNORE INTO mcp_user (id, username, password_hash, display_name, is_enabled) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["id"], row["username"], row["password_hash"], row["display_name"],
                             row["is_enabled"]]
                            for row in users
                        ]
                    )
                    + ";",
                )
                lines.append("")

            cursor.execute(
                "SELECT user_id, role_code FROM mcp_user_role WHERE user_id <> 10001 "
                "ORDER BY user_id, role_code"
            )
            user_roles = cursor.fetchall()
            if user_roles:
                lines.append("-- 模块账号角色")
                lines.append("INSERT IGNORE INTO mcp_user_role (user_id, role_code) VALUES")
                lines.append(
                    values_sql([[row["user_id"], row["role_code"]] for row in user_roles]) + ";",
                )
                lines.append("")

            cursor.execute(
                "SELECT project_key, provider_key, name, protocol, base_url, model_name, is_enabled, "
                "description FROM mcp_upstream_api WHERE project_key <> 'default' ORDER BY id"
            )
            extra_upstreams = cursor.fetchall()
            if extra_upstreams:
                lines.append("-- 非 default 项目的模型配置（Key 留空，clone 后按需在管理台补）")
                lines.append(
                    "INSERT IGNORE INTO mcp_upstream_api "
                    "(project_key, provider_key, name, protocol, base_url, model_name, "
                    "api_key_encrypted, api_key_hint, is_enabled, description) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["project_key"], row["provider_key"], row["name"], row["protocol"],
                             row["base_url"], row["model_name"], "", "", row["is_enabled"],
                             row["description"]]
                            for row in extra_upstreams
                        ]
                    )
                    + ";",
                )
                lines.append("")

            cursor.execute(
                "SELECT v.id, v.action, v.before_json, v.after_json, v.operator_id, v.create_time, "
                "u.project_key, u.provider_key AS upstream_provider_key "
                "FROM mcp_config_version v LEFT JOIN mcp_upstream_api u ON u.id = v.upstream_id "
                "ORDER BY v.id"
            )
            versions = cursor.fetchall()
            if versions:
                lines.append("-- 配置变更历史：upstream_id 用 (项目, 上游标识) 子查询定位，不依赖自增 ID")
                lines.append(
                    "INSERT IGNORE INTO mcp_config_version "
                    "(id, upstream_id, provider_key, action, before_json, after_json, operator_id, create_time) VALUES"
                )
                version_rows: list[list[object]] = []
                for row in versions:
                    if not row["upstream_provider_key"]:
                        continue
                    upstream_expr = (
                        "(SELECT id FROM mcp_upstream_api WHERE project_key="
                        + sql_value(row["project_key"])
                        + " AND provider_key="
                        + sql_value(row["upstream_provider_key"])
                        + " LIMIT 1)"
                    )
                    version_rows.append(
                        [
                            row["id"], upstream_expr, row["upstream_provider_key"], row["action"],
                            sanitize_snapshot(row["before_json"]), sanitize_snapshot(row["after_json"]),
                            row["operator_id"], row["create_time"],
                        ]
                    )
                if version_rows:
                    body = ",\n".join(
                        "(" + ", ".join(
                            value if isinstance(value, str) and value.startswith("(SELECT")
                            else sql_value(value)
                            for value in row
                        ) + ")"
                        for row in version_rows
                    )
                    lines.append(body + ";")
                    lines.append("")
                counts["config_version"] = len(version_rows)

            cursor.execute(
                "SELECT id, create_time, user_id, user_name, tool_name, request_params, "
                "response_summary, status, error_message, duration_ms "
                "FROM mcp_audit_log ORDER BY id"
            )
            audits = cursor.fetchall()
            if audits:
                lines.append("-- 工具调用审计")
                lines.append(
                    "INSERT IGNORE INTO mcp_audit_log "
                    "(id, create_time, user_id, user_name, tool_name, request_params, "
                    "response_summary, status, error_message, duration_ms) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["id"], row["create_time"], row["user_id"], row["user_name"],
                             row["tool_name"], row["request_params"], row["response_summary"],
                             row["status"], row["error_message"], row["duration_ms"]]
                            for row in audits
                        ]
                    )
                    + ";",
                )
                lines.append("")
                counts["audit_log"] = len(audits)

            # ---- 社区演示内容：Prompt / Resource / API 能力 / 动态工具 ----
            cursor.execute(
                "SELECT prompt_name, title, description, arguments_schema, template_content, "
                "linked_tool_names, creator_id, is_enabled, publish_status "
                "FROM mcp_prompt_template ORDER BY id"
            )
            prompts = cursor.fetchall()
            if prompts:
                lines.append("-- MCP Prompt 模板（社区可见）")
                lines.append(
                    "INSERT IGNORE INTO mcp_prompt_template "
                    "(prompt_name, title, description, arguments_schema, template_content, "
                    "linked_tool_names, creator_id, is_enabled, publish_status) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["prompt_name"], row["title"], row["description"],
                             row["arguments_schema"], row["template_content"],
                             row["linked_tool_names"], row["creator_id"], row["is_enabled"],
                             row["publish_status"]]
                            for row in prompts
                        ]
                    )
                    + ";",
                )
                lines.append("")
                counts["prompt"] = len(prompts)

            cursor.execute(
                "SELECT resource_uri, name, description, mime_type, object_key, file_name, file_size, "
                "creator_id, is_enabled, publish_status FROM mcp_resource ORDER BY id"
            )
            resources = cursor.fetchall()
            if resources:
                lines.append("-- MCP Resource（正文见 mcp-platform/docs/resources/，compose 已挂到本地对象存储）")
                lines.append(
                    "INSERT IGNORE INTO mcp_resource "
                    "(resource_uri, name, description, mime_type, object_key, file_name, file_size, "
                    "creator_id, is_enabled, publish_status) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["resource_uri"], row["name"], row["description"], row["mime_type"],
                             row["object_key"], row["file_name"], row["file_size"], row["creator_id"],
                             row["is_enabled"], row["publish_status"]]
                            for row in resources
                        ]
                    )
                    + ";",
                )
                lines.append("")
                counts["resource"] = len(resources)

            cursor.execute(
                "SELECT request_id, config_key, name, type, method, url, headers, body_template, "
                "params_default, connect_timeout_ms, read_timeout_ms, service_name, method_name, "
                "args_schema, creator_id, is_enabled, rate_limit_per_minute, publish_status, "
                "description, category FROM mcp_request_config ORDER BY id"
            )
            request_configs = cursor.fetchall()
            if request_configs:
                lines.append("-- API 能力（请求配置）：鉴权 Header 不导出")
                lines.append(
                    "INSERT IGNORE INTO mcp_request_config "
                    "(request_id, config_key, name, type, method, url, headers, body_template, "
                    "params_default, connect_timeout_ms, read_timeout_ms, service_name, method_name, "
                    "args_schema, creator_id, is_enabled, rate_limit_per_minute, publish_status, "
                    "description, category) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["request_id"], row["config_key"], row["name"], row["type"],
                             row["method"], row["url"], sanitize_headers(row["headers"]),
                             row["body_template"], row["params_default"], row["connect_timeout_ms"],
                             row["read_timeout_ms"], row["service_name"], row["method_name"],
                             row["args_schema"], row["creator_id"], row["is_enabled"],
                             row["rate_limit_per_minute"], row["publish_status"],
                             row["description"], row["category"]]
                            for row in request_configs
                        ]
                    )
                    + ";",
                )
                lines.append("")
                counts["request_config"] = len(request_configs)

            cursor.execute(
                "SELECT tool_name, tool_description, input_schema, groovy_script, linked_request_keys, "
                "linked_data_source_ids, linked_feishu_tool_names, linked_remote_credentials, "
                "linked_mcp_keys, is_enabled, publish_status FROM mcp_dynamic_tool ORDER BY id"
            )
            dynamic_tools = cursor.fetchall()
            if dynamic_tools:
                lines.append("-- 动态工具（含演示用的历史重复工具 product_search_v2，供 Tool 治理页展示）")
                lines.append(
                    "INSERT IGNORE INTO mcp_dynamic_tool "
                    "(tool_name, tool_description, input_schema, groovy_script, linked_request_keys, "
                    "linked_data_source_ids, linked_feishu_tool_names, linked_remote_credentials, "
                    "linked_mcp_keys, is_enabled, publish_status) VALUES"
                )
                lines.append(
                    values_sql(
                        [
                            [row["tool_name"], row["tool_description"], row["input_schema"],
                             row["groovy_script"], row["linked_request_keys"],
                             row["linked_data_source_ids"], row["linked_feishu_tool_names"],
                             row["linked_remote_credentials"], row["linked_mcp_keys"],
                             row["is_enabled"], row["publish_status"]]
                            for row in dynamic_tools
                        ]
                    )
                    + ";",
                )
                lines.append("")
                counts["dynamic_tool"] = len(dynamic_tools)
    finally:
        connection.close()

    lines.append("COMMIT;")
    lines.append("")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"已导出 {OUTPUT.relative_to(ROOT)}：审计 {counts.get('audit_log', 0)} 条，"
          f"配置历史 {counts.get('config_version', 0)} 条，"
          f"Prompt {counts.get('prompt', 0)} / Resource {counts.get('resource', 0)} / "
          f"API 能力 {counts.get('request_config', 0)} / 动态工具 {counts.get('dynamic_tool', 0)}，"
          f"{OUTPUT.stat().st_size / 1024:.1f} KB")


def main() -> int:
    parser = argparse.ArgumentParser(description="导出 MCP 管理台演示记录")
    parser.add_argument("--host", default=os.getenv("BEAR_MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("BEAR_MYSQL_PORT", "3306")))
    parser.add_argument("--user", default=os.getenv("BEAR_MYSQL_USERNAME", "root"))
    parser.add_argument("--password", default=os.getenv("BEAR_MYSQL_PASSWORD", "root"))
    parser.add_argument("--database", default="yf_listing_mcp")
    export(parser.parse_args())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
