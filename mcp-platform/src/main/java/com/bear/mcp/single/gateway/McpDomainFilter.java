package com.bear.mcp.single.gateway;

import com.bear.mcp.single.core.context.McpDomainContext;
import com.bear.mcp.single.core.tools.ToolCatalogTools;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletRequestWrapper;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.core.annotation.Order;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * 逻辑 MCP Server：把 /mcp/{domain} 重写回 /mcp，并记录当前业务域。
 *
 * <p>物理上仍是同一个 Spring Boot 实例，只是让 Agent 可以按业务域只加载一部分工具，
 * 减少 Schema 占用与误选。鉴权、Session、审计仍然复用 /mcp 的整套链路。</p>
 */
@Component
@Order(5)
public class McpDomainFilter extends OncePerRequestFilter {

    private static final Pattern DOMAIN_PATH = Pattern.compile("^/mcp/([A-Za-z0-9_-]{1,32})/?$");

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain filterChain)
            throws ServletException, IOException {
        String contextPath = request.getContextPath();
        String uri = request.getRequestURI();
        String path = contextPath != null && !contextPath.isBlank() && uri.startsWith(contextPath)
                ? uri.substring(contextPath.length())
                : uri;
        Matcher matcher = DOMAIN_PATH.matcher(path);
        if (!matcher.matches()) {
            filterChain.doFilter(request, response);
            return;
        }

        String domain = matcher.group(1).toLowerCase(Locale.ROOT);
        if (!"all".equals(domain) && !ToolCatalogTools.domains().contains(domain)) {
            response.setStatus(HttpServletResponse.SC_NOT_FOUND);
            response.setContentType("application/json;charset=UTF-8");
            response.getWriter().write("{\"error\":\"unknown_mcp_domain\",\"domain\":\"" + domain + "\"}");
            return;
        }

        if (!"all".equals(domain)) {
            McpDomainContext.set(domain);
        }
        try {
            filterChain.doFilter(new DomainRequest(request, contextPath), response);
        } finally {
            McpDomainContext.clear();
        }
    }

    /** 把对外的 /mcp/{domain} 改写成内部的 /mcp，后续过滤器与 Spring AI 无需感知。 */
    private static final class DomainRequest extends HttpServletRequestWrapper {

        private final String contextPath;

        private DomainRequest(HttpServletRequest request, String contextPath) {
            super(request);
            this.contextPath = contextPath == null ? "" : contextPath;
        }

        @Override
        public String getRequestURI() {
            return contextPath + "/mcp";
        }

        @Override
        public String getServletPath() {
            return "/mcp";
        }

        @Override
        public String getPathInfo() {
            return null;
        }
    }
}
