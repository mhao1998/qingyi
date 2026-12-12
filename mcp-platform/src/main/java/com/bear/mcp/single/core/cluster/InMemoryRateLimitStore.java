package com.bear.mcp.single.core.cluster;

import java.time.Duration;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/** 单机实现：key 里已经带了分钟窗口，计数不会跨窗口累加。 */
public class InMemoryRateLimitStore implements RateLimitStore {

    private final ConcurrentHashMap<String, AtomicInteger> counters = new ConcurrentHashMap<>();

    @Override
    public String backend() {
        return "memory";
    }

    @Override
    public int increment(String key, Duration window) {
        return counters.computeIfAbsent(key, ignored -> new AtomicInteger()).incrementAndGet();
    }
}
