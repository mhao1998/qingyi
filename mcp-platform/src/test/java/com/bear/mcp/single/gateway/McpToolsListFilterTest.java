package com.bear.mcp.single.gateway;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONArray;
import com.alibaba.fastjson.JSONObject;
import com.bear.mcp.single.core.context.McpDomainContext;
import com.bear.mcp.single.core.context.McpUserContext;
import com.bear.mcp.single.core.context.McpUserContextHolder;
import com.bear.mcp.single.core.dynamic.DynamicToolService;
import com.bear.mcp.single.core.dynamic.ToolInfo;
import jakarta.servlet.http.HttpServletResponse;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anySet;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.when;

/**
 * tools/list 的域过滤：/mcp/{domain} 只返回该业务域工具，动态工具只在全量端点可见。
 */
class McpToolsListFilterTest {

    private static final String TOOLS_LIST_REQUEST =
            "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"tools/list\"}";

    /** 模拟 Spring AI 生成的原始响应：只有内置工具的完整 schema。 */
    private static final String SPRING_AI_RESPONSE = """
            {"jsonrpc":"2.0","id":1,"result":{"tools":[
              {"name":"listing_validate","description":"","inputSchema":{"type":"object","properties":{}}},
              {"name":"product_search","description":"","inputSchema":{"type":"object","properties":{}}},
              {"name":"hello","description":"","inputSchema":{"type":"object","properties":{}}}
            ]}}
            """;

    private McpToolsListFilter filter;

    @BeforeEach
    void setUp() {
        DynamicToolService dynamicToolService = mock(DynamicToolService.class);
        when(dynamicToolService.getUserFinalTools(anyLong(), anyLong(), anySet()))
                .thenReturn(List.of(
                        new ToolInfo("listing_validate", "", "{}", DynamicToolService.TYPE_BUILTIN),
                        new ToolInfo("product_search", "", "{}", DynamicToolService.TYPE_BUILTIN),
                        new ToolInfo("echo_dynamic", "动态工具", "{\"type\":\"object\"}",
                                DynamicToolService.TYPE_DYNAMIC)));
        filter = new McpToolsListFilter(dynamicToolService);
        setPermissions(Set.of());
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
    void keepsOnlyDomainToolsOnDomainEndpoint() throws Exception {
        McpDomainContext.set("compliance");

        JSONArray tools = toolsOf(runToolsList());

        assertEquals(List.of("listing_validate"), names(tools));
    }

    @Test
    void domainEndpointExcludesDynamicToolsEvenWhenSelected() throws Exception {
        McpDomainContext.set("catalog");

        JSONArray tools = toolsOf(runToolsList());

        // product_search 属于 catalog；动态工具没有域归属，只在 /mcp 全量端点可见
        assertEquals(List.of("product_search"), names(tools));
    }

    @Test
    void fullEndpointKeepsBuiltinAndDynamicTools() throws Exception {
        JSONArray tools = toolsOf(runToolsList());

        assertEquals(List.of("listing_validate", "product_search", "echo_dynamic"), names(tools));
    }

    @Test
    void domainEndpointWithoutMatchingToolsReturnsEmptyList() throws Exception {
        McpDomainContext.set("platform");

        JSONArray tools = toolsOf(runToolsList());

        assertTrue(tools.isEmpty(), "当前 Token 没有 platform 域工具，应返回空列表而不是全量工具");
    }

    @Test
    void tokenDomainScopeFiltersFullEndpoint() throws Exception {
        setPermissions(Set.of("mcp:tools:read", "mcp:tools:call", "domain:compliance"));

        JSONArray tools = toolsOf(runToolsList());

        // 配了域 scope 后，即使访问 /mcp 全量端点也只保留授权域；动态工具无域归属，一并隐藏
        assertEquals(List.of("listing_validate"), names(tools));
    }

    @Test
    void tokenDomainScopeAndDomainEndpointBothApply() throws Exception {
        setPermissions(Set.of("domain:compliance"));
        McpDomainContext.set("market");

        JSONArray tools = toolsOf(runToolsList());

        assertTrue(tools.isEmpty(), "market 不在 Token scope 内，域端点应返回空列表");
    }

    private JSONObject runToolsList() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp");
        request.setContentType("application/json");
        request.setContent(TOOLS_LIST_REQUEST.getBytes(StandardCharsets.UTF_8));
        MockHttpServletResponse response = new MockHttpServletResponse();

        filter.doFilter(request, response, (req, res) -> {
            HttpServletResponse httpResponse = (HttpServletResponse) res;
            httpResponse.setContentType("application/json;charset=UTF-8");
            httpResponse.getWriter().write(SPRING_AI_RESPONSE);
        });

        return JSON.parseObject(response.getContentAsString());
    }

    private JSONArray toolsOf(JSONObject responseNode) {
        return responseNode.getJSONObject("result").getJSONArray("tools");
    }

    private List<String> names(JSONArray tools) {
        List<String> names = new ArrayList<>();
        for (int i = 0; i < tools.size(); i++) {
            names.add(tools.getJSONObject(i).getString("name"));
        }
        return names;
    }
}
