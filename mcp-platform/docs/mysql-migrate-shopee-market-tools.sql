-- Shopee 市场工具（知虾数据源）授权：角色 + 本地演示 Token
-- 幂等：重复执行不会产生重复行

INSERT INTO mcp_role_tool (role_code, tool_name)
SELECT 'ADMIN', t.tool_name FROM (
    SELECT 'shopee_category_list' AS tool_name
    UNION ALL SELECT 'shopee_market_overview'
    UNION ALL SELECT 'shopee_item_ranking'
    UNION ALL SELECT 'shopee_keyword_ranking'
) t
WHERE NOT EXISTS (
    SELECT 1 FROM mcp_role_tool r
    WHERE r.role_code = 'ADMIN' AND r.tool_name = t.tool_name
);

INSERT INTO mcp_user_tool_selection (token_id, tool_name, tool_type, is_enabled)
SELECT 1, t.tool_name, 'BUILTIN', 1 FROM (
    SELECT 'shopee_category_list' AS tool_name
    UNION ALL SELECT 'shopee_market_overview'
    UNION ALL SELECT 'shopee_item_ranking'
    UNION ALL SELECT 'shopee_keyword_ranking'
) t
WHERE NOT EXISTS (
    SELECT 1 FROM mcp_user_tool_selection s
    WHERE s.token_id = 1 AND s.tool_name = t.tool_name
);
