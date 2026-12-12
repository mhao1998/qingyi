package com.bear.mcp.single.core.tools.retrieval;

import java.util.Map;

/**
 * 工具检索的精排层，可替换。
 *
 * <p>精排只改排序与 rerank 分，不改融合分 {@code score}；
 * 失败返回 {@code null}，检索层保留原融合排序。</p>
 */
public interface ToolRerankProvider {

    /** 实现标识：none / dashscope。 */
    String id();

    default String model() {
        return "";
    }

    boolean available();

    /**
     * @param query     用户查询
     * @param documents 有序的工具文档（key=工具名，value=文档文本）
     * @return 工具名到精排分的映射；失败返回 null
     */
    Map<String, Double> rerank(String query, Map<String, String> documents);
}
