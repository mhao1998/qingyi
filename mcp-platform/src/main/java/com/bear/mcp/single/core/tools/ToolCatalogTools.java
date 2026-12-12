package com.bear.mcp.single.core.tools;

import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Tool Discovery：按自然语言检索当前 Token 可见的业务工具。
 *
 * <p>工具数量增长后，Agent 不应一次性拉取全部 Schema。
 * 先通过 search_tools 找到 TopN，再按需获取 Schema 并调用。</p>
 */
@Component
public class ToolCatalogTools {

    public record ToolMeta(String name, String domain, List<String> scopes, List<String> tags,
                           String riskLevel, String description) {
    }

    private static final List<ToolMeta> CATALOG = List.of(
            new ToolMeta("product_search", "catalog", List.of("catalog:read"),
                    List.of("商品", "选品", "shopee", "搜索", "product", "search"), "LOW",
                    "按关键词搜索 Shopee 商品，返回商品 ID、名称、价格、月销、评分和店铺。"),
            new ToolMeta("competitor_snapshot", "catalog", List.of("catalog:read"),
                    List.of("竞品", "价格", "评分", "评论", "competitor", "snapshot"), "LOW",
                    "查询指定商品的竞品价格、评分、评论数和卖点快照。"),
            new ToolMeta("review_sample", "catalog", List.of("catalog:read"),
                    List.of("评论", "差评", "review", "sample"), "LOW",
                    "查询指定商品的评论样本，用于差评归因和卖点提炼。"),
            new ToolMeta("supplier_quote", "sourcing", List.of("sourcing:read"),
                    List.of("供应商", "报价", "MOQ", "交期", "supplier", "quote"), "MEDIUM",
                    "查询供应商报价、MOQ、交期、运费和信任分。"),
            new ToolMeta("platform_rule_search", "compliance", List.of("compliance:read"),
                    List.of("平台规则", "禁词", "认证", "类目", "rule", "policy"), "LOW",
                    "查询平台规则：字符限制、禁词、认证、类目门槛。"),
            new ToolMeta("listing_validate", "compliance", List.of("compliance:read"),
                    List.of("Listing", "校验", "禁词", "标题", "validate", "lint"), "LOW",
                    "校验 Listing 标题、五点、Search Terms 是否符合平台规则。"),
            new ToolMeta("shopee_category_list", "market", List.of("market:read"),
                    List.of("Shopee", "类目", "市场", "选品", "category", "market"), "LOW",
                    "查询 Shopee 站点一级类目及类目 ID，用于后续榜单与市场分析。"),
            new ToolMeta("shopee_market_overview", "market", List.of("market:read"),
                    List.of("Shopee", "大盘", "类目规模", "GMV", "销量", "overview"), "LOW",
                    "查询 Shopee 类目市场大盘：销量、GMV、商品数、店铺数和均价。"),
            new ToolMeta("shopee_item_ranking", "market", List.of("market:read"),
                    List.of("Shopee", "商品榜", "热销", "飙升", "item", "ranking"), "LOW",
                    "查询 Shopee 类目商品榜单，支持热销榜/飙升榜与天/周/月周期。"),
            new ToolMeta("shopee_keyword_ranking", "market", List.of("market:read"),
                    List.of("Shopee", "热搜词", "关键词", "趋势", "keyword", "word"), "LOW",
                    "查询 Shopee 类目热搜词榜单：搜索指数、销量、GMV 和推荐价格。"),
            new ToolMeta("amazon_product_search", "market", List.of("market:read"),
                    List.of("Amazon", "ASIN", "搜索", "选品", "amazon", "product"), "LOW",
                    "按关键词搜索 Amazon 在售商品，返回 ASIN、价格、评分和评论数。")
    );

    public static ToolMeta metaOf(String toolName) {
        return CATALOG.stream()
                .filter(item -> item.name().equals(toolName))
                .findFirst()
                .orElse(null);
    }

    @Tool(name = "search_tools",
            description = "按自然语言检索当前可见的跨境业务工具，返回 TopN 工具名、业务域、Scope、标签和风险级别。工具较多时先检索再调用。")
    public Map<String, Object> searchTools(
            @ToolParam(description = "任务描述或关键词，例如 查询竞品价格、校验 Listing 禁词") String query,
            @ToolParam(description = "返回条数，默认 5，最大 10") int limit) {

        int size = Math.max(1, Math.min(limit <= 0 ? 5 : limit, 10));
        String normalized = query == null ? "" : query.trim().toLowerCase(Locale.ROOT);
        List<String> tokens = normalized.isEmpty()
                ? List.of()
                : Arrays.stream(normalized.split("\\s+")).filter(token -> !token.isBlank()).toList();

        List<Map<String, Object>> scored = new ArrayList<>();
        for (ToolMeta meta : CATALOG) {
            double score = 0;
            String name = meta.name().toLowerCase(Locale.ROOT);
            String description = meta.description().toLowerCase(Locale.ROOT);
            String tags = String.join(" ", meta.tags()).toLowerCase(Locale.ROOT);
            for (String token : tokens) {
                if (name.contains(token)) {
                    score += 3;
                }
                if (tags.contains(token)) {
                    score += 2;
                } else {
                    // 中文查询通常没有空格，例如“竞品价格”，需要按标签做子串匹配。
                    for (String tag : meta.tags()) {
                        String normalizedTag = tag.toLowerCase(Locale.ROOT);
                        if (normalizedTag.length() >= 2
                                && (normalizedTag.contains(token) || token.contains(normalizedTag))) {
                            score += 2;
                        }
                    }
                }
                if (description.contains(token)) {
                    score += 1;
                }
                if (meta.domain().toLowerCase(Locale.ROOT).contains(token)) {
                    score += 1;
                }
            }
            if (tokens.isEmpty()) {
                score = 1;
            }
            if (score <= 0) {
                continue;
            }
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("name", meta.name());
            row.put("domain", meta.domain());
            row.put("scopes", meta.scopes());
            row.put("tags", meta.tags());
            row.put("risk_level", meta.riskLevel());
            row.put("description", meta.description());
            row.put("score", Math.round(score * 100.0) / 100.0);
            scored.add(row);
        }

        scored.sort(Comparator.comparingDouble((Map<String, Object> row) ->
                ((Number) row.get("score")).doubleValue()).reversed());
        List<Map<String, Object>> top = scored.stream().limit(size).toList();

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("query", query);
        result.put("count", top.size());
        result.put("tools", top);
        result.put("note", "Tool Discovery：先检索 TopN，再按需获取 Schema 调用。");
        return result;
    }
}
