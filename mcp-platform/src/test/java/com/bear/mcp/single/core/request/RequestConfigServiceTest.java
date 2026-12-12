package com.bear.mcp.single.core.request;

import com.bear.mcp.single.core.cluster.InMemoryRateLimitStore;
import com.fasterxml.jackson.databind.ObjectMapper;
import okhttp3.Request;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class RequestConfigServiceTest {

    @Test
    void injectsServiceHeadersForQingyiAdminRequests() {
        RequestConfigService service = service("http://qingyi-admin:8080/", "shared-secret");
        Request.Builder builder = new Request.Builder().url("http://qingyi-admin:8080/qy-admin/api/projectgroups");

        service.applyQingyiAdminAuth(builder, "http://qingyi-admin:8080/qy-admin/api/projectgroups");

        Request request = builder.build();
        assertEquals("true", request.header("X-Bear-Mcp-Request"));
        assertEquals("shared-secret", request.header("X-Bear-Mcp-Secret"));
    }

    @Test
    void doesNotLeakServiceSecretToOtherHosts() {
        RequestConfigService service = service("http://qingyi-admin:8080", "shared-secret");
        Request.Builder builder = new Request.Builder().url("https://example.com/qy-admin/api/projectgroups");

        service.applyQingyiAdminAuth(builder, "https://example.com/qy-admin/api/projectgroups");

        Request request = builder.build();
        assertNull(request.header("X-Bear-Mcp-Request"));
        assertNull(request.header("X-Bear-Mcp-Secret"));
    }

    @Test
    void doesNotInjectHeadersWhenSecretIsMissing() {
        RequestConfigService service = service("http://qingyi-admin:8080", "");
        Request.Builder builder = new Request.Builder().url("http://qingyi-admin:8080/qy-admin/api/projectgroups");

        service.applyQingyiAdminAuth(builder, "http://qingyi-admin:8080/qy-admin/api/projectgroups");

        Request request = builder.build();
        assertNull(request.header("X-Bear-Mcp-Request"));
        assertNull(request.header("X-Bear-Mcp-Secret"));
    }

    @Test
    void resolvesEnvironmentVariablePlaceholderAtRuntime() {
        RequestConfigService service = service("http://qingyi-admin:8080", "");

        String resolved = service.resolveEnvironmentPlaceholders("Bearer ${PATH}");

        assertTrue(resolved.startsWith("Bearer "));
        assertTrue(resolved.length() > "Bearer ".length());
    }

    @Test
    void rejectsMissingEnvironmentVariable() {
        RequestConfigService service = service("http://qingyi-admin:8080", "");

        IllegalStateException exception = assertThrows(
                IllegalStateException.class,
                () -> service.resolveEnvironmentPlaceholders("Bearer ${BEAR_MISSING_TEST_SECRET}")
        );

        assertEquals("请求配置依赖的环境变量未配置: BEAR_MISSING_TEST_SECRET", exception.getMessage());
    }

    private RequestConfigService service(String baseUrl, String secret) {
        return new RequestConfigService(null, new ObjectMapper(), new InMemoryRateLimitStore(), baseUrl, secret);
    }
}
