package com.bear.mcp.single.core.tools;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ToolCatalogToolsTest {

    private final ToolCatalogTools catalog = new ToolCatalogTools();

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
    void exposesPlatformToolsAsDomain() {
        assertTrue(ToolCatalogTools.domains().containsAll(List.of("catalog", "compliance", "market", "platform")));
        assertEquals("platform", ToolCatalogTools.metaOf("call_tool").domain());
        assertEquals("platform", ToolCatalogTools.metaOf("search_tools").domain());
        assertEquals("catalog", ToolCatalogTools.metaOf("product_search").domain());
        assertNull(ToolCatalogTools.metaOf("echo_dynamic"));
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
