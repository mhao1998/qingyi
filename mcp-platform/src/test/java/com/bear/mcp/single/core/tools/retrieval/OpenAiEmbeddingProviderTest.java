package com.bear.mcp.single.core.tools.retrieval;

import com.sun.net.httpserver.HttpServer;
import okhttp3.OkHttpClient;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class OpenAiEmbeddingProviderTest {

    private HttpServer server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.stop(0);
        }
    }

    @Test
    void unavailableWithoutApiKey() {
        OpenAiEmbeddingProvider provider = new OpenAiEmbeddingProvider("http://127.0.0.1:9/v1", "", "m", 500);

        assertFalse(provider.available());
        assertNull(provider.embed("竞品价格"));
    }

    @Test
    void parsesAndNormalizesCompatibleResponse() throws IOException {
        startServer(200, "{\"data\":[{\"embedding\":[3.0,4.0]}]}");
        OpenAiEmbeddingProvider provider = provider("http://127.0.0.1:" + server.getAddress().getPort() + "/v1");

        float[] vector = provider.embed("竞品价格");

        assertNotNull(vector);
        assertEquals(0.6f, vector[0], 1e-4);
        assertEquals(0.8f, vector[1], 1e-4);
        assertEquals("openai", provider.id());
        assertEquals("test-embedding", provider.model());
        assertTrue(provider.available());
    }

    @Test
    void returnsNullOnServerError() throws IOException {
        startServer(500, "{\"error\":\"boom\"}");
        OpenAiEmbeddingProvider provider = provider("http://127.0.0.1:" + server.getAddress().getPort() + "/v1");

        assertNull(provider.embed("竞品价格"));
    }

    @Test
    void returnsNullWhenResponseShapeIsUnexpected() throws IOException {
        startServer(200, "{\"data\":[]}");
        OpenAiEmbeddingProvider provider = provider("http://127.0.0.1:" + server.getAddress().getPort() + "/v1");

        assertNull(provider.embed("竞品价格"));
    }

    @Test
    void normalizesEndpointPath() {
        assertEquals("https://api.openai.com/v1/embeddings",
                new OpenAiEmbeddingProvider("https://api.openai.com/v1/", "k", "m", 1000).endpoint());
        assertEquals("https://api.openai.com/v1/embeddings",
                new OpenAiEmbeddingProvider("https://api.openai.com/v1/embeddings", "k", "m", 1000).endpoint());
    }

    private OpenAiEmbeddingProvider provider(String baseUrl) {
        OkHttpClient client = new OkHttpClient.Builder().proxy(Proxy.NO_PROXY).build();
        return new OpenAiEmbeddingProvider(baseUrl, "test-key", "test-embedding", 2000, client);
    }

    private void startServer(int status, String body) throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/embeddings", exchange -> {
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
    }
}
