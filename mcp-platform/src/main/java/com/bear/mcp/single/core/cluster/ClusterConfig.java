package com.bear.mcp.single.core.cluster;

import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.core.StringRedisTemplate;

/**
 * 集群能力装配：默认单机实现，bear.cluster.backend=redis 时切到 Redis。
 *
 * <p>用同一个开关控制锁与限流，避免出现“锁是 Redis、限流还在各实例内存”的半吊子状态。</p>
 */
@Configuration
public class ClusterConfig {

    @Bean
    public ClusterLock clusterLock(ObjectProvider<StringRedisTemplate> redisTemplateProvider,
                                   @Value("${bear.cluster.backend:memory}") String backend,
                                   @Value("${bear.cluster.key-prefix:yf:mcp:}") String keyPrefix) {
        if (useRedis(backend)) {
            return new RedisClusterLock(requireRedis(redisTemplateProvider, backend), keyPrefix);
        }
        return new InMemoryClusterLock();
    }

    @Bean
    public RateLimitStore rateLimitStore(ObjectProvider<StringRedisTemplate> redisTemplateProvider,
                                         @Value("${bear.cluster.backend:memory}") String backend,
                                         @Value("${bear.cluster.key-prefix:yf:mcp:}") String keyPrefix) {
        if (useRedis(backend)) {
            return new RedisRateLimitStore(requireRedis(redisTemplateProvider, backend), keyPrefix);
        }
        return new InMemoryRateLimitStore();
    }

    private static boolean useRedis(String backend) {
        return "redis".equalsIgnoreCase(backend == null ? "" : backend.trim());
    }

    private static StringRedisTemplate requireRedis(ObjectProvider<StringRedisTemplate> provider, String backend) {
        StringRedisTemplate template = provider.getIfAvailable();
        if (template == null) {
            throw new IllegalStateException("bear.cluster.backend=" + backend + " 但未找到 StringRedisTemplate");
        }
        return template;
    }
}
