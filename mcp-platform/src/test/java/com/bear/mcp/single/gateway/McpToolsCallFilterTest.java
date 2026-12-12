package com.bear.mcp.single.gateway;

import com.bear.mcp.single.core.audit.AuditLogService;
import com.bear.mcp.single.core.context.McpDomainContext;
import com.bear.mcp.single.core.context.McpUserContext;
import com.bear.mcp.single.core.context.McpUserContextHolder;
import com.bear.mcp.single.core.dynamic.DynamicToolService;
import com.bear.mcp.single.core.selection.ToolSelectionService;
import com.bear.mcp.single.core.tools.ToolResultLimiter;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.servlet.http.HttpServletResponse;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.nio.charset.StandardCharsets;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.atomic.AtomicBoolean;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

/**
 * tools/call 的域过滤：/mcp/{domain} 只放行本域工具，且不绕过原有 Token 权限校验。
 */
class McpToolsCallFilterTest {

    private static final String SUCCESS_RESPONSE =
            "{\"jsonrpc\":\"2.0\",\"id\":1,\"result\":{\"content\":[{\"type\":\"text\",\"text\":\"ok\"}]}}";

    private DynamicToolService dynamicToolService;
    private ToolSelectionService toolSelectionService;
    private AuditLogService auditLogService;
    private McpToolsCallFilter filter;

    @BeforeEach
    void setUp() {
        dynamicToolService = mock(DynamicToolService.class);
        toolSelectionService = mock(ToolSelectionService.class);
        auditLogService = mock(AuditLogService.class);
        filter = new McpToolsCallFilter(dynamicToolService, toolSelectionService, auditLogService,
                new ToolResultLimiter(8000), new ObjectMapper());
        setPermissions(Set.of());
        when(toolSelectionService.isToolSelected(anyLong(), anyString())).thenReturn(true);
    }

    private void setPermissions(Set<String> permissions) {
        McpUserContextHolder.set(new McpUserContext(1L, 2L, "tester", Set.of("VIEWER"),
                Set.of("listing_validate", "product_search", "echo_dynamic"),
                Set.of(), Set.of(), permissions, null, "127.0.0.1"));
    }

    @AfterEach
    void tearDown() {
        McpUserContextHolder.clear();
        McpDomainContext.clear();
    }

    @Test
    void rejectsCrossDomainToolAndRecordsAudit() throws Exception {
        McpDomainContext.set("compliance");
        AtomicBoolean invoked = new AtomicBoolean(false);

        MockHttpServletResponse response = callTool("product_search", invoked);

        assertFalse(invoked.get(), "跨域调用不应继续进入 Spring AI / 动态工具执行");
        String body = response.getContentAsString();
        assertTrue(body.contains("\"error\""));
        assertTrue(body.contains("工具 product_search 不属于 /mcp/compliance 业务域"));
        verify(auditLogService).recordToolCall(eq(1L), eq("tester"), eq("product_search"), eq("ERROR"),
                anyLong(), anyString(), isNull(), contains("/mcp/compliance"));
    }

    @Test
    void rejectsDynamicToolOnDomainEndpoint() throws Exception {
        McpDomainContext.set("compliance");
        AtomicBoolean invoked = new AtomicBoolean(false);

        MockHttpServletResponse response = callTool("echo_dynamic", invoked);

        assertFalse(invoked.get());
        assertTrue(response.getContentAsString().contains("不属于 /mcp/compliance"));
    }

    @Test
    void allowsToolInsideDomain() throws Exception {
        McpDomainContext.set("compliance");
        when(dynamicToolService.findEnabledByName("listing_validate")).thenReturn(Optional.empty());
        AtomicBoolean invoked = new AtomicBoolean(false);

        MockHttpServletResponse response = callTool("listing_validate", invoked);

        assertTrue(invoked.get());
        assertTrue(response.getContentAsString().contains("\"text\":\"ok\""));
        verify(auditLogService).recordToolCall(eq(1L), eq("tester"), eq("listing_validate"), eq("SUCCESS"),
                anyLong(), anyString(), anyString(), isNull());
    }

    @Test
    void plainEndpointStillAllowsAnyDomain() throws Exception {
        when(dynamicToolService.findEnabledByName("product_search")).thenReturn(Optional.empty());
        AtomicBoolean invoked = new AtomicBoolean(false);

        MockHttpServletResponse response = callTool("product_search", invoked);

        assertTrue(invoked.get(), "/mcp 全量端点不做域限制");
        assertTrue(response.getContentAsString().contains("\"text\":\"ok\""));
    }

    @Test
    void stillChecksTokenPermissionInsideDomain() throws Exception {
        McpDomainContext.set("compliance");
        when(toolSelectionService.isToolSelected(2L, "listing_validate")).thenReturn(false);
        AtomicBoolean invoked = new AtomicBoolean(false);

        MockHttpServletResponse response = callTool("listing_validate", invoked);

        assertFalse(invoked.get(), "域校验通过后仍要继续校验 Token 权限");
        assertTrue(response.getContentAsString().contains("未获授权"));
    }

    @Test
    void rejectsToolOutsideTokenDomainScope() throws Exception {
        setPermissions(Set.of("mcp:tools:read", "mcp:tools:call", "domain:compliance"));
        AtomicBoolean invoked = new AtomicBoolean(false);

        // 没有 /mcp/{domain} 前缀，但 Token 只授权 compliance，catalog 工具仍应被拒
        MockHttpServletResponse response = callTool("product_search", invoked);

        assertFalse(invoked.get());
        assertTrue(response.getContentAsString().contains("未获授权访问工具所在业务域"));
        verify(auditLogService).recordToolCall(eq(1L), eq("tester"), eq("product_search"), eq("ERROR"),
                anyLong(), anyString(), isNull(), contains("业务域"));
    }

    @Test
    void rejectsDynamicToolUnderTokenScope() throws Exception {
        setPermissions(Set.of("domain:compliance"));
        AtomicBoolean invoked = new AtomicBoolean(false);

        MockHttpServletResponse response = callTool("echo_dynamic", invoked);

        assertFalse(invoked.get(), "动态工具没有域归属，配了域 scope 的 Token 不能调用");
        assertTrue(response.getContentAsString().contains("业务域"));
    }

    private MockHttpServletResponse callTool(String toolName, AtomicBoolean chainInvoked) throws Exception {
        String body = "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/call\",\"params\":{\"name\":\""
                + toolName + "\",\"arguments\":{}}}";
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp");
        request.setContentType("application/json");
        request.setContent(body.getBytes(StandardCharsets.UTF_8));
        MockHttpServletResponse response = new MockHttpServletResponse();

        filter.doFilter(request, response, (req, res) -> {
            chainInvoked.set(true);
            HttpServletResponse httpResponse = (HttpServletResponse) res;
            httpResponse.setContentType("application/json;charset=UTF-8");
            httpResponse.getWriter().write(SUCCESS_RESPONSE);
        });
        return response;
    }
}
