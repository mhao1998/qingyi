package com.bear.mcp.single.core.tools;

import com.bear.mcp.single.core.context.McpUserContext;
import com.bear.mcp.single.core.context.McpUserContextHolder;
import com.bear.mcp.single.core.tools.retrieval.EmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.HashingEmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.NoopEmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.OpenAiEmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.ToolRerankProvider;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ToolCatalogToolsTest {

    private final ToolCatalogTools catalog = new ToolCatalogTools("weighted", 0.7, 60);

    @AfterEach
    void clearContext() {
        McpUserContextHolder.clear();
    }

    @Test
    void ranksCompetitorSnapshotFirstForChineseQuery() {
        assertEquals("competitor_snapshot", firstName(catalog.searchTools("查一下竞品价格和评分", null, 5)));
    }

    @Test
    void matchesSingleChineseWordByBigram() {
        // “竞品”没有空格，旧的关键词实现会召回 0；分词后应命中 competitor_snapshot
        assertEquals("competitor_snapshot", firstName(catalog.searchTools("竞品", null, 3)));
    }

    @Test
    void ranksListingValidateFirstForListingQuery() {
        assertEquals("listing_validate", firstName(catalog.searchTools("listing 标题禁词校验", null, 5)));
    }

    @Test
    void ranksSupplierQuoteFirstForEnglishQuery() {
        assertEquals("supplier_quote", firstName(catalog.searchTools("supplier MOQ 交期", null, 3)));
    }

    @Test
    void returnsEmptyWhenNoTermMatches() {
        Map<String, Object> result = catalog.searchTools("量子纠缠引力波", null, 5);

        assertEquals(0, result.get("count"));
        assertTrue(toolsOf(result).isEmpty());
    }

    @Test
    void blankQueryFallsBackToCatalogOrder() {
        Map<String, Object> result = catalog.searchTools("   ", null, 5);

        assertEquals(5, result.get("count"));
        // 空查询不打分，按目录顺序返回，第一条是 product_search
        assertEquals("product_search", firstName(result));
        assertEquals(1.0, scoreOf(toolsOf(result).get(0)));
    }

    @Test
    void clampsLimitIntoRange() {
        assertEquals(5, resultCount(catalog.searchTools("", null, 0)));
        assertEquals(1, resultCount(catalog.searchTools("", null, 1)));
        assertEquals(10, resultCount(catalog.searchTools("", null, 99)));
    }

    @Test
    void scoresAreSortedDescending() {
        List<Map<String, Object>> tools = toolsOf(catalog.searchTools("竞品 价格 评论 评分", null, 10));

        assertFalse(tools.isEmpty());
        for (int i = 0; i + 1 < tools.size(); i++) {
            assertTrue(scoreOf(tools.get(i)) >= scoreOf(tools.get(i + 1)),
                    "第 " + i + " 条分数应不低于后一条");
        }
    }

    @Test
    void exposesBothRetrievalSignalsAndFusionMode() {
        Map<String, Object> result = catalog.searchTools("竞品价格", null, 3);

        Map<String, Object> top = toolsOf(result).get(0);
        assertEquals("competitor_snapshot", top.get("name"));
        assertTrue(((Number) top.get("bm25_score")).doubleValue() > 0, "BM25 分数应参与排序");
        assertTrue(((Number) top.get("cosine_score")).doubleValue() > 0, "词频余弦分数应参与排序");

        Map<?, ?> retrieval = (Map<?, ?>) result.get("retrieval");
        assertEquals("weighted", retrieval.get("mode"));
        assertEquals(0.7, ((Number) retrieval.get("dense_weight")).doubleValue());
        assertEquals("tf-cosine", retrieval.get("dense_backend"));
        assertEquals("none", retrieval.get("embedding_provider"));
    }

    @Test
    void hashingEmbeddingBecomesTheDenseBackend() {
        ToolCatalogTools embedded = new ToolCatalogTools("weighted", 0.7, 60, new HashingEmbeddingProvider());

        Map<String, Object> result = embedded.searchTools("查一下竞品价格和评分", null, 5);

        assertEquals("competitor_snapshot", firstName(result));
        Map<?, ?> retrieval = (Map<?, ?>) result.get("retrieval");
        assertEquals("hashing", retrieval.get("dense_backend"));
        assertEquals("hashing", retrieval.get("embedding_provider"));
        assertEquals("hashing-256d", retrieval.get("embedding_model"));
        assertEquals(false, retrieval.get("embedding_fallback"));
        assertTrue(((Number) toolsOf(result).get(0).get("cosine_score")).doubleValue() > 0,
                "embedding 余弦应作为稠密分回显");
    }

    @Test
    void embeddingNoiseIsFilteredWhenNoTermMatches() {
        ToolCatalogTools embedded = new ToolCatalogTools("weighted", 0.7, 60, new HashingEmbeddingProvider());

        assertEquals(0, resultCount(embedded.searchTools("量子纠缠引力波", null, 5)));
    }

    @Test
    void embeddingKeepsDomainAndScopeFilters() {
        ToolCatalogTools embedded = new ToolCatalogTools("weighted", 0.7, 60, new HashingEmbeddingProvider());
        setPermissions(Set.of("domain:market"));

        List<Map<String, Object>> tools = toolsOf(embedded.searchTools("竞品", null, 10));

        assertTrue(tools.isEmpty(), "catalog 域不在 Token scope 内，向量检索也不能越权召回");
    }

    @Test
    void failsBackToLexicalWhenEmbeddingUnavailable() {
        ToolCatalogTools degraded = new ToolCatalogTools("weighted", 0.7, 60,
                new OpenAiEmbeddingProvider("https://api.example.com/v1", "", "m", 500));

        Map<String, Object> result = degraded.searchTools("竞品价格", null, 3);

        assertEquals("competitor_snapshot", firstName(result));
        Map<?, ?> retrieval = (Map<?, ?>) result.get("retrieval");
        assertEquals("tf-cosine", retrieval.get("dense_backend"));
        assertEquals("openai", retrieval.get("embedding_provider"));
        assertEquals(true, retrieval.get("embedding_fallback"));
    }

    @Test
    void semanticEmbeddingCanRecallWithoutLexicalOverlap() {
        // 语义层允许“词面不重合但向量相近”的召回；词法的 hashing 层不允许，所以用 stub 区分
        EmbeddingProvider semanticStub = new EmbeddingProvider() {
            @Override
            public String id() {
                return "stub";
            }

            @Override
            public boolean semantic() {
                return true;
            }

            @Override
            public boolean available() {
                return true;
            }

            @Override
            public float[] embed(String text) {
                return new float[]{1f, 0f};
            }
        };
        ToolCatalogTools semantic = new ToolCatalogTools("weighted", 0.7, 60, semanticStub);

        Map<String, Object> result = semantic.searchTools("量子纠缠引力波", null, 5);

        assertEquals(5, resultCount(result));
        assertEquals("stub", ((Map<?, ?>) result.get("retrieval")).get("dense_backend"));
    }

    @Test
    void rerankerReordersCandidatesAndExposesScore() {
        ToolRerankProvider stub = new ToolRerankProvider() {
            @Override
            public String id() {
                return "stub";
            }

            @Override
            public String model() {
                return "stub-rerank";
            }

            @Override
            public boolean available() {
                return true;
            }

            @Override
            public Map<String, Double> rerank(String query, Map<String, String> documents) {
                Map<String, Double> scores = new LinkedHashMap<>();
                for (String name : documents.keySet()) {
                    scores.put(name, "shopee_keyword_ranking".equals(name) ? 0.99 : 0.05);
                }
                return scores;
            }
        };
        ToolCatalogTools reranked = new ToolCatalogTools(
                "weighted", 0.7, 60, NoopEmbeddingProvider.INSTANCE, stub);

        Map<String, Object> result = reranked.searchTools("竞品价格", null, 3);

        assertEquals("shopee_keyword_ranking", firstName(result));
        assertTrue(((Number) toolsOf(result).get(0).get("rerank_score")).doubleValue() > 0,
                "精排分应回显");
        Map<?, ?> retrieval = (Map<?, ?>) result.get("retrieval");
        assertEquals("stub", retrieval.get("rerank_backend"));
        assertEquals("stub-rerank", retrieval.get("rerank_model"));
    }

    @Test
    void rerankerFailureKeepsFusedOrder() {
        ToolRerankProvider failing = new ToolRerankProvider() {
            @Override
            public String id() {
                return "stub";
            }

            @Override
            public boolean available() {
                return true;
            }

            @Override
            public Map<String, Double> rerank(String query, Map<String, String> documents) {
                return null;
            }
        };
        ToolCatalogTools reranked = new ToolCatalogTools(
                "weighted", 0.7, 60, NoopEmbeddingProvider.INSTANCE, failing);

        Map<String, Object> result = reranked.searchTools("竞品价格", null, 3);

        assertEquals("competitor_snapshot", firstName(result));
        assertEquals("none", ((Map<?, ?>) result.get("retrieval")).get("rerank_backend"));
    }

    @Test
    void rrfFusionKeepsChineseRanking() {
        ToolCatalogTools rrf = new ToolCatalogTools("rrf", 0.7, 60);

        assertEquals("competitor_snapshot", firstName(rrf.searchTools("查一下竞品价格和评分", null, 5)));
        assertEquals("listing_validate", firstName(rrf.searchTools("listing 标题禁词校验", null, 5)));
        // 无任何词面重叠时，RRF 也不应把无关工具带出来
        assertEquals(0, resultCount(rrf.searchTools("量子纠缠引力波", null, 5)));
    }

    @Test
    void unknownFusionModeFallsBackToWeighted() {
        ToolCatalogTools fallback = new ToolCatalogTools("nope", 0.7, 60);

        Map<?, ?> retrieval = (Map<?, ?>) fallback.searchTools("", null, 3).get("retrieval");
        assertEquals("weighted", retrieval.get("mode"));
    }

    @Test
    void filtersByDomain() {
        Map<String, Object> result = catalog.searchTools("禁词", "compliance", 5);

        List<Map<String, Object>> tools = toolsOf(result);
        assertFalse(tools.isEmpty());
        for (Map<String, Object> tool : tools) {
            assertEquals("compliance", tool.get("domain"));
        }
        assertEquals("compliance", result.get("domain"));
    }

    @Test
    void domainFilterAlsoRestrictsEnglishQueries() {
        List<Map<String, Object>> tools = toolsOf(catalog.searchTools("supplier quote", "market", 10));

        assertTrue(tools.isEmpty(), "supplier_quote 属于 sourcing，不应出现在 market 域里");
    }

    @Test
    void unknownDomainYieldsEmptyResult() {
        Map<String, Object> result = catalog.searchTools("禁词", "nope", 5);

        assertEquals(0, result.get("count"));
        assertEquals("nope", result.get("domain"));
    }

    @Test
    void tokenDomainScopeFiltersSearchResults() {
        setPermissions(Set.of("domain:compliance"));

        List<Map<String, Object>> tools = toolsOf(catalog.searchTools("禁词", null, 10));

        assertFalse(tools.isEmpty());
        for (Map<String, Object> tool : tools) {
            assertEquals("compliance", tool.get("domain"));
        }
        assertEquals(0, resultCount(catalog.searchTools("竞品价格", null, 5)),
                "catalog 域不在 Token scope 内，检索结果应为空");
    }

    @Test
    void unscopedTokenStillSeesAllDomains() {
        setPermissions(Set.of("mcp:tools:read", "mcp:tools:call"));

        assertEquals("competitor_snapshot", firstName(catalog.searchTools("竞品", null, 3)));
    }

    @Test
    void exposesPlatformToolsAsDomain() {
        assertTrue(ToolCatalogTools.domains().containsAll(List.of("catalog", "compliance", "market", "platform")));
        assertEquals("platform", ToolCatalogTools.metaOf("call_tool").domain());
        assertEquals("platform", ToolCatalogTools.metaOf("search_tools").domain());
        assertEquals("catalog", ToolCatalogTools.metaOf("product_search").domain());
        assertNull(ToolCatalogTools.metaOf("echo_dynamic"));
    }

    private void setPermissions(Set<String> permissions) {
        McpUserContextHolder.set(new McpUserContext(1L, 2L, "tester", Set.of("VIEWER"),
                Set.of("listing_validate", "product_search"), Set.of(), Set.of(),
                permissions, null, "127.0.0.1"));
    }

    @SuppressWarnings("unchecked")
    private List<Map<String, Object>> toolsOf(Map<String, Object> result) {
        return (List<Map<String, Object>>) result.get("tools");
    }

    private String firstName(Map<String, Object> result) {
        return toolsOf(result).get(0).get("name").toString();
    }

    private double scoreOf(Map<String, Object> tool) {
        return ((Number) tool.get("score")).doubleValue();
    }

    private int resultCount(Map<String, Object> result) {
        return ((Number) result.get("count")).intValue();
    }
}
