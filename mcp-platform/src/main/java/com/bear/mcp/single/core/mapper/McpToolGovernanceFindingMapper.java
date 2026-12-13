package com.bear.mcp.single.core.mapper;

import com.bear.mcp.single.core.entity.McpToolGovernanceFindingEntity;
import org.apache.ibatis.annotations.Param;

import java.util.List;

/**
 * mcp_tool_governance_finding 表 Mapper。
 */
public interface McpToolGovernanceFindingMapper {

    /** 清掉上一轮还没人工处理的建议，避免每次扫描都累积重复行。 */
    int deletePending();

    /**
     * 写入一条建议。
     *
     * <p>同一对工具已有记录（包括已忽略）时不覆盖，返回 0。</p>
     */
    int insertIgnore(McpToolGovernanceFindingEntity entity);

    /** 管理台列表：按状态过滤，空则全部。 */
    List<McpToolGovernanceFindingEntity> findAll(@Param("status") String status);

    /** 人工标记忽略。 */
    int updateStatus(@Param("id") Long id, @Param("status") String status);

    /** 待处理建议数。 */
    int countByStatus(@Param("status") String status);
}
