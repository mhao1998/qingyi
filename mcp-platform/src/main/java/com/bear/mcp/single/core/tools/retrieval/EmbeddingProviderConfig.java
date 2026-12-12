package com.bear.mcp.single.core.tools.retrieval;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.Locale;

/**
 * 选择工具检索的稠密向量实现。
 *
 * <p>bear.tool.search.embedding-provider：</p>
 * <ul>
 *   <li>none：只用 BM25 + 词频余弦（零依赖）；</li>
 *   <li>hashing：离线确定性向量，默认值；</li>
 *   <li>openai：OpenAI 兼容 /embeddings，缺 Key 时自动回退。</li>
 * </ul>
 */
@Configuration
public class EmbeddingProviderConfig {

    @Bean
    public EmbeddingProvider toolEmbeddingProvider(
            @Value("${bear.tool.search.embedding-provider:hashing}") String provider,
            @Value("${bear.tool.search.embedding-dimensions:" + HashingEmbeddingProvider.DEFAULT_DIMENSIONS + "}")
            int dimensions,
            @Value("${bear.tool.search.embedding-base-url:https://api.openai.com/v1}") String baseUrl,
            @Value("${bear.tool.search.embedding-api-key:}") String apiKey,
            @Value("${bear.tool.search.embedding-model:text-embedding-3-small}") String model,
            @Value("${bear.tool.search.embedding-timeout-ms:3000}") int timeoutMs) {
        String normalized = provider == null ? "" : provider.trim().toLowerCase(Locale.ROOT);
        return switch (normalized) {
            case "hashing" -> new HashingEmbeddingProvider(dimensions);
            case "openai" -> new OpenAiEmbeddingProvider(baseUrl, apiKey, model, timeoutMs);
            default -> NoopEmbeddingProvider.INSTANCE;
        };
    }
}
