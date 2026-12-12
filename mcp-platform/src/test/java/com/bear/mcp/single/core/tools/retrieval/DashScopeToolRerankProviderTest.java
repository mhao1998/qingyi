package com.bear.mcp.single.core.tools.retrieval;

import com.sun.net.httpserver.HttpServer;
import okhttp3.OkHttpClient;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class DashScopeToolRerankProviderTest {

    private HttpServer server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.stop(0);
        }
    }

    @Test
    void unavailableWithoutApiKey() {
        DashScopeToolRerankProvider provider = new DashScopeToolRerankProvider(
                "http://127.0.0.1:9/rerank", "", "gte-rerank-v2", 500);

        assertFalse(provider.available());
        assertNull(provider.rerank("竞品价格", Map.of("a", "doc a")));
    }

    @Test
    void mapsScoresBackByDocumentIndex() throws IOException {
        startServer(200,
                "{\"output\":{\"results\":["
                        + "{\"index\":1,\"relevance_score\":0.91},"
                        + "{\"index\":0,\"relevance_score\":0.12}]}}");
        DashScopeToolRerankProvider provider = provider("http://127.0.0.1:" + server.getAddress().getPort() + "/rerank");

        Map<String, String> documents = new LinkedHashMap<>();
        documents.put("a", "doc a");
        documents.put("b", "doc b");

        Map<String, Double> scores = provider.rerank("竞品价格", documents);

        assertNotNull(scores);
        assertEquals(0.12, scores.get("a"), 1e-4);
        assertEquals(0.91, scores.get("b"), 1e-4);
        assertEquals("dashscope", provider.id());
        assertEquals("gte-rerank-v2", provider.model());
        assertTrue(provider.available());
    }

    @Test
    void returnsNullOnServerError() throws IOException {
        startServer(429, "{\"message\":\"rate limited\"}");
        DashScopeToolRerankProvider provider = provider("http://127.0.0.1:" + server.getAddress().getPort() + "/rerank");

        assertNull(provider.rerank("竞品价格", Map.of("a", "doc a")));
    }

    @Test
    void returnsNullWithoutDocuments() {
        DashScopeToolRerankProvider provider = new DashScopeToolRerankProvider(
                "http://127.0.0.1:9/rerank", "key", "gte-rerank-v2", 500);

        assertNull(provider.rerank("竞品价格", Map.of()));
    }

    private DashScopeToolRerankProvider provider(String url) {
        OkHttpClient client = new OkHttpClient.Builder().proxy(Proxy.NO_PROXY).build();
        return new DashScopeToolRerankProvider(url, "test-key", "gte-rerank-v2", 2000, client);
    }

    private void startServer(int status, String body) throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/rerank", exchange -> {
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
    }
}
