package com.bear.mcp.single.core.tools;

import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.ai.tool.annotation.Tool;
import org.springframework.ai.tool.annotation.ToolParam;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/**
 * YF-LISTING 跨境业务工具。
 *
 * <p>工具本身只做 MCP 协议适配，真实数据由 Python Agent 服务的 /api/mcp/* 提供。
 * 这样 MCP 平台负责能力治理，业务服务仍保持独立。</p>
 */
@Component
public class CrossBorderTools {

    private final RestClient client;
    private final ObjectMapper objectMapper;
    private final HttpClient httpClient;
    private final String baseUrl;

    public CrossBorderTools(
            @Value("${yf.agent.base-url:http://127.0.0.1:8010}") String baseUrl,
            ObjectMapper objectMapper) {
        this.client = RestClient.builder().baseUrl(baseUrl).build();
        this.objectMapper = objectMapper;
        this.httpClient = HttpClient.newBuilder()
                .version(HttpClient.Version.HTTP_1_1)
                .build();
        this.baseUrl = baseUrl;
    }

    @Tool(name = "product_search", description = "按关键词搜索跨境商品，返回商品 ID、名称、类目、品牌和属性。")
    public Map<String, Object> productSearch(
            @ToolParam(description = "商品关键词，例如 storage box") String query,
            @ToolParam(required = false, description = "返回条数，默认 5，最大 20") Integer limit) {
        int size = limit == null || limit <= 0 ? 5 : Math.min(limit, 20);
        return get("/api/mcp/products?query={query}&limit={limit}", query, size);
    }

    @Tool(name = "competitor_snapshot", description = "查询指定商品的竞品快照：价格、评分、评论数、BSR 和卖点。")
    public Map<String, Object> competitorSnapshot(
            @ToolParam(description = "商品 ID，例如 prod_box_001") String productId) {
        return get("/api/mcp/competitors?product_id={productId}", productId);
    }

    @Tool(name = "review_sample", description = "查询指定商品的评论样本，用于差评归因和卖点提炼。")
    public Map<String, Object> reviewSample(
            @ToolParam(description = "商品 ID，例如 prod_box_001") String productId,
            @ToolParam(required = false, description = "返回条数，默认 20，最大 50") Integer limit) {
        int size = limit == null || limit <= 0 ? 20 : Math.min(limit, 50);
        return get("/api/mcp/reviews?product_id={productId}&limit={limit}", productId, size);
    }

    @Tool(name = "supplier_quote", description = "查询供应商报价：价格、MOQ、交期、运费和信任分。")
    public Map<String, Object> supplierQuote(
            @ToolParam(description = "商品名称关键词，例如 Foldable Storage Box") String productName) {
        return get("/api/mcp/suppliers?product_name={productName}", productName);
    }

    @Tool(name = "platform_rule_search", description = "查询平台规则：字符限制、禁词、认证、类目门槛等。")
    public Map<String, Object> platformRuleSearch(
            @ToolParam(description = "平台，例如 amazon、tiktok_shop") String platform,
            @ToolParam(required = false, description = "规则类型，例如 max_length、forbidden、gating；不填表示全部")
            String ruleType) {
        String type = ruleType == null ? "" : ruleType;
        return get("/api/mcp/platform-rules?platform={platform}&rule_type={ruleType}", platform, type);
    }

    @Tool(name = "listing_validate", description = "校验 Listing 标题、五点和 Search Terms 是否符合平台硬规则。")
    public Map<String, Object> listingValidate(
            @ToolParam(description = "Listing 标题") String title,
            @ToolParam(description = "五点描述，用 | 分隔") String bulletPoints,
            @ToolParam(description = "Search Terms") String searchTerms,
            @ToolParam(description = "平台，例如 amazon") String platform) {
        List<String> bullets = Arrays.stream(bulletPoints.split("\\|"))
                .map(String::trim)
                .filter(item -> !item.isEmpty())
                .toList();
        Map<String, Object> body = Map.of(
                "title", title,
                "bullet_points", bullets,
                "search_terms", searchTerms,
                "platform", platform
        );
        try {
            String payload = objectMapper.writeValueAsString(body);
            HttpRequest request = HttpRequest.newBuilder()
                    .uri(URI.create(baseUrl + "/api/mcp/listing-validate"))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(payload))
                    .build();
            HttpResponse<String> response = httpClient.send(request, HttpResponse.BodyHandlers.ofString());
            return objectMapper.readValue(response.body(), Map.class);
        } catch (Exception exception) {
            return error(exception);
        }
    }

    @Tool(name = "amazon_product_search",
            description = "按关键词搜索 Amazon 在售商品，返回 ASIN、标题、价格、评分、评论数、图片和链接。数据来自 Canopy 数据源。")
    public Map<String, Object> amazonProductSearch(
            @ToolParam(description = "搜索关键词，例如 wireless earbuds") String keyword,
            @ToolParam(required = false, description = "返回条数，默认 5，最大 10") Integer limit) {
        int size = limit == null || limit <= 0 ? 5 : Math.min(limit, 10);
        return get("/api/amazon/market/search?keyword={keyword}&limit={limit}", keyword, size);
    }

    private Map<String, Object> get(String uri, Object... variables) {
        try {
            return client.get().uri(uri, variables).retrieve().body(Map.class);
        } catch (Exception exception) {
            return error(exception);
        }
    }

    private Map<String, Object> error(Exception exception) {
        return Map.of(
                "error", exception.getClass().getSimpleName(),
                "message", String.valueOf(exception.getMessage())
        );
    }
}
