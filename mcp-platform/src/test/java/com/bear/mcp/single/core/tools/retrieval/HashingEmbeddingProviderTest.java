package com.bear.mcp.single.core.tools.retrieval;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class HashingEmbeddingProviderTest {

    private final HashingEmbeddingProvider provider = new HashingEmbeddingProvider();

    @Test
    void isDeterministicAcrossInstances() {
        assertArrayEquals(provider.embed("竞品价格与评分"), new HashingEmbeddingProvider().embed("竞品价格与评分"));
    }

    @Test
    void producesFixedLengthUnitVector() {
        float[] vector = provider.embed("listing 标题禁词校验");

        assertEquals(HashingEmbeddingProvider.DEFAULT_DIMENSIONS, vector.length);
        double sum = 0;
        for (float value : vector) {
            sum += (double) value * value;
        }
        assertEquals(1.0, Math.sqrt(sum), 1e-6);
    }

    @Test
    void blankTextHasNoVector() {
        assertNull(provider.embed("   "));
    }

    @Test
    void relatedTextScoresHigherThanUnrelated() {
        float[] query = provider.embed("竞品价格和评分");
        double related = VectorMath.cosine(query, provider.embed("竞品 价格 评分 competitor snapshot"));
        double unrelated = VectorMath.cosine(query, provider.embed("量子纠缠引力波"));

        assertTrue(related > 0.2, "同词文本的余弦应明显为正，实际 " + related);
        assertTrue(related > unrelated, "相关文本应高于无关文本");
    }

    @Test
    void exposesProviderMetadata() {
        assertEquals("hashing", provider.id());
        assertEquals("hashing-256d", provider.model());
        assertTrue(provider.available());
        assertEquals("hashing-64d", new HashingEmbeddingProvider(64).model());
        // 维度过小时抬到下限，避免散列空间过密
        assertEquals(32, new HashingEmbeddingProvider(8).embed("竞品").length);
    }
}
