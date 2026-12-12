package com.bear.mcp.single.core.tools;

import org.springframework.ai.tool.ToolCallback;
import org.springframework.ai.tool.method.MethodToolCallbackProvider;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;

/** 内置工具按名称调用：给 call_tool 元工具做路由。 */
@Service
public class ToolInvoker {

    private final BuiltinToolObjects toolObjects;
    private volatile Map<String, ToolCallback> callbacks;

    public ToolInvoker(BuiltinToolObjects toolObjects) {
        this.toolObjects = toolObjects;
    }

    public Optional<ToolCallback> find(String toolName) {
        if (toolName == null || toolName.isBlank()) {
            return Optional.empty();
        }
        return Optional.ofNullable(registry().get(toolName));
    }

    private Map<String, ToolCallback> registry() {
        Map<String, ToolCallback> local = callbacks;
        if (local != null) {
            return local;
        }
        synchronized (this) {
            if (callbacks == null) {
                Map<String, ToolCallback> built = new LinkedHashMap<>();
                ToolCallback[] array = MethodToolCallbackProvider.builder()
                        .toolObjects(toolObjects.tools().toArray())
                        .build()
                        .getToolCallbacks();
                for (ToolCallback callback : array) {
                    built.put(callback.getToolDefinition().name(), callback);
                }
                callbacks = built;
            }
            return callbacks;
        }
    }
}
