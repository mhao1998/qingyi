-- 为 ADMIN 角色和默认演示 Token 开启火山引擎 qingyi-admin 日志查询工具。

INSERT IGNORE INTO mcp_role_tool (role_code, tool_name)
VALUES ('ADMIN', 'search_qingyi_admin_logs');

INSERT INTO mcp_user_tool_selection (token_id, tool_name, tool_type, is_enabled)
VALUES (1, 'search_qingyi_admin_logs', 'BUILTIN', 1)
ON DUPLICATE KEY UPDATE
    tool_type = VALUES(tool_type),
    is_enabled = VALUES(is_enabled);
