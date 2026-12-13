package com.bear.mcp.single.core.tools;

import com.bear.mcp.single.core.context.McpUserContext;
import com.bear.mcp.single.core.context.McpUserContextHolder;
import com.bear.mcp.single.core.tools.retrieval.EmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.NoopEmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.NoopToolRerankProvider;
import com.bear.mcp.single.core.tools.retrieval.TextTokenizer;
import com.bear.mcp.single.core.tools.retrieval.ToolRerankProvider;
import com.bear.mcp.single.core.tools.retrieval.VectorMath;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Tool Discovery：按自然语言检索当前 Token 可见的业务工具。
 *
 * <p>工具数量增长后，Agent 不应一次性拉取全部 Schema。
 * 先通过 search_tools 找到 TopN，再按需获取 Schema 并调用。</p>
 *
 * <p>排序是混合检索：BM25 稀疏分 + 稠密分 + 可选精排，支持 weighted / rrf / wrrf 三种融合。
 * 稠密分由 {@link EmbeddingProvider} 提供（hashing / OpenAI 兼容 embedding），
 * 精排由 {@link ToolRerankProvider} 提供（DashScope /rerank）；两层都可替换，
 * 未配置或调用失败时逐级回退，保证没有 Key、没有网络时检索仍然可用。</p>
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

    /** 只读目录快照，供离线治理 Job 扫描（不参与检索排序）。 */
    public static List<ToolMeta> catalog() {
        return CATALOG;
    }

    private static final double K1 = 1.2;
    private static final double B = 0.75;
    /** 名称与标签在文档里重复几次，等价于字段加权，比额外加常量更稳定。 */
    private static final int NAME_REPEAT = 3;
    private static final int TAG_REPEAT = 2;
    private static final double DEFAULT_EMBEDDING_MIN_SCORE = 0.2;
    private static final int DEFAULT_RERANK_CANDIDATES = 10;

    private final String fusionMode;
    private final double denseWeight;
    private final int rrfK;
    private final double embeddingMinScore;
    private final int rerankCandidateK;
    private final EmbeddingProvider embeddingProvider;
    private final ToolRerankProvider toolRerankProvider;
    /** 工具目录是静态的，文档向量算一次即可；OpenAI 模式下避免每次检索都发 13 次请求。 */
    private final Map<String, float[]> documentEmbeddings = new ConcurrentHashMap<>();

    /** 单测与纯词法场景：等价于 embedding-provider=none、rerank-provider=none。 */
    public ToolCatalogTools(String fusionMode, double denseWeight, int rrfK) {
        this(fusionMode, denseWeight, rrfK, NoopEmbeddingProvider.INSTANCE, NoopToolRerankProvider.INSTANCE);
    }

    public ToolCatalogTools(String fusionMode, double denseWeight, int rrfK, EmbeddingProvider embeddingProvider) {
        this(fusionMode, denseWeight, rrfK, embeddingProvider, NoopToolRerankProvider.INSTANCE);
    }

    public ToolCatalogTools(String fusionMode, double denseWeight, int rrfK,
                            EmbeddingProvider embeddingProvider, ToolRerankProvider toolRerankProvider) {
        this(fusionMode, denseWeight, rrfK, DEFAULT_EMBEDDING_MIN_SCORE, DEFAULT_RERANK_CANDIDATES,
                embeddingProvider, toolRerankProvider);
    }

    @Autowired
    public ToolCatalogTools(@Value("${bear.tool.search.fusion-mode:weighted}") String fusionMode,
                            @Value("${bear.tool.search.dense-weight:0.7}") double denseWeight,
                            @Value("${bear.tool.search.rrf-k:60}") int rrfK,
                            @Value("${bear.tool.search.embedding-min-score:0.2}") double embeddingMinScore,
                            @Value("${bear.tool.search.rerank-candidate-k:10}") int rerankCandidateK,
                            EmbeddingProvider embeddingProvider,
                            ToolRerankProvider toolRerankProvider) {
        this.fusionMode = normalizeMode(fusionMode);
        this.denseWeight = Math.max(0, Math.min(1, denseWeight));
        this.rrfK = Math.max(1, rrfK);
        this.embeddingMinScore = Math.max(0, Math.min(1, embeddingMinScore));
        this.rerankCandidateK = Math.max(1, rerankCandidateK);
        this.embeddingProvider = embeddingProvider == null ? NoopEmbeddingProvider.INSTANCE : embeddingProvider;
        this.toolRerankProvider = toolRerankProvider == null
                ? NoopToolRerankProvider.INSTANCE : toolRerankProvider;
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
        List<ToolMeta> pool = CATALOG.stream()
                .filter(meta -> domainFilter.isEmpty() || meta.domain().equalsIgnoreCase(domainFilter))
                .toList();

        // Token 配了 domain:* 时，检索结果也要收敛，避免暴露未授权域的工具
        McpUserContext context = McpUserContextHolder.get();
        if (context != null && !context.domains().isEmpty()) {
            pool = pool.stream().filter(meta -> context.allowsDomain(meta.domain())).toList();
        }

        List<String> queryTokens = TextTokenizer.tokenize(query);
        List<List<String>> documents = new ArrayList<>();
        Map<String, Integer> documentFrequency = new HashMap<>();
        int totalLength = 0;
        for (ToolMeta meta : pool) {
            List<String> docTokens = documentTokens(meta);
            documents.add(docTokens);
            totalLength += docTokens.size();
            for (String token : new LinkedHashSet<>(docTokens)) {
                documentFrequency.merge(token, 1, Integer::sum);
            }
        }

        int documentCount = pool.size();
        double averageLength = documentCount == 0 ? 0 : (double) totalLength / documentCount;
        List<Double> sparseRaw = new ArrayList<>();
        List<Double> denseRaw = new ArrayList<>();
        for (int i = 0; i < documentCount; i++) {
            sparseRaw.add(bm25(documents.get(i), queryTokens, documentFrequency, documentCount, averageLength));
        }

        // 稠密层：优先 embedding；取不到向量就整体回退到词频余弦，避免一半向量一半词法
        boolean embeddingEnabled = embeddingProvider.available();
        float[] queryVector = embeddingEnabled ? embedSafely(query) : null;
        boolean denseFromEmbedding = false;
        if (queryVector != null) {
            for (ToolMeta meta : pool) {
                float[] documentVector = documentEmbedding(meta);
                if (documentVector == null) {
                    denseRaw.clear();
                    break;
                }
                // 余弦可能为负，排序上按 0 处理，避免语义不相关反而扣分
                denseRaw.add(Math.max(0, VectorMath.cosine(queryVector, documentVector)));
            }
            denseFromEmbedding = denseRaw.size() == documentCount;
        }
        if (!denseFromEmbedding) {
            denseRaw.clear();
            for (int i = 0; i < documentCount; i++) {
                denseRaw.add(cosine(queryTokens, documents.get(i)));
            }
        }

        List<Double> sparseNormalized = maxNormalize(sparseRaw);
        int[] denseRanks = ranks(denseRaw);
        int[] sparseRanks = ranks(sparseRaw);

        List<Double> fused = new ArrayList<>();
        for (int i = 0; i < documentCount; i++) {
            if (queryTokens.isEmpty()) {
                // 空查询当成“浏览目录”，按目录顺序返回
                fused.add(1.0);
                continue;
            }
            // 词面完全没命中时，只有语义向量层可以凭分数召回，且要过门槛，避免噪声带出无关工具
            boolean semanticHit = denseFromEmbedding && embeddingProvider.semantic()
                    && denseRaw.get(i) >= embeddingMinScore;
            if (sparseRaw.get(i) <= 0 && !semanticHit) {
                fused.add(0.0);
                continue;
            }
            fused.add(fuse(denseRaw.get(i), sparseNormalized.get(i), denseRanks[i], sparseRanks[i]));
        }
        if (!queryTokens.isEmpty() && isRankFusion()) {
            fused = normalizeByMax(fused);
        }

        List<Map<String, Object>> scored = new ArrayList<>();
        for (int i = 0; i < documentCount; i++) {
            double score = fused.get(i);
            if (score <= 0) {
                continue;
            }
            ToolMeta meta = pool.get(i);
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("name", meta.name());
            row.put("domain", meta.domain());
            row.put("scopes", meta.scopes());
            row.put("tags", meta.tags());
            row.put("risk_level", meta.riskLevel());
            row.put("description", meta.description());
            row.put("score", round2(score));
            row.put("bm25_score", round4(sparseNormalized.get(i)));
            row.put("cosine_score", round4(denseRaw.get(i)));
            scored.add(row);
        }

        scored.sort(Comparator.comparingDouble((Map<String, Object> row) ->
                ((Number) row.get("score")).doubleValue()).reversed());
        boolean rerankApplied = applyRerank(query, queryTokens, scored);
        List<Map<String, Object>> top = scored.stream().limit(size).toList();

        Map<String, Object> retrieval = new LinkedHashMap<>();
        retrieval.put("mode", fusionMode);
        retrieval.put("dense_weight", denseWeight);
        retrieval.put("rrf_k", rrfK);
        retrieval.put("dense_backend", denseFromEmbedding ? embeddingProvider.id() : "tf-cosine");
        retrieval.put("embedding_provider", embeddingProvider.id());
        if (!embeddingProvider.model().isBlank()) {
            retrieval.put("embedding_model", embeddingProvider.model());
        }
        boolean embeddingRequested = !"none".equals(embeddingProvider.id());
        retrieval.put("embedding_fallback", embeddingRequested && !queryTokens.isEmpty() && !denseFromEmbedding);
        retrieval.put("embedding_min_score", embeddingMinScore);
        retrieval.put("rerank_backend", rerankApplied ? toolRerankProvider.id() : "none");
        if (rerankApplied && !toolRerankProvider.model().isBlank()) {
            retrieval.put("rerank_model", toolRerankProvider.model());
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("query", query);
        result.put("domain", domainFilter.isEmpty() ? "all" : domainFilter);
        result.put("retrieval", retrieval);
        result.put("count", top.size());
        result.put("tools", top);
        result.put("note", "Tool Discovery：BM25 + 稠密向量 + 可选精排（两层都可替换，见 retrieval.dense_backend / rerank_backend）；"
                + "调用时用 call_tool(toolName, arguments)。");
        return result;
    }

    /**
     * 精排：只重排候选顺序并补 rerank_score，不改融合分 score。
     *
     * <p>外部依赖失败时保持原顺序，返回 false，由 retrieval.rerank_backend=none 体现。</p>
     */
    private boolean applyRerank(String query, List<String> queryTokens,
                                List<Map<String, Object>> scored) {
        if (queryTokens.isEmpty() || scored.isEmpty()
                || toolRerankProvider == null || !toolRerankProvider.available()) {
            return false;
        }
        int candidateCount = Math.min(rerankCandidateK, scored.size());
        Map<String, String> documents = new LinkedHashMap<>();
        for (int i = 0; i < candidateCount; i++) {
            String name = String.valueOf(scored.get(i).get("name"));
            ToolMeta meta = metaOf(name);
            if (meta != null) {
                documents.put(name, documentText(meta));
            }
        }
        if (documents.size() < 2) {
            return false;
        }
        Map<String, Double> scores;
        try {
            scores = toolRerankProvider.rerank(query, documents);
        } catch (RuntimeException e) {
            scores = null;
        }
        if (scores == null || scores.isEmpty()) {
            return false;
        }
        final Map<String, Double> rerankScores = scores;
        Comparator<Map<String, Object>> rerankOrder = Comparator
                .comparingDouble((Map<String, Object> row) ->
                        rerankScores.getOrDefault(String.valueOf(row.get("name")), 0.0))
                .reversed()
                .thenComparing(Comparator.comparingDouble((Map<String, Object> row) ->
                        ((Number) row.get("score")).doubleValue()).reversed());
        scored.sort(rerankOrder);
        for (Map<String, Object> row : scored) {
            String name = String.valueOf(row.get("name"));
            if (rerankScores.containsKey(name)) {
                row.put("rerank_score", round4(rerankScores.get(name)));
            }
        }
        return true;
    }

    /** 工具文档文本：名称、标签、域、描述；向量与精排共用一份。 */
    private static String documentText(ToolMeta meta) {
        return String.join(" ", meta.name().replace('_', ' '), String.join(" ", meta.tags()),
                meta.domain(), meta.description());
    }

    /** 工具文档向量：名称、标签、域、描述拼成一段文本；失败返回 null 触发回退。 */
    private float[] documentEmbedding(ToolMeta meta) {
        float[] cached = documentEmbeddings.get(meta.name());
        if (cached != null) {
            return cached;
        }
        float[] vector = embedSafely(documentText(meta));
        if (vector == null) {
            return null;
        }
        documentEmbeddings.put(meta.name(), vector);
        return vector;
    }

    /** 外部 embedding 是边界依赖，异常统一吞掉并回退，不让检索整体失败。 */
    private float[] embedSafely(String text) {
        try {
            return embeddingProvider.embed(text);
        } catch (RuntimeException e) {
            return null;
        }
    }

    private double fuse(double dense, double sparse, int denseRank, int sparseRank) {
        return switch (fusionMode) {
            case "rrf" -> 1.0 / (rrfK + denseRank) + 1.0 / (rrfK + sparseRank);
            case "wrrf" -> denseWeight / (rrfK + denseRank) + (1 - denseWeight) / (rrfK + sparseRank);
            default -> denseWeight * dense + (1 - denseWeight) * sparse;
        };
    }

    private boolean isRankFusion() {
        return "rrf".equals(fusionMode) || "wrrf".equals(fusionMode);
    }

    private static String normalizeMode(String mode) {
        String normalized = mode == null ? "" : mode.trim().toLowerCase(Locale.ROOT);
        return switch (normalized) {
            case "rrf", "wrrf", "weighted" -> normalized;
            default -> "weighted";
        };
    }

    /** 名称/标签重复计入文档，让精确命中在 BM25 与余弦里同时占优。 */
    private static List<String> documentTokens(ToolMeta meta) {
        List<String> tokens = new ArrayList<>();
        List<String> nameTokens = TextTokenizer.tokenize(meta.name().replace('_', ' '));
        List<String> tagTokens = TextTokenizer.tokenize(String.join(" ", meta.tags()));
        for (int i = 0; i < NAME_REPEAT; i++) {
            tokens.addAll(nameTokens);
        }
        for (int i = 0; i < TAG_REPEAT; i++) {
            tokens.addAll(tagTokens);
        }
        tokens.addAll(TextTokenizer.tokenize(meta.domain()));
        tokens.addAll(TextTokenizer.tokenize(meta.description()));
        return tokens;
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

    /** 词频余弦：与后端 RAG 本地实现的 dense 分一致，属于词法向量。 */
    private static double cosine(List<String> queryTokens, List<String> documentTokens) {
        if (queryTokens.isEmpty() || documentTokens.isEmpty()) {
            return 0;
        }
        Map<String, Integer> queryCounts = counts(queryTokens);
        Map<String, Integer> documentCounts = counts(documentTokens);
        double dot = 0;
        for (Map.Entry<String, Integer> entry : queryCounts.entrySet()) {
            Integer frequency = documentCounts.get(entry.getKey());
            if (frequency != null) {
                dot += (double) entry.getValue() * frequency;
            }
        }
        if (dot <= 0) {
            return 0;
        }
        return dot / (norm(queryCounts) * norm(documentCounts));
    }

    private static Map<String, Integer> counts(List<String> tokens) {
        Map<String, Integer> counts = new HashMap<>();
        for (String token : tokens) {
            counts.merge(token, 1, Integer::sum);
        }
        return counts;
    }

    private static double norm(Map<String, Integer> counts) {
        double sum = 0;
        for (int value : counts.values()) {
            sum += (double) value * value;
        }
        return Math.sqrt(sum);
    }

    private static List<Double> maxNormalize(List<Double> values) {
        double max = values.stream().mapToDouble(Double::doubleValue).max().orElse(0);
        List<Double> normalized = new ArrayList<>(values.size());
        for (double value : values) {
            normalized.add(max <= 0 ? 0 : value / max);
        }
        return normalized;
    }

    private static List<Double> normalizeByMax(List<Double> values) {
        double max = values.stream().mapToDouble(Double::doubleValue).max().orElse(0);
        if (max <= 0) {
            return values;
        }
        List<Double> normalized = new ArrayList<>(values.size());
        for (double value : values) {
            normalized.add(value / max);
        }
        return normalized;
    }

    private static int[] ranks(List<Double> values) {
        int size = values.size();
        List<Integer> order = new ArrayList<>(size);
        for (int i = 0; i < size; i++) {
            order.add(i);
        }
        order.sort((left, right) -> Double.compare(values.get(right), values.get(left)));
        int[] ranks = new int[size];
        for (int rank = 0; rank < size; rank++) {
            ranks[order.get(rank)] = rank + 1;
        }
        return ranks;
    }

    private static double round2(double value) {
        return Math.round(value * 100.0) / 100.0;
    }

    private static double round4(double value) {
        return Math.round(value * 10000.0) / 10000.0;
    }
}
