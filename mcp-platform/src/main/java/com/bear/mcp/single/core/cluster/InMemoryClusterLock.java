package com.bear.mcp.single.core.cluster;

import java.time.Duration;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/** 单机实现：进程内互斥，带过期时间，避免异常路径留下死锁。 */
public class InMemoryClusterLock implements ClusterLock {

    private final ConcurrentHashMap<String, Entry> locks = new ConcurrentHashMap<>();

    @Override
    public String backend() {
        return "memory";
    }

    @Override
    public Optional<String> tryLock(String key, Duration ttl) {
        long now = System.currentTimeMillis();
        Entry candidate = new Entry(UUID.randomUUID().toString(), now + Math.max(1, ttl.toMillis()));
        Entry existing = locks.putIfAbsent(key, candidate);
        if (existing == null) {
            return Optional.of(candidate.token());
        }
        if (existing.expireAt() > now) {
            return Optional.empty();
        }
        // 过期锁允许抢占；并发抢占只有一个能成功
        return locks.replace(key, existing, candidate)
                ? Optional.of(candidate.token())
                : Optional.empty();
    }

    @Override
    public void unlock(String key, String token) {
        locks.computeIfPresent(key, (ignored, entry) -> entry.token().equals(token) ? null : entry);
    }

    private record Entry(String token, long expireAt) {
    }
}
