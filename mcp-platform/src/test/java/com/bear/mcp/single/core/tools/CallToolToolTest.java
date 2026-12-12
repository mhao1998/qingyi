package com.bear.mcp.single.core.tools;

import com.bear.mcp.single.core.context.McpUserContext;
import com.bear.mcp.single.core.context.McpUserContextHolder;
import com.bear.mcp.single.core.dynamic.DynamicToolService;
import com.bear.mcp.single.core.selection.ToolSelectionService;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * call_tool 是元工具，必须和普通 tools/call 一样受 Token 业务域 scope 约束。
 */
class CallToolToolTest {

    private final ToolSelectionService toolSelectionService = mock(ToolSelectionService.class);
    private final CallToolTool callTool = new CallToolTool(
            mock(ToolInvoker.class), mock(DynamicToolService.class), toolSelectionService,
            new ToolResultLimiter(8000), new ObjectMapper());

    @AfterEach
    void clearContext() {
        McpUserContextHolder.clear();
    }

    @Test
    void rejectsToolOutsideTokenDomain() {
        context(Set.of("mcp:tools:call", "domain:compliance"));
        when(toolSelectionService.isToolSelected(2L, "product_search")).thenReturn(true);

        Map<String, Object> result = callTool.callTool("product_search", "{}");

        assertEquals(false, result.get("success"));
        assertTrue(String.valueOf(result.get("error")).contains("业务域"));
    }

    @Test
    void rejectsDynamicToolWhenTokenIsScoped() {
        context(Set.of("domain:compliance"));
        when(toolSelectionService.isToolSelected(2L, "echo_dynamic")).thenReturn(true);

        Map<String, Object> result = callTool.callTool("echo_dynamic", "{}");

        assertEquals(false, result.get("success"));
        assertTrue(String.valueOf(result.get("error")).contains("业务域"));
    }

    private void context(Set<String> permissions) {
        McpUserContextHolder.set(new McpUserContext(1L, 2L, "tester", Set.of("VIEWER"),
                Set.of("product_search", "echo_dynamic"), Set.of(), Set.of(),
                permissions, null, "127.0.0.1"));
    }
}
