package com.bear.mcp.single.core.entity;

import java.time.LocalDateTime;

/**
 * Tool 治理建议：一条记录代表一对疑似重复/相近的工具。
 *
 * <p>由离线治理 Job 生成，人工在管理台标记忽略或待合并。
 * 语义相近不等于功能相同，所以这里只产出建议，不做自动删除。</p>
 */
public class McpToolGovernanceFindingEntity {

    /** 主键。 */
    private Long id;

    /** 本轮扫描批次号，便于按次查看。 */
    private String batchId;

    /** 工具 A（字典序较小者，保证唯一键稳定）。 */
    private String toolA;

    /** 工具 B。 */
    private String toolB;

    /** 相似度，0-1。 */
    private Double score;

    /** 相似度算法：embedding / lexical。 */
    private String method;

    /** 规则结论：DUPLICATE / LIKELY_DUPLICATE / REVIEW。 */
    private String verdict;

    /** 判定依据。 */
    private String reason;

    /** 人工结论：PENDING / IGNORED / MERGE_PLANNED。 */
    private String status;

    /** 生成时间。 */
    private LocalDateTime createTime;

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getBatchId() {
        return batchId;
    }

    public void setBatchId(String batchId) {
        this.batchId = batchId;
    }

    public String getToolA() {
        return toolA;
    }

    public void setToolA(String toolA) {
        this.toolA = toolA;
    }

    public String getToolB() {
        return toolB;
    }

    public void setToolB(String toolB) {
        this.toolB = toolB;
    }

    public Double getScore() {
        return score;
    }

    public void setScore(Double score) {
        this.score = score;
    }

    public String getMethod() {
        return method;
    }

    public void setMethod(String method) {
        this.method = method;
    }

    public String getVerdict() {
        return verdict;
    }

    public void setVerdict(String verdict) {
        this.verdict = verdict;
    }

    public String getReason() {
        return reason;
    }

    public void setReason(String reason) {
        this.reason = reason;
    }

    public String getStatus() {
        return status;
    }

    public void setStatus(String status) {
        this.status = status;
    }

    public LocalDateTime getCreateTime() {
        return createTime;
    }

    public void setCreateTime(LocalDateTime createTime) {
        this.createTime = createTime;
    }
}
