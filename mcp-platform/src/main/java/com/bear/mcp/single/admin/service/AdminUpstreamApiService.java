package com.bear.mcp.single.admin.service;

import cn.hutool.crypto.SecureUtil;
import cn.hutool.crypto.symmetric.AES;
import com.bear.mcp.single.admin.req.AdminUpstreamApiSaveReq;
import com.bear.mcp.single.admin.res.AdminUpstreamApiRes;
import com.bear.mcp.single.common.exception.BusinessException;
import com.bear.mcp.single.core.entity.McpConfigVersionEntity;
import com.bear.mcp.single.core.entity.McpUpstreamApiEntity;
import com.bear.mcp.single.core.mapper.McpConfigVersionMapper;
import com.bear.mcp.single.core.mapper.McpUpstreamApiMapper;
import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** 上游 API（Shopee 等 MCP 数据源）配置管理。 */
@Service
public class AdminUpstreamApiService {
    private static final String MCP_HTTP = "MCP_HTTP";
    private static final String REST = "REST";
    private static final String OPENAI = "OPENAI";

    private final McpUpstreamApiMapper mapper;
    private final McpConfigVersionMapper versionMapper;
    private final ObjectMapper objectMapper;
    private final AES apiKeyAes;

    public AdminUpstreamApiService(McpUpstreamApiMapper mapper,
                                   McpConfigVersionMapper versionMapper,
                                   ObjectMapper objectMapper,
                                   @Value("${bear.admin.jwt-secret}") String secret) {
        this.mapper = mapper;
        this.versionMapper = versionMapper;
        this.objectMapper = objectMapper;
        this.apiKeyAes = SecureUtil.aes(aesKey(secret));
    }

    public List<AdminUpstreamApiRes> list() {
        return mapper.findAll().stream().map(this::toRes).toList();
    }

    @Transactional
    public AdminUpstreamApiRes create(AdminUpstreamApiSaveReq req, Long operatorId) {
        normalize(req);
        if (mapper.findByProjectAndProvider(req.getProjectKey(), req.getProviderKey()) != null) {
            throw new BusinessException(400, "同一项目下上游标识已存在: " + req.getProviderKey());
        }
        // OPENAI 且地址留空 = 跟随默认 model，不需要单独的 Key
        boolean inherit = OPENAI.equals(req.getProtocol()) && req.getBaseUrl().isBlank();
        if (!inherit && (req.getApiKey() == null || req.getApiKey().isBlank())) {
            throw new BusinessException(400, "新建上游时必须填写 API Key");
        }
        if (!inherit) {
            probe(req.getBaseUrl(), req.getApiKey().trim(), req.getProtocol(), req.getModelName());
        }

        String plain = inherit ? "" : req.getApiKey().trim();
        McpUpstreamApiEntity entity = toEntity(req);
        entity.setApiKeyEncrypted(plain.isEmpty() ? "" : apiKeyAes.encryptBase64(plain));
        entity.setApiKeyHint(plain.isEmpty() ? "" : hint(plain));
        entity.setLastOperatorId(operatorId);
        mapper.insert(entity);
        McpUpstreamApiEntity fresh = mapper.findById(entity.getId());
        recordVersion(fresh.getId(), fresh.getProviderKey(), "CREATE", null, snapshotOf(fresh), operatorId);
        return toRes(fresh);
    }

    @Transactional
    public AdminUpstreamApiRes update(Long id, AdminUpstreamApiSaveReq req, Long operatorId) {
        McpUpstreamApiEntity old = mapper.findById(id);
        if (old == null) {
            throw new BusinessException(404, "上游配置不存在");
        }
        normalize(req);
        if (!old.getProviderKey().equals(req.getProviderKey())) {
            throw new BusinessException(400, "上游标识创建后不能修改");
        }
        if (!old.getProjectKey().equals(req.getProjectKey())) {
            throw new BusinessException(400, "项目标识创建后不能修改");
        }
        boolean inherit = OPENAI.equals(req.getProtocol()) && req.getBaseUrl().isBlank();
        if (!inherit && !java.util.Objects.equals(req.getBaseUrl(),old.getBaseUrl()) && (req.getApiKey()==null || req.getApiKey().isBlank()) && old.getApiKeyEncrypted()!=null && !old.getApiKeyEncrypted().isBlank())
            throw new BusinessException(400,"更改服务地址时请重新填写密钥");
        Map<String, Object> before = snapshotOf(old);

        String plainKey = old.getApiKeyEncrypted() == null || old.getApiKeyEncrypted().isBlank()
                ? ""
                : apiKeyAes.decryptStr(old.getApiKeyEncrypted());
        if (req.getApiKey() != null && !req.getApiKey().isBlank()) {
            plainKey = req.getApiKey().trim();
        }
        if (!inherit) {
            probe(req.getBaseUrl(), plainKey, req.getProtocol(), req.getModelName());
        } else {
            plainKey = "";
        }

        McpUpstreamApiEntity entity = toEntity(req);
        entity.setId(id);
        entity.setProviderKey(old.getProviderKey());
        if (inherit) {
            entity.setApiKeyEncrypted("");
            entity.setApiKeyHint("");
        } else if (req.getApiKey() != null && !req.getApiKey().isBlank()) {
            entity.setApiKeyEncrypted(apiKeyAes.encryptBase64(plainKey));
            entity.setApiKeyHint(hint(plainKey));
        }
        entity.setLastOperatorId(operatorId);
        mapper.update(entity);
        if (inherit) {
            mapper.clearKey(id, operatorId);
        }
        McpUpstreamApiEntity fresh = mapper.findById(id);
        recordVersion(id, old.getProviderKey(), "UPDATE", before, snapshotOf(fresh), operatorId);
        return toRes(fresh);
    }

    public void test(Long id) {
        McpUpstreamApiEntity entity = mapper.findById(id);
        if (entity == null) {
            throw new BusinessException(404, "上游配置不存在");
        }
        if (OPENAI.equals(entity.getProtocol()) && (entity.getBaseUrl() == null || entity.getBaseUrl().isBlank())) {
            throw new BusinessException(400, "该配置跟随默认 model，无需单独测试；要单独测试请先填模型服务地址与模型名");
        }
        String key = plainKey(entity);
        if (key.isBlank()) {
            throw new BusinessException(400, "该上游未配置 Key，运行时会回退到后端 .env；请填写 Key 后再测试");
        }
        probe(entity.getBaseUrl(), key, entity.getProtocol(), entity.getModelName());
    }

    public void test(AdminUpstreamApiSaveReq req) {
        normalize(req);
        if (OPENAI.equals(req.getProtocol()) && req.getBaseUrl().isBlank()) {
            throw new BusinessException(400, "地址留空表示跟随默认 model，无需测试；要单独测试请先填模型服务地址与模型名");
        }
        if (req.getApiKey() == null || req.getApiKey().isBlank()) {
            throw new BusinessException(400, "测试连接时请填写 API Key");
        }
        probe(req.getBaseUrl(), req.getApiKey().trim(), req.getProtocol(), req.getModelName());
    }

    /** 供内部服务拉取当前生效配置：项目内找不到时回退 default 项目。 */
    public McpUpstreamApiEntity active(String providerKey, String projectKey) {
        String project = projectKey == null || projectKey.isBlank() ? "default" : projectKey.trim();
        McpUpstreamApiEntity entity = mapper.findByProjectAndProvider(project, providerKey);
        if (entity == null && !"default".equals(project)) {
            entity = mapper.findByProjectAndProvider("default", providerKey);
        }
        if (entity == null) {
            throw new BusinessException(404, "上游配置不存在: " + providerKey);
        }
        if (entity.getIsEnabled() == null || entity.getIsEnabled() != 1) {
            throw new BusinessException(409, "上游配置已停用: " + providerKey);
        }
        return entity;
    }

    public String plainKey(McpUpstreamApiEntity entity) {
        if (entity.getApiKeyEncrypted() == null || entity.getApiKeyEncrypted().isBlank()) {
            return "";
        }
        try {
            return apiKeyAes.decryptStr(entity.getApiKeyEncrypted());
        } catch (Exception e) {
            throw new BusinessException(500, "上游密钥解密失败");
        }
    }

    /** 变更历史：只回传非密钥字段，密钥只保留「是否已配置 + 尾号」。 */
    public List<Map<String, Object>> history(Long id) {
        if (mapper.findById(id) == null) {
            throw new BusinessException(404, "上游配置不存在");
        }
        return versionMapper.findByUpstreamId(id).stream().map(version -> {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("id", version.getId());
            row.put("action", version.getAction());
            row.put("operatorId", version.getOperatorId());
            row.put("createTime", version.getCreateTime());
            row.put("before", parseSnapshot(version.getBeforeJson()));
            row.put("after", parseSnapshot(version.getAfterJson()));
            return row;
        }).toList();
    }

    /** 回滚到某个历史版本的非密钥字段；密钥保持当前值不动。 */
    @Transactional
    public AdminUpstreamApiRes rollback(Long id, Long versionId, Long operatorId) {
        McpUpstreamApiEntity entity = mapper.findById(id);
        if (entity == null) {
            throw new BusinessException(404, "上游配置不存在");
        }
        McpConfigVersionEntity version = versionMapper.findById(versionId);
        if (version == null || !id.equals(version.getUpstreamId())) {
            throw new BusinessException(404, "历史版本不存在");
        }
        Map<String, Object> snapshot = parseSnapshot(version.getAfterJson());
        if (snapshot == null) {
            throw new BusinessException(400, "历史版本快照为空，无法回滚");
        }

        String protocol = text(snapshot.get("protocol"), entity.getProtocol());
        String baseUrl = text(snapshot.get("baseUrl"), entity.getBaseUrl());
        String modelName = text(snapshot.get("modelName"), entity.getModelName());
        if (OPENAI.equals(protocol)) {
            if (baseUrl.isBlank()) {
                modelName = "";
            } else if (modelName.isBlank()) {
                throw new BusinessException(400, "该历史版本缺少模型名，无法回滚");
            }
        }
        Map<String, Object> before = snapshotOf(entity);

        McpUpstreamApiEntity target = new McpUpstreamApiEntity();
        target.setId(id);
        target.setProviderKey(entity.getProviderKey());
        target.setName(text(snapshot.get("name"), entity.getName()));
        target.setProtocol(protocol);
        target.setBaseUrl(baseUrl);
        target.setModelName(modelName);
        target.setIsEnabled(snapshot.get("isEnabled") instanceof Number number
                ? number.intValue() : entity.getIsEnabled());
        target.setDescription(snapshot.get("description") == null ? null : String.valueOf(snapshot.get("description")));
        target.setLastOperatorId(operatorId);
        mapper.update(target);

        McpUpstreamApiEntity fresh = mapper.findById(id);
        recordVersion(id, entity.getProviderKey(), "ROLLBACK", before, snapshotOf(fresh), operatorId);
        return toRes(fresh);
    }

    private Map<String, Object> snapshotOf(McpUpstreamApiEntity entity) {
        Map<String, Object> snapshot = new LinkedHashMap<>();
        snapshot.put("name", entity.getName());
        snapshot.put("protocol", entity.getProtocol());
        snapshot.put("baseUrl", entity.getBaseUrl());
        snapshot.put("modelName", entity.getModelName());
        snapshot.put("isEnabled", entity.getIsEnabled());
        snapshot.put("description", entity.getDescription());
        // 密钥不入快照，只记录是否配置与尾号
        snapshot.put("apiKeySet", entity.getApiKeyEncrypted() != null && !entity.getApiKeyEncrypted().isBlank());
        snapshot.put("apiKeyHint", entity.getApiKeyHint());
        return snapshot;
    }

    private void recordVersion(Long upstreamId, String providerKey, String action,
                               Map<String, Object> before, Map<String, Object> after, Long operatorId) {
        McpConfigVersionEntity version = new McpConfigVersionEntity();
        version.setUpstreamId(upstreamId);
        version.setProviderKey(providerKey);
        version.setAction(action);
        version.setBeforeJson(toJson(before));
        version.setAfterJson(toJson(after));
        version.setOperatorId(operatorId);
        versionMapper.insert(version);
    }

    private String toJson(Map<String, Object> snapshot) {
        if (snapshot == null) {
            return null;
        }
        try {
            return objectMapper.writeValueAsString(snapshot);
        } catch (JsonProcessingException e) {
            throw new BusinessException(500, "配置快照序列化失败");
        }
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> parseSnapshot(String json) {
        if (json == null || json.isBlank()) {
            return null;
        }
        try {
            return objectMapper.readValue(json, Map.class);
        } catch (JsonProcessingException e) {
            return null;
        }
    }

    private String text(Object value, String fallback) {
        if (value == null) {
            return fallback == null ? "" : fallback;
        }
        String text = String.valueOf(value).trim();
        return text.isEmpty() ? (fallback == null ? "" : fallback) : text;
    }

    private void probe(String baseUrl, String apiKey, String protocol, String modelName) {
        if (OPENAI.equalsIgnoreCase(protocol)) {
            probeOpenAi(baseUrl, apiKey, modelName);
            return;
        }
        if (REST.equalsIgnoreCase(protocol)) {
            probeRest(baseUrl, apiKey);
            return;
        }
        String body = "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{"
                + "\"protocolVersion\":\"2025-06-18\",\"capabilities\":{},"
                + "\"clientInfo\":{\"name\":\"mcp-platform\",\"version\":\"1.0.0\"}}}";
        try {
            HttpClient client = HttpClient.newBuilder()
                    .connectTimeout(Duration.ofSeconds(6))
                    .build();
            HttpRequest request = HttpRequest.newBuilder(URI.create(baseUrl))
                    .timeout(Duration.ofSeconds(12))
                    .header("Content-Type", "application/json")
                    .header("Accept", "application/json, text/event-stream")
                    .header("Authorization", apiKey)
                    .POST(HttpRequest.BodyPublishers.ofString(body))
                    .build();
            HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
            int status = response.statusCode();
            String text = response.body() == null ? "" : response.body();
            if (status == 401 || status == 403) {
                throw new BusinessException(400, "上游鉴权失败（HTTP " + status + "），请检查 API Key");
            }
            if (status == 402) {
                throw new BusinessException(400, "上游额度不足（HTTP 402）：" + snippet(text));
            }
            if (status >= 400) {
                throw new BusinessException(400, "上游请求失败（HTTP " + status + "）：" + snippet(text));
            }
            if (!text.contains("\"result\"")) {
                throw new BusinessException(400, "上游响应格式异常：" + snippet(text));
            }
        } catch (BusinessException e) {
            throw e;
        } catch (Exception e) {
            throw new BusinessException(400, "上游连接失败：" + e.getMessage());
        }
    }

    /** REST 上游用真实查询探活，当前约定为 Canopy 商品详情接口。 */
    private void probeRest(String baseUrl, String apiKey) {
        String root = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        String url = root + "/api/amazon/product?asin=B0D1XD1ZV3";
        try {
            HttpClient client = HttpClient.newBuilder()
                    .connectTimeout(Duration.ofSeconds(6))
                    .build();
            HttpRequest request = HttpRequest.newBuilder(URI.create(url))
                    .timeout(Duration.ofSeconds(12))
                    .header("Accept", "application/json")
                    .header("API-KEY", apiKey)
                    .GET()
                    .build();
            HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
            int status = response.statusCode();
            String text = response.body() == null ? "" : response.body();
            if (status == 401 || status == 403) {
                throw new BusinessException(400, "上游鉴权失败（HTTP " + status + "），请检查 API Key");
            }
            if (status == 402) {
                throw new BusinessException(400, "上游额度不足（HTTP 402）：" + snippet(text));
            }
            if (status == 429) {
                throw new BusinessException(400, "上游限流（HTTP 429），请稍后再试");
            }
            if (status >= 400) {
                throw new BusinessException(400, "上游请求失败（HTTP " + status + "）：" + snippet(text));
            }
            if (!text.contains("asin")) {
                throw new BusinessException(400, "上游响应缺少商品字段：" + snippet(text));
            }
        } catch (BusinessException e) {
            throw e;
        } catch (Exception e) {
            throw new BusinessException(400, "上游连接失败：" + e.getMessage());
        }
    }

    /** OPENAI 兼容协议：发一次最小 chat 请求，确认地址、Key 与模型名都可用。 */
    private void probeOpenAi(String baseUrl, String apiKey, String modelName) {
        String model = modelName == null ? "" : modelName.trim();
        if (model.isBlank()) {
            throw new BusinessException(400, "OPENAI 协议必须填写模型名，例如 deepseek-chat");
        }
        String root = baseUrl.endsWith("/") ? baseUrl.substring(0, baseUrl.length() - 1) : baseUrl;
        String url = root + "/chat/completions";
        String body = "{\"model\":\"" + model.replace("\"", "") + "\","
                + "\"messages\":[{\"role\":\"user\",\"content\":\"ping\"}],"
                + "\"max_tokens\":8,\"stream\":false}";
        try {
            HttpClient client = HttpClient.newBuilder()
                    .connectTimeout(Duration.ofSeconds(6))
                    .build();
            HttpRequest request = HttpRequest.newBuilder(URI.create(url))
                    .timeout(Duration.ofSeconds(20))
                    .header("Content-Type", "application/json")
                    .header("Authorization", "Bearer " + apiKey)
                    .POST(HttpRequest.BodyPublishers.ofString(body))
                    .build();
            HttpResponse<String> response = client.send(request, HttpResponse.BodyHandlers.ofString());
            int status = response.statusCode();
            String text = response.body() == null ? "" : response.body();
            if (status == 401 || status == 403) {
                throw new BusinessException(400, "模型鉴权失败（HTTP " + status + "），请检查 API Key");
            }
            if (status == 402) {
                throw new BusinessException(400, "模型额度不足（HTTP 402）：" + snippet(text));
            }
            if (status == 404) {
                throw new BusinessException(400, "模型或接口不存在（HTTP 404），请检查服务地址与模型名：" + snippet(text));
            }
            if (status == 429) {
                throw new BusinessException(400, "模型限流（HTTP 429），请稍后再试");
            }
            if (status >= 400) {
                throw new BusinessException(400, "模型请求失败（HTTP " + status + "）：" + snippet(text));
            }
            if (!text.contains("\"choices\"")) {
                throw new BusinessException(400, "模型响应格式异常：" + snippet(text));
            }
        } catch (BusinessException e) {
            throw e;
        } catch (Exception e) {
            throw new BusinessException(400, "模型连接失败：" + e.getMessage());
        }
    }

    private McpUpstreamApiEntity toEntity(AdminUpstreamApiSaveReq req) {
        McpUpstreamApiEntity entity = new McpUpstreamApiEntity();
        entity.setProjectKey(req.getProjectKey());
        entity.setProviderKey(req.getProviderKey());
        entity.setName(req.getName());
        entity.setProtocol(req.getProtocol());
        entity.setBaseUrl(req.getBaseUrl());
        entity.setModelName(req.getModelName());
        entity.setIsEnabled(req.getIsEnabled());
        entity.setDescription(req.getDescription());
        return entity;
    }

    private AdminUpstreamApiRes toRes(McpUpstreamApiEntity entity) {
        AdminUpstreamApiRes res = new AdminUpstreamApiRes();
        res.setId(entity.getId());
        res.setProjectKey(entity.getProjectKey());
        res.setProviderKey(entity.getProviderKey());
        res.setName(entity.getName());
        res.setProtocol(entity.getProtocol());
        res.setBaseUrl(entity.getBaseUrl());
        res.setModelName(entity.getModelName());
        res.setApiKeyHint(entity.getApiKeyHint());
        res.setApiKeySet(entity.getApiKeyEncrypted() != null && !entity.getApiKeyEncrypted().isBlank());
        res.setIsEnabled(entity.getIsEnabled());
        res.setDescription(entity.getDescription());
        res.setLastOperatorId(entity.getLastOperatorId());
        res.setCreateTime(entity.getCreateTime());
        res.setUpdateTime(entity.getUpdateTime());
        return res;
    }

    private void normalize(AdminUpstreamApiSaveReq req) {
        String projectKey = req.getProjectKey() == null ? "" : req.getProjectKey().trim();
        if (projectKey.isEmpty()) {
            projectKey = "default";
        }
        if (!projectKey.matches("[A-Za-z0-9_-]{1,64}")) {
            throw new BusinessException(400, "项目标识只能是字母、数字、下划线或短横线");
        }
        req.setProjectKey(projectKey);
        req.setProviderKey(required(req.getProviderKey(), "上游标识不能为空"));
        req.setName(required(req.getName(), "名称不能为空"));
        req.setBaseUrl(req.getBaseUrl() == null ? "" : req.getBaseUrl().trim());
        String protocol = req.getProtocol() == null || req.getProtocol().isBlank()
                ? MCP_HTTP : req.getProtocol().trim().toUpperCase();
        if (!MCP_HTTP.equals(protocol) && !REST.equals(protocol) && !OPENAI.equals(protocol)) {
            throw new BusinessException(400, "当前仅支持 MCP_HTTP、REST、OPENAI 三种协议");
        }
        req.setProtocol(protocol);
        String modelName = req.getModelName() == null ? "" : req.getModelName().trim();
        req.setModelName(modelName);
        if (OPENAI.equals(protocol)) {
            // 地址留空 = 跟随默认 model，此时模型名与 Key 都可以不填
            if (req.getBaseUrl().isBlank()) {
                req.setModelName("");
            } else if (modelName.isBlank()) {
                throw new BusinessException(400, "填了模型服务地址就要填模型名，例如 deepseek-chat；地址留空表示跟随默认模型");
            }
        } else if (req.getBaseUrl().isBlank()) {
            throw new BusinessException(400, "服务地址不能为空");
        }
        if (req.getIsEnabled() == null) {
            req.setIsEnabled(1);
        }
        if (req.getIsEnabled() != 0 && req.getIsEnabled() != 1) {
            throw new BusinessException(400, "启用状态只能是 0 或 1");
        }
        if (!req.getBaseUrl().isBlank()
                && !req.getBaseUrl().startsWith("http://")
                && !req.getBaseUrl().startsWith("https://")) {
            throw new BusinessException(400, "服务地址必须以 http:// 或 https:// 开头");
        }
    }

    private String required(String value, String message) {
        if (value == null || value.isBlank()) {
            throw new BusinessException(400, message);
        }
        return value.trim();
    }

    private String hint(String apiKey) {
        if (apiKey == null || apiKey.isBlank()) {
            return "";
        }
        String tail = apiKey.length() <= 4 ? apiKey : apiKey.substring(apiKey.length() - 4);
        return "****" + tail;
    }

    private String snippet(String text) {
        String value = text == null ? "" : text.trim();
        return value.length() > 160 ? value.substring(0, 160) : value;
    }

    private byte[] aesKey(String secret) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(secret.getBytes(StandardCharsets.UTF_8));
            return Arrays.copyOf(digest, 16);
        } catch (Exception e) {
            throw new IllegalStateException("初始化上游密钥加密器失败", e);
        }
    }
}
