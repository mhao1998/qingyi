package com.bear.mcp.single.gateway;

import com.bear.mcp.single.core.context.McpDomainContext;
import jakarta.servlet.http.HttpServletRequest;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;

import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class McpDomainFilterTest {

    private final McpDomainFilter filter = new McpDomainFilter();

    @AfterEach
    void clearDomainContext() {
        McpDomainContext.clear();
    }

    @Test
    void rewritesDomainPathAndClearsContextAfterRequest() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp/compliance");
        MockHttpServletResponse response = new MockHttpServletResponse();
        AtomicReference<String> uri = new AtomicReference<>();
        AtomicReference<String> servletPath = new AtomicReference<>();
        AtomicReference<String> domain = new AtomicReference<>();

        filter.doFilter(request, response, (req, res) -> {
            HttpServletRequest httpRequest = (HttpServletRequest) req;
            uri.set(httpRequest.getRequestURI());
            servletPath.set(httpRequest.getServletPath());
            domain.set(McpDomainContext.get());
        });

        assertEquals("/mcp", uri.get(), "对下游必须表现为 /mcp，Spring AI 才能匹配到 Handler");
        assertEquals("/mcp", servletPath.get());
        assertEquals("compliance", domain.get());
        assertNull(McpDomainContext.get(), "请求结束后必须清理 ThreadLocal，避免线程复用串域");
    }

    @Test
    void keepsContextPathWhenRewriting() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/app/mcp/market");
        request.setContextPath("/app");
        MockHttpServletResponse response = new MockHttpServletResponse();
        AtomicReference<String> uri = new AtomicReference<>();

        filter.doFilter(request, response, (req, res) -> uri.set(((HttpServletRequest) req).getRequestURI()));

        assertEquals("/app/mcp", uri.get());
    }

    @Test
    void acceptsUpperCaseAndTrailingSlash() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp/Compliance/");
        MockHttpServletResponse response = new MockHttpServletResponse();
        AtomicReference<String> domain = new AtomicReference<>();

        filter.doFilter(request, response, (req, res) -> domain.set(McpDomainContext.get()));

        assertEquals("compliance", domain.get());
    }

    @Test
    void rejectsUnknownDomainWithoutInvokingChain() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp/unknown");
        MockHttpServletResponse response = new MockHttpServletResponse();
        AtomicBoolean invoked = new AtomicBoolean(false);

        filter.doFilter(request, response, (req, res) -> invoked.set(true));

        assertFalse(invoked.get());
        assertEquals(404, response.getStatus());
        String body = response.getContentAsString();
        assertTrue(body.contains("\"error\":\"unknown_mcp_domain\""));
        assertTrue(body.contains("\"domain\":\"unknown\""));
    }

    @Test
    void allDomainMeansNoRestriction() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp/all");
        MockHttpServletResponse response = new MockHttpServletResponse();
        AtomicReference<String> uri = new AtomicReference<>();
        AtomicBoolean domainSet = new AtomicBoolean(false);

        filter.doFilter(request, response, (req, res) -> {
            uri.set(((HttpServletRequest) req).getRequestURI());
            domainSet.set(McpDomainContext.get() != null);
        });

        assertEquals("/mcp", uri.get());
        assertFalse(domainSet.get(), "/mcp/all 表示不限制，不应写入域上下文");
        assertNull(McpDomainContext.get());
    }

    @Test
    void leavesPlainEndpointUntouched() throws Exception {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp");
        MockHttpServletResponse response = new MockHttpServletResponse();
        AtomicReference<String> uri = new AtomicReference<>();
        AtomicBoolean invoked = new AtomicBoolean(false);

        filter.doFilter(request, response, (req, res) -> {
            invoked.set(true);
            uri.set(((HttpServletRequest) req).getRequestURI());
        });

        assertTrue(invoked.get());
        assertEquals("/mcp", uri.get());
        assertNull(McpDomainContext.get());
    }

    @Test
    void clearsContextEvenWhenDownstreamFails() {
        MockHttpServletRequest request = new MockHttpServletRequest("POST", "/mcp/market");
        MockHttpServletResponse response = new MockHttpServletResponse();

        assertThrows(IllegalStateException.class, () -> filter.doFilter(request, response, (req, res) -> {
            throw new IllegalStateException("boom");
        }));
        assertNull(McpDomainContext.get());
    }
}
