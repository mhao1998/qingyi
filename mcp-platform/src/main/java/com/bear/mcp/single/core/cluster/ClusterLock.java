package com.bear.mcp.single.core.cluster;

import java.time.Duration;
import java.util.Optional;

/**
 * 跨实例互斥锁：治理 Job 等后台任务用，保证同一时刻只有一个实例在执行。
 *
 * <p>单机默认走进程内实现；多实例部署时把 bear.cluster.backend 切成 redis。</p>
 */
public interface ClusterLock {

    /** 当前实现：memory / redis。 */
    String backend();

    /**
     * 尝试加锁，不阻塞。
     *
     * @return 成功返回持有凭证 token；失败返回 empty
     */
    Optional<String> tryLock(String key, Duration ttl);

    /** 释放锁；token 不匹配时不会误删其他实例的锁。 */
    void unlock(String key, String token);
}
