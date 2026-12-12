package com.bear.mcp.single.core.tools.retrieval;

/**
 * 工具检索的稠密向量层，可替换。
 *
 * <p>实现约定：</p>
 * <ul>
 *   <li>{@link #available()} 表示当前配置是否具备运行条件（例如 OpenAI 兼容实现需要 Key）；</li>
 *   <li>{@link #embed(String)} 返回单位化向量，失败时返回 {@code null}，
 *       由检索层回退到词频余弦，保证检索不因外部依赖不可用而失效。</li>
 * </ul>
 */
public interface EmbeddingProvider {

    /** 实现标识：none / hashing / openai，会回显在 search_tools 的 retrieval 里。 */
    String id();

    /** 向量模型名，仅用于可观测性；词法实现可返回空串。 */
    default String model() {
        return "";
    }

    /**
     * 是否具备语义泛化能力。
     *
     * <p>hashing 只是词法特征的定长表示，词面完全没命中时不应凭向量噪声召回；
     * OpenAI 等真实 embedding 才允许“无语面重合但语义相关”的召回。</p>
     */
    default boolean semantic() {
        return false;
    }

    boolean available();

    float[] embed(String text);
}
