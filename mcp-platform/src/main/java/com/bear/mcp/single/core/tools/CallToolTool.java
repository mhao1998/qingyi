package com.bear.mcp.single.core.tools;

import com.bear.mcp.single.core.context.McpUserContext;
import com.bear.mcp.single.core.context.McpUserContextHolder;
import com.bear.mcp.single.core.dynamic.DynamicToolService;
import com.bear.mcp.single.core.groovy.ScriptResult;
import com.bear.mcp.single.core.selection.ToolSelectionService;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.ai.tool.ToolCallback;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;

/**
 * call_tool 元工具：用一个固定入口按名称调用其他已授权工具。
 *
 * <p>有些 MCP 客户端在 initialize 时只拉一次 tools/list 并缓存，无法感知后续新增的工具；
 * 提供这个元工具后，客户端只需认识 call_tool，就能渐进式调用中台里的其余能力。</p>
 *
 * <p>安全边界：外层的 call_tool 已由网关过滤器校验，内部目标工具还要再校验一次
 * 「角色资格 + Token 选择」，并禁止递归调用自身。</p>
 */
@Component
public class CallToolTool {

    public static final String TOOL_NAME = "call_tool";
    private static final TypeReference<Map<String, Object>> MAP_TYPE = new TypeReference<>() {
    };

    private final ToolInvoker toolInvoker;
    private final DynamicToolService dynamicToolService;
    private final ToolSelectionService toolSelectionService;
    private final ToolResultLimiter resultLimiter;
    private final ObjectMapper objectMapper;

    public CallToolTool(ToolInvoker toolInvoker,
                        DynamicToolService dynamicToolService,
                        ToolSelectionService toolSelectionService,
                        ToolResultLimiter resultLimiter,
                        ObjectMapper objectMapper) {
        this.toolInvoker = toolInvoker;
        this.dynamicToolService = dynamicToolService;
        this.toolSelectionService = toolSelectionService;
        this.resultLimiter = resultLimiter;
        this.objectMapper = objectMapper;
    }

    @Tool(name = TOOL_NAME,
            description = "按名称调用中台里已授权的另一个工具；arguments 传 JSON 对象字符串。"
                    + "当客户端只看到少量工具、或不确定该用哪个工具时，先用 search_tools 检索，再用 call_tool 调用。")
    public Map<String, Object> callTool(
            @ToolParam(description = "目标工具名，例如 product_search") String toolName,
            @ToolParam(description = "目标工具入参 JSON 字符串，例如 {\"keyword\":\"closet organizer\"}", required = false)
            String arguments) {

        McpUserContext context = McpUserContextHolder.get();
        if (context == null) {
            return failure("没有 MCP 请求上下文，无法校验权限");
        }
        String name = toolName == null ? "" : toolName.trim();
        if (name.isEmpty()) {
            return failure("toolName 不能为空");
        }
        if (TOOL_NAME.equals(name)) {
            return failure("call_tool 不能递归调用自身");
        }
        if (!context.allowedTools().contains(name)
                || !toolSelectionService.isToolSelected(context.tokenId(), name)) {
            return failure("当前 Token 未获授权调用工具: " + name);
        }
        // call_tool 是元工具，不能绕过 Token 的业务域 scope
        if (!context.domains().isEmpty()) {
            ToolCatalogTools.ToolMeta meta = ToolCatalogTools.metaOf(name);
            if (meta == null || !context.allowsDomain(meta.domain())) {
                return failure("当前 Token 未获授权访问工具所在业务域: " + name);
            }
        }

        Map<String, Object> args;
        try {
            args = parseArguments(arguments);
        } catch (Exception e) {
            return failure("arguments 必须是 JSON 对象字符串: " + e.getMessage());
        }

        Optional<ScriptResult> dynamic = dynamicToolService.findEnabledByName(name)
                .map(tool -> dynamicToolService.execute(name, args));
        if (dynamic.isPresent()) {
            ScriptResult result = dynamic.get();
            if (!result.success()) {
                return failure("工具执行失败: " + (result.errorMessage() == null ? "unknown" : result.errorMessage()));
            }
            return success(name, result.result(), result.durationMs());
        }

        Optional<ToolCallback> callback = toolInvoker.find(name);
        if (callback.isEmpty()) {
            return failure("工具不存在或未启用: " + name);
        }
        long startedAt = System.currentTimeMillis();
        try {
            String output = callback.get().call(objectMapper.writeValueAsString(args));
            return success(name, output, System.currentTimeMillis() - startedAt);
        } catch (Exception e) {
            return failure("工具执行失败: " + e.getMessage());
        }
    }

    private Map<String, Object> parseArguments(String arguments) throws Exception {
        if (arguments == null || arguments.isBlank()) {
            return Map.of();
        }
        return objectMapper.readValue(arguments, MAP_TYPE);
    }

    private Map<String, Object> success(String toolName, Object rawValue, long durationMs) {
        String text = rawValue instanceof String string ? string : toJson(rawValue);
        String limited = resultLimiter.limit(text);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", true);
        result.put("tool", toolName);
        result.put("truncated", limited != null && !limited.equals(text));
        result.put("duration_ms", durationMs);
        result.put("result", asJsonValue(limited));
        return result;
    }

    private Map<String, Object> failure(String message) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("success", false);
        result.put("error", message);
        return result;
    }

    /** 结果本身是 JSON 就展开，否则按字符串返回，避免二次转义。 */
    private Object asJsonValue(String text) {
        if (text == null || text.isBlank()) {
            return text;
        }
        try {
            return objectMapper.readTree(text);
        } catch (Exception ignored) {
            return text;
        }
    }

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (Exception e) {
            return String.valueOf(value);
        }
    }
}
