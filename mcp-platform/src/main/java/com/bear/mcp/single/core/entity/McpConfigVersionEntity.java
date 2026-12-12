package com.bear.mcp.single.core.entity;

import lombok.Data;

import java.util.Date;

/** 对应 mcp_config_version 表：每次上游配置变更留一份前后快照（不存密钥明文）。 */
@Data
public class McpConfigVersionEntity {
    /** 主键。 */
    private Long id;
    /** 上游配置 ID。 */
    private Long upstreamId;
    /** 上游标识，便于按 provider 查历史。 */
    private String providerKey;
    /** 动作：CREATE / UPDATE / ROLLBACK。 */
    private String action;
    /** 变更前快照 JSON（不含密钥）。 */
    private String beforeJson;
    /** 变更后快照 JSON（不含密钥）。 */
    private String afterJson;
    /** 操作人用户 ID。 */
    private Long operatorId;
    /** 变更时间。 */
    private Date createTime;
}
