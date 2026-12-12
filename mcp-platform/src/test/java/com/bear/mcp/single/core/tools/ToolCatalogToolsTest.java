package com.bear.mcp.single.core.tools;

import org.junit.jupiter.api.Test;

import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ToolCatalogToolsTest {

    private final ToolCatalogTools catalog = new ToolCatalogTools();

    @Test
    @SuppressWarnings("unchecked")
    void ranksCompetitorSnapshotFirstForChineseQuery() {
        Map<String, Object> result = catalog.searchTools("查一下竞品价格和评分", null, 5);

        List<Map<String, Object>> tools = (List<Map<String, Object>>) result.get("tools");
        assertEquals("competitor_snapshot", tools.get(0).get("name"));
    }

    @Test
    @SuppressWarnings("unchecked")
    void ranksListingValidateFirstForListingQuery() {
        Map<String, Object> result = catalog.searchTools("listing 标题禁词校验", null, 5);

        List<Map<String, Object>> tools = (List<Map<String, Object>>) result.get("tools");
        assertEquals("listing_validate", tools.get(0).get("name"));
    }

    @Test
    @SuppressWarnings("unchecked")
    void filtersByDomain() {
        Map<String, Object> result = catalog.searchTools("禁词", "compliance", 5);

        List<Map<String, Object>> tools = (List<Map<String, Object>>) result.get("tools");
        assertFalse(tools.isEmpty());
        for (Map<String, Object> tool : tools) {
            assertEquals("compliance", tool.get("domain"));
        }
        assertEquals("compliance", result.get("domain"));
    }

    @Test
    void exposesPlatformToolsAsDomain() {
        assertTrue(ToolCatalogTools.domains().containsAll(List.of("catalog", "compliance", "market", "platform")));
        assertEquals("platform", ToolCatalogTools.metaOf("call_tool").domain());
        assertEquals("platform", ToolCatalogTools.metaOf("search_tools").domain());
    }
}
