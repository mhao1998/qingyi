package com.bear.mcp.single.core.cluster;

import org.junit.jupiter.api.Test;

import java.time.Duration;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ClusterLockTest {

    @Test
    void lockIsExclusive() {
        ClusterLock lock = new InMemoryClusterLock();

        Optional<String> token = lock.tryLock("governance:cleanup", Duration.ofMinutes(5));

        assertTrue(token.isPresent());
        assertTrue(lock.tryLock("governance:cleanup", Duration.ofMinutes(5)).isEmpty());
        assertEquals("memory", lock.backend());
    }

    @Test
    void unlockOnlyWithMatchingToken() {
        ClusterLock lock = new InMemoryClusterLock();
        String token = lock.tryLock("job", Duration.ofMinutes(5)).orElseThrow();

        lock.unlock("job", "wrong-token");
        assertTrue(lock.tryLock("job", Duration.ofMinutes(5)).isEmpty(), "错误 token 不应释放锁");

        lock.unlock("job", token);
        assertTrue(lock.tryLock("job", Duration.ofMinutes(5)).isPresent());
    }

    @Test
    void expiredLockCanBeTakenOver() throws Exception {
        ClusterLock lock = new InMemoryClusterLock();

        assertTrue(lock.tryLock("job", Duration.ofMillis(50)).isPresent());
        Thread.sleep(100);

        assertTrue(lock.tryLock("job", Duration.ofMinutes(1)).isPresent());
    }

    @Test
    void rateLimitCounterIncrements() {
        RateLimitStore store = new InMemoryRateLimitStore();

        assertEquals(1, store.increment("request:demo:202612121730", Duration.ofMinutes(2)));
        assertEquals(2, store.increment("request:demo:202612121730", Duration.ofMinutes(2)));
        assertEquals("memory", store.backend());
    }
}
