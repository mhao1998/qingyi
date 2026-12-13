package com.bear.mcp.single.core.governance;

import com.bear.mcp.single.core.entity.McpDynamicToolEntity;
import com.bear.mcp.single.core.entity.McpToolGovernanceFindingEntity;
import com.bear.mcp.single.core.mapper.McpDynamicToolMapper;
import com.bear.mcp.single.core.mapper.McpToolGovernanceFindingMapper;
import com.bear.mcp.single.core.tools.ToolCatalogTools;
import com.bear.mcp.single.core.tools.retrieval.EmbeddingProvider;
import com.bear.mcp.single.core.tools.retrieval.TextTokenizer;
import com.bear.mcp.single.core.tools.retrieval.VectorMath;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/**
 * 离线 Tool 治理：发现能力重叠的工具对，产出建议交给人工确认。
 *
 * <p>流程与方案一致：工具快照 → 相似度召回 → 规则判断 → 落库建议。
 * 语义相似不代表功能相同，因此这里不做自动合并或删除。</p>
 *
 * <p>相似度优先用 {@link EmbeddingProvider}（hashing / OpenAI 兼容），
 * 不可用时回退到中英文分词后的 Jaccard，保证没有 Key 也能跑出结果。</p>
 */
@Service
public class ToolGovernanceService {

    /** 参与治理的工具快照。 */
    public record ToolCandidate(String name, String domain, String source, String description,
                                List<String> tags) {
    }

    private static final String PENDING = "PENDING";
    private static final DateTimeFormatter BATCH_FORMAT = DateTimeFormatter.ofPattern("yyyyMMddHHmmss");

    private final EmbeddingProvider embeddingProvider;
    private final McpDynamicToolMapper dynamicToolMapper;
    private final McpToolGovernanceFindingMapper findingMapper;
    private final boolean enabled;
    private final double threshold;

    public ToolGovernanceService(EmbeddingProvider embeddingProvider,
                                 McpDynamicToolMapper dynamicToolMapper,
                                 McpToolGovernanceFindingMapper findingMapper,
                                 @Value("${bear.governance.tool-dedup.enabled:true}") boolean enabled,
                                 @Value("${bear.governance.tool-dedup.threshold:0.82}") double threshold) {
        this.embeddingProvider = embeddingProvider;
        this.dynamicToolMapper = dynamicToolMapper;
        this.findingMapper = findingMapper;
        this.enabled = enabled;
        this.threshold = Math.max(0.3, Math.min(0.99, threshold));
    }

    public boolean isEnabled() {
        return enabled;
    }

    /** 工具目录快照：静态内置工具 + 已上架的动态工具。 */
    public List<ToolCandidate> snapshot() {
        List<ToolCandidate> tools = new ArrayList<>();
        for (ToolCatalogTools.ToolMeta meta : ToolCatalogTools.catalog()) {
            tools.add(new ToolCandidate(meta.name(), meta.domain(), "STATIC", meta.description(), meta.tags()));
        }
        for (McpDynamicToolEntity tool : dynamicToolMapper.findAll()) {
            if (tool.getEnabled() != null && tool.getEnabled() == 0) {
                continue;
            }
            if (tool.getPublishStatus() != null && tool.getPublishStatus() == 0) {
                continue;
            }
            tools.add(new ToolCandidate(tool.getToolName(), "dynamic", "DYNAMIC",
                    tool.getToolDescription(), List.of()));
        }
        return tools;
    }

    /** 执行一轮治理扫描，返回本轮统计。 */
    public Map<String, Object> scan(String trigger) {
        List<ToolCandidate> tools = snapshot();
        boolean semantic = embeddingProvider != null && embeddingProvider.available();
        Map<String, float[]> vectors = new HashMap<>();
        if (semantic) {
            for (ToolCandidate tool : tools) {
                float[] vector = VectorMath.normalize(embeddingProvider.embed(searchText(tool)));
                if (vector != null) {
                    vectors.put(tool.name(), vector);
                }
            }
        }

        String batchId = "tg_" + LocalDateTime.now().format(BATCH_FORMAT);
        List<McpToolGovernanceFindingEntity> findings = new ArrayList<>();
        for (int i = 0; i < tools.size(); i++) {
            for (int j = i + 1; j < tools.size(); j++) {
                ToolCandidate left = tools.get(i);
                ToolCandidate right = tools.get(j);
                float[] leftVector = vectors.get(left.name());
                float[] rightVector = vectors.get(right.name());
                double score;
                String method;
                if (leftVector != null && rightVector != null) {
                    score = VectorMath.cosine(leftVector, rightVector);
                    method = "embedding";
                } else {
                    score = lexicalScore(left, right);
                    method = "lexical";
                }
                if (score < threshold) {
                    continue;
                }
                findings.add(buildFinding(batchId, left, right, score, method));
            }
        }

        findingMapper.deletePending();
        int inserted = 0;
        for (McpToolGovernanceFindingEntity finding : findings) {
            inserted += findingMapper.insertIgnore(finding);
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("batchId", batchId);
        result.put("trigger", trigger);
        result.put("tools", tools.size());
        result.put("method", semantic ? "embedding:" + embeddingProvider.id() : "lexical");
        result.put("threshold", threshold);
        result.put("candidates", findings.size());
        result.put("inserted", inserted);
        result.put("pending", findingMapper.countByStatus(PENDING));
        return result;
    }

    private McpToolGovernanceFindingEntity buildFinding(String batchId, ToolCandidate left,
                                                        ToolCandidate right, double score, String method) {
        // 统一按名称字典序存放，配合唯一键避免同一对重复出现
        ToolCandidate first = left.name().compareToIgnoreCase(right.name()) <= 0 ? left : right;
        ToolCandidate second = first == left ? right : left;

        String nameA = first.name().toLowerCase(Locale.ROOT);
        String nameB = second.name().toLowerCase(Locale.ROOT);
        String verdict;
        String reason;
        if (nameA.equals(nameB)) {
            verdict = "DUPLICATE";
            reason = "工具名完全相同";
        } else if (nameA.startsWith(nameB) || nameB.startsWith(nameA)) {
            verdict = "LIKELY_DUPLICATE";
            reason = "工具名互为前缀，疑似同一能力的复数/变体写法";
        } else {
            double overlap = lexicalScore(first, second);
            if (overlap >= 0.6) {
                verdict = "LIKELY_DUPLICATE";
                reason = String.format(Locale.ROOT, "名称与描述词表重合度 %.2f，疑似能力重叠", overlap);
            } else {
                verdict = "REVIEW";
                reason = "语义相近但词表差异较大，语义相似不代表功能相同，需人工确认";
            }
        }

        McpToolGovernanceFindingEntity finding = new McpToolGovernanceFindingEntity();
        finding.setBatchId(batchId);
        finding.setToolA(first.name());
        finding.setToolB(second.name());
        finding.setScore(Math.round(score * 10000d) / 10000d);
        finding.setMethod(method);
        finding.setVerdict(verdict);
        finding.setReason(reason);
        finding.setStatus(PENDING);
        return finding;
    }

    private String searchText(ToolCandidate tool) {
        return String.join(" ", tool.name(), tool.description(), String.join(" ", tool.tags()));
    }

    private double lexicalScore(ToolCandidate left, ToolCandidate right) {
        Set<String> leftTokens = new HashSet<>(TextTokenizer.tokenize(searchText(left)));
        Set<String> rightTokens = new HashSet<>(TextTokenizer.tokenize(searchText(right)));
        if (leftTokens.isEmpty() || rightTokens.isEmpty()) {
            return 0;
        }
        Set<String> intersection = new HashSet<>(leftTokens);
        intersection.retainAll(rightTokens);
        Set<String> union = new HashSet<>(leftTokens);
        union.addAll(rightTokens);
        return (double) intersection.size() / union.size();
    }
}
