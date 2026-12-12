package com.bear.mcp.single.core.tools.retrieval;

import java.util.Map;

/** 关闭精排：按 BM25 + 稠密层的融合分返回。 */
public final class NoopToolRerankProvider implements ToolRerankProvider {

    public static final NoopToolRerankProvider INSTANCE = new NoopToolRerankProvider();

    private NoopToolRerankProvider() {
    }

    @Override
    public String id() {
        return "none";
    }

    @Override
    public boolean available() {
        return false;
    }

    @Override
    public Map<String, Double> rerank(String query, Map<String, String> documents) {
        return null;
    }
}
