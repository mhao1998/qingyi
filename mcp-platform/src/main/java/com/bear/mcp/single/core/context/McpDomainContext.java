package com.bear.mcp.single.core.context;

/**
 * 当前请求的业务域。
 *
 * <p>当客户端连接 /mcp/{domain} 时由 McpDomainFilter 写入，tools/list 与 tools/call
 * 会据此只暴露/放行该域的工具；连接 /mcp 时为空，表示不限制。</p>
 */
public final class McpDomainContext {

    private static final ThreadLocal<String> HOLDER = new ThreadLocal<>();

    private McpDomainContext() {
    }

    public static void set(String domain) {
        HOLDER.set(domain);
    }

    public static String get() {
        return HOLDER.get();
    }

    public static void clear() {
        HOLDER.remove();
    }
}
