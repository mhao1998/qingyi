package com.bear.mcp.single.core.tools.retrieval;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ArrayNode;
import com.fasterxml.jackson.databind.node.ObjectNode;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.ResponseBody;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/**
 * 阿里云百炼文本排序：/api/v1/services/rerank/text-rerank/text-rerank。
 *
 * <p>任何异常都返回 null，检索层回退到融合排序，不让精排拖垮工具发现。</p>
 */
public final class DashScopeToolRerankProvider implements ToolRerankProvider {

    private static final MediaType JSON_MEDIA_TYPE = MediaType.parse("application/json; charset=utf-8");

    private final String url;
    private final String apiKey;
    private final String model;
    private final OkHttpClient client;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public DashScopeToolRerankProvider(String url, String apiKey, String model, int timeoutMs) {
        this(url, apiKey, model, timeoutMs, null);
    }

    DashScopeToolRerankProvider(String url, String apiKey, String model, int timeoutMs, OkHttpClient client) {
        this.url = url == null ? "" : url.trim();
        this.apiKey = apiKey == null ? "" : apiKey.trim();
        this.model = model == null || model.isBlank() ? "gte-rerank-v2" : model.trim();
        int timeout = Math.max(500, timeoutMs);
        this.client = client != null ? client : new OkHttpClient.Builder()
                .connectTimeout(timeout, TimeUnit.MILLISECONDS)
                .readTimeout(timeout, TimeUnit.MILLISECONDS)
                .writeTimeout(timeout, TimeUnit.MILLISECONDS)
                .build();
    }

    @Override
    public String id() {
        return "dashscope";
    }

    @Override
    public String model() {
        return model;
    }

    @Override
    public boolean available() {
        return !url.isBlank() && !apiKey.isBlank();
    }

    @Override
    public Map<String, Double> rerank(String query, Map<String, String> documents) {
        if (!available() || query == null || query.isBlank() || documents == null || documents.isEmpty()) {
            return null;
        }
        List<String> names = new ArrayList<>(documents.keySet());
        ArrayNode documentNodes = objectMapper.createArrayNode();
        for (String name : names) {
            documentNodes.add(documents.get(name));
        }
        ObjectNode input = objectMapper.createObjectNode();
        input.put("query", query);
        input.set("documents", documentNodes);
        ObjectNode parameters = objectMapper.createObjectNode();
        parameters.put("return_documents", false);
        parameters.put("top_n", names.size());
        ObjectNode payload = objectMapper.createObjectNode();
        payload.put("model", model);
        payload.set("input", input);
        payload.set("parameters", parameters);

        Request request = new Request.Builder()
                .url(url)
                .header("Authorization", "Bearer " + apiKey)
                .header("Content-Type", "application/json; charset=UTF-8")
                .post(RequestBody.create(payload.toString(), JSON_MEDIA_TYPE))
                .build();
        try (Response response = client.newCall(request).execute()) {
            ResponseBody body = response.body();
            if (!response.isSuccessful() || body == null) {
                return null;
            }
            JsonNode results = objectMapper.readTree(body.string()).path("output").path("results");
            if (!results.isArray() || results.isEmpty()) {
                return null;
            }
            Map<String, Double> scores = new LinkedHashMap<>();
            for (String name : names) {
                scores.put(name, 0.0);
            }
            for (JsonNode item : results) {
                int index = item.path("index").asInt(-1);
                if (index < 0 || index >= names.size()) {
                    continue;
                }
                scores.put(names.get(index), item.path("relevance_score").asDouble(0.0));
            }
            return scores;
        } catch (Exception e) {
            return null;
        }
    }
}
