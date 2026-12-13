package com.bear.mcp.single.core.governance;

import com.bear.mcp.single.core.cluster.ClusterLock;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.Map;
import java.util.Optional;

/**
 * 定时 Tool 治理 Job：定时扫一遍工具目录，产出重复/相近工具建议。
 *
 * <p>用 {@link ClusterLock} 保证多实例下只有一台执行；拿不到锁直接跳过，
 * 不排队、不重试，最坏情况下一轮不跑，不会写坏数据。</p>
 */
@Component
public class ToolGovernanceJob {

    private static final Logger log = LoggerFactory.getLogger(ToolGovernanceJob.class);
    private static final String LOCK_KEY = "governance:tool-dedup";

    private final ToolGovernanceService governanceService;
    private final ClusterLock clusterLock;

    public ToolGovernanceJob(ToolGovernanceService governanceService, ClusterLock clusterLock) {
        this.governanceService = governanceService;
        this.clusterLock = clusterLock;
    }

    @Scheduled(cron = "${bear.governance.tool-dedup.cron:0 0 3 * * ?}")
    public void run() {
        if (!governanceService.isEnabled()) {
            return;
        }
        Optional<String> token = clusterLock.tryLock(LOCK_KEY, Duration.ofMinutes(5));
        if (token.isEmpty()) {
            log.info("tool governance skipped: another instance holds the lock");
            return;
        }
        try {
            Map<String, Object> result = governanceService.scan("scheduled");
            log.info("tool governance done: {}", result);
        } catch (Exception exc) {
            log.warn("tool governance failed: {}", exc.getMessage(), exc);
        } finally {
            clusterLock.unlock(LOCK_KEY, token.get());
        }
    }
}
