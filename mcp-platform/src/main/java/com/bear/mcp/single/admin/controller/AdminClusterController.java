package com.bear.mcp.single.admin.controller;

import com.bear.mcp.single.common.api.ApiResponse;
import com.bear.mcp.single.core.cluster.ClusterLock;
import com.bear.mcp.single.core.cluster.RateLimitStore;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.data.redis.connection.RedisConnection;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.web.bind.annotation.CrossOrigin;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.Map;

/** 集群状态：确认当前实例用的是单机实现还是 Redis，以及 Redis 是否可达。 */
@RestController
@CrossOrigin
@RequestMapping("/api/admin/cluster")
public class AdminClusterController {

    private final ClusterLock clusterLock;
    private final RateLimitStore rateLimitStore;
    private final ObjectProvider<StringRedisTemplate> redisTemplateProvider;

    public AdminClusterController(ClusterLock clusterLock,
                                  RateLimitStore rateLimitStore,
                                  ObjectProvider<StringRedisTemplate> redisTemplateProvider) {
        this.clusterLock = clusterLock;
        this.rateLimitStore = rateLimitStore;
        this.redisTemplateProvider = redisTemplateProvider;
    }

    @GetMapping("/status")
    public ApiResponse<Map<String, Object>> status() {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("lockBackend", clusterLock.backend());
        body.put("rateLimitBackend", rateLimitStore.backend());
        body.put("redisPing", ping());
        return ApiResponse.success(body);
    }

    private String ping() {
        if (!"redis".equals(clusterLock.backend())) {
            return "skipped";
        }
        StringRedisTemplate template = redisTemplateProvider.getIfAvailable();
        if (template == null) {
            return "missing";
        }
        try {
            String pong = template.execute((RedisCallback<String>) RedisConnection::ping);
            return pong == null ? "unknown" : pong;
        } catch (Exception e) {
            return "error:" + e.getClass().getSimpleName();
        }
    }
}
