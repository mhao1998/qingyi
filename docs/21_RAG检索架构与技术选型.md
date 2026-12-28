# RAG 检索架构与技术选型

> 范围：素材匹配 RAG（`backend/app/services/retrieval/` + `backend/app/skills/material/`）以及 MCP `search_tools` 的复用部分。
> 原则：只写代码里存在的步骤；不存在的环节明确标为「未实现」。

## 0. 一页结论

| 结论 | 证据 | 等级 |
|---|---|---|
| 检索单元是「一条素材 = 一篇文档」，没有子块切分 | `material_text()` 拼接 asset_type/object_key/tags | L1 |
| 稀疏层 BM25（k1=1.2、b=0.75）+ 中文二元组分词 | `local.py` `_tokens()` / BM25 循环 | L1 |
| 稠密层三选一：词频余弦（none）/ hashing 256 维 / OpenAI 兼容 embedding | `embedding.py` | L1 |
| 融合三选一：weighted / rrf / wrrf，默认 weighted 0.7/0.3 | `config.py` + `local.py` | L1 |
| 精排 DashScope gte-rerank，只改顺序不改融合分，保留 30% 融合分先验 | `rerank.py` + `local.py` `_rerank()` | L1 |
| 素材技能层再做类型加权、去重、MMR、0.75 阈值、兜底图 | `skills/material/rerank.py`、`tools.py` | L1 |
| 外部依赖失败逐级回退，检索不整体报错 | embedding/rerank 的 cooldown + try/except | L1 |
| 没有向量库、没有离线索引、没有多模态检索 | 无 Milvus 实现；`material_asset` 只有文本标签 | L5 |
| 素材版本管理只到 `content_revision`，没有索引版本 | `material_need` / `material_match` 的 id 规则 | L3 |

## 1. 业务问题

Listing 的每个卖点都需要配图：主图、场景、细节、规格。运营的真实困难不是「没有图」，而是：

- 商品库有多个商品的图，容易拿错；
- 同一张图在不同商品下标签不同，关键词检索会漏；
- 图片文件名（`assets/.../x.jpg`）没有语义，必须靠标签；
- 素材质量参差，检索只能缩小范围，不能替代人工确认。

所以检索要解决的是「在**当前商品**的素材里，为**当前 Listing 的一个视觉需求**找出 Top5 候选」，而不是开放域图片搜索。

## 2. 为什么是「混合检索 + 规则精排」，而不是纯向量

| 方案 | 在本项目的表现 | 结论 |
|---|---|---|
| 纯 BM25 | 型号、类目、类型词命中稳；同义词（去背图）直接失败 | 不够 |
| 纯向量（hashing） | 仍是词法特征，Recall 反而 0.9417 | 不够 |
| 纯向量（真 embedding） | 历史记录 Recall 1.0（仓库无落盘产物），依赖 Key、延迟与费用 | 可选增强 |
| BM25 + 稠密 + 融合 | 无 Key 可跑，有 Key 可升级；失败可回退 | 采用 |
| 再叠加规则精排 | 类型偏好、去重、多样性可控，不依赖模型 | 采用 |

项目的取舍是：**默认零 Key 可跑，语义能力作为可替换增强**，而不是把外部模型变成硬依赖。

## 3. 数据生产与知识库构建

### 3.1 数据来源

| 来源 | 内容 | 采集方式 | 位置 |
|---|---|---|---|
| 苏宁公开搜索页 | 24 条国内宠物商品（标题/价格/店铺/图片/链接） | `scripts/collect_suning_pet.py`，公开页、低频 | `data/candidates/cn_pet_suning.jsonl` |
| Priceza 泰国公开页 | 家居收纳候选（价格、标题、店铺、链接） | `backend/scripts/collect_priceza.py` | `data/raw/priceza/`、`data/candidates/` |
| 素材文件 | 图片/视频对象 | 演示素材随仓库、后台上传 | `data/objects/` |
| 平台规则 | 标题/五点/禁词/图片规则 | 规则表（带 `verified_at`） | `compliance_rule` |
| 政策/SOP 知识 | 10 条 Amazon 政策/SOP | 本地词法检索 | `backend/app/amazon/knowledge.py` |

素材与商品的关联：`material_asset.product_id`；素材与任务需求的关联：`material_need`（按 `content_revision`）与 `material_match`（按 `need_id`）。

### 3.2 原始数据与清洗

采集脚本做了四类确定性清洗（`scripts/collect_suning_pet.py`）：

1. 价格解析与区间过滤（1–2000 元）；
2. 宠物关键词必须命中，家电/个护等无关词直接跳过（`SKIP_RE`）；
3. 类目用正则归类（美容/窝垫/清洁/洗护/笼具/其他）；
4. 品牌从标题括号或白名单提取。

二次归一化脚本 `scripts/normalize_cn_pet.py` 做批次合并与按 `id` 去重，输出 JSONL + CSV。

已知边界：没有做标题分词清洗、没有实体对齐、没有图片去重；`content_hash` 只在 Priceza 数据里使用（README 口径），苏宁这批没有。

### 3.3 切片方式

**一条素材 = 一篇检索文档**，不切子块。文档文本由三部分拼接（[local.py](../backend/app/services/retrieval/local.py#L45-L54)）：

```text
asset_type + object_key + tags[]
例：IMAGE_WHITE_BG assets/eval/sn_12094089939_image_white_bg.jpg
    小狗狗上拉屎厕所… 宠物清洁 pet cleaning 白色 white 塑料 plastic 小型
    白底图 产品主图 主图 white background product photo
```

选择理由：

- 素材本身是原子资产（一张图/一段视频），检索结果必须落到完整素材，切块反而无法返回可用对象；
- 素材文本很短（几十个 token），不存在长文档的上下文窗口问题；
- 运营的确认单位也是「一张图」，与切分粒度一致。

代价：

- 无法做「图里某个局部」的检索；
- 标签少时召回差，标签多时 BM25 长度惩罚明显（这正是「去背图」失败的直接原因，见 [22_RAG评测体系与实验分析](22_RAG评测体系与实验分析.md#42-6-条失败案例的完整证据链)）。

规则库（`compliance_rule`）是另一种粒度：一条规则一个 chunk，带 `platform / rule_type / verified_at / version`，用于规则命中，不进入素材索引。

### 3.4 元数据设计

`material_asset` 表字段：

| 字段 | 用途 |
|---|---|
| `id` | 素材主键，评测 qrels 也用它 |
| `product_id` | 商品隔离过滤 |
| `asset_type` | 扩展评测集 9 类；生产 fixture 6 类（含 `IMAGE_SPEC`），两者口径不同；主流程是类型加权，不是硬过滤 |
| `object_key` | 文件相对路径，检索文本的一部分 |
| `width / height / duration_ms` | 图片/视频质检 |
| `tags_json` | 检索文本主体，同时用于去重/MMR |
| `index_status` | 资产化流水线状态（PENDING/INDEXED） |

没有 `tenant_id / shop_id / version`；多租户隔离未实现。

### 3.5 文本与图片如何建立检索关系

当前是**文本代理**：人工/脚本给图片打标签，检索只查标签，不查像素。图片文件本身不参与向量化。

- 优点：零模型依赖、可解释、可离线；
- 缺点：标签没写到的说法检索不到（同义词问题）；无法按画面内容检索；
- 多模态 embedding（CLIP 类）未实现，也没有图片 caption 生成。

`backend/app/services/media_pipeline/` 的 8 步资产化里，`ASR_TRANSCRIBE`（P0 fixture 模拟）与 `STRUCTURE_SELLING_POINTS` 会产出转写与卖点；`BUILD_METADATA` 把卖点并入 tags，`INDEX_MATERIALS` 再把 tags 写入索引，转写文本没有进入检索文档。这是一处明确的未完成项。

### 3.6 索引构建与更新

没有独立索引：

- 在线检索时从 SQLite 读取素材（`repo.get_materials()`），按 `product_id` 过滤后在内存里算 BM25/向量；
- embedding 有进程内文本缓存，但没有持久化向量；
- `media_pipeline` 第 8 步只更新 `index_status` 与 `tags_json`，不写向量库。

```mermaid
flowchart LR
    A[公开页/后台导入] --> B[候选 JSONL]
    B --> C[素材登记 material_asset]
    C --> D[8 步资产化]
    D --> E[更新 tags / index_status]
    E --> F[(SQLite)]
    F --> G[在线检索时即时计算 BM25/向量]
    C --> H[data/objects 文件]
```

增量与失效：

- 新素材 `upsert_material_asset` 直接可见（下一次查询即生效）；
- 标签变更会写回 `tags_json`，下一次查询生效；
- 没有「删除/下架」的索引失效逻辑，删除素材需要同时清理 `material_match`（当前无级联）；
- 没有 embedding 维度/模型版本记录，换模型后旧缓存只在进程内，重启即失效。

### 3.7 不同商品的素材隔离

第一层：检索前按 `product_id` 过滤（`_documents()`）。评测也走同一路径。

第二层：任务绑定。`material_need` 的主键是 `need_{task_id}_r{revision}_{need_id}`，`material_match` 是 `match_{task_id}_r{revision}_{need_id}`；G3 审批时按 `need_id` 逐项核对（`gates.py` `validate_gate_resume`）。

第三层：导出时只取当前任务匹配到的图片（`repo.list_task_images(task_id)`）。

残留风险：如果调用方传入 `product_id=None`，检索会退化为全库搜索；当前流水线由 G1 选中候选后写入 `product_id`，但没有在 `search()` 层强制拒绝空 `product_id`。

### 3.8 存储组件职责

| 组件 | 存什么 | 不存什么 |
|---|---|---|
| SQLite（`data/app.db`） | 业务表、素材元数据、需求/匹配/审核、评测结果 | 向量、文件二进制 |
| 文件系统（`data/objects/`） | 图片/视频/SVG 产物 | 索引 |
| SQLite（`data/checkpoints.db`） | LangGraph Checkpoint | 业务查询 |
| Redis（可选） | 任务锁、限流 | 业务数据 |
| MySQL（MCP 平台） | Token/角色/工具/审计/上游配置 | 素材 |
| Milvus | **未接入**（仅配置项与依赖） | — |

## 4. 在线检索流程

### 4.1 真实链路

```mermaid
flowchart TD
    Q[Listing bullet / 规格] --> N[need_analysis 固定拆 4 个 need]
    N --> P[模板拼 query + preferred_asset_types]
    P --> T[分词：英文词 + 中文二元组]
    T --> S[BM25 稀疏分]
    P --> D{稠密层}
    D -->|none| D1[词频余弦]
    D -->|hashing| D2[256 维 feature hashing]
    D -->|openai| D3[DashScope text-embedding-v3]
    D1 --> F[归一化 + 融合]
    D2 --> F
    D3 --> F
    S --> F
    F -->|none| R0[融合分排序 Top20]
    F -->|dashscope| R1[gte-rerank Top20 → 0.7*rerank+0.3*融合]
    R0 --> K[类型加权 0.65/0.35 + 去重 + MMR → Top5]
    R1 --> K
    K --> TH{最高分 ≥ 0.75?}
    TH -->|是| M[MATCHED 写 material_match]
    TH -->|否| RT[换查询重试，最多 3 次]
    RT --> TH
    TH -->|仍失败| FB[占位图 FALLBACK]
```

关键事实：

- **没有 Query 意图识别**。`need_analysis.py` 固定拆 4 个需求（主图/场景/规格/细节），query 是模板拼接，例如 `f"{name} white background product photo front view"`；
- **没有查询改写/同义词扩展**；
- **元数据过滤**只有 `product_id`；`asset_type` 不是硬过滤，而是在技能层做类型加权（`search_materials` 工具支持按类型过滤，但主流程不用它）；
- **Top20 召回**（`RECALL_TOP_K=20`）→ 精排/类型加权取 **Top5**（`RERANK_TOP_K=5`）；
- **0.75 阈值**作用在技能层最终分上，不是检索融合分。

### 4.2 分词：中文为什么用二元组

`_tokens()`（[local.py](../backend/app/services/retrieval/local.py#L32-L42)）：

```python
TOKEN_RE = re.compile(r"[a-z0-9]+")     # 英文/数字
CJK_RE = re.compile(r"[\u4e00-\u9fff]+")  # 连续汉字
# 连续汉字按 2-gram 切：宠物清洁场景图
# → 宠物 / 物清 / 清洁 / 洁场 / 场景 / 景图
```

原因：

- 不引入 jieba 等分词依赖，零安装；
- 中文 query 若按空格切，整句会变成一个 token，BM25 召回直接为 0；
- 二元组能覆盖大部分复合词，且实现稳定。

代价：

- 会产生无意义组合（`物清`、`洁场`），增加噪声；
- 长 run 内不保留单字 unigram；独立单字 run 会保留；
- 不做停用词（中文），「的/了」也会进入 token。

英文停用词有处理（`STOPWORDS`），中文没有。

### 4.3 BM25 公式与参数

源码（[local.py](../backend/app/services/retrieval/local.py#L194-L207)）：

```text
idf(t) = ln( (N - df(t) + 0.5) / (df(t) + 0.5) + 1 )

score(D,Q) = Σ_{t∈Q} idf(t) · (tf(t,D) · 2.2)
                          / ( tf(t,D) + 1.2 · (0.25 + 0.75 · |D| / avgdl) )
```

- `k1=1.2`、`b=0.75`，`k1+1=2.2` 是标准 BM25；
- `N` 是**过滤后的候选数**（扩展评测集按商品过滤后为 9，不是 216；演示库单商品是 6/2 条真实素材，另有生成图，不能假定都是 9 条）；
- `avgdl` 是候选文档平均长度；
- 同一 query token 重复出现会重复累加（没有去重），这是实现细节，与标准 BM25 略有差异。

长度归一化的副作用：文档越长，`|D|/avgdl` 越大，分母越大，分数越低。在本例所有候选 `tf(宠物)=2` 时，排序由文档长度决定——这是「去背图」案例的直接机制。

### 4.4 稠密层：三种实现

| 实现 | 维度 | 计算 | 能力 | 失败行为 |
|---|---|---|---|---|
| 词频余弦（none） | 词表大小 | `dot(q,d)/(|q||d|)` | 纯词法 | 不会失败 |
| hashing | 256（可配） | blake2b 分桶 + 符号累加 + L2 归一化 | 词法降维，无同义泛化 | 不会失败 |
| openai | 由服务决定 | `/embeddings` + cosine | 语义 | Key 缺失/超时/非 200 → 回退词频余弦，冷却 30s |

hashing 的实现（[embedding.py](../backend/app/services/retrieval/embedding.py#L82-L109)）：

```text
feature（英文词或中文二元组）
  → blake2b(feature, 8 bytes) → 64 位整数 h
  → bucket = h % 256
  → sign = +1 / -1（取 h 的最高位）
  → vector[bucket] += sign
  → L2 归一化
```

它不是「语义向量」：

- 同义词（去背图 vs 白底图）哈希到完全不同的桶；
- 有哈希碰撞，碰撞会引入噪声；
- 没有 idf，高频词与低频词同权。

真 embedding 与它的区别：连续空间、训练过语义相似度、同义/近义可接近；代价是网络、费用、维度更大、需要统一模型（query 与 document 必须同模型）。

### 4.5 分数归一化与融合

#### Weighted（默认）

```text
dense_score ∈ [0,1]（cosine 截断负值）
sparse_norm = sparse_raw / max(sparse_raw)      # 仅 max 归一化
score = 0.7 · dense_score + 0.3 · sparse_norm
```

为什么不用 Min-Max：小语料下 Min-Max 会把 Top1 强行拉到 1.0，导致 0.75 阈值失真（代码注释明确写了这一点）。max 归一化保留相对差距。

默认权重来源：`config.py` 的 `fusion_dense_weight = 0.7`，不是文档里随手写的比例；可用 `LocalHybridBackend(dense_weight=...)` 或环境变量覆盖。

#### RRF

```text
score = 1/(60 + rank_dense) + 1/(60 + rank_sparse)
再除以本轮最大值（归一化到 0–1）
```

- `k=60`（`fusion_rrf_k`），作用是压平头部差距；
- 只看名次，不看分数，适合两路分数量纲不可比的场景；
- 本项目两路同源（都是词法），RRF 与 weighted 的目标素材名次和五项指标相同，但 Top5 顺序在 81/120 条 query 上不同、完整顺序在 105/120 条上不同；指标没有收益。

#### Weighted RRF

```text
score = 0.7/(60 + rank_dense) + 0.3/(60 + rank_sparse)
再除以最大值
```

- 在排名融合上再控权重；
- 本项目实测 NDCG 0.8166，低于 weighted 0.8781，原因同上：同源信号下排名融合丢失了分数信息。

#### RRF 的 k 与 Top-K 的区别

| 参数 | 含义 | 本项目取值 |
|---|---|---|
| `rrf_k` | 排名平滑常数，出现在分母 | 60 |
| `top_k` | 最终返回条数 | 评测 5；召回 20；技能层 5 |

`rrf_k` 越大，头部与尾部的分数差越小；`top_k` 只是截断，不改变分数。

#### 多路召回与融合

```mermaid
flowchart LR
    Q[query] --> S[BM25 稀疏分]
    Q --> D[稠密层<br/>词频余弦 / hashing / embedding]
    S --> N1[sparse / max<br/>max 归一化]
    D --> N2[cosine 截断到 0-1]
    N1 --> F{fusion_mode}
    N2 --> F
    F -->|weighted| W["0.7·dense + 0.3·sparse"]
    F -->|rrf| R["1/(60+rank_d) + 1/(60+rank_s)"]
    F -->|wrrf| R2["0.7/(60+rank_d) + 0.3/(60+rank_s)"]
    W --> T[Top20 候选]
    R --> T
    R2 --> T
    T --> RR[可选精排<br/>0.7·rerank + 0.3·融合分]
    RR --> K[技能层<br/>0.65·检索 + 0.35·类型 + 去重/MMR]
    K --> O[Top5 / 0.75 阈值]
```

### 4.6 精排：两层，各管一段

#### 第一层：检索层 rerank（可选，DashScope）

`_rerank()`（[local.py](../backend/app/services/retrieval/local.py#L149-L173)）：

```text
candidates = hits[:min(rerank_candidate_k=20, len(hits))]
scores = POST /rerank(model=gte-rerank-v2, query, documents)
blended = 0.7 · rerank_score + 0.3 · fused_score   # RERANK_PRIOR_WEIGHT=0.3
按 blended 排序前 candidates，其余保持原顺序追加
hit.rerank_score = rerank_score；hit.score 不变
```

- 为什么保留 30% 融合分：防止纯 rerank 把强词法命中的素材挤下去；
- 为什么 `score` 不变：0.75 阈值按混合分配置，rerank 分数量纲不同，混用会让合格判定漂移；
- 候选数 20 与召回数一致，等于对全部召回结果重排；`rerank_candidate_k` 可配。

#### 第二层：技能层规则精排

`skills/material/rerank.py`：

```text
type_match: 偏好类型 1.0；VIDEO_SCENE 可替代 IMAGE_SCENE 0.8；
            VIDEO_CLIP 可替代 IMAGE_DETAIL 0.7；其他 0
score = 0.65 · retrieval_score + 0.35 · type_match
按 score 降序 → tag Jaccard ≥ 0.9 去重 → MMR(λ=0.7) 取 Top5
```

阈值 0.75 作用在这个 `score` 上。由此可推：

- 类型完全匹配时，检索分至少 `(0.75-0.35)/0.65 = 0.6154` 才能通过；
- 类型完全不匹配时，最高分只有 0.65（检索分 1.0），**永远无法通过 0.75**。

这意味着类型偏好是一个软硬门：检索可以把任何类型排进候选，但只有偏好类型或允许的替代类型才可能成为 MATCHED（`VIDEO_SCENE` 0.8、`VIDEO_CLIP` 0.7）；`type_match=0` 的类型最高只有 0.65，永远无法通过 0.75。这是设计选择，也解释了为什么 `need_analysis` 的 `preferred_asset_types` 必须写全（例如 `need_scene` 同时允许 `IMAGE_SCENE` 与 `VIDEO_SCENE`）。

数值示例（用评测里「去背图」的真实检索分）：

```text
retrieval_score = 0.3347（white_bg，排名第 9）
type_match = 1.0
score = 0.65×0.3347 + 0.35 = 0.5676 < 0.75 → 即使召回也不会被采用，走重试/兜底
```

### 4.7 失败重试与兜底

`skills/material/tools.py`：

1. 首轮用 `need.query` 原始查询；
2. 低于 0.75 时，若模型可用，让模型基于工具 schema 给出后续 query；否则用固定变体（`+ product photo`、`+ detail close up`）；
3. 最多 3 次（`MAX_ATTEMPTS=3`）；
4. 仍失败 → `image_fallback.create()` 生成占位 SVG，`status=FALLBACK`；
5. 每次尝试写 `TOOL_CALL` 事件，记录 `attempt / query / hits / best`。

局部失败局部处理：`regenerate_need()` 只重做一个 `need_id`，不影响其他已成功素材（`matching.py`）。

### 4.8 外部依赖不可用时如何降级

| 故障 | 行为 | 源码 |
|---|---|---|
| 未配置 Key | `available()=False`，直接用词频余弦 | `embedding.py` |
| embedding 超时/非 200/JSON 异常 | 返回 None，回退词频余弦；冷却 30s | `embedding.py` `_cooldown_until` |
| 向量全 0（纯符号 query） | 回退词法结果 | `local.py` `_dense_scores()` |
| rerank 超时/非 200 | 返回 None，保持融合分排序 | `rerank.py` |
| rerank 返回条数不匹配 | 忽略精排结果 | `local.py` `_rerank()` |
| MCP 会话失效 | 清 session，重新 initialize，重试一次 | `mcp_client.py` |
| MCP 的 `search_tools` 失败但 `tools/list` 仍可用 | 回退到本地元数据打分 | `mcp_client.py` `_local_search()`；MCP 完全不可用时没有本地目录兜底 |

### 4.9 MCP `search_tools` 的差异

Java 侧 `ToolCatalogTools` 与 Python 素材检索同源但不同实现：

| 维度 | Python 素材检索 | Java 工具检索 |
|---|---|---|
| 文档 | 素材标签 | 工具名/标签/域/描述（名称与标签重复计入） |
| 稀疏 | BM25 | BM25（同一组 k1/b） |
| 稠密 | none/hashing/openai | none/hashing/openai，**文档向量缓存** |
| 过滤 | 无 | 稀疏=0 且语义分 < 0.2 的候选直接丢弃 |
| 融合 | weighted/rrf/wrrf | 同 |
| 精排 | 0.7 rerank + 0.3 融合 | 纯 rerank 排序（不混合） |
| 精排候选 | 20 | 10 |
| 归一化 | sparse max；排名融合再归一化 | sparse max；排名融合再归一化 |

这也是为什么两套评测不能混用：同一套指标，不同的候选构造与阈值。

## 5. 公式与数字汇总

| 项 | 值 | 位置 |
|---|---|---|
| BM25 k1 / b | 1.2 / 0.75 | `local.py` |
| 中文切分 | 2-gram | `_tokens()` |
| 默认稠密权重 | 0.7 | `config.py` |
| RRF k | 60 | `config.py` |
| hashing 维度 | 256 | `config.py` |
| 检索精排先验 | 0.3（即 0.7 rerank + 0.3 融合） | `local.py` |
| 技能层类型权重 | 0.35（0.65 检索） | `skills/material/rerank.py` |
| 去重阈值 | tag Jaccard ≥ 0.9 | `config.py` |
| MMR λ | 0.7 | `config.py` |
| 召回 Top | 20 | `matching.py` |
| 精排 Top | 5 | `matching.py` |
| 合格阈值 | 0.75 | `matching.py` |
| 最大重试 | 3 | `tools.py` |

## 6. 测试与评测

| 类型 | 覆盖 | 位置 |
|---|---|---|
| 单测 | 中文二元组、hashing 确定性/归一化、embedding 缓存与失败回退、rerank 改序不改分、评测集一致性 | `backend/tests/test_retrieval_upgrade.py`；类型过滤暂无单测 |
| 单测 | 五项指标小样本、Precision 分母、场景样本结构 | `test_retrieval_upgrade.py`、`test_labeled_eval.py`、`test_tool_search_eval.py` |
| 离线评测 | 120 query 五项指标、参数扫描、门禁、MTEB 导出 | `backend/app/eval/retrieval_eval.py` |
| 真实调用 | DashScope embedding/rerank、工具检索 | 历史记录 + 2026-12-14 落盘明细 + 12/28 复跑（MCP 审计 46 次；本轮未重复调用收费接口） |

## 7. 实际结果

- 词法基线：Recall@5 0.95、NDCG@5 0.8781、MRR 0.8542（本次复跑）；
- hashing：Recall 0.9417、NDCG 0.8987、MRR 0.8843；
- 真 embedding + rerank：历史记录 Recall 1.0、NDCG 0.9788、MRR 0.9715（未复跑）；
- 6 条同义 query 失败；补同义词后 Recall 1.0、NDCG 0.9281（内存消融）。

完整分析见 [22_RAG评测体系与实验分析](22_RAG评测体系与实验分析.md)。

## 8. 局限

1. **无向量索引**：每次查询重算所有候选的 BM25/embedding；素材上量后延迟线性增长；
2. **无多模态**：图片内容不可检索，只能依赖标签；
3. **无查询理解**：没有意图识别、改写、同义词扩展；
4. **切分粒度粗**：一条素材一篇文档，长标签文档受 BM25 长度惩罚；
5. **无版本化索引**：换 embedding 模型不会触发重刷，也没有索引版本；
6. **无跨商品评测**：评测按商品过滤，全局检索质量未知；
7. **阈值是双重门**：0.75 + 类型权重使 `type_match=0` 的类型必然失败；`VIDEO_SCENE`（0.8）/`VIDEO_CLIP`（0.7）等替代类型仍可能通过，需保证 `preferred_asset_types` 完整；
8. **无权限元数据**：没有 tenant/shop 过滤，多租户不可用；
9. **`product_id=None` 风险**：检索层不强制拒绝空商品，依赖上游传参；
10. **MCP 与素材两套实现**：融合/精排细节不同，维护成本与口径风险并存。

## 9. 下一步

| 优先级 | 事项 | 说明 |
|---|---|---|
| P0 | 索引化：把文档向量持久化（Milvus/FAISS），增量更新 | 先做离线索引，在线只查索引 |
| P0 | 查询侧同义词表 + 版本化 | 解决 24 条同义 query 中「去背图」类的词表缺口 |
| P1 | 素材文档补 transcript/caption | 8 步资产化的转写结果进入检索 |
| P1 | 强制 `product_id` 或显式 `allow_global` 参数 | 消除跨商品误用 |
| P1 | 引入多标签评测与跨商品评测 | 见评测文档 |
| P2 | 多模态 embedding | 图片/视频帧向量化 |
| P2 | 索引版本与重建脚本 | 换模型可回归 |

## 10. 常见追问与回答

**Q1：为什么不用现成的向量库？**
扩展评测集规模是「单商品 9 条、评测 216 条」；演示库单商品是 6/2 条真实素材（另有生成图），不是固定 9 条。当前规模每次全量计算在毫秒级；引入 Milvus 会增加部署与一致性成本，收益要等素材上量才出现。项目把 `retrieval_backend` 预留为配置项，但没有实现，文档不把它写成已有能力。

**Q2：BM25 和向量为什么要融合，而不是二选一？**
BM25 对型号/类目/类型词稳定，向量对同义表达更好；但项目默认没有真向量，hashing 仍是词法，所以当前融合更像「两路词法互补」。`embedding+rerank` 的历史收益是 NDCG 0.8781→0.9788，纯 embedding 为 0.9732（仓库无落盘产物），都没有复跑。

**Q3：为什么用 max 归一化而不是 Min-Max？**
小语料下 Min-Max 会把 Top1 拉到 1.0，0.75 阈值变成「Top1 永远合格」，失去筛选意义。

**Q4：为什么精排不改融合分？**
0.75 阈值是按融合分定的；rerank 分数量纲不同，直接覆盖会让「合格/不合格」漂移。项目只把 rerank 分写进 `rerank_score` 供展示与排序。

**Q5：为什么类型权重会让某些类型永远不合格？**
因为 `0.65×1.0+0.35×0=0.65 < 0.75`。这是有意的：素材需求明确要主图时，场景图（`type_match=0`）不该被自动采用。但 `VIDEO_SCENE`（0.8）和 `VIDEO_CLIP`（0.7）是允许的替代类型，仍可通过 0.75；要求 `preferred_asset_types` 写全，否则会误判为失败。

**Q6：hashing 和真 embedding 差在哪？**
hashing 是词法 n-gram 的固定映射，同义词不在同一桶；真 embedding 是训练过的语义空间。消融实验里 hashing 只能部分缓解：6 条「去背图」有 3 条进 Top5，另有 4 条其他同义 query 失败；补同义词后 6 条才稳定到第 1，但 hashing 整体仍为 0.9667。

**Q7：如何避免拿错商品的图？**
检索前按 `product_id` 过滤；需求和匹配都带 `task_id + content_revision`；G3 逐 need 人工确认；导出只取当前任务的 `material_match`。残留风险是 `product_id=None` 时退化为全局搜索。

**Q8：素材更新后索引怎么失效？**
当前没有索引，标签更新下一次查询即生效；如果有向量索引，需要按 `material_id + version` 幂等 upsert，并在模型变更时全量重建（未实现）。
