# RAG 评测体系与实验分析

> 本文回答四个问题：评测集怎么造、指标怎么算、结果说明什么、改动如何被门槛拦住。
> 所有数字均可由 `backend/app/eval/` 下的脚本与数据复现；本文标注了「本次复跑」与「历史记录」的区别，未复跑的项不写成已验证。

## 0. 一页结论

| 结论 | 证据 | 等级 |
|---|---|---|
| 素材检索离线评测可零 Key 复现，五项指标与参数扫描均有 CLI | `retrieval_eval.py --extended / --sweep / --gate` | L1 |
| 词法基线 120 query：Recall@5 0.95、Precision@5 0.19、NDCG@5 0.8781、MRR 0.8542 | 2026-12-28 本机复跑，与 `retrieval_baseline.json` 逐位一致 | L1 |
| 6 条未命中全部来自「去背图」同义查询，且目标素材排名第 9 | 本机以 `sn_12094089939` 为例导出：`sparse=0.9601`、`dense=0.0667`，9 条候选中垫底；其余 5 条白底图 62–76 token、数值略异，均排第 9 | L1 |
| 补同义词（语料侧或查询侧）可把 6 条全部拉回第 1，Recall 0.95→1.0、NDCG 0.8781→0.9281 | 内存消融实验（未改仓库数据/代码） | L1（实验） |
| 回归门禁：各指标相对基线容差 0.02，Recall@5 绝对红线 0.93，越线退出码 1 | `run_gate()`；本机 `GATE PASS`，退出码 0 | L1 |
| 扩展集只覆盖 9 类素材中的 4 类；每条 query 只有 1 个期望 ID，且先按 product_id 过滤到 9 条候选 | 本机统计 `retrieval_cases_ext.json` / `retrieval_corpus_ext.json` | L1 |
| 精排候选数 5/10/20 的扫描代码已接，但未实跑 | `run_sweep()` 只在 `--upgrade` 且配置 Key 时执行；本次为离线 | L3 |
| 工具检索 46 条 qrels 可跑通真实 MCP，负向 0/5 | 2026-12-14 落盘明细（46 条）；12/28 MCP 审计可见 46 次复跑（调用 DashScope，见 §8） | L1 |
| 生成侧 RAGAS 0.8852 / 0.9215 为历史记录，本次未复跑 | `docs/18_评测框架.md`、CHANGELOG；需 live 模型 | L2 |

## 1. 为什么需要独立评测集

```mermaid
flowchart LR
    A[检索改动 / 数据更新] --> B[固定语料 + 固定 query + qrels]
    B --> C[五项指标]
    C --> D{相对基线}
    D -->|在容差内| E[允许合并]
    D -->|超容差/低于红线| F[查 missing 与中间量]
    F --> G[错误分类: 词表/过滤/排序/模型]
    G --> H[假设 + 消融实验]
    H --> C
```

素材检索的产出会直接进入 Listing 的图片位。没有独立评测集时，改一次分词、换一次 embedding、调一次权重，只能靠「打开任务详情看几张图」判断好坏：

- 结果不可比：不同商品、不同 query，分数没有共同基线；
- 无法发现退化：修好了 A 商品，可能悄悄弄坏 B 商品；
- 无法约束上线：没有门槛，改动是否合并取决于主观感觉。

因此项目把「检索质量」拆成一个可离线执行的工程对象：固定语料 + 固定 query + 固定 qrels + 固定指标实现 + 版本化基线 + CI 门禁。

## 2. 评测集怎么构建

### 2.1 数据来源与生成脚本

扩展集由 `backend/scripts/build_retrieval_eval_set.py` 生成，输入是仓库内的真实候选快照 `data/candidates/cn_pet_suning.jsonl`（24 条苏宁公开搜索商品），不是手写假数据。

```text
24 个候选商品
  └─ 每个商品生成 9 类素材（白底/场景/细节/尺寸/卖点/包装/对比/视频场景/开箱视频）
       = 216 条 material_asset 记录
  └─ 每个商品生成 5 条 query（白底图 / 场景图 / 尺寸图 / 同义改写 / 英文）
       = 120 条 query，每条 1 个 expected_ids
```

关键实现：颜色、材质、尺寸按索引确定性轮换（`COLORS / MATERIALS / SIZES`），素材标签 = 商品标题 + 类目 + 中英文属性 + 类型标签；query 模板见 `raw_queries`（[build_retrieval_eval_set.py](../backend/scripts/build_retrieval_eval_set.py#L132-L161)）。

### 2.2 本机核对结果（2026-12-29）

| 项 | 文档口径 | 实际核对 | 说明 |
|---|---|---|---|
| 商品数 | 24 | 24 | 一致 |
| 素材数 | 216 | 216 | 每商品 9 条，无重复 ID |
| query 数 | 120 | 120 | 每商品 5 条，无重复 query |
| 每条期望 ID | 1 | 1 | 120 条全部为单标签 |
| 覆盖素材类型 | 未写明 | **4/9** | 仅白底 36、场景 36、尺寸 36、细节 12；卖点/包装/对比/两类视频 **0 条 query** |
| 英文 query | 未单列 | 24 | 每商品 1 条 |
| 同义改写 query | README 写「24 条」 | **24 条**：去背图 6、氛围图 6、微距局部 6、参数表 6 | 数量一致；其中只有 6 条「去背图」未命中 |

这不是文字游戏：**5 类素材从未被评测过**，因此「Recall@5 0.95」不能外推为「9 类素材都达 0.95」。这也是后文所有结论都限定在「4 类 × 24 商品」范围内的原因。

### 2.3 为什么先按 product_id 过滤

`evaluate()` 对每条 query 调用 `backend.search(..., product_id=case["product_id"])`（[retrieval_eval.py](../backend/app/eval/retrieval_eval.py#L108-L111)）。检索前先在 `_documents()` 中按商品过滤（[local.py](../backend/app/services/retrieval/local.py#L98-L112)），候选从 216 条降到 9 条。

影响：

- 任务难度大幅降低：Top-5 相当于在 9 条里选 5 条，随机命中的概率就有 5/9；
- Precision@5 的天花板被锁死：每条 query 只有 1 个相关素材，返回 5 条，最高 Precision = 1/5 = 0.2；
- 它测的是「同一商品内部，素材类型是否排对」，不是「跨商品全局检索」；
- 真实业务里确实应先按商品隔离（避免把 A 商品的图用到 B 商品），所以这个过滤是合理的工程约束；但**评测结论只能描述这个场景**。

### 2.4 测试集泄漏与样本偏差

严格意义的「训练/测试泄漏」不存在：项目没有用这批数据训练模型，embedding 是通用模型或离线 hashing。但仍有三类偏差：

1. **模板重合**：120 条 query 中 96 条直接包含标签词（白底图/场景图/尺寸图、英文类型词），词法检索几乎必然命中；
2. **语料同源**：素材标签由脚本按商品标题拼装，query 也由同一批字段拼装，词面重合度高；
3. **单标签**：每条 query 只有 1 个正确素材，无法评估「多个都相关」的排序质量，NDCG 的增益也只有 0/1。

因此基线 0.95 更像「同分布模板题」的成绩，而不是开放语义检索的上限。真正有区分度的是 24 条同义 query（其中 6 条失败）和 25 条场景样本（场景结果见 [docs/18](18_评测框架.md)）。

### 2.5 为什么区分素材检索、工具检索与生成评测

| 评测对象 | 失败含义 | 数据 | 能否离线 |
|---|---|---|---|
| 素材检索 | 图/视频没被召回或排错 | 216 素材 / 120 query | 可以（none/hashing） |
| 工具检索 | Agent 选错工具或召回了不该用的工具 | 46 qrels / 13 工具 | 需要 MCP 中台；纯词法可离线 |
| 生成质量 | 文案不忠于上下文、事实错误 | 20 条 RAGAS 案例 | 需要 live 模型 |

三者混在一起会导致「检索分数高」被误读成「端到端质量高」。项目在代码层也分开：素材与工具共用 `score_ranking()`，但数据、入口、门槛各自独立。

## 3. 五项指标

源码统一入口是 `backend/app/eval/retrieval_eval.py` 的 `score_ranking()`（[L60-L79](../backend/app/eval/retrieval_eval.py#L60-L79)），素材与工具检索共用。

### 3.1 Recall@5（召回率）

- **业务含义**：该找到的素材，有多大比例进入了前 5 名。
- **公式**：`Recall@5 = |Top5 ∩ Expected| / |Expected|`
- **源码**：`relevant / len(expected)`，`relevant = len(expected & set(ids))`。
- **为什么选**：素材任务首先怕「找不到」，召回是硬底线。
- **局限**：不关心排在第 1 还是第 5；不惩罚返回一堆无关项；单标签下与 HitRate 等价。
- **下降怎么定位**：先看 `missing` 列表 → 查该 query 的 `sparse/dense` 分与命中的 token → 判断是词表缺失、过滤错误还是候选被截断。

### 3.2 Precision@5（精确率）

- **业务含义**：返回的 5 条里，有多少条真的相关。
- **公式**：`Precision@5 = |Top5 ∩ Expected| / |Top5 实际返回条数|`
- **源码细节**：分母是 `len(ids)`，不是固定的 5（[L65-L66](../backend/app/eval/retrieval_eval.py#L65-L66)）。语料不足 5 条时不会虚增惩罚；本项目 9 条候选、Top5 返回 5 条，所以分母为 5。
- **为什么选**：检索结果会进入人工确认列表，无关项越多，运营核对成本越高。
- **局限**：单标签 + 固定返回 5 条时，天花板只有 0.2，数值看起来「很低」但不代表系统差。
- **下降怎么定位**：区分「相关项变少」（召回问题）与「返回条数变多」（Top-K 变大导致的稀释）。

### 3.3 NDCG@5（归一化折损累计增益）

- **业务含义**：相关素材排得越靠前越好，并且按位置打折。
- **公式**：

```text
DCG@5  = Σ_{i=1..5} rel_i / log2(i + 1)
IDCG@5 = Σ_{i=1..min(|Expected|,5)} 1 / log2(i + 1)
NDCG@5 = DCG@5 / IDCG@5
```

- **源码**：`_ndcg()`，二值相关性（命中记 1，不命中记 0），[L50-L57](../backend/app/eval/retrieval_eval.py#L50-L57)。
- **为什么选**：同样 Recall=1，排第 1 和排第 4 的体验完全不同，NDCG 能反映排序质量。
- **局限**：无分级相关性（没有「非常相关/部分相关」）；单标签时 IDCG=1，NDCG 实际就是 `1/log2(rank+1)`。
- **下降怎么定位**：看排名分布是否从「第 1 名居多」向「第 2–4 名」漂移；NDCG 降而 Recall 不降，通常是融合权重或精排顺序变了。

### 3.4 MRR（平均倒数排名）

- **业务含义**：第一个相关结果排在第几名的倒数，越接近 1 越好。
- **公式**：`MRR = (1/N) Σ 1/rank_first_relevant`
- **源码**：遍历 ids，命中即 `1/rank` 并 break（[L68-L72](../backend/app/eval/retrieval_eval.py#L68-L72)）。
- **为什么选**：素材匹配通常只看第一条（默认选中），MRR 直接刻画「第一名对不对」。
- **局限**：只看第一个相关项，忽略其余相关项；多标签场景下信息损失大。
- **下降怎么定位**：与 NDCG 一起看。MRR 降幅大于 NDCG，说明「原本第 1 的掉到第 2/3」，而不是整体顺序微调。

### 3.5 HitRate@5（命中率）

- **业务含义**：有多少条 query 至少命中一个相关素材。
- **公式**：`HitRate@5 = 命中 query 数 / 总 query 数`
- **源码**：`1.0 if relevant else 0.0`（[L67](../backend/app/eval/retrieval_eval.py#L67)）。
- **为什么选**：作为「完全失败率」的直观指标，便于和业务方沟通。
- **局限**：不区分命中 1 个还是全部；单标签下与 Recall@5 完全相同。
- **下降怎么定位**：HitRate 下降说明出现了「整条 query 零命中」，优先查分词/过滤，而不是排序。

### 3.6 用同一组结果手算五项指标

假设某商品的 9 条素材中，Top-5 返回 `[A, B, C, D, E]`，期望是 `{C}`：

| 指标 | 计算 | 结果 |
|---|---|---|
| Recall@5 | 1 / 1 | 1.0000 |
| Precision@5 | 1 / 5 | 0.2000 |
| NDCG@5 | `(1/log2(4)) / 1 = 0.5` | 0.5000 |
| MRR | 1 / 3 | 0.3333 |
| HitRate@5 | 至少命中 1 个 | 1.0000 |

若 C 掉到第 9 名（未进 Top-5），五项全部为 0。

### 3.7 为什么 Recall@5 是 0.95，Precision@5 只有 0.19

本机复跑的排名分布（120 条）：

| 目标素材排名 | 条数 |
|---|---|
| 第 1 名 | 96 |
| 第 2 名 | 6 |
| 第 3 名 | 6 |
| 第 4 名 | 6 |
| 第 5 名 | 0 |
| 未进 Top-5 | 6 |

按公式反推：

```text
Recall@5    = (96+6+6+6) / 120 = 114/120 = 0.9500
Precision@5 = 114 × (1/5) / 120 = 0.1900
MRR         = (96×1 + 6×1/2 + 6×1/3 + 6×1/4) / 120
            = (96 + 3 + 2 + 1.5) / 120 = 102.5/120 = 0.8542
NDCG@5      = (96×1 + 6×0.6309 + 6×0.5 + 6×0.4307) / 120
            = 105.369/120 = 0.8781
HitRate@5   = 114/120 = 0.9500
```

五个指标与基线文件逐位一致（HitRate 与 Recall 相等，但仍是独立指标），说明指标实现、排名分布、基线三者自洽。

结论：

- Precision 低不是「检索很差」，而是**评测设计决定的上限**（1 个相关 / 5 条返回）；
- 如果业务只关心「第一条对不对」，应看 MRR（0.8542）；如果关心「别漏」，看 Recall（0.95）；
- 同一套结果下，Recall 与 HitRate 相同，因为每条 query 只有 1 个期望 ID：`relevant/1` 与 `1{relevant>0}` 恒等。

### 3.8 为什么召回率提高不等于业务效果提高

- 召回的是「候选」，最终用哪张图还要过 G3 人工确认和 0.75 阈值；
- Top-K 从 5 放到 10 可以把 Recall 拉到 1.0，但返回项从 5 增到 9（约 1.8 倍）、Precision 降到 0.1111（9 条候选时实际返回 9 条），人工核对成本上升；
- 若召回的是「错误但相似」的素材，会诱导运营误选，比「没召回」更危险；
- 真正该看的端到端指标是「G3 一次通过率 / 单任务人工编辑次数」，当前没有按节点统计，且 `content_revision` 不能区分人工/自动编辑（见 [24_Agent可观测性与成本治理](24_Agent可观测性与成本治理.md)）。

## 4. 真实实验结果

### 4.1 离线主结果（本次复跑）

命令：`cd backend && py -3.11 -m app.eval.retrieval_eval --extended`

| 配置 | Recall@5 | Precision@5 | NDCG@5 | MRR | HitRate@5 |
|---|---|---|---|---|---|
| weighted / 词法（tf-cosine，无 Key） | 0.9500 | 0.1900 | 0.8781 | 0.8542 | 0.9500 |
| rrf / 词法 | 0.9500 | 0.1900 | 0.8781 | 0.8542 | 0.9500 |
| wrrf / 词法 | 0.9500 | 0.1900 | 0.8166 | 0.7708 | 0.9500 |
| weighted / hashing 256 维 | 0.9417 | 0.1883 | 0.8987 | 0.8843 | 0.9417 |

解读：

- 无 Key 时 `dense` 层是词频余弦，与 BM25 同属词法信号，weighted 实际是「两路词法加权」；
- rrf 与 weighted 的目标素材名次和五项指标相同，但 Top5 顺序在 81/120 条 query 上不同、完整顺序在 105/120 条上不同；两路排名高度重合，所以指标没有收益。wrrf 把 0.7 权重压在排名融合上，NDCG 反而下降（0.8166），说明**排名融合不适合当前这种「两路同源」的场景**；
- hashing 把 NDCG/MRR 抬高，但 Recall 略降（0.9417），属于「排序更稳、个别召回丢失」的典型权衡。

历史记录（未复跑，需 live DashScope）：纯 `embedding` 为 `1.0 / 0.9732 / 0.9639`，但仓库中没有对应的落盘产物，只能视为历史记录；`embedding+rerank` 为 `1.0 / 0.9788 / 0.9715`（[docs/18](18_评测框架.md#四实测结果)），有 CHANGELOG 记录但本轮未复跑，同样不标记为「本次已验证」。

### 4.2 6 条失败案例的完整证据链

6 条未命中 query 全部形如：

```text
米白{材质同义词}宠物{类目同义词} 去背图
例：米白PP 树脂宠物卫生 去背图
```

它们在 9 条候选中全部把 `IMAGE_INFO`（卖点图/信息图）排第 1，目标 `IMAGE_WHITE_BG` 排第 9。词法基线下，24 条同义 query 里只有这 6 条「去背图」失败；其余 18 条（氛围图/微距局部/参数表）都能命中，但都排在第 2–4 名（各 6 条），没有一条第 1。这说明问题集中在「去背图」这个词上，不是所有同义改写都失效。

本机取出一条（`sn_12094089939`）的中间量：

| 素材类型 | 文档 token 数 | 命中 query token | sparse（归一化） | dense | 最终分 | 名次 |
|---|---:|---|---:|---:|---:|---:|
| IMAGE_INFO | 52 | `宠物` | 1.0000 | 0.0821 | 0.3574 | 1 |
| IMAGE_SCENE | 54 | `宠物` | 0.9897 | 0.0745 | 0.3491 | 2 |
| IMAGE_DETAIL | 54 | `宠物` | 0.9897 | 0.0745 | 0.3491 | 3 |
| IMAGE_SIZE | 54 | `宠物` | 0.9897 | 0.0745 | 0.3491 | 4 |
| IMAGE_COMPARISON | 54 | `宠物` | 0.9897 | 0.0745 | 0.3491 | 5 |
| VIDEO_SCENE | 54 | `宠物` | 0.9897 | 0.0711 | 0.3467 | 6 |
| IMAGE_PACKAGE | 56 | `宠物` | 0.9796 | 0.0745 | 0.3461 | 7 |
| VIDEO_CLIP | 56 | `宠物` | 0.9796 | 0.0695 | 0.3425 | 8 |
| IMAGE_WHITE_BG | **60** | `宠物` | **0.9601** | **0.0667** | **0.3347** | **9** |

query 分词结果：`pp / 米白 / 树脂 / 脂宠 / 宠物 / 物卫 / 卫生 / 去背 / 背图`。语料里白底图的标签是「白底图 / 产品主图 / 主图 / white background / product photo」，**没有「去背图」**；其余 8 条素材共享同一个商品标题标签，标题里含「宠物」，因此在这个示例里唯一有效匹配是 `宠物`。另外 3 条含「宠物用品」的 query 还会命中 `物用` / `用品`，不是所有 6 条都只有「宠物」一个共享词。

在本例 9 条候选的 `tf(宠物)=2` 相同时，排序退化为「谁的文档更短，谁的分更高」：BM25 的长度归一化（`b=0.75`）和词频余弦的分母都惩罚长文档，白底图标签最多、文档最长（60 token），被压到最后。其余 5 条白底图是 62–76 token，数值略异，但同样排第 9。

这不是：
- 分词错误（`宠物` 被正确切出）；
- 标注错误（期望 ID 确实是白底图）；
- 融合/精排错误（`fusion_mode=weighted`、精排未启用）；
- 语义模型问题（本次根本没启用 embedding）。

它是**同义词缺失 + BM25 长度归一化的排序副作用**叠加。

验证方法：直接打印 `RetrievalHit` 的 `dense_score / sparse_score / dense_rank / sparse_rank`（返回对象已带这些字段，[base.py](../backend/app/services/retrieval/base.py#L9-L25)），再对照每条素材的 token 列表，就能复现上表。

### 4.3 消融实验（内存运行，不改数据/代码）

为验证「是不是只要补上同义词就能修好」，在内存副本上做了五组实验（A 为基线，B–E 为四组对照；脚本不写仓库文件）：

| 实验 | 6 条「去背图」排名 | Recall@5 | NDCG@5 | MRR |
|---|---|---|---|---|
| A 原始 | 9,9,9,9,9,9（Top1=INFO） | 0.9500 | 0.8781 | 0.8542 |
| B 语料侧：白底图标签补「去背图」 | 1,1,1,1,1,1 | 1.0000 | 0.9281 | 0.9042 |
| C 查询侧：把「去背图」改写为「白底图」 | 1,1,1,1,1,1 | 1.0000 | 0.9281 | 0.9042 |
| D hashing + 语料补同义词 | 1,1,1,1,1,1 | 0.9667 | 0.9351 | 0.9246 |
| E 仅 hashing（不补） | 6,8,3,7,3,2 | 0.9417 | 0.8987 | 0.8843 |

结论：

- 语料侧与查询侧同等有效，说明瓶颈是词汇表对齐，不是排序算法；
- hashing 对同义词没有稳定帮助：6 条里 3 条（完整排名 2/3/3）进入 Top5，另 3 条（6/8/7）仍失败；hashing 总失败 7 条，另有 4 条非「去背图」的同义 query 失败（参数表 2、氛围图 2）。3 条进 Top5 可能来自哈希碰撞或共享词，现有数据没有单独验证因果。补同义词后 6 条才稳定到第 1；这说明 hashing 不是语义模型，不能替代同义词治理；
- 词法基线补同义词后 NDCG 提升 0.05、MRR 提升 0.05，说明这 6 条原本是「硬失败」，不是轻微排序问题；
- 但 hashing + 补同义词的全量 Recall 是 0.9667（仍有 4 条未命中），不是 1.0：修好这 6 条不等于整集通过，这正是必须全量回归、不能只盯失败样本的原因。

### 4.4 优化方案与防过拟合

候选方案（按工程成本排序）：

| 方案 | 做法 | 风险 | 验证 |
|---|---|---|---|
| 受控同义词表 | 维护 `asset_type` 同义词映射（去背图/抠图/白底），入库时扩展标签或查询时扩展 | 词典膨胀、跨类目误扩 | 在独立回归集上验证 + 人工抽检 |
| 查询改写 | 用规则/模型把 query 归一为素材类型词 | 模型改写引入不确定性 | 记录改写前后 query 与命中 |
| 类型先验 | 识别「图/视频」意图后按 `asset_type` 过滤 | 意图识别错误会漏召回 | 混淆矩阵 |
| 换真 embedding | 语义模型把同义表达映射到相近向量 | 成本、延迟、外部依赖 | `--upgrade` 实跑 + 延迟对比 |
| 调 BM25 b | 降低长度惩罚 | 全局影响，可能伤害其他 query | 参数扫描 |

防止「只对这 6 条过拟合」：

1. 不直接把这 6 条 query 加进训练/词典就结束，而是把同义词规则应用到**未参与调参的保留集**（例如新增商品或另一批 query）；
2. 优化前后都跑全量 120 条 + 25 条场景样本，检查 normal/boundary 是否回退；
3. 同义词表版本化，评测时冻结版本，避免「评测时用新词典、线上用旧词典」；
4. 任何提升都要同时报告 Precision/NDCG 与延迟，禁止只报 Recall。

## 5. 参数扫描与技术选型

### 5.1 扫描机制

`run_sweep()`（[L222-L304](../backend/app/eval/retrieval_eval.py#L222-L304)）：

- 固定 `fusion=weighted`，扫 `top_k ∈ {3,5,10}` × `dense_weight ∈ {0.3,0.5,0.7,0.9}`，共 12 组；
- 使用 hashing 作为稠密层，保证零 Key、可重复；
- 仅当 `--upgrade` 且 reranker 可用时，再扫 `rerank_candidate_k ∈ {5,10,20}`；
- 输出 CSV：`group / top_k / dense_weight / rerank_candidate_k / recall / precision / ndcg / mrr / hit_rate`。

### 5.2 本次扫描结果（离线 hashing）

| top_k | 最佳 dense_weight | Recall@k | Precision@k | NDCG@k | MRR |
|---|---|---|---|---|---|
| 3 | 0.7 | 0.9250 | 0.3083 | 0.8919 | 0.8806 |
| 5 | 0.9 | 0.9417 | 0.1883 | 0.8992 | 0.8850 |
| 10 | 0.9 | 1.0000 | 0.1111 | 0.9185 | 0.8933 |

### 5.3 如何读这张表

- `top_k=3` 的 Precision 最高，但 Recall 只有 0.925，会漏素材；
- `top_k=10` 的 Recall 到 1.0，但 9 条候选全返回，Precision 失去区分度（1/9），且下游要核对更多图；
- `top_k=5` 是折中：Recall 0.9417、NDCG 0.8992，且默认配置保持 5，避免把更多候选塞进上下文；
- 离线 hashing 下，`top_k=5/10` 时 `dense_weight=0.9` 最好；`top_k=3` 时最佳是 `0.7`。但**这不等于线上该用 0.9**：hashing 是词法特征，权重偏向它只是在当前语料上更贴合；换成真 embedding 后最优权重可能不同（历史记录只跑了默认 0.7，未做 embedding 权重扫描，0.7 是否足够未验证）。

### 5.4 为什么不能只选分数最高的配置

| 维度 | 只看 NDCG 的后果 | 项目取舍 |
|---|---|---|
| 延迟 | top_k=10 会增加返回项与下游核对成本；精排调用数由 `rerank_candidate_k` 与候选总数决定，rerank 候选 20 才会增加精排调用 | 默认 top5，精排候选 20 只对候选重排 |
| 成本 | 每条 query 多一次 embedding/rerank 调用 | 无 Key 时完全走词法；有 Key 才启用 |
| 人工成本 | 返回越多，G3 核对越慢 | 0.75 阈值 + Top5 + 类型加权（偏好/替代类型） |
| 泛化 | 在模板化评测集上调参容易过拟合 | 25 条场景样本是独立对照；24 条同义 query 属于 120 条评测集，**不是 holdout**；当前没有真正的保留集 |
| 可解释 | 分数高但不知道为什么 | 每次命中保留 `dense/sparse/rank` 中间量 |

### 5.5 离线 hashing 与真实 embedding/rerank 的区别

- hashing：256 维、blake2b 分桶、带符号、L2 归一化；本质是**词法特征的降维哈希**，同义词不会靠近；
- 真 embedding（DashScope `text-embedding-v3`）：连续语义空间，同义表达可接近，但依赖网络、Key、费用；
- rerank（`gte-rerank-v2`）：Cross-Encoder 式精排，只对候选重排；排序用 `0.7×rerank + 0.3×融合分`，`hit.score` 仍保留融合分供 0.75 阈值使用，精排原始分单独写入 `rerank_score`（[local.py](../backend/app/services/retrieval/local.py#L149-L173)、[rerank.py](../backend/app/services/retrieval/rerank.py#L1-L5)）。

## 6. 回归门禁与上线约束

### 6.1 基线文件

`backend/app/eval/retrieval_baseline.json`：

```json
{
  "dataset": "extended: 216 materials / 120 queries",
  "config": "fusion=weighted, embedding=none(lexical), reranker=none, top_k=5",
  "metrics": {"recall@5": 0.95, "precision@5": 0.19, "ndcg@5": 0.8781, "mrr": 0.8542, "hit_rate@5": 0.95},
  "tolerance": 0.02,
  "floor": {"recall@5": 0.93},
  "generated_at": "2026-12-14T03:14:47+00:00"
}
```

### 6.2 `run_gate()` 的判定

源码 [L469-L504](../backend/app/eval/retrieval_eval.py#L469-L504)：

```text
对每个指标：current >= baseline - tolerance  → PASS
否则：FAIL，记录「下降 abs(delta) > 容差 0.02」
再检查 floor：recall@5 >= 0.93
任一 FAIL → 打印 GATE FAIL，返回 1；全部通过 → GATE PASS，返回 0
```

关键细节：

- `0.02` 是**指标绝对差值**，不是相对百分比。NDCG 从 0.8781 掉到 0.8581 仍然 PASS（恰好等于下界），掉到 0.8580 才 FAIL；
- 红线 0.93 与「0.95−0.02」数值相同是巧合，但语义不同：前者是绝对底线，后者是相对退化容忍；
- 缺基线文件直接返回 1，避免「没有基线就默认通过」；
- CI 在 `.github/workflows/ci.yml` 中作为独立步骤执行：`python -m app.eval.retrieval_eval --extended --gate`。

本机实测：

```text
recall@5      0.95    0.95    +0.0000  PASS
precision@5   0.19    0.19    +0.0000  PASS
ndcg@5        0.8781  0.8781  +0.0000  PASS
mrr           0.8542  0.8542  +0.0000  PASS
hit_rate@5    0.95    0.95    +0.0000  PASS
floor recall@5 0.95  >=0.93    -        PASS
GATE PASS（退出码 0）
```

失败示例（手工代入，未改基线）：

| 场景 | 计算 | 结果 |
|---|---|---|
| NDCG=0.8581 | 0.8581 >= 0.8781−0.02 | PASS |
| NDCG=0.8580 | 0.8580 < 0.8581 | FAIL，退出码 1 |
| Recall=0.92 | 0.92 < 0.93（相对与红线同时越界） | FAIL |
| Recall=0.94 | 0.94 >= 0.93，且 >= 0.93 红线 | PASS |

### 6.3 基线如何安全更新

`--update-baseline` 会用当前扩展集结果覆盖 `retrieval_baseline.json`（[L453-L466](../backend/app/eval/retrieval_eval.py#L453-L466)），没有任何审批或版本约束。当前治理方式只能靠流程：

1. 基线变更必须单独提 PR，附「为什么变」「哪些指标变」「是否换数据集/配置」；
2. 不允许在同一 PR 里既改检索逻辑又降基线；
3. 基线文件的 `config` 字段应与本次运行配置一致；但 `run_gate()` 只打印 `config`，并不强制校验，这是流程约束而非代码门禁；
4. 更稳的做法（未实现）：基线加签/CODEOWNERS、基线变更需要第二人 review、CI 校验 `generated_at` 与数据集 hash。

### 6.4 不同改动该跑哪些评测

| 改动 | 必跑 | 说明 |
|---|---|---|
| 分词/BM25/融合/精排代码 | `--extended --gate` + `--labeled` + `--sweep` | 检索主链路 |
| 换 embedding 模型 | `--extended --upgrade` + 延迟记录 | 需 Key，对比 NDCG/MRR/耗时 |
| 素材数据/标签更新 | `--extended --gate` + 重新导出 MTEB | 数据变了，基线可能失效 |
| Prompt/生成逻辑 | `--labeled --persist` + RAGAS（有 Key） | 生成侧不能只看检索 |
| MCP 工具目录/描述 | `tool_search_eval --min-recall` | 工具检索单独门槛 |
| 任务链路/Gate | 后端单测 + smoke | 不是检索评测能覆盖的 |

## 7. MTEB、RAGAS 与 MCP 工具评测

### 7.1 Corpus / Queries / Qrels 三件套

`--export-mteb DIR` 导出（[L170-L219](../backend/app/eval/retrieval_eval.py#L170-L219)）：

| 文件 | 字段 | 说明 |
|---|---|---|
| `corpus.jsonl` | `id / title / text` | 216 条素材，`text` 与在线检索同一拼接口径 |
| `queries.jsonl` | `id / text` | 120 条 query，ID 为 `q001...q120` |
| `qrels.jsonl` | `query-id / corpus-id / score` | 每条 query 1 行，`score=1`，只标相关性 |

**导出 ≠ 跑 MTEB**：项目只做了格式对齐，没有安装/执行 MTEB 基准，也没有在 BEIR 等公开集上跑分。导出可用于外部工具复用同一份数据。

### 7.2 RAGAS 口径

`backend/app/eval/ragas_eval.py`：

- Faithfulness：把回答拆成陈述句，逐句判断能否由 `retrieved_contexts` 支持，要求给出 evidence 编号；`supported / statements`；
- AnswerCorrectness：`0.75 × 事实 F1 + 0.25 × 语义相似度`；事实 F1 由 LLM 数 TP/FP/FN，语义相似度优先用 embedding，否则 difflib；
- 无 live 模型时打印 `SKIP` 并退出 0，不阻塞离线流程。

局限：裁判与生成是同一模型，存在乐观偏差；20 条样本量小；只评生成侧，不评检索。

### 7.3 MCP 工具检索评测

`backend/app/eval/tool_search_eval.py`：

- 通过 JSON-RPC 调用真实 `search_tools`，不是本地模拟；
- qrels：46 条（normal 13 / ambiguity 12 / boundary 11 / regression 5 / negative 5），覆盖 13 个工具、5 个业务域；
- 复用 `score_ranking()`，负向样本要求「一条都不召回」；
- 无 MCP 中台时打印 `SKIP` 退出 0。

2026-12-14 落盘明细（MCP 中台在运行，配置为 OpenAI 兼容 embedding：DashScope `text-embedding-v3` + `dashscope` gte-rerank-v2）；12/28 MCP 审计又见 46 次 `search_tools` 复跑，但未另存新明细：

| 指标 | 值 |
|---|---|
| Recall@5 | 1.0000 |
| Precision@5 | 0.2341 |
| NDCG@5 | 0.9469 |
| MRR | 0.9289 |
| 负向通过 | 0/5 |
| 整体通过率 | 0.8913 |

13 个工具下正向指标接近饱和，**它的定位是回归基线，不是能力上限**；负向 0/5 说明 `embedding-min-score=0.2` 过松，无关 query 也会召回工具（详见 [23_Agent失败分析与持续迭代](23_Agent失败分析与持续迭代.md)）。

**工具检索准确率 ≠ 工具执行成功率**：

| 指标 | 定义 | 本项目怎么测 |
|---|---|---|
| 工具检索准确率 | query 是否把正确的工具排进 Top-K | `tool_search_eval` 的 Recall/NDCG/MRR |
| 工具执行成功率 | 选中的工具调用是否成功返回 | MCP 审计的 `SUCCESS / 总数`（`/api/internal/audit-metrics`） |
| 端到端工具任务成功率 | 从选工具到业务结果可用 | **未实现**，需要把检索、调用、结果校验串起来统计 |

检索对了不代表调用会成功（参数错、权限不足、上游 500 都会失败）；调用成功也不代表工具选对了。两套指标必须分开看。


### 7.4 哪些需要 Key，哪些完全离线

| 评测 | 依赖 | 本次是否执行 |
|---|---|---|
| 素材检索（none/hashing） | 无 | 是 |
| 素材检索（embedding/rerank） | DashScope Key | 否（历史记录） |
| 场景样本（none/hashing） | 无 | 是 |
| 工具检索（hashing） | MCP 中台配置为 hashing + none | 可用；12/28 跑的是配置版（OpenAI 兼容 DashScope embedding + gte-rerank） |
| RAGAS | live 模型 | 否 |
| 任务评测 `/api/eval/task` | 本地 DB | 未单独调用 |

## 8. 本次执行的命令与结果

```powershell
cd backend

py -3.11 -m app.eval.retrieval_eval --extended
# weighted/lexical 0.95 / 0.19 / 0.8781 / 0.8542 / 0.95
# rrf/lexical      0.95 / 0.19 / 0.8781 / 0.8542 / 0.95
# wrrf/lexical     0.95 / 0.19 / 0.8166 / 0.7708 / 0.95
# weighted/hashing 0.9417 / 0.1883 / 0.8987 / 0.8843 / 0.9417

py -3.11 -m app.eval.retrieval_eval --extended --gate        # GATE PASS，退出码 0
py -3.11 -m app.eval.retrieval_eval --labeled                # 词法 0.68 / hashing 0.72
py -3.11 -m app.eval.retrieval_eval --extended --sweep       # 12 组，top_k=10 NDCG 0.9185 / Recall 1.0
py -3.11 -m app.eval.retrieval_eval                          # 20 条小集：1.0 / 0.22 / 0.9591 / 0.95（依赖当前 demo DB，不是固定语料）

$env:MCP_TOKEN='<按本地 MCP 配置填写>'
py -3.11 -m app.eval.tool_search_eval --top-k 5              # 落盘记录：Recall 1.0 / NDCG 0.9469 / 负向 0/5
```

说明：工具检索走的是已运行的 MCP 中台，其配置启用了 OpenAI 兼容 embedding（DashScope）与 gte-rerank，因此会调用外部模型服务，费用未单独核算；2026-12-14 的明细已落盘，12/28 的复跑只有 MCP 审计记录。素材检索与场景样本均为纯离线。2026-12-29 本轮复核只重跑离线项，没有再次调用收费接口，也没有修改评测数据、基线或业务代码。

## 9. 当前局限

1. **覆盖面**：120 条 query 只覆盖 4/9 类素材；卖点图、包装图、对比图、两类视频没有评测。更关键的是，生产 `need_spec` 请求的是 `IMAGE_SPEC`，而扩展集只有 `IMAGE_SIZE`，两者未对齐，所以“尺寸图”结论不能直接外推到生产规格图；
2. **难度**：先按商品过滤到 9 条，Top5 的随机命中概率高；Precision 天花板 0.2；
3. **标签**：单标签、二值相关，无法评估多素材都相关时的排序；
4. **数据来源**：素材标签由真实商品标题拼装，query 与标签同源，存在模板化偏差；
5. **精排扫描**：`rerank_candidate_k` 三组未实跑；
6. **生成评测**：RAGAS 小样本、自评偏差；
7. **工具评测**：13 个工具、指标饱和，负向阈值未调；
8. **门禁**：只拦检索指标，不拦生成质量、任务通过率、延迟与成本；
9. **基线治理**：`--update-baseline` 无权限约束，依赖流程纪律；
10. **无灰度对比**：没有 USER/EVAL 双轨流量，也没有线上 A/B。

## 10. 下一步

| 优先级 | 事项 | 验收标准 |
|---|---|---|
| P0 | 扩评测集到 9 类素材；每条 query 增加多标签与困难负例 | 覆盖率 9/9，至少 30 条多标签 |
| P0 | 增加「跨商品全局检索」评测组 | 不传 product_id 的 Recall/NDCG 单独报告 |
| P1 | 实跑 rerank 候选扫描，记录延迟与费用 | CSV 含 latency_ms / cost |
| P1 | 同义词表版本化 + 消融回归 | 词典版本参与 run_id |
| P1 | 生成侧扩充到 50 条，增加人工校准抽样 | 人工与 LLM 评分相关性报告 |
| P2 | 门禁纳入任务通过率与 P95 延迟 | CI 两项额外步骤 |
| P2 | 基线变更审批（CODEOWNERS + 数据集 hash） | 基线 PR 必须双人 review |

## 11. 源码与数据索引

| 内容 | 位置 |
|---|---|
| 指标实现、评测主流程 | `backend/app/eval/retrieval_eval.py` |
| 基线 | `backend/app/eval/retrieval_baseline.json` |
| 扩展集 | `backend/app/eval/retrieval_corpus_ext.json`、`retrieval_cases_ext.json` |
| 场景样本 | `backend/app/eval/retrieval_cases_labeled.json` |
| 生成脚本 | `backend/scripts/build_retrieval_eval_set.py` |
| 工具 qrels / 评测 | `backend/app/eval/tool_search_qrels.json`、`tool_search_eval.py` |
| RAGAS | `backend/app/eval/ragas_eval.py`、`ragas_cases.jsonl` |
| 结果落库 | `backend/app/eval/store.py`、`backend/app/schema.sql`（`eval_case` / `eval_result`） |
| CI 门禁 | `.github/workflows/ci.yml` |
| 单测 | `backend/tests/test_retrieval_upgrade.py`、`test_labeled_eval.py` |

## 12. 常见追问与回答

**Q1：为什么 Recall 0.95 但 Precision 0.19？是不是检索很差？**
不是。每条 query 只有 1 个正确素材，Top5 返回 5 条，Precision 上限就是 0.2；0.19 说明 120 条里有 114 条把正确素材放进了前 5，且多数在第 1 名（96 条）。

**Q2：为什么 Recall 和 HitRate 一样？**
单标签：`relevant/1` 与「是否命中」恒等。多标签时两者才会分开。

**Q3：NDCG 和 MRR 都在 0.85 左右，说明什么？**
96/120 排第 1；剩下 24 条中，18 条排第 2–4，6 条排第 9（未进 Top5）。MRR 0.8542 与 NDCG 0.8781 的差距来自对数折扣比倒数更温和。

**Q4：Top-K 调到 10 能到 Recall 1.0，为什么不用？**
候选只有 9 条，Top10 等于全返回，Recall 必然 1.0，但 Precision 掉到 0.1111，人工核对项从 5 增到 9（约 1.8 倍）；这是「指标好看、业务更慢」的典型。

**Q5：RRF 为什么没赢 Weighted？**
两路都是词法信号、排名高度重合，RRF 只保留名次，丢掉了分数差异；wrrf 再把 0.7 权重压到排名上，NDCG 反而降到 0.8166。RRF 适合两路分数不可比的异构召回，不适合同源信号。

**Q6：精排为什么只占 70%？**
`0.7 × rerank + 0.3 × 融合分` 是为了保留强词法证据，避免纯精排把明确命中的素材挤下去；同时融合分 `score` 不改，0.75 合格阈值不漂移。

**Q7：门禁的 0.02 是相对还是绝对？**
绝对差值。`current >= baseline - 0.02`；Recall 另有绝对红线 0.93。

**Q8：这 6 条失败是不是只要加词典就行？**
加词典能修好，但只对这批 query 有效；要用「同义词表 + 未参与调参的保留集 + 全量回归」验证，否则就是把评测集当训练集。

**Q9：为什么不用 MTEB 的分数？**
只导出了 MTEB 三件套格式，没有执行 MTEB 基准；项目自评的是业务语料上的检索指标，二者不能混用。

**Q10：RAGAS 0.88 能说明文案可信吗？**
不能。裁判与生成同模型、样本 20 条、只评生成不评检索；它适合版本对比，不适合对外承诺质量。
