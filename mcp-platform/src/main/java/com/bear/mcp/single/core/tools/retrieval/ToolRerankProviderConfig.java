package com.bear.mcp.single.core.tools.retrieval;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.Locale;

/**
 * 选择工具检索的精排实现。
 *
 * <p>bear.tool.search.rerank-provider：none（默认） / dashscope。
 * Key 留空时回退到 embedding 的 Key，DashScope 一套 Key 可同时用于向量与精排。</p>
 */
@Configuration
public class ToolRerankProviderConfig {

    @Bean
    public ToolRerankProvider toolRerankProvider(
            @Value("${bear.tool.search.rerank-provider:none}") String provider,
            @Value("${bear.tool.search.rerank-url:https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank}")
            String url,
            @Value("${bear.tool.search.rerank-model:gte-rerank-v2}") String model,
            @Value("${bear.tool.search.rerank-api-key:}") String apiKey,
            @Value("${bear.tool.search.embedding-api-key:}") String embeddingApiKey,
            @Value("${bear.tool.search.rerank-timeout-ms:3000}") int timeoutMs) {
        String normalized = provider == null ? "" : provider.trim().toLowerCase(Locale.ROOT);
        String key = apiKey == null || apiKey.isBlank() ? embeddingApiKey : apiKey;
        return switch (normalized) {
            case "dashscope" -> new DashScopeToolRerankProvider(url, key, model, timeoutMs);
            default -> NoopToolRerankProvider.INSTANCE;
        };
    }
}
