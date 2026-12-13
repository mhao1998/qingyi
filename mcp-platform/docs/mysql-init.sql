-- 容器初始化时 mysql 客户端默认字符集可能是 latin1，先声明本会话字符集，避免中文双重编码
SET NAMES utf8mb4;

DROP TABLE IF EXISTS mcp_audit_log;
DROP TABLE IF EXISTS mcp_config_version;
DROP TABLE IF EXISTS mcp_upstream_api;
DROP TABLE IF EXISTS mcp_community_like;
DROP TABLE IF EXISTS mcp_user_resource_selection;
DROP TABLE IF EXISTS mcp_user_prompt_selection;
DROP TABLE IF EXISTS mcp_user_tool_selection;
DROP TABLE IF EXISTS mcp_role_resource;
DROP TABLE IF EXISTS mcp_role_prompt;
DROP TABLE IF EXISTS mcp_role_tool;
DROP TABLE IF EXISTS mcp_user_role;
DROP TABLE IF EXISTS mcp_skill;
DROP TABLE IF EXISTS mcp_resource;
DROP TABLE IF EXISTS mcp_prompt_template;
DROP TABLE IF EXISTS mcp_dynamic_tool;
DROP TABLE IF EXISTS mcp_data_source;
DROP TABLE IF EXISTS mcp_request_config;
DROP TABLE IF EXISTS mcp_user_token;
DROP TABLE IF EXISTS mcp_role;
DROP TABLE IF EXISTS mcp_user;

CREATE TABLE mcp_user (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '用户主键',
    username VARCHAR(64) NOT NULL COMMENT '登录用户名',
    password_hash VARCHAR(100) NOT NULL COMMENT 'BCrypt 加密后的管理端登录密码',
    display_name VARCHAR(64) NOT NULL COMMENT '展示名称',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_user_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MCP 用户表';

CREATE TABLE mcp_role (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '角色主键',
    role_code VARCHAR(64) NOT NULL COMMENT '角色编码',
    role_name VARCHAR(64) NOT NULL COMMENT '角色名称',
    description VARCHAR(255) NULL COMMENT '角色描述',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_role_code (role_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MCP 角色表';

CREATE TABLE mcp_user_role (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    user_id BIGINT NOT NULL COMMENT '用户 ID',
    role_code VARCHAR(64) NOT NULL COMMENT '角色编码',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_mcp_user_role (user_id, role_code),
    CONSTRAINT fk_mcp_user_role_user FOREIGN KEY (user_id) REFERENCES mcp_user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户角色关联表';

CREATE TABLE mcp_role_tool (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    role_code VARCHAR(64) NOT NULL COMMENT '角色编码',
    tool_name VARCHAR(128) NOT NULL COMMENT 'MCP 工具名',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_mcp_role_tool (role_code, tool_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='角色工具权限表';

CREATE TABLE mcp_role_prompt (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    role_code VARCHAR(64) NOT NULL COMMENT '角色编码',
    prompt_name VARCHAR(128) NOT NULL COMMENT 'MCP Prompt 名称',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_mcp_role_prompt (role_code, prompt_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='角色 Prompt 权限表';

CREATE TABLE mcp_role_resource (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    role_code VARCHAR(64) NOT NULL COMMENT '角色编码',
    resource_uri VARCHAR(255) NOT NULL COMMENT 'MCP Resource URI',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_mcp_role_resource (role_code, resource_uri)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='角色 Resource 权限表';

CREATE TABLE mcp_user_token (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT 'Token 主键',
    user_id BIGINT NOT NULL COMMENT '用户 ID',
    project_key VARCHAR(64) NOT NULL DEFAULT 'default' COMMENT '绑定的项目/环境标识',
    token_name VARCHAR(64) NOT NULL COMMENT 'Token 名称',
    token_hash CHAR(64) NOT NULL COMMENT 'Token 的 SHA-256 哈希值，用于鉴权查询',
    token_encrypted TEXT NULL COMMENT 'AES 加密后的 Token，仅管理后台需要时使用',
    token_prefix VARCHAR(32) NOT NULL COMMENT 'Token 展示前缀，避免泄露完整 Token',
    permissions JSON NULL COMMENT 'Token 权限范围',
    expire_time DATETIME NULL COMMENT '过期时间',
    last_used_time DATETIME NULL COMMENT '最后使用时间',
    last_used_ip VARCHAR(64) NULL COMMENT '最后使用 IP',
    is_active TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_mcp_user_token_hash (token_hash),
    CONSTRAINT fk_mcp_user_token_user FOREIGN KEY (user_id) REFERENCES mcp_user (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MCP Token 表';

CREATE TABLE mcp_user_tool_selection (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    token_id BIGINT NOT NULL COMMENT 'Token ID',
    tool_name VARCHAR(128) NOT NULL COMMENT '工具名',
    tool_type VARCHAR(32) NOT NULL COMMENT 'BUILTIN / DYNAMIC',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    KEY idx_mcp_tool_selection_token (token_id),
    CONSTRAINT fk_mcp_tool_selection_token FOREIGN KEY (token_id) REFERENCES mcp_user_token (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Token 工具选择表';

CREATE TABLE mcp_user_prompt_selection (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    token_id BIGINT NOT NULL COMMENT 'Token ID',
    prompt_name VARCHAR(128) NOT NULL COMMENT 'MCP Prompt 名称',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    KEY idx_mcp_prompt_selection_token (token_id),
    CONSTRAINT fk_mcp_prompt_selection_token FOREIGN KEY (token_id) REFERENCES mcp_user_token (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Token Prompt 选择表';

CREATE TABLE mcp_user_resource_selection (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    token_id BIGINT NOT NULL COMMENT 'Token ID',
    resource_uri VARCHAR(255) NOT NULL COMMENT 'MCP Resource URI',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    KEY idx_mcp_resource_selection_token (token_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Token Resource 选择表';

CREATE TABLE mcp_dynamic_tool (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    tool_name VARCHAR(128) NOT NULL COMMENT 'MCP 工具名',
    tool_description TEXT NOT NULL COMMENT '工具描述',
    input_schema JSON NOT NULL COMMENT 'MCP inputSchema',
    groovy_script TEXT NOT NULL COMMENT 'Groovy 脚本',
    linked_request_keys JSON NOT NULL COMMENT '允许 runRequest 调用的配置 key',
    linked_data_source_ids JSON NOT NULL COMMENT '允许 runSql 查询的数据源 id',
    linked_feishu_tool_names JSON NULL COMMENT '允许调用的飞书远程 MCP 工具名',
    linked_remote_credentials JSON NULL COMMENT '远程 MCP 凭证引用',
    linked_mcp_keys JSON NULL COMMENT '关联的 MCP 能力 key',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    publish_status TINYINT NOT NULL DEFAULT 0 COMMENT '发布状态：0-草稿，1-已上架不公开，2-已上架公开',
    UNIQUE KEY uk_mcp_dynamic_tool_name (tool_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='动态工具表';

CREATE TABLE mcp_prompt_template (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    prompt_name VARCHAR(128) NOT NULL COMMENT 'MCP Prompt 名称',
    title VARCHAR(128) NOT NULL COMMENT '展示标题',
    description TEXT NULL COMMENT 'Prompt 描述',
    arguments_schema JSON NOT NULL COMMENT 'MCP Prompt 参数定义 JSON 数组',
    template_content MEDIUMTEXT NOT NULL COMMENT 'Prompt 模板内容',
    linked_tool_names JSON NOT NULL COMMENT '建议使用的工具名',
    creator_id BIGINT NULL COMMENT '创建者用户 ID',
    is_enabled TINYINT NOT NULL DEFAULT 0 COMMENT '是否启用',
    publish_status TINYINT NOT NULL DEFAULT 0 COMMENT '发布状态：0-草稿，1-已上架不公开，2-已上架公开',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_prompt_template_name (prompt_name),
    KEY idx_mcp_prompt_template_creator (creator_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Prompt 模板表';

CREATE TABLE mcp_resource (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    resource_uri VARCHAR(255) NOT NULL COMMENT 'MCP Resource URI',
    name VARCHAR(128) NOT NULL COMMENT '资源名称',
    description TEXT NULL COMMENT '资源描述',
    mime_type VARCHAR(128) NOT NULL DEFAULT 'text/markdown' COMMENT '资源 MIME 类型',
    object_key VARCHAR(512) NOT NULL COMMENT '对象存储 key',
    file_name VARCHAR(255) NULL COMMENT '原始文件名',
    file_size BIGINT NULL COMMENT '文件大小',
    creator_id BIGINT NULL COMMENT '创建者用户 ID',
    is_enabled TINYINT NOT NULL DEFAULT 0 COMMENT '是否启用',
    publish_status TINYINT NOT NULL DEFAULT 0 COMMENT '发布状态：0-草稿，1-已上架不公开，2-已上架公开',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_resource_uri (resource_uri),
    KEY idx_mcp_resource_creator (creator_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MCP Resource 资源表';

CREATE TABLE mcp_skill (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    skill_code VARCHAR(32) NOT NULL COMMENT 'Skill 编码，如 SKILL0000000001',
    name VARCHAR(128) NOT NULL COMMENT 'Skill 名称',
    description TEXT NULL COMMENT 'Skill 描述，用于 Agent 判断何时使用',
    category VARCHAR(64) NULL COMMENT '分类',
    object_key VARCHAR(512) NOT NULL COMMENT 'TOS 中的 SKILL.md 对象 key',
    file_name VARCHAR(255) NULL COMMENT '原始文件名',
    file_size BIGINT NULL COMMENT '文件大小',
    creator_id BIGINT NULL COMMENT '创建者用户 ID',
    is_enabled TINYINT NOT NULL DEFAULT 0 COMMENT '是否启用',
    publish_status TINYINT NOT NULL DEFAULT 0 COMMENT '发布状态：0-草稿，1-已上架不公开，2-已上架公开',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_skill_code (skill_code),
    KEY idx_mcp_skill_creator (creator_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MCP Skill 表';

CREATE TABLE mcp_community_like (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    target_type VARCHAR(32) NOT NULL COMMENT '点赞对象类型：SKILL、PROMPT、RESOURCE、DYNAMIC_TOOL、BUILTIN_TOOL',
    target_key VARCHAR(128) NOT NULL COMMENT '点赞对象键：数据库 ID 或内置 Tool 名称',
    user_id BIGINT NOT NULL COMMENT '点赞用户 ID',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    UNIQUE KEY uk_mcp_community_like_user_target (user_id, target_type, target_key),
    KEY idx_mcp_community_like_target (target_type, target_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='社区点赞表';

CREATE TABLE mcp_request_config (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    request_id VARCHAR(32) NOT NULL COMMENT '接口唯一 ID，例如 API0000000001',
    config_key VARCHAR(128) NOT NULL COMMENT '请求配置 key',
    name VARCHAR(128) NOT NULL COMMENT '配置名称',
    type VARCHAR(16) NOT NULL COMMENT '协议类型：HTTP、SOA、HESSIAN、MOCK',
    method VARCHAR(16) NULL COMMENT 'HTTP 方法：GET、POST 等；MOCK 类型可为 MOCK',
    url TEXT NULL COMMENT '请求 URL',
    headers JSON NULL COMMENT '请求头 JSON',
    body_template TEXT NULL COMMENT '请求体模板',
    params_default JSON NULL COMMENT '调试及运行时默认参数 JSON',
    connect_timeout_ms INT NOT NULL DEFAULT 5000 COMMENT '连接超时毫秒',
    read_timeout_ms INT NOT NULL DEFAULT 15000 COMMENT '读取超时毫秒',
    service_name VARCHAR(255) NULL COMMENT 'SOA/Hessian 服务名称',
    method_name VARCHAR(255) NULL COMMENT 'SOA/Hessian 方法名称',
    args_schema JSON NULL COMMENT 'SOA/Hessian 参数 schema JSON',
    creator_id BIGINT NULL COMMENT '创建者用户 ID',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    rate_limit_per_minute INT NOT NULL DEFAULT 0 COMMENT '每分钟限流次数，0 表示不限制',
    publish_status TINYINT NOT NULL DEFAULT 0 COMMENT '发布状态：0-草稿，1-已上架不公开，2-已上架公开',
    description TEXT NULL COMMENT '接口描述',
    category VARCHAR(64) NULL COMMENT '接口分类',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_request_config_request_id (request_id),
    UNIQUE KEY uk_mcp_request_config_key (config_key),
    KEY idx_mcp_request_config_creator (creator_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='请求配置表';

CREATE TABLE mcp_data_source (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    name VARCHAR(128) NOT NULL COMMENT '数据源名称',
    datasource_key VARCHAR(128) NOT NULL COMMENT '数据源唯一 key',
    db_type VARCHAR(16) NOT NULL COMMENT '数据库类型：MYSQL、TIDB',
    jdbc_url TEXT NOT NULL COMMENT 'JDBC URL',
    username VARCHAR(128) NOT NULL COMMENT '数据库用户名',
    password_encrypted TEXT NOT NULL COMMENT 'AES 加密后的数据库密码',
    extra_jdbc_props JSON NULL COMMENT '额外 JDBC 参数 JSON',
    description TEXT NULL COMMENT '数据源说明',
    publish_status TINYINT NOT NULL DEFAULT 0 COMMENT '发布状态：0-草稿，1-已发布',
    last_operator_id BIGINT NULL COMMENT '最近操作人用户 ID',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_data_source_key (datasource_key),
    KEY idx_mcp_data_source_publish (publish_status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='外部数据源配置表';

CREATE TABLE mcp_upstream_api (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    project_key VARCHAR(64) NOT NULL DEFAULT 'default' COMMENT '项目/环境标识',
    provider_key VARCHAR(64) NOT NULL COMMENT '上游唯一标识，例如 zhixia',
    name VARCHAR(128) NOT NULL COMMENT '展示名称',
    protocol VARCHAR(32) NOT NULL DEFAULT 'MCP_HTTP' COMMENT '协议类型',
    base_url VARCHAR(512) NOT NULL COMMENT 'MCP 服务地址',
    model_name VARCHAR(128) NOT NULL DEFAULT '' COMMENT 'OPENAI 协议的模型名，例如 deepseek-chat',
    api_key_encrypted TEXT NOT NULL COMMENT 'AES 加密后的 API Key，空表示回退 .env',
    api_key_hint VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'Key 尾号提示',
    is_enabled TINYINT NOT NULL DEFAULT 1 COMMENT '是否启用',
    description TEXT NULL COMMENT '说明',
    last_operator_id BIGINT NULL COMMENT '最近操作人用户 ID',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_upstream_project_provider (project_key, provider_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='上游 MCP 数据源配置表';

INSERT INTO mcp_upstream_api
    (project_key, provider_key, name, protocol, base_url, model_name, api_key_encrypted, api_key_hint, is_enabled, description)
VALUES
    ('default', 'zhixia', '知虾 Shopee 数据源', 'MCP_HTTP',
     'https://api.menglar.com/gateway/ai/mcp/shopee-service/mcp', '', '', '', 1,
     'Shopee 市场数据上游；Key 留空时回退到后端 .env'),
    ('default', 'model', 'Agent 模型（OpenAI 兼容）', 'OPENAI',
     'https://api.deepseek.com/v1', 'deepseek-chat', '', '', 1,
     'Agent 建议与工具决策使用的默认模型；换供应商/Key/模型改这里，30 秒内生效'),
    ('default', 'model_listing', 'Agent 模型 · Listing 创作', 'OPENAI', '', '', '', '', 1,
     'Listing 自查工具决策；地址留空表示跟随默认 model'),
    ('default', 'model_material', 'Agent 模型 · 素材匹配', 'OPENAI', '', '', '', '', 1,
     '检索失败后的查询/占位图决策；地址留空跟随默认 model'),
    ('default', 'model_compliance', 'Agent 模型 · 合规审核', 'OPENAI', '', '', '', '', 1,
     '审核收尾的问题排查/升级人工决策；地址留空跟随默认 model'),
    ('default', 'model_advice', 'Agent 模型 · 建议层（G1-G4 / 选片）', 'OPENAI', '', '', '', '', 1,
     'Gate 建议与选片建议；地址留空跟随默认 model');

CREATE TABLE mcp_config_version (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    upstream_id BIGINT NOT NULL COMMENT '上游配置 ID',
    provider_key VARCHAR(64) NOT NULL COMMENT '上游标识',
    action VARCHAR(32) NOT NULL COMMENT 'CREATE / UPDATE / ROLLBACK',
    before_json TEXT NULL COMMENT '变更前快照，不含密钥',
    after_json TEXT NULL COMMENT '变更后快照，不含密钥',
    operator_id BIGINT NULL COMMENT '操作人用户 ID',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY idx_config_version_upstream (upstream_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='上游配置变更历史';

CREATE TABLE mcp_audit_log (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    create_time DATETIME NOT NULL COMMENT '创建时间',
    user_id BIGINT NULL COMMENT '用户 ID',
    user_name VARCHAR(64) NULL COMMENT '用户名',
    tool_name VARCHAR(128) NULL COMMENT '工具名',
    request_params TEXT NULL COMMENT '请求参数摘要',
    response_summary TEXT NULL COMMENT '响应摘要',
    status VARCHAR(32) NULL COMMENT '状态',
    error_message TEXT NULL COMMENT '错误信息',
    duration_ms BIGINT NULL COMMENT '耗时毫秒',
    KEY idx_mcp_audit_log_tool (tool_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='MCP 审计日志表';

-- demo-admin 的默认密码为 admin123，生产环境必须由后台重置为个人密码。
INSERT INTO mcp_user (id, username, password_hash, display_name, is_enabled) VALUES
(10001, 'demo-admin', '$2a$10$0BkEfhsDbdilg8opNJg.4ehtPFmuAp.0wEk.5qms2hcxFToCblbz2', '本地演示管理员', 1);

INSERT INTO mcp_role (role_code, role_name, description, is_enabled) VALUES
('ADMIN', '系统管理员', '拥有全部工具权限', 1),
('DEVELOPER', '开发者', '可使用开发调试工具', 1);

INSERT INTO mcp_user_role (user_id, role_code) VALUES
(10001, 'ADMIN'),
(10001, 'DEVELOPER');

INSERT INTO mcp_role_tool (role_code, tool_name) VALUES
('ADMIN', 'hello'),
('ADMIN', 'call_tool'),
('ADMIN', 'current_time'),
('ADMIN', 'system_info'),
('ADMIN', 'calculate'),
('ADMIN', 'create_request_config'),
('ADMIN', 'list_request_configs'),
('ADMIN', 'create_dynamic_tool'),
('ADMIN', 'list_dynamic_tools'),
('ADMIN', 'update_dynamic_tool_script'),
('ADMIN', 'create_resource'),
('ADMIN', 'list_mcp_prompts'),
('ADMIN', 'list_mcp_resources'),
('ADMIN', 'read_mcp_resource'),
('ADMIN', 'create_prompt'),
('ADMIN', 'render_prompt'),
('ADMIN', 'create_skill'),
('ADMIN', 'list_data_sources'),
('ADMIN', 'query_data_source'),
('ADMIN', 'get_skill'),
('ADMIN', 'search_qingyi_admin_logs'),
('ADMIN', 'run_repository_command'),
('ADMIN', 'echo_dynamic'),
('ADMIN', 'product_search'),
('ADMIN', 'competitor_snapshot'),
('ADMIN', 'review_sample'),
('ADMIN', 'supplier_quote'),
('ADMIN', 'platform_rule_search'),
('ADMIN', 'listing_validate'),
('ADMIN', 'shopee_category_list'),
('ADMIN', 'shopee_market_overview'),
('ADMIN', 'shopee_item_ranking'),
('ADMIN', 'shopee_keyword_ranking'),
('ADMIN', 'search_tools'),
('ADMIN', 'text_stats');

-- 原始 Token yf_mcp_dev_token 只用于本地 curl/Agent 演示，数据库只保存它的 SHA-256 哈希。
INSERT INTO mcp_user_token (
    id, user_id, project_key, token_name, token_hash, token_encrypted, token_prefix, permissions, is_active
) VALUES (
    1,
    10001,
    'default',
    'qingyi 本地演示 Token',
    'fcecf3f0cb0c58e014cee5b3343b0cbda69a5c3e8adc28a9814737f80573a3db',
    NULL,
    'yf_mcp_dev_token...',
    JSON_ARRAY('mcp:tools:read', 'mcp:tools:call'),
    1
);

INSERT INTO mcp_user_tool_selection (token_id, tool_name, tool_type, is_enabled) VALUES
(1, 'hello', 'BUILTIN', 1),
(1, 'current_time', 'BUILTIN', 1),
(1, 'system_info', 'BUILTIN', 1),
(1, 'calculate', 'BUILTIN', 1),
(1, 'product_search', 'BUILTIN', 1),
(1, 'competitor_snapshot', 'BUILTIN', 1),
(1, 'review_sample', 'BUILTIN', 1),
(1, 'supplier_quote', 'BUILTIN', 1),
(1, 'platform_rule_search', 'BUILTIN', 1),
(1, 'listing_validate', 'BUILTIN', 1),
(1, 'shopee_category_list', 'BUILTIN', 1),
(1, 'shopee_market_overview', 'BUILTIN', 1),
(1, 'shopee_item_ranking', 'BUILTIN', 1),
(1, 'shopee_keyword_ranking', 'BUILTIN', 1),
(1, 'search_tools', 'BUILTIN', 1),
(1, 'text_stats', 'DYNAMIC', 1);

INSERT INTO mcp_request_config (
    request_id, config_key, name, type, method, url, headers, body_template, params_default,
    connect_timeout_ms, read_timeout_ms, creator_id, is_enabled, rate_limit_per_minute,
    publish_status, description, category
) VALUES (
    'API0000000001',
    'demo_clock',
    '演示时钟',
    'MOCK',
    'MOCK',
    '',
    JSON_OBJECT(),
    '',
    JSON_OBJECT('message', '默认消息'),
    5000,
    15000,
    10001,
    1,
    60,
    2,
    '用于演示动态工具通过 runRequest 调用请求配置',
    '演示'
);

INSERT INTO mcp_dynamic_tool (
    tool_name, tool_description, input_schema, groovy_script, linked_request_keys, linked_data_source_ids, is_enabled, publish_status
) VALUES (
    'echo_dynamic',
    '动态工具示例：回显输入参数，并演示通过 runRequest 调用白名单请求配置。',
    JSON_OBJECT(
      'type', 'object',
      'properties', JSON_OBJECT('message', JSON_OBJECT('type', 'string', 'description', '要回显的内容')),
      'required', JSON_ARRAY('message')
    ),
    'def clock = runRequest.runRequest("demo_clock", [message: params.message])
return [
  message: params.message,
  currentUser: userName,
  clock: clock
]',
    JSON_ARRAY('demo_clock'),
    JSON_ARRAY(),
    1,
    2
);

INSERT INTO mcp_dynamic_tool (
    tool_name, tool_description, input_schema, groovy_script, linked_request_keys, linked_data_source_ids, is_enabled, publish_status
) VALUES (
    'text_stats',
    '通用文本统计：返回字符数、去空白字符数、词数、行数和预计阅读时长（按 300 字/分钟估算），适合发布前快速检查文案长度。',
    JSON_OBJECT(
      'type', 'object',
      'properties', JSON_OBJECT('text', JSON_OBJECT('type', 'string', 'description', '要统计的文本内容')),
      'required', JSON_ARRAY('text')
    ),
    'def text = (params.text ?: "").toString()

def chars = text.length()
def charsNoSpace = text.replaceAll(/\s/, "").length()
def words = (text =~ /\S+/).count
def lines = text ? text.readLines().size() : 0
def readingSeconds = charsNoSpace == 0 ? 0 : (charsNoSpace + 299).intdiv(300)

return [
    chars: chars,
    chars_no_space: charsNoSpace,
    words: words,
    lines: lines,
    reading_seconds: readingSeconds
]',
    JSON_ARRAY(),
    JSON_ARRAY(),
    1,
    2
);

-- ============ 离线 Tool 治理 ============
-- 由定时治理 Job 写入：一对疑似重复/相近的工具 + 规则结论，人工在管理台标记忽略或待合并。
-- 语义相似不代表功能相同，所以这里只存建议，不做自动合并或删除。
CREATE TABLE mcp_tool_governance_finding (
    id BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '主键',
    batch_id VARCHAR(64) NOT NULL COMMENT '扫描批次号',
    tool_a VARCHAR(128) NOT NULL COMMENT '工具 A（字典序较小者）',
    tool_b VARCHAR(128) NOT NULL COMMENT '工具 B',
    score DECIMAL(6,4) NOT NULL COMMENT '相似度 0-1',
    method VARCHAR(32) NOT NULL DEFAULT 'lexical' COMMENT '相似度算法：embedding / lexical',
    verdict VARCHAR(32) NOT NULL COMMENT '规则结论：DUPLICATE / LIKELY_DUPLICATE / REVIEW',
    reason VARCHAR(512) NULL COMMENT '判定依据',
    status VARCHAR(16) NOT NULL DEFAULT 'PENDING' COMMENT '人工结论：PENDING / IGNORED / MERGE_PLANNED',
    create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '生成时间',
    update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    UNIQUE KEY uk_mcp_tool_governance_pair (tool_a, tool_b),
    KEY idx_mcp_tool_governance_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='Tool 治理建议表';
