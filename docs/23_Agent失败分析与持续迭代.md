# Agent 失败分析与持续迭代

> 本文区分两件事：项目已经具备的「失败可见、样本可导出、检索改动可回归」能力，与尚未实现的「自动总结失败模式、自动生成规则补丁」。
> 结论先行：**当前是半自动闭环，最后一公里靠人**。

## 0. 一页结论

| 能力 | 现状 | 证据 | 等级 |
|---|---|---|---|
| 节点级失败记录 | 已实现：`NODE_STARTED/COMPLETED/FAILED` + 耗时 + 错误摘要 | `graph/nodes.py`、`run_event` 表 | L1 |
| 工具决策/调用记录 | 已实现：`TOOL_DECISION` / `TOOL_CALL`，含尝试次数、query、命中数 | `tool_runner.py`、`skills/material/tools.py` | L1 |
| 审核问题沉淀 | 已实现：`review_issue`（类型/级别/字段/状态）；规则命中在 `compliance_report` 的 `hit_rule_ids` / `rules` | `review_run` / `review_issue` / `compliance_report` | L1 |
| Bad case 候选导出 | 已实现：内容改版（REVISION，当前未区分人工/自动）、失败任务、未处理问题 → JSON/CSV | `/api/eval/bad-cases`、`eval/online.py` | L1 |
| 评测结果历史 | 已实现（opt-in `--persist`）：labeled 检索与 tool_search 写 `eval_case` / `eval_result`；RAGAS 写 JSON，extended 不落库 | `eval/store.py` | L1 |
| 失败自动分类/聚类 | 未实现 | — | L5 |
| 自动生成规则补丁/Prompt 改进 | 未实现 | — | L5 |
| 补丁人工审批后生效 | 未实现：Agent 业务指令有版本但保存即生效，Prompt 无版本历史 | `agent_policies` | L5 |
| Bad case 自动并入回归集 | 未实现，当前人工确认后手工加 | — | L5 |
| 优化前后自动对比 | 部分：有基线 delta（`--gate`），无历史 run 间/页面 diff | `list_runs()` | L3 |
| 回滚 | 部分：上游配置可回滚；Agent 策略只能追加新版本 | `AdminUpstreamApiService` | L3 |

## 1. 失败信号从哪里来

| 信号源 | 内容 | 能回答什么 | 位置 |
|---|---|---|---|
| `run_event` | 节点开始/结束/失败、Gate 等待/恢复、工具决策/调用 | 哪一步失败、耗时多少、试了什么 | `backend/app/graph/repository.py` |
| `listing_task` | 状态、当前节点、内容版本（错误摘要见图状态/任务详情） | 任务卡在哪、改了几版 | `schema.sql` |
| `review_issue` | 规则/规格/证据/IP/语义/图片问题 | 审核为什么不过 | `skills/compliance/reviewer.py` |
| `task_gate` | 每关状态、审批人、载荷 | 谁在什么时候放行/驳回 | `schema.sql` |
| MCP `mcp_audit_log` | 工具名、参数摘要、响应摘要、状态、耗时 | 调了什么工具、成功没有 | `mcp-platform` |
| 离线评测 | 指标、失败 query、缺失 ID | 检索是否退化 | `app/eval/` |
| Bad case API | 内容改版（REVISION，未区分人工/自动）、失败任务、未处理问题 | 哪些样本值得回流 | `eval/online.py` |

注意：MCP 审计没有 `request_id` / `task_id`，当前 MCP 调用也没有透传 `task_id`；跨服务只能按时间、用户、工具名、参数摘要近似关联，做不到精确 trace（见 [24_Agent可观测性与成本治理](24_Agent可观测性与成本治理.md)）。

## 2. 错误分类

### 2.1 五类错误

| 类型 | 典型表现 | 先看什么 | 本项目案例 |
|---|---|---|---|
| 检索错误 | 期望素材没进 Top5；排第 1 的是错误类型 | 评测 `missing`、`sparse/dense` 分、token 命中 | 「去背图」6 条，目标排第 9 |
| 工具错误 | 选不存在的工具、调用失败、选错工具 | `TOOL_DECISION` / `TOOL_CALL`、MCP 审计 | 工具负向通过 0/5（5 条全部误召回，阈值 0.2 过松） |
| 模型错误 | JSON 不合法、字段缺失、编造内容 | `LLMError`、Pydantic 校验、Claim 证据 | 设计上被 `_strip_json` + Pydantic + 证据校验拦住 |
| 数据错误 | 上游字段缺失/错误（容量、价格、类目） | `product_brief`、`spec_table`、证据原文 | 候选标题无规格 → 方案只能写「待补充」 |
| 流程错误 | Gate 越权、重复审批、版本错配、状态卡住 | `task_gate`、`run_event`、任务状态 | 改稿后旧审核必须失效（已用测试覆盖） |

### 2.2 为什么必须分类

不同错误的修复位置完全不同：

- 检索错误 → 改词典/权重/模型，跑检索评测；
- 工具错误 → 改工具描述/阈值/权限，跑工具评测；
- 模型错误 → 改 Prompt/校验/降级，跑生成评测；
- 数据错误 → 修上游数据或加校验，不碰检索；
- 流程错误 → 改状态机/Gate，跑单测与端到端。

如果不分类，最常见的错误做法是「看到效果不好就换模型」，既贵又可能修错层。

## 3. Bad case 如何被发现

当前有四条入口：

1. **离线评测失败**：`--labeled` 输出 `rows`，每条带 `missing`、`returned`、`metrics`；
2. **线上任务失败**：`/api/eval/bad-cases` 的 `FAILED_TASK`；
3. **内容改版**：`content_revision > 0` 的任务进入 `REVISION` 候选。注意：版本号由首次自动生成、合规自动改写和人工编辑共同递增，当前实现**没有区分人工编辑**，所以 `REVISION` 只能作为“内容改版候选”，不能直接当“人工改写样本”；
4. **未处理审核问题**：`review_issue.status=OPEN` 进入 `OPEN_ISSUE`。

`--labeled` 需要加 `--labeled-out` 才写逐条 `rows`；正向行带 `missing` / `returned` / `metrics`，负向行带 `returned` / `top_score` / `passed`。导出为 CSV（带 BOM，Excel 可直接打开），由人判断是否值得回流。

局限：

- `REVISION` 只说明「内容版本 > 0」，当前无法区分首次自动生成、自动改写与人工编辑；不说明「改得对」，也可能只是风格偏好；
- `FAILED_TASK` 只有失败节点，没有失败原因分类；
- `OPEN_ISSUE` 可能是误报；且当前代码没有把 `review_issue` 置为 RESOLVED/IGNORED 的写入路径，历史已解决项也会留在 OPEN，因此这个候选池会累积陈旧项；
- 没有按错误类型聚合，也没有相似案例聚类。

## 4. 贯穿案例：「去背图」从发现到回归

### 4.1 发现

`retrieval_eval --extended` 显示 Recall@5 0.95，`--labeled` 的词法基线显示 regression 场景 0/5（hashing 为 2/5）。两条信号指向同一类 query：`去背图`。

### 4.2 记录执行轨迹

- 评测脚本输出每条 query 的 `returned` 与 `missing`；
- 在线链路的每次素材检索写 `TOOL_CALL`：`attempt 1 (fixed): <query> → hits=N best=0.xxx`；素材检索尝试当前以 `RUNNING` 记录，不代表成功或失败；
- 任务详情「Agent 轨迹」可看到 `material_retrieval` 的尝试记录。

### 4.3 分类

按 §2 的分类，这属于**检索错误 → 词表缺失 + 长度归一化副作用**，不是模型错误，也不是流程错误。

证据：

- query token 只有 `宠物` 命中；
- 目标素材标签没有「去背图」；
- 目标素材文档最长（60 token），BM25 长度惩罚使其 sparse 分最低（0.9601 vs 1.0）。

### 4.4 假设与验证

假设：补同义词即可修复。

验证：内存消融（不改仓库数据/代码）：

| 实验 | 6 条排名 | Recall@5 | NDCG@5 |
|---|---|---|---|
| 原始 | 9,9,9,9,9,9 | 0.95 | 0.8781 |
| 语料补「去背图」 | 1,1,1,1,1,1 | 1.00 | 0.9281 |
| 查询改写「去背图→白底图」 | 1,1,1,1,1,1 | 1.00 | 0.9281 |
| hashing + 语料补「去背图」 | 1,1,1,1,1,1 | 0.9667 | 0.9351 |

结论：对这 6 条，词表对齐是充分的；是否「必要」还要在未参与调参的保留集上验证。hashing 不能稳定替代词表对齐（同义词不在同一桶）。另外，hashing + 补词表后 6 条都回到第 1，但全量 Recall 只有 0.9667（仍有 4 条未命中），说明修好失败样本不等于整集通过，必须跑全量回归。

### 4.5 修复方案如何变成可上线改动

当前项目**没有**自动生成补丁；可行的工程路径是：

1. 维护一份受控同义词表（`asset_type` → 同义说法），版本化；
2. 入库时扩展标签，或查询时扩展 query（二选一，不能同时无限扩张）；
3. 在**未参与调参的保留集**上验证，而不是只跑这 6 条；
4. 全量跑 `--extended --gate` + `--labeled`，确认 normal/boundary 不回退；
5. 人工 review 同义词表与评测报告；
6. 合并后把 6 条 query 保留在回归集（它们本来就在扩展集里）。

### 4.6 如何防止「只对这 6 条过拟合」

以下防护目前都还是建议，尚未实现（词典没有版本、没有独立 holdout 集）。

| 风险 | 防护 |
|---|---|
| 词典只覆盖这 6 条 query | 同义词按「类型」维护，不按 query 维护 |
| 评测集被当成训练集 | 新增未参与调参的商品/query 作为保留集 |
| 指标提升但其他场景退化 | 同时看 normal/ambiguity/boundary/negative |
| 线上词典与评测词典不一致 | 词典版本化，评测记录版本 |
| 只报 Recall | 同时报 Precision/NDCG 与延迟 |

### 4.7 回归

- 把失败的 query 留在扩展集（已存在）；
- 在 `--labeled` 的 regression 场景增加同类样本；
- CI 跑 `--extended --gate`；
- 如果指标提升，按 §6 的流程更新基线。

## 5. 从人工修改到规则/Prompt 改进

### 5.1 当前可用的「改进原语」

| 原语 | 现状 | 位置 |
|---|---|---|
| Agent 业务指令 | 有版本号（`revision`），保存走 `BEGIN IMMEDIATE` 乐观锁 | `agent_profiles.py` |
| 模型来源切换 | 可按 Agent 配 `model_<profile>`，30 秒生效 | `upstream.py` |
| 上游配置历史/回滚 | 有 `mcp_config_version` 与 rollback（不含密钥） | `AdminUpstreamApiService` |
| Prompt 模板 | MCP 有模板与发布状态，但**没有版本历史/回滚** | `mcp_prompt_template` |
| 规则表 | `compliance_rule` 有 `version / verified_at / source` | `schema.sql` |
| 检索权重/融合 | 配置可改，评测可验证 | `config.py` |

### 5.2 内容改版如何变成候选建议

当前是人工流程：

1. `/api/eval/bad-cases` 导出 `REVISION`（内容改版候选；当前无法区分自动生成/自动改写/人工编辑）；
2. 人对比 `product_brief_history` 与 `listing_draft` 的版本差异；
3. 判断是「事实错误」「表达偏好」还是「结构问题」；
4. 事实错误 → 补证据/改上游；表达偏好 → 改模板/Prompt；结构问题 → 改 Lint 规则；
5. 改完跑评测，人工确认后合并。

没有实现：自动归因、自动生成 Prompt 补丁；历史 run 间 diff 也未实现（目前只有 `--gate` 的 baseline delta）。

### 5.3 如果要做「自动总结」，建议的最小闭环

```text
Trace 采样
  → 规则化特征提取（错误类型、节点、工具、query、缺失 ID）
  → 聚类（同义词缺失/阈值过松/类型偏好缺失/数据缺字段）
  → 生成候选补丁（词典条目、阈值、Prompt 片段、规则）
  → 沙箱评测（固定评测集，禁止改测试集）
  → 人工审批（双人/负责人）
  → 灰度（小流量）
  → 回归门禁
  → 合并/回滚
```

约束：

- 补丁只能「建议」，不能自动改评测数据或基线；
- 每次补丁必须记录「依据的失败样本 ID」；
- 沙箱评测必须与线上配置隔离；
- 回滚按钮必须存在。

这些都还没有实现，属于设计建议。

一个「候选补丁」应该长这样（示例，不是仓库里的真实文件）：

```json
{
  "patch_id": "patch_20261228_synonym_white_bg",
  "type": "synonym_dictionary",
  "target": "IMAGE_WHITE_BG",
  "evidence_cases": ["extended:q017", "extended:q042", "labeled:lab_r01"],
  "change": {"add": ["去背图", "抠图", "纯白底"]},
  "expected_effect": {"recall@5": "+0.05", "ndcg@5": "+0.05"},
  "risk": "可能把「白底场景图」误扩到白底图",
  "verification": ["--extended --gate", "--labeled", "人工抽检 20 条"],
  "status": "PROPOSED"
}
```

Prompt 改进也应是「片段 + 依据」，而不是整段重写：

```text
依据：3 条 OPEN_ISSUE 显示「wear-resistant」缺少测试报告
建议：在 listing 的 system 规则中增加一句
  「对比性耐用声明必须绑定测试报告；没有报告时改为自有事实表述」
影响面：listing profile
验证：重跑 20 条 RAGAS + 10 条人工抽检
```

这两种补丁都应该经过「沙箱评测 → 人工审批 → 合并 → 回归」，而不是直接改线上配置。


## 6. 版本管理与回滚

### 6.1 已有

| 对象 | 版本方式 | 回滚 |
|---|---|---|
| Agent 业务指令 | `agent_policies(profile, revision)`，保存时校验 revision，冲突 409 | 只能追加新版本，无「回滚到旧版本」按钮 |
| 上游模型配置 | `mcp_config_version`（before/after，不含密钥） | 支持 rollback 到历史版本 |
| 合规规则 | `version / verified_at / source` | 无回滚，靠规则表更新 |
| 评测运行 | `run_id = dataset:variant:timestamp` | 可查历史，无 run 间/页面 diff |
| 检索基线 | 单文件 + `generated_at` | Git 历史；无审批约束 |
| 素材/索引 | 无版本 | 无 |

### 6.2 缺失

- Prompt 版本历史与回滚；
- 词典版本；
- 评测基线的变更审批；
- 模型/Prompt 版本与单次调用的绑定：Prompt 模板无版本；Agent 业务指令有 `revision` 且会注入调用，但调用日志不记录，无法把一次输出归因到具体版本。

## 7. 已实现与未实现（避免夸大）

| 能力 | 状态 | 说明 |
|---|---|---|
| 失败可见 | 已实现 | 节点/工具/Gate/审核都有记录 |
| 样本可导出 | 已实现 | JSON + CSV |
| 结果可落库 | 已实现 | `eval_case` / `eval_result` |
| 指标可回归 | 已实现（仅检索扩展集） | `--gate` + CI |
| 失败自动分类 | 未实现 | 目前靠人 |
| 失败模式聚类 | 未实现 | 无 embedding 聚类/规则聚合 |
| 规则补丁生成 | 未实现 | 无自动生成 |
| Prompt 改进建议 | 未实现 | 只有人工改 Agent 指令 |
| 补丁审批流 | 未实现 | Agent 指令保存即生效（有版本） |
| 自动灰度 | 未实现 | 无双轨流量 |
| 自动回滚 | 部分 | 仅上游配置 |

## 8. 局限

1. Bad case 依赖人工判断，导出即结束；
2. 没有把「内容改版（REVISION）」与「审核问题」关联到具体失败模式；
3. `run_event` 没有统一的 `error_type` 字段，分类靠读文本；
4. 有基线 delta，但没有历史 run 间/页面 diff（这次比上次好多少要自己算）；
5. Prompt/词典没有版本，无法回答「这次提升是哪个版本带来的」；
6. 没有线上 A/B，改动只能离线验证；
7. 工具负向通过 0/5（5 条全部误召回）已发现但未修，说明「发现 → 修复」之间仍靠排期。

## 9. 下一步

| 优先级 | 事项 | 产出 |
|---|---|---|
| P0 | `run_event` 增加 `error_type` 枚举与 `trace_id` | 可聚合的失败分类 |
| P0 | Bad case 导出增加「失败类型/节点/缺失 ID」列 | 减少人工判断成本 |
| P1 | 同义词表版本化 + 评测记录词典版本 | 可归因的提升 |
| P1 | Prompt 模板版本历史与回滚 | 与上游配置一致 |
| P1 | 评测 run 自动 diff（相对上一次/基线） | 页面直接看变化 |
| P2 | 失败样本聚类（按 query 相似度/错误类型） | 发现系统性问题 |
| P2 | 补丁审批 + 灰度 + 自动回滚 | 全自动闭环的前置 |

## 10. 常见追问与回答

**Q1：你们能做到 Agent 自我优化吗？**
不能。当前能做的是「失败可见 + 样本可导出 + 改动可回归」，补丁仍由人设计与合并。自动聚类、自动生成 Prompt/规则、自动灰度都没有实现。

**Q2：那为什么还叫持续迭代？**
因为闭环的工程基础已经具备：有固定评测集、有基线、有门禁、有 bad case 导出、有版本化配置。缺的是自动化决策，不是可观测性。

**Q3：内容改版/人工改写一定是坏样本吗？**
不一定，可能只是风格偏好；而且当前 `REVISION` 候选由 `content_revision > 0` 筛出，无法区分首次自动生成、自动改写和人工编辑。所以导出的是「内容改版候选」，需要人确认后才进回归集。

**Q4：怎么区分检索错误和模型错误？**
看失败发生在哪一层：素材没召回 → 检索；召回了但文案写错 → 生成/数据；工具没调用 → 工具；Gate 状态不对 → 流程。每层都有独立日志与评测。

**Q5：为什么不直接把失败样本加进训练？**
项目没有训练环节；embedding 是通用模型。能做的是补词典、改查询策略、换模型，并防止评测集被当成训练集。

**Q6：工具负向通过 0/5（5 条全部误召回）怎么修？**
调 `embedding-min-score`（当前 0.2）或加负向分类器；修完必须同时看正向 Recall，避免「少召回换低误召回」。当前未修，是已知待办。

**Q7：怎么防止有人降低基线让 CI 通过？**
当前只能靠流程（基线单独 PR、双人 review）。技术上可加 CODEOWNERS、基线签名、数据集 hash 校验，但都未实现。

**Q8：如果 Prompt 改坏了怎么回滚？**
Agent 业务指令可以再保存一个新版本改回去；上游配置有历史回滚；Prompt 模板没有版本历史，这是缺口。
