package com.bear.mcp.single.core.mapper;

import com.bear.mcp.single.core.entity.McpConfigVersionEntity;
import org.apache.ibatis.annotations.Param;

import java.util.List;

/** mcp_config_version 表 Mapper：上游配置的变更历史。 */
public interface McpConfigVersionMapper {
    int insert(McpConfigVersionEntity entity);

    McpConfigVersionEntity findById(@Param("id") Long id);

    List<McpConfigVersionEntity> findByUpstreamId(@Param("upstreamId") Long upstreamId);
}
