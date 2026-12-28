# RAG 参考资料与项目改造清单

> 状态注：本文第二节记录的是 Phase 6.5 改造前的现状；文末「Phase 6.5 实施结果」已完成。当前检索架构、参数与评测口径以 [21_RAG检索架构与技术选型](21_RAG检索架构与技术选型.md) 和 [22_RAG评测体系与实验分析](22_RAG评测体系与实验分析.md) 为准。

> 参考目录：`C:\Users\admin\Desktop\多agent文档资料\02 RAG 与知识检索`
> 目的：把企业级 RAG 的离线构建、在线检索和评测方法映射到本项目，明确当前实现、差距和下一步改造。

## 一、参考资料的核心结论

### 1. 离线构建

```text
Document → Parsing → Cleaning → Chunking → Metadata Enrichment → Embedding → Indexing
```

- Parsing 用确定性路由，不用 LLM 判断文件类型；保留 page、sequence、position。
- Chunking 优先结构切分，再按语义/大小二次切分；大段用 Parent-Child，子块召回、父块补上下文。
- Metadata 不参与向量化，但用于过滤和权限：document_id、version、page、section、tenant、user_id。
- Embedding 的 Query 和 Document 必须同一模型；模型更换要重刷历史索引。
- 索引在 Recall 和延迟之间权衡：FLAT 做 Ground Truth，HNSW/IVF 做生产。

### 2. 在线检索

```text
Query Understanding → Query Transformation → Metadata Filtering
→ Hybrid Retrieval → Fusion → Reranker → MMR/Dedup → Context Assembly
```

- 粗召回 + 精排：Dense 管语义，BM25 管型号/规格/关键词。
- Fusion：
  - Weighted：先做 Score Normalization（Min-Max/Z-Score），否则两路分数尺度不同。
  - RRF：只看排名，`sum(1/(k+rank))`，k 常取 60。
  - Weighted RRF：在多路 rank 融合上控制每路权重。
- Reranker：Bi-Encoder 负责召回，Cross-Encoder 负责精排；精排贵，只对 Top20/Top50 做。
- MMR/Dedup：Rerank 后仍可能有重复内容；MMR 兼顾相关性和多样性，Dedup 分 ID/Hash/相似度三层。
- 上下文组装：压缩、裁剪、去冗余，只把高价值内容放进 Prompt。

### 3. 评测体系

- 检索评测三件套：`corpus.jsonl`、`queries.jsonl`、`qrels.jsonl`。
- 指标：Recall@K、Precision@K、NDCG@K、MRR、HitRate@K。
- 生成评测：RAGAS 的 ContextPrecision/ContextRecall/Faithfulness/AnswerRelevancy/AnswerCorrectness。
- 方法组合：自动指标打底 + LLM Judge 规模化 + 人工抽样校准。
- 先横向对比方案（纯向量 / 向量+BM25 / +重排），再纵向扫参数（TopK、rerank TopN）。

## 二、本项目当前实现

| 环节 | 当前实现 | 说明 |
|---|---|---|
| 离线构建 | 无独立索引构建 | 每次检索从 SQLite 读 8 个素材，适合 P0 小数据 |
| Chunking | 素材级元数据 | `material_asset` 的 asset_type、tags、object_key 作为检索文档 |
| Metadata | product_id、asset_type、tags | 已支持按 product_id 过滤 |
| Dense | 词频余弦 | 本地近似，不是真实 Embedding |
| Sparse | BM25 | 本地实现 |
| Fusion | Weighted 0.7/0.3 | BM25 按最大值归一化，Cosine 本身 0-1 |
| Rerank | 0.65 检索分 + 0.35 类型匹配 | 规则精排，不是 Cross-Encoder |
| Threshold | 0.75 | 低于阈值走图片兜底 |
| MMR/Dedup | 无 | 8 个素材暂不需要，素材库变大后必须补 |
| 评测 | 无检索评测 | 只有流程验证，没有 Recall@K/NDCG |

## 三、差距与优先级

| 优先级 | 差距 | 影响 | 改造 |
|---|---|---|---|
| P0 | 没有检索评测集 | 无法证明 Top20/Top5/0.75 是合理的 | 建 20 条 query-qrels，算 Recall@5、NDCG@5、MRR |
| P0 | 没有 MMR/Dedup | Top5 可能重复，浪费上下文 | 在 rerank 后加 tag 相似度去重 + MMR |
| P0 | 没有 RRF 对比 | Weighted 依赖分数归一化，泛化性弱 | 加 RRF/Weighted RRF，配置切换，离线对比 |
| P1 | 没有真实 Embedding | 语义召回弱，只适合小素材库 | 接 OpenAI 兼容 Embedding，本地缓存 |
| P1 | 没有 Cross-Encoder | 精排精度有限 | 可选 qwen3-rerank，本地失败降级规则精排 |
| P1 | 没有离线索引构建 | 素材多了每次全表加载 | Phase 7 第 8 步建索引，Phase 11 接 Milvus |
| P1 | 平台规则没有 RAG | 合规规则只能硬编码 | 按 rule 切分，metadata 带 platform/rule_type/verified_at |
| P2 | 没有权限 metadata | 多租户/多店铺不可用 | 加 tenant、shop_id、user_id 过滤 |

## 四、具体改造清单

### Phase 6.5：检索质量小步升级（建议先做）

1. `RetrievalHit` 增加 `metadata`、`dense_rank`、`sparse_rank`。
2. `local.py` 支持三种融合：
   - `weighted`：Min-Max 归一化后加权；
   - `rrf`：`sum(1/(60+rank))`；
   - `wrrf`：带权 RRF。
   用 `YF_FUSION` 切换，默认仍 `weighted`。
3. `rerank.py` 增加 Dedup + MMR：
   - Dedup：相同 material_id、相同 object_key、tag Jaccard > 0.9 的只保留一个。
   - MMR：`lambda=0.7`，相关性用 rerank 分，多样性用 tag Jaccard。
4. 新增 `eval/retrieval_cases.json`：
   - 20 条 query，标注期望命中的 material_id。
   - 脚本输出 Recall@5、NDCG@5、MRR。
5. 对比 `weighted` vs `rrf` vs `rrf+MMR` 三组结果，选默认配置。

### Phase 7：离线构建与索引

- 8 步素材资产化第 8 步不只写 Milvus，还写 `material_document`：
  - `doc_id`、`material_id`、`product_id`、`asset_type`、`tags`、`transcript`、`caption`、`version`、`source`。
- 每个素材文档带 page/clip 时间戳、版本号、来源。
- 索引构建与检索解耦：离线建索引，在线只查索引。
- 失败步骤续跑；索引按 `material_id + version` 幂等 upsert。

### Phase 8：平台规则 RAG

- 规则按 `rule_id` 切分，一条规则一个 chunk，不按固定 token 切。
- metadata：`platform`、`rule_type`、`verified_at`、`version`、`source`。
- 检索时先按 platform + rule_type 过滤，再做 BM25/向量召回。
- 规则过期（`verified_at` 超期）要降权或提示人工复核。

### P1：模型与评测

- Embedding：OpenAI 兼容接口，本地缓存；Query 和 Document 同一模型。
- Rerank：qwen3-rerank 可选，失败降级规则精排。
- 评测：
  - 检索：Recall@5、NDCG@5、MRR。
  - 生成：证据有效率、虚构声明拦截率、审核误报/漏报。
  - LLM Judge 只做抽样校准，不替代人工。

## 五、面试口径映射

| 参考资料概念 | 本项目落点 | 面试可讲 |
|---|---|---|
| 离线构建 | Phase 7 8 步资产化 + 索引 | 素材先离线处理成片段级资产，在线只做召回 |
| Hybrid Search | BM25 + 余弦/Embedding | 型号、规格用 BM25，语义用向量 |
| Fusion | Weighted / RRF | 做过离线对比，不是拍脑袋选权重 |
| Reranker | 规则精排，P1 接 qwen3-rerank | 粗排保召回，精排保精度 |
| MMR/Dedup | Phase 6.5 | 避免 Top5 重复，节省上下文 |
| 评测 | Recall@5 / NDCG@5 / MRR | 用 qrels 证明召回策略有效 |
| Metadata | product_id/asset_type/version | 检索前先过滤，避免跨商品/跨版本污染 |

## 六、Phase 6.5 实施结果（已完成）

已实现：

- `LocalHybridBackend` 支持 `weighted / rrf / wrrf` 三种融合，`YF_FUSION_MODE` 切换。
- Weighted 保留“Dense 余弦 + Sparse max 归一化”，不用 Min-Max，避免小语料把 Top1 强行拉到 1.0。
- `rerank.py` 增加 Dedup + MMR（`lambda=0.7`，tag Jaccard 去重）。
- 新增 20 条检索评测集与 `app.eval.retrieval_eval`。

评测结果（Recall@5 / NDCG@5 / MRR）：

| Fusion | Recall@5 | NDCG@5 | MRR |
|---|---:|---:|---:|
| weighted | 1.0000 | 0.9591 | 0.9500 |
| rrf | 1.0000 | 0.9478 | 0.9250 |
| wrrf | 1.0000 | 0.9591 | 0.9500 |

结论：

- 三组 Recall@5 都是 1.0，说明 20 条样例下召回都够。
- Weighted 与 WRRF 的排序质量最好，默认保留 `weighted`，`rrf/wrrf` 作为可切换方案。
- 素材匹配结果未受 MMR 影响：收纳盒 4 个 need 全部命中；置物架 2 命中 + 2 兜底。

## 七、下一步

1. Phase 7：8 步资产化 + 索引构建，把“每次全表加载”换成“离线建索引、在线只查索引”。
2. Phase 8：平台规则按 rule 切分，接同一套 metadata 过滤与检索。
3. P1：真实 Embedding、Cross-Encoder、Milvus HNSW/IVF。
