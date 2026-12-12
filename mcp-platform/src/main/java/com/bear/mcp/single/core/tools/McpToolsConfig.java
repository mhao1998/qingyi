package com.bear.mcp.single.core.tools;

import org.springframework.ai.tool.ToolCallbackProvider;
import org.springframework.ai.tool.method.MethodToolCallbackProvider;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import java.util.ArrayList;
import java.util.List;

@Configuration
public class McpToolsConfig {

    /**
     * 内置工具对象清单（不含 call_tool）。
     *
     * <p>ToolInvoker 用它按名称调用内置工具；ToolCallbackProvider 再补上 call_tool 暴露给 MCP 客户端。</p>
     */
    @Bean
    public BuiltinToolObjects builtinToolObjects(McpMetaTools mcpMetaTools, SystemTools systemTools,
                                                 CalculatorTools calculatorTools,
                                                 RequestConfigTools requestConfigTools,
                                                 DynamicStudioTools dynamicStudioTools,
                                                 ResourceStudioTools resourceStudioTools,
                                                 PromptStudioTools promptStudioTools,
                                                 PromptRuntimeTools promptRuntimeTools,
                                                 SkillStudioTools skillStudioTools,
                                                 DataSourceTools dataSourceTools,
                                                 FeishuRemoteMcpTools feishuRemoteMcpTools,
                                                 GetSkillTool getSkillTool,
                                                 QingyiLogTools qingyiLogTools,
                                                 RepositoryCommandTools repositoryCommandTools,
                                                 CrossBorderTools crossBorderTools,
                                                 ShopeeMarketTools shopeeMarketTools,
                                                 ToolCatalogTools toolCatalogTools) {
        return new BuiltinToolObjects(List.of(mcpMetaTools, systemTools, calculatorTools, requestConfigTools,
                dynamicStudioTools, resourceStudioTools, promptStudioTools, promptRuntimeTools, skillStudioTools,
                dataSourceTools, feishuRemoteMcpTools, getSkillTool, qingyiLogTools, repositoryCommandTools,
                crossBorderTools, shopeeMarketTools, toolCatalogTools));
    }

    /**
     * 注册内置 MCP Tools。
     *
     * <p>Spring AI 会扫描传入对象上的 @Tool 方法，并把它们暴露给 MCP Server。
     * 这里注册的是代码内置工具；数据库里的动态工具由 DynamicToolService 额外注入到 tools/list。</p>
     */
    @Bean
    public ToolCallbackProvider builtinTools(BuiltinToolObjects builtinToolObjects, CallToolTool callToolTool) {
        List<Object> objects = new ArrayList<>(builtinToolObjects.tools());
        objects.add(callToolTool);
        return MethodToolCallbackProvider.builder()
                .toolObjects(objects.toArray())
                .build();
    }
}
