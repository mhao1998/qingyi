-- 为 ADMIN 角色和默认演示 Token 开启服务器源码只读检索工具。

INSERT IGNORE INTO mcp_role_tool (role_code, tool_name)
VALUES ('ADMIN', 'run_repository_command');

INSERT INTO mcp_user_tool_selection (token_id, tool_name, tool_type, is_enabled)
SELECT 1, 'run_repository_command', 'BUILTIN', 1
WHERE NOT EXISTS (
    SELECT 1
    FROM mcp_user_tool_selection
    WHERE token_id = 1 AND tool_name = 'run_repository_command'
);
