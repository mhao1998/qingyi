package com.bear.mcp.single.core.tools;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ToolResultLimiterTest {

    private final ToolResultLimiter limiter = new ToolResultLimiter(600);

    @Test
    void keepsShortTextUnchanged() {
        assertEquals("hello", limiter.limit("hello"));
        assertEquals("", limiter.limit(""));
        assertEquals(null, limiter.limit(null));
    }

    @Test
    void truncatesLongTextAndKeepsHeadAndTail() {
        String text = "HEAD" + "x".repeat(2000) + "TAIL";
        String limited = limiter.limit(text);

        assertTrue(limited.length() <= 600);
        assertTrue(limited.startsWith("HEAD"));
        assertTrue(limited.endsWith("TAIL"));
        assertTrue(limited.contains("截断"));
    }

    @Test
    void truncatesOnlyJsonRpcTextContent() {
        String text = "y".repeat(2000);
        String body = "{\"jsonrpc\":\"2.0\",\"id\":1,\"result\":{\"content\":["
                + "{\"type\":\"text\",\"text\":\"" + text + "\"}]}}";

        String limited = limiter.limitJsonRpc(body);

        assertTrue(limited.length() < body.length());
        assertTrue(limited.contains("\"jsonrpc\":\"2.0\""));
        assertTrue(limited.contains("\"type\":\"text\""));
        assertTrue(limited.contains("截断"));
    }

    @Test
    void keepsInvalidJsonUnchanged() {
        String body = "{not-json" + "z".repeat(2000);
        assertEquals(body, limiter.limitJsonRpc(body));
    }
}
