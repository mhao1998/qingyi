package com.bear.mcp.single.core.tools.retrieval;

/**
 * 关闭稠密向量层：检索退回 BM25 + 词频余弦。
 *
 * <p>显式保留这个实现，是为了让 “none” 也是一种可选项，而不是靠缺省 null 判断。</p>
 */
public final class NoopEmbeddingProvider implements EmbeddingProvider {

    public static final NoopEmbeddingProvider INSTANCE = new NoopEmbeddingProvider();

    private NoopEmbeddingProvider() {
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
    public float[] embed(String text) {
        return null;
    }
}
