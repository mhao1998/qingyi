package com.bear.mcp.single.core.cluster;

import org.springframework.data.redis.core.StringRedisTemplate;

import java.time.Duration;

/** Redis 实现：计数值所有实例共享，第一次自增时设置窗口过期时间。 */
public class RedisRateLimitStore implements RateLimitStore {

    private final StringRedisTemplate redisTemplate;
    private final String keyPrefix;

    public RedisRateLimitStore(StringRedisTemplate redisTemplate, String keyPrefix) {
        this.redisTemplate = redisTemplate;
        this.keyPrefix = keyPrefix;
    }

    @Override
    public String backend() {
        return "redis";
    }

    @Override
    public int increment(String key, Duration window) {
        String redisKey = keyPrefix + "rate:" + key;
        Long current = redisTemplate.opsForValue().increment(redisKey);
        if (current != null && current == 1L) {
            redisTemplate.expire(redisKey, window);
        }
        return current == null ? 0 : current.intValue();
    }
}
