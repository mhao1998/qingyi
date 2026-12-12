package com.bear.mcp.single.core.entity;

import lombok.Data;

import java.util.Date;

/** 对应 mcp_upstream_api 表，保存上游数据源（MCP 协议）地址与密钥。 */
@Data
public class McpUpstreamApiEntity {
    /** 主键。 */
    private Long id;
    /** 项目/环境标识，默认 default；同一项目内 providerKey 唯一。 */
    private String projectKey;
    /** 上游唯一标识，例如 zhixia。 */
    private String providerKey;
    /** 展示名称。 */
    private String name;
    /** 协议类型，当前固定 MCP_HTTP。 */
    private String protocol;
    /** MCP 服务地址。 */
    private String baseUrl;
    /** OPENAI 协议下要调用的模型名，例如 deepseek-chat；其它协议为空。 */
    private String modelName;
    /** AES 加密后的 API Key；为空表示回退到后端环境变量。 */
    private String apiKeyEncrypted;
    /** Key 尾号提示，便于确认当前使用的是哪把 Key。 */
    private String apiKeyHint;
    /** 是否启用。 */
    private Integer isEnabled;
    /** 说明。 */
    private String description;
    /** 最近操作人用户 ID。 */
    private Long lastOperatorId;
    /** 创建时间。 */
    private Date createTime;
    /** 更新时间。 */
    private Date updateTime;
}
