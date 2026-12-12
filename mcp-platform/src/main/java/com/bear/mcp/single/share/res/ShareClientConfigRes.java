package com.bear.mcp.single.share.res;

import lombok.Data;

/** 面向不同 MCP 客户端的配置结果。 */
@Data
public class ShareClientConfigRes {
    /** 客户端标识：cursor / claude / codex / json。 */
    private String client;

    /** 客户端展示名称。 */
    private String label;

    /** MCP 服务名。 */
    private String serverName;

    /** MCP 服务地址。 */
    private String mcpUrl;

    /** 通用 mcpServers JSON。 */
    private String configJson;

    /** 可直接复制的配置内容：命令、TOML 或 JSON。 */
    private String content;

    /** 内容语言：bash / toml / json。 */
    private String language;

    /** 建议写入的文件或位置。 */
    private String filename;

    /** Cursor 一键安装链接，仅 cursor 客户端返回。 */
    private String deeplink;
}
