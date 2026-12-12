package com.bear.mcp.single.core.tools;

import java.util.List;

/**
 * 内置工具对象清单（不含 call_tool 自身）。
 *
 * <p>单独抽成 Bean 是为了让 {@link ToolInvoker} 能按名称调用内置工具，
 * 又不会和 {@code ToolCallbackProvider} 形成循环依赖。</p>
 */
public record BuiltinToolObjects(List<Object> tools) {
}
