package com.bear.mcp.single.admin.res;

import lombok.Data;

import java.util.Date;

/** 上游 API 展示对象，不回传密钥明文。 */
@Data
public class AdminUpstreamApiRes {
    private Long id;
    /** 项目/环境标识。 */
    private String projectKey;
    private String providerKey;
    private String name;
    private String protocol;
    private String baseUrl;
    /** OPENAI 协议下的模型名。 */
    private String modelName;
    /** 密钥尾号，例如 ****a1b2；未配置时为空。 */
    private String apiKeyHint;
    /** 是否已配置密钥。 */
    private Boolean apiKeySet;
    private Integer isEnabled;
    private String description;
    private Long lastOperatorId;
    private Date createTime;
    private Date updateTime;
}
