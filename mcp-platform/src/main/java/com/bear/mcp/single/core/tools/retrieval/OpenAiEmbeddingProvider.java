package com.bear.mcp.single.core.tools.retrieval;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.ResponseBody;

import java.util.concurrent.TimeUnit;

/**
 * OpenAI 兼容的语义 embedding（/v1/embeddings）。
 *
 * <p>地址、Key、模型都来自配置，可指向 DeepSeek、通义、火山等兼容服务。
 * 任何异常（无 Key、超时、非 2xx、响应缺字段）都返回 null，由检索层回退，
 * 不让工具检索被外部服务拖垮。</p>
 */
public final class OpenAiEmbeddingProvider implements EmbeddingProvider {

    private static final MediaType JSON_MEDIA_TYPE = MediaType.parse("application/json; charset=utf-8");

    private final String baseUrl;
    private final String apiKey;
    private final String model;
    private final OkHttpClient client;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public OpenAiEmbeddingProvider(String baseUrl, String apiKey, String model, int timeoutMs) {
        this(baseUrl, apiKey, model, timeoutMs, null);
    }

    OpenAiEmbeddingProvider(String baseUrl, String apiKey, String model, int timeoutMs, OkHttpClient client) {
        this.baseUrl = baseUrl == null ? "" : baseUrl.trim();
        this.apiKey = apiKey == null ? "" : apiKey.trim();
        this.model = model == null || model.isBlank() ? "text-embedding-3-small" : model.trim();
        int timeout = Math.max(500, timeoutMs);
        this.client = client != null ? client : new OkHttpClient.Builder()
                .connectTimeout(timeout, TimeUnit.MILLISECONDS)
                .readTimeout(timeout, TimeUnit.MILLISECONDS)
                .writeTimeout(timeout, TimeUnit.MILLISECONDS)
                .build();
    }

    @Override
    public String id() {
        return "openai";
    }

    @Override
    public String model() {
        return model;
    }

    @Override
    public boolean semantic() {
        return true;
    }

    @Override
    public boolean available() {
        return !baseUrl.isBlank() && !apiKey.isBlank();
    }

    @Override
    public float[] embed(String text) {
        if (!available() || text == null || text.isBlank()) {
            return null;
        }
        try {
            ObjectNode payload = objectMapper.createObjectNode();
            payload.put("model", model);
            payload.put("input", text);
            Request request = new Request.Builder()
                    .url(endpoint())
                    .header("Authorization", "Bearer " + apiKey)
                    .header("Content-Type", "application/json; charset=UTF-8")
                    .post(RequestBody.create(payload.toString(), JSON_MEDIA_TYPE))
                    .build();
            try (Response response = client.newCall(request).execute()) {
                ResponseBody body = response.body();
                if (!response.isSuccessful() || body == null) {
                    return null;
                }
                JsonNode root = objectMapper.readTree(body.string());
                JsonNode embedding = root.path("data").path(0).path("embedding");
                if (!embedding.isArray() || embedding.isEmpty()) {
                    return null;
                }
                float[] vector = new float[embedding.size()];
                for (int i = 0; i < vector.length; i++) {
                    vector[i] = (float) embedding.get(i).asDouble();
                }
                return VectorMath.normalize(vector);
            }
        } catch (Exception e) {
            return null;
        }
    }

    String endpoint() {
        String trimmed = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        return trimmed.endsWith("/embeddings") ? trimmed : trimmed + "/embeddings";
    }
}
