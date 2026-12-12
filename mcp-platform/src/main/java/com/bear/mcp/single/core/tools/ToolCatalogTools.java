package com.bear.mcp.single.core.tools;

import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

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
                    "按关键词搜索 Amazon 在售商品，返回 ASIN、价格、评分和评论数。"),
            new ToolMeta("call_tool", "platform", List.of("platform:tool"),
                    List.of("调用", "路由", "元工具", "call", "dispatch", "tool"), "MEDIUM",
                    "按名称调用其他已授权工具；客户端只暴露少量入口时用它做渐进式调用。"),
            new ToolMeta("search_tools", "platform", List.of("platform:tool"),
                    List.of("检索", "工具发现", "搜索", "search", "discovery", "tool"), "LOW",
                    "按自然语言检索当前可见的业务工具，返回工具名、业务域、Scope 和风险级别。")
    );

    public static ToolMeta metaOf(String toolName) {
        return CATALOG.stream()
                .filter(item -> item.name().equals(toolName))
                .findFirst()
                .orElse(null);
    }

    /** 当前目录里出现过的业务域，供 /mcp/{domain} 端点提示。 */
    public static List<String> domains() {
        return CATALOG.stream().map(ToolMeta::domain).distinct().sorted().toList();
    }

    @Tool(name = "search_tools",
            description = "按自然语言检索当前可见的跨境业务工具，返回 TopN 工具名、业务域、Scope、标签和风险级别。"
                    + "工具较多时先检索，再用 call_tool 按名称调用。")
    public Map<String, Object> searchTools(
            @ToolParam(description = "任务描述或关键词，例如 查询竞品价格、校验 Listing 禁词") String query,
            @ToolParam(description = "可选：限定业务域，例如 catalog / compliance / market / platform", required = false)
            String domain,
            @ToolParam(description = "返回条数，默认 5，最大 10") int limit) {

        int size = Math.max(1, Math.min(limit <= 0 ? 5 : limit, 10));
        String domainFilter = domain == null ? "" : domain.trim().toLowerCase(Locale.ROOT);
        List<ToolMeta> pool = domainFilter.isEmpty()
                ? CATALOG
                : CATALOG.stream().filter(meta -> meta.domain().equalsIgnoreCase(domainFilter)).toList();
        List<String> queryTokens = tokenize(query);

        Map<String, List<String>> documents = new LinkedHashMap<>();
        Map<String, Integer> documentFrequency = new HashMap<>();
        int totalLength = 0;
        for (ToolMeta meta : pool) {
            List<String> docTokens = documentTokens(meta);
            documents.put(meta.name(), docTokens);
            totalLength += docTokens.size();
            for (String token : new LinkedHashSet<>(docTokens)) {
                documentFrequency.merge(token, 1, Integer::sum);
            }
        }
        double averageLength = documents.isEmpty() ? 0 : (double) totalLength / documents.size();
        String phrase = query == null ? "" : query.trim().toLowerCase(Locale.ROOT);

        List<Map<String, Object>> scored = new ArrayList<>();
        for (ToolMeta meta : pool) {
            double score = queryTokens.isEmpty()
                    ? 1
                    : bm25(documents.get(meta.name()), queryTokens, documentFrequency, documents.size(), averageLength)
                    + boost(meta, queryTokens, phrase);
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
        result.put("domain", domainFilter.isEmpty() ? "all" : domainFilter);
        result.put("count", top.size());
        result.put("tools", top);
        result.put("note", "Tool Discovery：BM25 + 领域加权排序；调用时用 call_tool(toolName, arguments)。");
        return result;
    }

    private static final double K1 = 1.2;
    private static final double B = 0.75;
    private static final Pattern LATIN = Pattern.compile("[a-z0-9_]+");
    private static final Pattern CJK = Pattern.compile("[\\u4e00-\\u9fff]+");

    /** 中英混合分词：英文按词切分，中文按二元组切分，避免无空格中文查询召回为 0。 */
    private static List<String> tokenize(String text) {
        if (text == null || text.isBlank()) {
            return List.of();
        }
        String lower = text.toLowerCase(Locale.ROOT);
        LinkedHashSet<String> tokens = new LinkedHashSet<>();
        Matcher latin = LATIN.matcher(lower);
        while (latin.find()) {
            if (latin.group().length() >= 2) {
                tokens.add(latin.group());
            }
        }
        Matcher cjk = CJK.matcher(lower);
        while (cjk.find()) {
            String run = cjk.group();
            if (run.length() == 1) {
                tokens.add(run);
                continue;
            }
            for (int i = 0; i + 1 < run.length(); i++) {
                tokens.add(run.substring(i, i + 2));
            }
        }
        return new ArrayList<>(tokens);
    }

    private static List<String> documentTokens(ToolMeta meta) {
        return tokenize(meta.name().replace('_', ' ') + " " + meta.domain() + " "
                + String.join(" ", meta.tags()) + " " + meta.description());
    }

    private static double bm25(List<String> document, List<String> queryTokens,
                               Map<String, Integer> documentFrequency, int documentCount, double averageLength) {
        if (document == null || document.isEmpty() || queryTokens.isEmpty()) {
            return 0;
        }
        Map<String, Integer> termFrequency = new HashMap<>();
        for (String token : document) {
            termFrequency.merge(token, 1, Integer::sum);
        }
        double score = 0;
        for (String term : new LinkedHashSet<>(queryTokens)) {
            int frequency = termFrequency.getOrDefault(term, 0);
            if (frequency == 0) {
                continue;
            }
            int frequencyInDocs = documentFrequency.getOrDefault(term, 0);
            double idf = Math.log(1 + (documentCount - frequencyInDocs + 0.5) / (frequencyInDocs + 0.5));
            double denominator = frequency + K1 * (1 - B + B * document.size() / Math.max(1.0, averageLength));
            score += idf * frequency * (K1 + 1) / denominator;
        }
        return score;
    }

    /** 名称与标签命中额外加权，避免长描述把精确命中的工具挤下去。 */
    private static double boost(ToolMeta meta, List<String> queryTokens, String phrase) {
        double extra = 0;
        String name = meta.name().toLowerCase(Locale.ROOT);
        String tags = String.join(" ", meta.tags()).toLowerCase(Locale.ROOT);
        for (String token : queryTokens) {
            if (name.contains(token)) {
                extra += 0.8;
            }
            if (tags.contains(token)) {
                extra += 0.4;
            }
        }
        if (!phrase.isEmpty()
                && (tags.contains(phrase) || meta.description().toLowerCase(Locale.ROOT).contains(phrase))) {
            extra += 1.0;
        }
        return extra;
    }
}
