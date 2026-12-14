package com.bear.mcp.single.internal;

import com.bear.mcp.single.core.entity.McpAuditLogEntity;
import com.bear.mcp.single.core.mapper.McpAuditLogMapper;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.CrossOrigin;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.time.Instant;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 内部接口：Python 业务侧读取 MCP 调用审计的在线指标（调用量 / 错误率 / P50/P95/P99）。
 *
 * <p>只做聚合，不暴露审计明细；X-Internal-Token 与服务间鉴权保持一致。</p>
 */
@RestController
@CrossOrigin
@RequestMapping("/api/internal/audit-metrics")
public class InternalAuditMetricsController {
    private final McpAuditLogMapper mapper;
    private final String internalToken;

    public InternalAuditMetricsController(McpAuditLogMapper mapper,
                                          @Value("${yf.internal.token:yf_internal_dev}") String internalToken) {
        this.mapper = mapper;
        this.internalToken = internalToken;
    }

    @GetMapping
    public Map<String, Object> get(@RequestParam(defaultValue = "7") int days,
                                   @RequestHeader(value = "X-Internal-Token", required = false) String token) {
        if (token == null || !token.equals(internalToken)) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "无效的内部访问令牌");
        }

        int window = Math.max(1, Math.min(days, 30));
        LocalDate startDate = LocalDate.now().minusDays(window - 1L);
        Date start = Date.from(startDate.atStartOfDay(ZoneId.systemDefault()).toInstant());
        List<McpAuditLogEntity> rows = mapper.findSince(start);
        long total = rows.size();
        long success = rows.stream()
                .filter(row -> "SUCCESS".equalsIgnoreCase(row.getStatus()))
                .count();

        List<Long> durations = new ArrayList<>();
        for (McpAuditLogEntity row : rows) {
            if (row.getDurationMs() != null) {
                durations.add(row.getDurationMs());
            }
        }
        durations.sort(Long::compareTo);

        Map<String, Integer> daily = new LinkedHashMap<>();
        for (int index = 0; index < window; index++) {
            daily.put(startDate.plusDays(index).toString(), 0);
        }
        Map<String, Integer> toolCounts = new HashMap<>();
        for (McpAuditLogEntity row : rows) {
            if (row.getCreateTime() != null) {
                String key = Instant.ofEpochMilli(row.getCreateTime().getTime())
                        .atZone(ZoneId.systemDefault())
                        .toLocalDate()
                        .toString();
                daily.computeIfPresent(key, (date, count) -> count + 1);
            }
            if (row.getToolName() != null && !row.getToolName().isBlank()) {
                toolCounts.merge(row.getToolName(), 1, Integer::sum);
            }
        }

        List<Map<String, Object>> topTools = toolCounts.entrySet().stream()
                .sorted(Map.Entry.<String, Integer>comparingByValue().reversed())
                .limit(5)
                .map(entry -> Map.<String, Object>of("name", entry.getKey(), "count", entry.getValue()))
                .toList();

        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("window_days", window);
        payload.put("total_calls", total);
        payload.put("success_calls", success);
        payload.put("error_rate", total == 0 ? 0.0 : round4((total - success) / (double) total));
        payload.put("avg_ms", round2(durations.stream().mapToLong(Long::longValue).average().orElse(0)));
        payload.put("p50_ms", percentile(durations, 50));
        payload.put("p95_ms", percentile(durations, 95));
        payload.put("p99_ms", percentile(durations, 99));
        payload.put("daily_calls", daily.entrySet().stream()
                .map(entry -> Map.<String, Object>of("date", entry.getKey(), "count", entry.getValue()))
                .toList());
        payload.put("top_tools", topTools);
        payload.put("sampled", total >= 5000);
        payload.put("generated_at", OffsetDateTime.now().toString());
        return payload;
    }

    /** 最近秩法：p=95、n=100 时取第 95 个（从 1 开始）。 */
    private long percentile(List<Long> sorted, int percentile) {
        if (sorted.isEmpty()) {
            return 0;
        }
        int index = (int) Math.ceil(percentile / 100.0 * sorted.size()) - 1;
        return sorted.get(Math.max(0, Math.min(index, sorted.size() - 1)));
    }

    private double round2(double value) {
        return Math.round(value * 100.0) / 100.0;
    }

    private double round4(double value) {
        return Math.round(value * 10000.0) / 10000.0;
    }
}
