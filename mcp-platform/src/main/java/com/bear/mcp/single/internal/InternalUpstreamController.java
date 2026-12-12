package com.bear.mcp.single.internal;

import com.bear.mcp.single.admin.service.AdminUpstreamApiService;
import com.bear.mcp.single.common.exception.BusinessException;
import com.bear.mcp.single.core.entity.McpUpstreamApiEntity;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

import java.util.LinkedHashMap;
import java.util.Map;

/** 内部接口：Python 业务服务读取当前生效的上游配置，实现免重启换 Key。 */
@RestController
@CrossOrigin
@RequestMapping("/api/internal/upstream")
public class InternalUpstreamController {
    private final AdminUpstreamApiService service;
    private final String internalToken;

    public InternalUpstreamController(AdminUpstreamApiService service,
                                      @Value("${yf.internal.token:yf_internal_dev}") String internalToken) {
        this.service = service;
        this.internalToken = internalToken;
    }

    @GetMapping("/{providerKey}")
    public Map<String, Object> get(@PathVariable String providerKey,
                                   @RequestParam(defaultValue = "default") String project,
                                   @RequestHeader(value = "X-Internal-Token", required = false) String token) {
        if (token == null || !token.equals(internalToken)) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "无效的内部访问令牌");
        }
        McpUpstreamApiEntity entity;
        try {
            entity = service.active(providerKey, project);
        } catch (BusinessException e) {
            throw new ResponseStatusException(HttpStatus.valueOf(e.getCode()), e.getMessage());
        }
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("projectKey", entity.getProjectKey());
        payload.put("providerKey", entity.getProviderKey());
        payload.put("protocol", entity.getProtocol());
        payload.put("baseUrl", entity.getBaseUrl());
        payload.put("modelName", entity.getModelName());
        payload.put("apiKey", service.plainKey(entity));
        payload.put("enabled", entity.getIsEnabled());
        payload.put("updatedAt", entity.getUpdateTime());
        return payload;
    }
}
