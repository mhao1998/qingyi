package com.bear.mcp.single.core.cluster;

import java.time.Duration;

/**
 * 请求配置限流计数：单机用内存，多实例用 Redis INCR + EXPIRE。
 */
public interface RateLimitStore {

    String backend();

    /** 当前窗口计数 +1，返回自增后的值。 */
    int increment(String key, Duration window);
}
