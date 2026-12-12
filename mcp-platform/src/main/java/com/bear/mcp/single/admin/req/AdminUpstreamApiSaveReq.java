package com.bear.mcp.single.admin.req;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import lombok.Data;

/** 上游 API 保存请求。 */
@Data
public class AdminUpstreamApiSaveReq {
    /** 项目/环境标识，创建后不可修改；留空表示 default。 */
    @Pattern(regexp = "^$|^[A-Za-z0-9_-]{1,64}$", message = "项目标识只能是字母、数字、下划线或短横线")
    private String projectKey;

    /** 上游标识，创建后不可修改。 */
    @NotBlank(message = "上游标识不能为空")
    @Size(max = 64, message = "上游标识长度不能超过 64")
    private String providerKey;

    /** 展示名称。 */
    @NotBlank(message = "名称不能为空")
    @Size(max = 128, message = "名称长度不能超过 128")
    private String name;

    /** 协议类型，默认 MCP_HTTP。 */
    private String protocol;

    /** MCP 服务地址；OPENAI 协议留空表示跟随默认 model。 */
    @Size(max = 512, message = "服务地址长度不能超过 512")
    private String baseUrl;

    /** OPENAI 协议下的模型名；其它协议可留空。 */
    @Size(max = 128, message = "模型名长度不能超过 128")
    private String modelName;

    /** 新的 API Key；留空表示不修改。 */
    private String apiKey;

    /** 是否启用：1 启用，0 停用。 */
    private Integer isEnabled;

    /** 说明。 */
    private String description;
}
