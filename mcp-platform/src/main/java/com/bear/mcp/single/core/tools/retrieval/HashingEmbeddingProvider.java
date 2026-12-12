package com.bear.mcp.single.core.tools.retrieval;

import java.util.List;

/**
 * 离线确定性向量：feature hashing。
 *
 * <p>把分词结果按稳定哈希映射到固定维度并做符号散列，得到可比较的稠密向量。
 * 优点是不依赖模型与网络、跨进程结果一致，适合演示和单测；它仍然是词法特征，
 * 不具备语义泛化能力，需要语义检索时切到 {@link OpenAiEmbeddingProvider}。</p>
 */
public final class HashingEmbeddingProvider implements EmbeddingProvider {

    public static final int DEFAULT_DIMENSIONS = 256;

    private final int dimensions;

    public HashingEmbeddingProvider() {
        this(DEFAULT_DIMENSIONS);
    }

    public HashingEmbeddingProvider(int dimensions) {
        this.dimensions = Math.max(32, dimensions);
    }

    @Override
    public String id() {
        return "hashing";
    }

    @Override
    public String model() {
        return "hashing-" + dimensions + "d";
    }

    @Override
    public boolean available() {
        return true;
    }

    @Override
    public float[] embed(String text) {
        List<String> tokens = TextTokenizer.tokenize(text);
        if (tokens.isEmpty()) {
            return null;
        }
        float[] vector = new float[dimensions];
        for (String token : tokens) {
            int hash = token.hashCode();
            int bucket = Math.floorMod(hash, dimensions);
            // 符号散列让碰撞互相抵消，避免维度内单调累加
            float sign = ((hash >>> 15) & 1) == 0 ? 1f : -1f;
            vector[bucket] += sign;
        }
        return VectorMath.normalize(vector);
    }
}
