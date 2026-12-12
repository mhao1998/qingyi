package com.bear.mcp.single.core.cluster;

import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.data.redis.connection.RedisConnection;
import org.springframework.data.redis.connection.lettuce.LettuceConnectionFactory;
import org.springframework.data.redis.core.RedisCallback;
import org.springframework.data.redis.core.StringRedisTemplate;

import java.time.Duration;
import java.util.Optional;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeTrue;

/** 需要本机 Redis；不可用时整组跳过，不影响 CI。 */
class RedisClusterLockTest {

    private static final String PREFIX = "yf:test:";
    private static LettuceConnectionFactory factory;
    private static StringRedisTemplate template;

    private String key;
    private RedisClusterLock lock;

    @BeforeAll
    static void connect() {
        String host = System.getenv().getOrDefault("BEAR_REDIS_HOST", "127.0.0.1");
        int port = Integer.parseInt(System.getenv().getOrDefault("BEAR_REDIS_PORT", "6379"));
        factory = new LettuceConnectionFactory(host, port);
        factory.afterPropertiesSet();
        template = new StringRedisTemplate(factory);
        try {
            template.execute((RedisCallback<String>) RedisConnection::ping);
        } catch (Exception e) {
            assumeTrue(false, "Redis 不可用：" + e.getClass().getSimpleName());
        }
    }

    @AfterAll
    static void close() {
        if (factory != null) {
            factory.destroy();
        }
    }

    @BeforeEach
    void setUp() {
        assumeTrue(template != null, "Redis 不可用");
        key = UUID.randomUUID().toString();
        lock = new RedisClusterLock(template, PREFIX);
    }

    @AfterEach
    void cleanup() {
        if (template == null) {
            return;
        }
        template.delete(PREFIX + "lock:" + key);
        template.delete(PREFIX + "rate:" + key);
    }

    @Test
    void twoInstancesShareOneLock() {
        RedisClusterLock another = new RedisClusterLock(template, PREFIX);

        Optional<String> token = lock.tryLock(key, Duration.ofMinutes(1));
        assertTrue(token.isPresent());
        assertTrue(another.tryLock(key, Duration.ofMinutes(1)).isEmpty(), "另一个实例拿不到同一把锁");

        another.unlock(key, "wrong-token");
        assertTrue(another.tryLock(key, Duration.ofMinutes(1)).isEmpty(), "错误 token 不应释放锁");

        lock.unlock(key, token.orElseThrow());
        assertTrue(another.tryLock(key, Duration.ofMinutes(1)).isPresent());
    }

    @Test
    void lockExpiresAfterTtl() throws Exception {
        assertTrue(lock.tryLock(key, Duration.ofMillis(100)).isPresent());
        Thread.sleep(300);
        assertTrue(lock.tryLock(key, Duration.ofMinutes(1)).isPresent());
    }

    @Test
    void rateLimitCounterIsSharedAcrossInstances() {
        RedisRateLimitStore first = new RedisRateLimitStore(template, PREFIX);
        RedisRateLimitStore second = new RedisRateLimitStore(template, PREFIX);

        assertEquals(1, first.increment(key, Duration.ofMinutes(1)));
        assertEquals(2, second.increment(key, Duration.ofMinutes(1)));

        Long ttl = template.getExpire(PREFIX + "rate:" + key);
        assertNotNull(ttl);
        assertTrue(ttl > 0, "限流窗口应有 TTL");
    }
}
