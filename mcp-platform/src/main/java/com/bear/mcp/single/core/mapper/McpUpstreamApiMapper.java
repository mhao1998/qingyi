package com.bear.mcp.single.core.mapper;

import com.bear.mcp.single.core.entity.McpUpstreamApiEntity;
import org.apache.ibatis.annotations.Param;

import java.util.List;

/** mcp_upstream_api 表 Mapper。 */
public interface McpUpstreamApiMapper {
    McpUpstreamApiEntity findById(@Param("id") Long id);

    McpUpstreamApiEntity findByProjectAndProvider(@Param("projectKey") String projectKey,
                                                  @Param("providerKey") String providerKey);

    List<McpUpstreamApiEntity> findAll();

    int insert(McpUpstreamApiEntity entity);

    int update(McpUpstreamApiEntity entity);

    /** 清空密钥：OPENAI 配置切回「跟随默认 model」时使用。 */
    int clearKey(@Param("id") Long id, @Param("operatorId") Long operatorId);
}
