# qingyi · 跨境商品开发与 Listing 运营多 Agent 平台

[![CI](https://github.com/mhao1998/qingyi/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mhao1998/qingyi/actions/workflows/ci.yml)
[![Smoke](https://github.com/mhao1998/qingyi/actions/workflows/smoke.yml/badge.svg?branch=main)](https://github.com/mhao1998/qingyi/actions/workflows/smoke.yml)

qingyi 把一件跨境商品从候选记录变成**可审核、可导出的 Listing 上架包**。选品洞察、Listing 创作、素材匹配、合规审核四个角色共享任务状态；运营和审核员在四个关卡决定是否放行。导出不等于向电商平台发布。供应商比价使用示例报价，打样与在售复盘不在主图内。

技术栈：`FastAPI + LangGraph`（业务编排 / 4 个 Gate / 素材 RAG 子图）· `React + Ant Design`（运营工作台）· `Spring Boot + MySQL + Redis`（MCP 工具中台）· `Vue 3`（治理管理台）· Docker Compose 一键起全栈。

## 一件商品怎样走完上架流程

以一款宠物饮水机为例。运营先选定商品、确认产品方案，系统再生成商品详情页文案（Listing）并匹配素材。**如果运营在审核后把容量从 2 L 改成 3 L，之前的审核还算数吗？** 这个问题贯穿了整个工作流。

[演示视频](#演示视频) · [工作台截图](#打开后先看这四屏) · [快速启动](#3-分钟跑起来) · [系统架构](#系统架构) · [问题路由](#问题路由) · [工作流](#工作流) · [断点与审批](#断点与审批) · [素材知识库与 RAG](#素材知识库与-rag) · [检索评测](#检索评测可复现) · [Agent 工程体系](#agent-工程体系)

## 系统架构

工作台负责展示和提交决定，FastAPI 校验并推进任务。**业务状态、执行断点、工具授权**各有自己的存储：查一条审批记录不需要反序列化整张图，恢复执行也不靠前端重放点击。

```mermaid
flowchart TB
    UI["React 运营工作台"] --> GW["nginx 业务网关 · 8020"]
    GW --> API["FastAPI · 两个业务实例"]
    API --> Graph["LangGraph 父图与素材子图"]
    API --> Business[("SQLite · 任务、审批、事件")]
    Graph --> Business
    Graph --> CP[("SQLite · Checkpoint")]
    API --> Lock[("Redis · 任务互斥锁")]
    Graph --> Local["本地技能：文案、检索、规则审核"]
    API --> Client["MCP 客户端：发现与调用工具"]
    Client --> MCP["Spring Boot MCP 中台"]
    Admin["Vue 治理后台"] --> MCP
    MCP --> MySQL[("MySQL · 权限、配置、调用审计")]
    MCP -->|业务工具请求| GW
```

图示为 Compose 部署。两个后端共享挂载目录，Redis 可协调任务锁；这不等于分布式 Checkpoint 服务，也不证明故障切换可用。主图可直接调用 Python 技能，不要求每一步都经 MCP。[部署配置](docker-compose.yml) · [父图](backend/app/graph/parent_graph.py) · [MCP 客户端](backend/app/services/mcp_client.py)

## 问题路由

运营问“给这款饮水机配一张白底主图”，系统要先回答两个问题：**该找谁？已有的输入够不够？** 编排页提交结构化意图和已有字段名，不是让模型从这句自然语言自行派单。

```mermaid
flowchart TD
    R["POST /api/agents/route"] --> I{"已声明的 intent？"}
    I -->|selection| S["选品洞察"]
    I -->|content| C["Listing 创作"]
    I -->|material| M["素材匹配"]
    I -->|compliance| A["合规审核"]
    I -->|未知| X["HTTP 400"]
    S & C & M & A --> V["核对输入名和 Skill 注册状态"]
    V --> H{"缺少硬依赖？"}
    H -->|是| B["blocked = true · 列出缺项"]
    H -->|否| P["blocked = false · 列出可用技能与回退建议"]
    B & P --> L["写入 route_id 审计并返回判定"]
```

例如请求 `{"intent":"material","platform":"amazon","inputs":["draft"]}`，草稿已声明，缺的是可选素材库。按 [route()](backend/app/services/agent_router.py#L107-L161) 计算，返回节选为 `{"agent":"material_matching","missing_hard":[],"missing_soft":["materials"],"blocked":false,"confidence":0.85}`。去掉 `draft` 才会硬阻断。`0.85 = 0.94 − 0.09` 是规则分，不是模型概率；`blocked` 取决于硬缺项，不是看分数是否低于 0.75。

**路由只返回建议，不校验草稿正文，也不执行技能。** 实际任务由 `POST /api/tasks` 创建，调用 `POST /api/tasks/{task_id}/run` 后按下图运行。节点可调用的工具由服务端注入，MCP 授权另行校验。[路由接口](backend/app/main.py#L2864-L2869) · [技能注册表](backend/app/skills/registry.py) · [工具执行器](backend/app/services/tool_runner.py)

## 工作流

```mermaid
flowchart TD
    A["选品洞察 → OpportunityCard"] --> B{"G1 · 选哪个商品？"}
    B -->|放行| C["产品方案与成本 → ProductBrief"]
    C --> D{"G2 · 规格与价格是否确认？"}
    D -->|放行| E["生成 ListingDraft，执行 Lint 与证据校验"]
    E -->|通过| M["素材子图：拆需求 → 匹配 → 汇总"]
    E -->|Lint 错误| Fail["停止本轮执行"]
    M -->|子图异常| Fail
    M -->|匹配或占位| F{"G3 · 逐项确认素材"}
    F -->|放行| G["合规审核 → 版本化报告"]
    G --> H{"G4 · 当前稿能否放行？"}
    H -->|放行| Z["finalize → COMPLETED"]
    Z -.->|另行请求且 can_export 为真| Out["导出上架包"]
    B & D & F & H -->|REJECT| Stop["REJECTED · 结束任务"]
```

四个菱形是固定的人工关卡。选品角色负责机会卡和产品方案两个节点，素材匹配封装为一个子图；加上 Listing、合规、四个 Gate 和 `finalize`，父图共 10 个节点。节点传递的是 [ListingTaskState](backend/app/graph/state.py) 中的商品、方案、草稿、匹配结果和版本等结构化字段，而不是完整聊天历史。

## 断点与审批

**实际实现了并发调度吗？没有。** 一次请求同步推进到下一个人工关卡或结束。父图按边串行，主图、场景、规格、细节四个素材需求也依次匹配。服务实例的 `RLock` 还会串行化该实例内的图操作。多实例可以接收不同请求，但既没有 Worker 队列，也没有把四个需求并发派出去。[服务锁](backend/app/graph/service.py#L30-L51) · [逐项匹配](backend/app/skills/material/matching.py) · [任务锁](backend/app/locks.py)

### 状态流转：驳回和改稿是两条路

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> RUNNING: 首次启动
    RUNNING --> WAITING_GATE: 遇到人工关卡
    WAITING_GATE --> RUNNING: 校验通过并恢复
    WAITING_GATE --> REJECTED: REJECT
    REJECTED --> [*]
    RUNNING --> FAILED: Listing 校验失败或素材子图异常
    RUNNING --> COMPLETED: G4 放行后收尾
    WAITING_GATE --> REVIEW_STALE: 已有草稿被编辑
    COMPLETED --> REVIEW_STALE: 放行后编辑
    REVIEW_STALE --> WAITING_GATE: 原本等待 G3，回到 G3
    REVIEW_STALE --> RUNNING: 从已完成的前置步骤后重审
```

以饮水机容量从 2 L 改成 3 L 为例：编辑使 `content_revision` 递增，旧报告变为 `STALE`，即便之前已完成也不能沿用旧放行结果。`re-review` 检查 G3：已确认就从 G3 **之后**重跑合规；仍在等 G3 就回到该关；否则需先通过文案校验，再从 Listing 节点之后重新匹配素材。`REJECT` 则结束任务，不会自动退回上一步。版本校验能证明审的是哪一稿，不能证明 3 L 这个事实正确。[重审与导出判定](backend/app/graph/service.py#L145-L193) · [改稿回归测试](backend/tests/test_api.py#L477-L537)

### 人工审批时序：隔天如何从 G2 继续

```mermaid
sequenceDiagram
    actor U as 运营
    participant API as FastAPI
    participant G as 工作流与 LangGraph
    participant DB as 业务 SQLite
    participant CP as SQLite Checkpoint
    G->>DB: 写 G2 WAITING，按事件键记录等待
    G->>CP: interrupt 挂起，按 thread_id 保存执行位置和状态
    G-->>API: 本轮调用返回
    API-->>U: 等待方案确认，结束 HTTP 请求
    U->>API: POST /api/tasks/{task_id}/gates/G2/resume
    API->>API: 校验身份和角色，获取任务锁
    API->>G: resume 传入 APPROVE 和 brief_id
    G->>DB: 查询当前等待关卡
    G->>CP: 按原 task_id 读取快照
    alt 关卡或方案 ID 不匹配
        G-->>API: 拒绝恢复
        API-->>U: 409，刷新任务
    else 校验通过且成功占用幂等键
        G->>G: Command 恢复，从 G2 节点开头重跑
        G->>DB: 更新审批决定，按事件键记录恢复
        G->>CP: 继续生成文案与匹配素材，保存新进度
        G-->>API: 返回最新状态
        API-->>U: 正常路径等待 G3
    end
```

| 工程问题 | 当前实现与限制 |
|---|---|
| 断点存什么？ | `SqliteSaver` 使用 `data/checkpoints.db`，`thread_id = task_id`。`get_state()` 读取 `values` 和 `next`；业务库另存任务、关卡和事件。重复 `/run` 发现已有快照便返回状态，不等于重试失败节点。等待人工不占着 HTTP 连接。 |
| 如何防重复审批？ | 同一任务先互斥，抢不到锁返回 409；已离开 G2 的顺序重复也返回 409。还在等待时，按任务、关卡、动作、排序后的 `payload.payload` 摘要占用幂等键；G4 再加内容版本。键已存在就返回状态。Gate 重跑用 `upsert_gate` 和 `record_event_once`，不在暂停点发起外部写操作。 |
| 崩溃能否自动恢复？ | `invoke` 抛异常会释放预占键；进程突然退出则可能留下键或半完成的审批。业务库与断点库不在同一事务内，不能保证任意崩溃后自动续跑或外部操作恰好一次。 |
| 超时怎么处理？ | 默认 LLM 请求 90 秒，仅空内容且因长度截断时扩大预算再试一次；MCP 20 秒，仅会话失效重建后再试一次。向量和精排各 8 秒，部分请求错误进入 30 秒冷却；向量失败改用词频余弦，精排失败保留融合顺序。没有节点级统一重试。 |

[恢复与幂等键](backend/app/graph/service.py#L100-L143) · [Gate 校验与事件](backend/app/graph/gates.py) · [重复审批测试](backend/tests/test_api.py#L449) · [MCP 会话测试](backend/tests/test_mcp_session.py) · [超时配置](backend/app/config.py)

**还有哪些边界？** G2 比对 `brief_id` 而非编辑版本；G3 逐项确认未绑定文案版本；G4 仅 `APPROVE` 要求当前审核无未解决的 ERROR，`IGNORE` 和 `MODIFY` 的放行条件不同。选品、方案、合规节点到下一关是无条件边，异常后仍可能显示等待审批。上图只展示主要路径，不表示所有异常都会自动停止。

<details>
<summary><strong>继续看七个业务问题：从选品、改稿到工具误召回（含源码与测试）</strong></summary>

<details>
<summary><strong>01　任务怎么拆？</strong>　我把生成、检索和审核拆开，让每一步都能单独检查。</summary>

选品阶段会给出多个候选，运营选定其中一个，产品方案节点才知道该围绕哪个商品工作。到了 G1，后端会核对提交的 `opportunity_id` 是否属于本轮候选。即使前端传来了一个真实存在的旧 ID，也不能直接通过。

我用 **LangGraph** 的节点表示工序，用条件边决定继续还是结束。父图用 `ListingTaskState` 传递跨步骤需要的结果，例如选中的商品、当前审核状态和内容版本。素材召回的候选列表、重试次数留在子流程里，后续节点不用翻整段对话来猜上一步选了什么。

[工作流连线](backend/app/graph/parent_graph.py) · [共享状态字段](backend/app/graph/state.py) · [审批入参校验](backend/app/graph/gates.py)

</details>

<details>
<summary><strong>02　人工隔天才审批怎么办？</strong>　我保存任务进度，等人确认后从暂停处继续。</summary>

产品方案做好后，流程走到 G2，调用 `interrupt()` 等待确认。我把任务 ID 当作 `thread_id`，用 SQLite 的 `SqliteSaver` 保存检查点。运营回来点通过时，后端先检查任务在等哪一关、提交的方案 ID 对不对，再用 `Command(resume=...)` 把决定交回工作流。

**如果连续点两次通过呢？** 顺序重复会被 `waiting` 校验拒绝（409），并发会被任务锁拒绝（409）。恢复流程还会用任务、关卡、动作和提交内容摘要组成幂等键，G4 额外带上内容版本；这个键是崩溃恢复/极端并发的兜底，键已占用时返回当前状态，避免再推进一次。

这里有个容易忽略的细节。恢复时会从暂停节点的开头重跑，所以我把这个节点里的操作限制在只读校验和幂等写入，避免重复触发外部操作。

[保存与恢复](backend/app/graph/service.py) · [暂停节点](backend/app/graph/gates.py) · [重复审批测试](backend/tests/test_api.py#L449)

</details>

<details>
<summary><strong>03　文案怎么配到正确的图？</strong>　我先找候选，再排序，最后让人逐项确认。</summary>

比如要找“方便拆洗”的图片，素材标签可能写着“可拆卸水箱”。关键词检索适合匹配型号和明确标签，语义检索可以补充不同说法。我把素材匹配做成子图，分别处理需求、检索和排序。

两路结果可以按归一化分数加权，也可以用 **RRF** 按名次融合。前者可以调节两路分数的影响，后者适合两边分数不好直接比较的情况。向量和精排是可选能力，外部服务不可用时保留词法检索路径。

**排第一的图能直接用吗？** G3 会核对当前素材任务和每个需求的审核记录。只要还有一项没确认合格，就不能通过。检索负责缩小选择范围，审核负责决定能不能用。

[素材子图](backend/app/skills/material/subgraph.py) · [召回、融合与精排](backend/app/services/retrieval/local.py) · [检索测试](backend/tests/test_retrieval_upgrade.py)

</details>

<details>
<summary><strong>04　审核通过后又改了容量怎么办？</strong>　我把审核报告和文案版本绑在一起。</summary>

假设第 1 版写的是 2 L，审核通过后，运营把文案改成 3 L。第 1 版的报告只能说明当时审核过 2 L 那份文案。系统会把旧审核标记为 `STALE`，新版本需要重新审核。

在最终放行的 G4，后端会检查审核报告的 `content_revision` 与当前内容是否一致。如果有人还开着旧页面，提交了旧版本号，后端也会拒绝。这个检查放在恢复工作流之前，直接请求接口也要经过它。

**这能证明 3 L 是真的吗？** 版本校验只能保证审的是当前稿。容量是否准确，还需要回到商品规格等原始证据核实。

[版本校验](backend/app/graph/gates.py) · [改稿后重审测试](backend/tests/test_api.py#L477) · [已批准后再修改](backend/tests/test_api.py#L537)

</details>

<details>
<summary><strong>05　Agent 怎么选工具？</strong>　我把查找工具、模型选择和实际执行分开处理。</summary>

以“帮我看看 Shopee 上有哪些宠物饮水机”为例，工具目录里的目标是商品搜索。MCP 客户端把授权目录整理成名称、用途、输入结构、所属业务域和权限等字段。发现工具时优先查询平台，搜索服务不可用时可以用本地元数据匹配。

工具执行器拿到的是本次允许使用的工具集合。模型根据目标和上一步结果给出结构化决定。选了不存在的工具、返回无法解析的 JSON 或主动结束时，就不再调用。默认最多走两步，避免模型不断尝试。

**失败要不要重试？** MCP 会话过期时，客户端清掉旧会话，重新初始化并重试一次。其他错误交给调用方处理。我会先查任务事件中的 `TOOL_DECISION` 和 `TOOL_CALL`，区分选错工具、没有执行和调用失败。

[MCP 客户端](backend/app/services/mcp_client.py) · [工具执行器](backend/app/services/tool_runner.py) · [停止条件测试](backend/tests/test_tool_runner.py)

</details>

<details>
<summary><strong>06　为什么召回率 100% 还会出错？</strong>　我把应该命中和应该返回空结果的请求分开测。</summary>

在一次 MCP 工具检索评测里，我用了两类输入。

| 输入 | 期望 | 当次结果 |
|---|---|---|
| 帮我找一款宠物饮水机，看看 Shopee 上有什么货 | 前五项中包含 `product_search` | 41 条正向样本的平均 Recall@5 为 100% |
| 公司年会在哪里办 | 不应返回任何工具 | 5 条负向样本全部误召回 |

当时工具库只有 13 个，正向题很容易拿高分。排查发现，语义召回最低分设为 0.2 时，无关问题也会进入结果。这里测到的是**返回了不相关的工具**，没有据此认定工具被执行。调整阈值后需要同时复测两组，检查减少误召回时有没有漏掉该找的工具。

**换成素材检索，我怎么判断改动能不能保留？** 我用另一套 216 份素材、120 条查询的离线数据做对照。词法基线 Recall@5 为 0.95，门槛为 0.93，同时检查各项指标相对基线的下降幅度。两套数据分别评估工具和素材，不能混用。

[工具样本](backend/app/eval/tool_search_qrels.json) · [判定逻辑](backend/app/eval/tool_search_eval.py) · [素材基线](backend/app/eval/retrieval_baseline.json) · [完整评测记录](docs/18_评测框架.md)

</details>

<details>
<summary><strong>07　如果运营总在改文案，我怎么查？</strong>　从改动的那个字段往回找。</summary>

假设运营把“3 L”改回“2 L”。我会先查产品方案里的容量，再对照文案、检索证据和审核报告。如果产品方案就错了，修正上游数据。如果方案正确但文案写错，补一条要求数值与来源一致的检查。如果改稿后仍可沿用旧报告，就查版本校验。

系统可以导出内容改版（REVISION，当前未区分自动生成/自动改写/人工编辑）、失败任务和未处理审核问题。它们是待复核的候选，改版也可能只是风格偏好。复核后再把有明确预期的案例放进回归集。

[节点事件](backend/app/graph/nodes.py) · [运行统计与样本导出](backend/app/eval/online.py) · [监控测试](backend/tests/test_online_eval.py)

</details>

</details>

## 素材知识库与 RAG

**一张图就是一个检索单元。** 运营要确认的是完整素材，而不是某段文字。系统用文字描述定位图片或视频，再用 `material_id` 找回原件。它不读像素，也不把一张图拆成多个文本块。这里的 RAG 用于给 Listing 配图；[Amazon 政策与 SOP 检索](backend/app/amazon/knowledge.py) 是另一套知识源。

```mermaid
flowchart TB
    subgraph Assets["素材登记与更新"]
        File["图片或视频原件"] --> FS["本地对象目录"]
        FS -->|object_key| DB[("SQLite · material_asset")]
        Meta["商品 ID、类型、标签、尺寸"] --> DB
        Pipe["资产化流程：整理卖点与标签"] -->|更新标签和状态| DB
    end
    subgraph Search["每个视觉需求独立检索"]
        Draft["Listing 草稿与产品方案"] --> Q["拆出四个需求，分别拼查询词"]
        DB --> Filter["按 product_id 选候选，拼接素材文本"]
        Filter --> BM["BM25"]
        Filter --> Dense["词频余弦或可选向量"]
        Q --> BM
        Q --> Dense
        BM & Dense --> Fuse["加权融合或按排名融合"]
        Fuse --> RR["可选模型精排，再返回最多 20 条"]
        RR --> Skill["类型加权、标签去重、MMR 选出最多 5 条"]
        Skill --> Check{"首项技能分 ≥ 0.75？"}
        Check -->|是| Match["MATCHED"]
        Check -->|否| Retry{"还有查询变体和尝试次数？"}
        Retry -->|有| Rewrite["只改当前需求的查询"]
        Rewrite --> BM & Dense
        Retry -->|无或选择占位| Placeholder["FALLBACK · SVG 占位图"]
    end
    Match & Placeholder --> Human["G3 · 逐项人工确认"]
```

### 知识库怎么建、怎么更新

1. **分开存原件和事实。** 原件放在 `data/objects/`，SQLite 用 `id` 标识素材，`object_key` 定位文件，`product_id` 关联商品，`asset_type` 和 `tags_json` 表达用途。候选商品页提供选品线索，不会自动变成已授权的图片库。这里没有独立的 SKU 级隔离，颜色和规格变体仍要核实。
2. **把标签变成可检索文本。** [资产化步骤](backend/app/services/media_pipeline/steps.py) 中 `BUILD_METADATA` 合并卖点，`INDEX_MATERIALS` 回写标签和状态；转写是模拟步骤，全文不进入检索。查询时 [material_text()](backend/app/services/retrieval/local.py#L45-L54) 拼接类型、对象路径和标签。比如白底图可通过 `IMAGE_WHITE_BG`、`白底图` 或 `white background` 被找到。
3. **更新不需要重建向量库。** [get_materials()](backend/app/graph/repository.py#L348-L350) 读全表，Python 在内存中过滤后即时算分。标签更新下次查询即可见；代价是读取量随全库增长。未传商品 ID 会搜索全库，且查询没有按 `index_status` 排除失效项。没有常驻向量索引、索引版本切换或自动下架机制。

### 饮水机主图怎么选

[需求分析](backend/app/skills/material/need_analysis.py#L25-L50) 把草稿拆为主图、场景、规格和细节。主图输入示意：

```json
{"need_id":"need_hero","excerpt":"宠物饮水机","query":"宠物饮水机 white background product photo front view","preferred_asset_types":["IMAGE_WHITE_BG"]}
```

| 环节 | 计算方式 | 为什么这样做 |
|---|---|---|
| 两路打分 | 英文按词、中文按相邻二字切分；BM25 看词频、稀有度和长度，另一路默认是 TF-Cosine。可换 256 维 Hashing 或 OpenAI 兼容语义向量 | 型号和明确标签适合词法匹配。Hashing 是离线词法对照，不会自动学到「去背图」等于「白底图」 |
| 融合与模型精排 | [默认配置](backend/app/config.py#L43-L70) 为 `0.7 × 余弦分 + 0.3 × BM25归一分`。可改用 RRF 或加权 RRF，平滑常数 60。可选精排按 `0.7 × 模型分 + 0.3 × 融合分` 调整候选顺序，保留原来的 `hit.score` | BM25 除以本轮最大正分，避免量纲压过余弦分；RRF 只比较排名。模型排序分不直接当作业务合格分 |
| 技能层选图 | 用 `0.65 × hit.score + 0.35 × 类型匹配分` 重新排序，按标签去重，再用 MMR 平衡相关性与多样性 | 融合分为 0.70 的白底图，类型完全匹配时得 0.805；类型分为 0 则只有 0.455。模型改序不保证最后当选 |
| 失败处理 | 低分或空结果时，只重试当前需求：先原查询，再用模型建议或固定变体，总计最多三次；仍失败则生成占位图 | 不重跑上游文案。占位图明确标为 `FALLBACK`，不能据此认定已找到真实商品图 |

**检索指标能说明配图质量吗？** 后端前五名和工作流交给人看的五张图可能不同。后者还经过类型重排、去重和重试。当前场景模板甚至含 `closet scene small apartment`，用于饮水机并不一定合适；只重放预先写好的查询测不到这个问题。

离线复跑中，词法加权在 120 条查询里命中 114 条，6 条漏召回都在找「去背图」。改用 Hashing 后，首位命中从 96 条增加到 102 条，但前五命中降至 113 条。选择方案前，必须先区分业务更在意「第一张就对」还是「候选里别漏」。[看评测集、手算示例和失败分析](#检索评测可复现)

[检索与精排实现](backend/app/services/retrieval/local.py) · [技能层重排](backend/app/skills/material/rerank.py#L64-L78) · [单需求重试](backend/app/skills/material/tools.py#L118-L198) · [检索测试](backend/tests/test_retrieval_upgrade.py) · [怎么评测](#检索评测可复现)

### 下一步开发计划

| 问题 | 下一步怎么验证 |
|---|---|
| 工具容易误召回 | 扩充无关、歧义和近似工具样本，在同一工具目录上比较阈值，同时记录正向召回和负向空结果率 |
| 审核后改稿 | 增加不同单位、同值换算和来源冲突的样例，分别检查字段事实和审核版本 |
| 自动化是否真的省时 | 按节点记录模型用量、等待时间与人工修改，比较每份合格上架包的耗时和成本 |

以上为后续计划。[当前实现与限制](#已完成--未完成) · [Mock 与 Live 切换](#mock--live-切换)

## 演示视频

3 分 12 秒实录（非幻灯片），按真实点击顺序走完：选品采集 → 任务素材 → Amazon 上架（A/B 生成 + 上架包导出）→ Agent 编排（Intent 路由 / Skill 绑定 / Tool Discovery）→ MCP 中台 Token 与工具授权。

<a href="https://mhao1998.github.io/qingyi/demo/qingyi-demo.mp4"><img src="https://mhao1998.github.io/qingyi/demo/poster.jpg" alt="qingyi 演示视频封面，点击播放" width="880"></a>

▶ **[在线观看完整演示（3 分 12 秒）](https://mhao1998.github.io/qingyi/demo/qingyi-demo.mp4)** · 支持拖动进度条，建议全屏观看

## 交付物对照

| 交付要求 | 位置 |
|---|---|
| 源代码：前后端、数据库初始化/迁移、必要配置 | `backend/`（FastAPI）、`frontend/`（React）、`mcp-platform/`（Spring Boot）、`mcp-platform/admin-web/`（Vue）；建表 `backend/app/schema.sql`、`mcp-platform/docs/mysql-init.sql`；配置示例 `backend/.env.example`、`.env.example`、`mcp-platform/deploy/.env.example` |
| README：操作步骤 / 环境变量 / 选型取舍 / 已完成未完成 / Mock-Live | 见下方「3 分钟跑起来」「环境变量」「技术选型与取舍」「已完成 / 未完成」「Mock / Live 切换」 |
| 架构说明（≤2 页，含 AI 参与与人工检查） | [docs/13_系统架构说明.md](docs/13_系统架构说明.md) |
| Demo 视频（3 分 12 秒，浏览器实际交互） | 在线播放见上方「演示视频」；另有 5–7 分钟版分镜脚本：[docs/17_Demo视频脚本.md](docs/17_Demo视频脚本.md)（与实际 3:12 成片不完全一致） |

## 3 分钟跑起来

前置只需要 Docker Desktop（不用在本机装 Python / Node / JDK / MySQL）。

```powershell
docker compose up -d --build     # 前端 + 业务网关 + 后端 ×2 + MCP 中台 + MySQL + Redis
```

| 入口 | 地址 | 账号 |
|---|---|---|
| 运营工作台 | http://127.0.0.1:5173 | admin / qingyi123 |
| MCP 治理管理台 | http://127.0.0.1:8190 | demo-admin / admin123 |
| 业务网关（前端与 MCP 的统一入口） | http://127.0.0.1:8020 | — |

- 首次启动自动建表，并导入演示数据：任务、候选池、素材、社区 Prompt/Resource/API、Tool 治理样本
- 业务数据落在宿主机 `./data`，重建容器不丢；`docker compose down` 不删数据（加 `-v` 才删）
- 本机已有开发工具链时，也可以走 [本地脚本模式](#方式一本地脚本推荐开发用)（Python 3.11 / Node 18+ / JDK17 / MySQL 8）

## 打开后先看这四屏

| | |
|---|---|
| ![任务详情与 Gate](./docs/screenshots/task_detail_tabs.png) | ![选品采集池](./docs/screenshots/selection_sites.png) |
| ![Amazon 上架包](./docs/screenshots/amazon_listing.png) | ![MCP 工具目录](./docs/screenshots/mcp_tools.png) |

## MCP 中台管理台

上一组是运营工作台；工具侧的鉴权、配置与审计在独立管理台里，随 `mcp-platform` 容器一起启动（http://127.0.0.1:8190 ，`demo-admin / admin123`）。

| | |
|---|---|
| ![概览：治理状态与最近调用](./docs/screenshots/mcp_admin_dashboard.png) | ![Token 与能力选择：角色与域 scope](./docs/screenshots/mcp_admin_tokens.png) |
| ![Tool 治理：相似度召回 + 规则判定](./docs/screenshots/mcp_admin_governance.png) | ![调用审计：入参、结果、状态与耗时](./docs/screenshots/mcp_admin_audit.png) |

- **概览**：用户 / 角色 / 有效 Token / 启用请求 / 动态工具 / 今日调用六个指标，下方是最近 100 条调用。
- **Token 与能力选择**：每个 Token 单独勾选可访问的 Tool / Prompt / Resource，并绑定域 scope（catalog / sourcing / compliance / market / platform）。
- **Tool 治理**：定时扫描工具快照，向量相似度召回 + 规则判定；本机用 `embedding:openai` 扫描时，`product_search` 与 `product_search_v2` 相似度 0.9238 被判为疑似重复（非预置数据，默认 `hashing` 结果不同）；合并与下线仍由人工确认。
- **调用审计**：每次 Tool / Prompt / Resource 调用的入参、返回摘要、状态与耗时，可按名称、类型、用户检索。
- **Agent 管理**：按「业务流程 / 公共能力 / 达人营销」列出项目内全部 Agent，逐个查看当前执行规则、技能与依赖、关联 API；可配置模型来源（跟随项目默认 / 该 Agent 独立上游配置）、是否允许模型辅助、业务指令（≤1200 字），带配置版本号防并发覆盖。达人营销 Agent 还可查看商品特征规则、匹配权重与邀约模板。

## 核心能力

1. **业务主线 + 4 个 Gate**：选品洞察 → 产品方案/成本 → Listing 创作 → 素材匹配 → 合规审核 → 上架包导出；G1–G4 人工放行，任务中断可从 checkpoint 恢复；顺序重复提交由 waiting 校验拒绝（409），并发由任务锁拒绝，Gate 写库按幂等键兜底。
2. **素材匹配 RAG 子图**：BM25 + 稠密向量 + 精排三段可替换（`none` / `hashing` / OpenAI 兼容 embedding / DashScope rerank）；扩展评测集 216 素材 / 120 query 上词法基线 Recall@5 0.95，`embedding+gte-rerank` 历史记录为 1.0 / NDCG@5 0.9788（纯 embedding 0.9732 无落盘产物）。
3. **MCP 工具中台四层治理**：业务域隔离（`/mcp/{domain}`）→ Token/角色/域 scope → `search_tools` 混合检索 + 渐进式披露 → 离线定时去重治理；带审计与结果截断，请求配置通道另有共享限流。
4. **工程化交付**：Docker Compose 七服务；业务侧双实例 + nginx 网关轮询，MCP 侧粘滞网关支持多实例；GitHub Actions 跑后端单测、前端 typecheck/test/build、检索门禁与 MCP 打包，Smoke 流水线跑 API/UI 冒烟。
5. **达人营销工作台**：`/creators`（CreatorFlow）串联商品理解 → 达人匹配 → 达人分析 → 智能建联 4 个达人 Agent，当前为模拟数据与确定性规则，邀约草稿人工批准后才记录为模拟发送。

## 技术亮点

1. **Agent 编排与可靠性**：LangGraph 父图承载 4 个业务 Agent + 4 个 Gate，素材匹配是独立子图；Gate 中断后按 `thread_id` 从 Checkpoint 恢复；顺序重复提交由 waiting 校验拒绝（409），并发由任务锁拒绝，幂等键兜底；任务级并发锁支持单机内存与多实例 Redis 两种后端。
2. **版本化 Agent 配置（乐观锁）**：每条 Agent 策略带 `revision`，保存时比对版本后在 `BEGIN IMMEDIATE` 事务内写入新版本，冲突返回 409；配置变更即生成新版本，旧版本产出的草稿审批时被拒绝。
3. **模型路由与降级**：按 Agent 维度独立配置 `model_<profile>` → 项目默认 `model` → 环境配置逐级回退，上游元数据缓存约 30 秒。聊天模型的 Mock 开关不等于全系统断网；向量、精排和 MCP 有各自的配置。
4. **AI 与确定性规则的边界**：模型只做建议与工具选择，评分、排序、合规判定、Gate 审批全部由规则和服务端执行；单个 Agent 可在管理台关闭模型辅助，立即退回纯规则路径。
5. **内网鉴权与密钥保护**：管理台调业务配置接口只走 `X-Internal-Token`（常量时间比较，未配置令牌返回 503）；上游 API 密钥加密存储、仅回显掩码，修改服务地址却未重新填写密钥直接 400。
6. **可替换检索 + 可复现评测**：Python 素材检索和 Java `search_tools` 采用相似的分层设计，但候选过滤和精排实现不同。素材检索的五项指标、参数扫描、回归门槛、MTEB 导出可离线复现，`search_tools` 评测需 MCP 中台在运行。


## Agent 工程体系

这一节按五个问题组织：工序怎么拆、任务怎么编排、失败怎么沉淀、效果怎么评、运行怎么看清。每项都区分「设计目标 / 当前落地 / 边界」，详细契约、源码位置与实验记录见 [docs/19](docs/19_Agent工序拆解与契约设计.md) 至 [docs/24](docs/24_Agent可观测性与成本治理.md) 的对应章节。

| 能力 | 设计目标 | 当前落地 | 边界 |
|---|---|---|---|
| 工序原子化 | 把采集到稽核拆成有输入输出契约、工具白名单和失败兜底的原子任务 | 4 个业务 Agent + 4 个 Gate；Pydantic 契约；单 need 重试/兜底；规则与证据校验 | 采集/解析仍是脚本；供应商打样、在售复盘未编排；pre-gate 节点失败仍会进入后续 Gate |
| 多 Agent 编排 | 任务派单、并发调度、断点续跑、超时重试、HITL 插入与回流 | LangGraph 父图/素材子图；SQLite Checkpoint；`interrupt`/`Command(resume)`；任务锁；Gate 校验与幂等 | 无队列/Worker、无并发派单、无节点级超时；G2/G3 版本绑定不完整 |
| 失败迭代 | 从 Trace/人工改版沉淀失败模式，生成规则/Prompt 补丁并回归 | 节点/工具/审核事件；bad case JSON/CSV；评测落库；Agent 配置版本 | 自动分类/聚类/补丁/Prompt 版本/审批/灰度/回滚未实现；`REVISION` 未区分人工 |
| 评测门禁 | 评测集、离线评估、灰度对比、上线门禁 | 216/120 素材、25 场景、46 工具 qrels、20 RAGAS；五指标、参数扫描、基线、CI 门禁 | 只拦检索；无灰度；4/9 类、单标签；生产 `IMAGE_SPEC` 未覆盖 |
| 可观测性 | 链路追踪、Token/成本、告警、效果看板 | `request_id`、JSON 日志、进程指标、`run_event`、MCP 审计、`/online` | 无统一 trace；无全链路 Token/成本/告警；自动化率未实现 |

### 1. 工序原子化：契约、工具与兜底

先把六道数据生产工序说清楚。**不是把六步都交给模型**：采集/解析用确定性脚本，切片/标注是数据准备，质检/稽核由规则、Agent 建议和人工 Gate 共同完成。

| 工序 | 谁执行 | 输入 → 输出 | 校验 / 兜底 | 现状 |
|---|---|---|---|---|
| 采集 | 确定性脚本 `collect_suning_pet.py`、`collect_priceza.py` | 公开页 → 候选 JSONL/CSV | 价格区间、关键词、类目/品牌、按 id 去重 | 脚本，不是 Agent；小样本 |
| 解析 | 脚本 + `candidate_bridge` | 原始页 → 标题/价格/店铺/类目 | 字段清洗、类目映射、来源/时间 | 已实现 |
| 切片 | 素材级：一条素材 = 一篇检索文档 | `asset_type + object_key + tags` → 文档 | 不切子块；规则一条一 chunk | 已实现；无多模态 |
| 标注 | 规则/脚本标签 + 人工 G3 | 素材/Listing → tags、need、review | 类型加权、0.75 阈值、去重/MMR、人工确认 | 规则/人工；无模型标注 |
| 质检 | 规则 + Pydantic + Lint + 证据 | 草稿/素材/报告 → 问题/通过/失败 | 字段校验、规格一致、Claim 证据、G4 版本 | 已实现；IP/语义为规则模拟 |
| 稽核 | 合规审核 Agent + G3/G4 | 规则/证据/素材 → ReviewIssue/报告/审批 | 规则/证据/版本/人工 Gate | 已实现；不是独立自动稽核 |

真正交给 Agent 的原子产物与契约：

| 原子产物 | 输入 → 输出 | 校验 / 兜底 | 位置 |
|---|---|---|---|
| `OpportunityCard` | 候选/竞品/评论 → 机会卡 | Pydantic；`evidence_ids` 至少 1 个；候选任务评分为固定值 | `graph/nodes.py`、`domain/schemas.py` |
| `ProductBrief` | 机会 + 商品事实 + 报价 → 方案 | `ensure_ready_for_listing()` 六字段；`break_even <= target_price`；G2 校验 `brief_id` | `domain/schemas.py`、`graph/gates.py` |
| `ListingDraft` | Brief + 关键词 + 规则 → 草稿 | Lint/规格一致/证据；`LINT_FAILED` 直接结束 | `graph/nodes.py`、`skills/listing/*` |
| `MaterialNeed` / `MaterialMatch` | 草稿 + Brief → 4 个 need → Top5 候选 | 类型加权、0.75 阈值、最多 3 次总尝试、兜底图；G3 全 need `APPROVED` | `skills/material/*` |
| `ReviewIssue` / `compliance_report` 字典 | 草稿 + Brief + 规则 + 证据 + 图片 → 报告 | 规则/证据/版本；G4 `APPROVE` 校验 `content_revision` 与 OPEN ERROR | `skills/compliance/*`、`graph/gates.py` |

**工具与权限**：模型不能自由调用工具。`tool_runner` 只接受服务端显式注入的 `tools` 字典；MCP 侧再按 Token、角色、业务域 scope 收口；Gate 审批权限在 `GATE_ROLES`，G4 只允许 REVIEWER/ADMIN。

**失败兜底**：工具决策解析失败或工具名不在白名单时停止调用；文案 Lint 出错则停止本轮执行。机会卡和方案中有证据 ID 不代表证据已核实，仍需 G2 对照原始规格。[工序契约与失败处理](docs/19_Agent工序拆解与契约设计.md)

### 2. 多 Agent 编排与 HITL

选 LangGraph 是因为 `interrupt`、Checkpoint、条件边是原生能力；代价是 State 必须可序列化，恢复时 Gate 节点会从头重跑，所以节点写库必须幂等。父图 10 个节点、6 条条件边，素材匹配是唯一子图（3 个节点）；State 只放跨节点结果，Top20 召回与 attempts 留在子图，最终 `material_matches` 带最多 5 条 `candidates` 与 `rerank_score`。

| 要求 | 当前设计/实现 | 边界 |
|---|---|---|
| 任务派单 | `POST /api/tasks/{id}/run` 调 `ListingWorkflowService.start()`，同步执行到 Gate 或结束；`task_id` 即 `thread_id` | 没有任务队列/Worker/独立派单器 |
| 并发调度 | 父图按边串行；素材 4 个 need 串行；任务级内存/Redis 锁，拿不到返回 409 | 没有并发派单、need 并行、Worker 池 |
| 断点续跑 | `SqliteSaver` 存 `data/checkpoints.db`；`interrupt()` 挂起；`Command(resume)` 恢复；`purge()` 清线程 | 多实例共享 Checkpoint 未实现；子图不单独存 |
| 超时重试 | LLM 90s；MCP 20s + 会话失效重建一次；embedding/rerank 8s + 30s 冷却回退；素材最多 3 次总尝试 | 无节点级统一超时/退避/死信 |
| HITL | G1 选题、G2 方案、G3 素材、G4 内容；Gate 服务端校验；G4 报告版本 + `STALE`；驳回/改稿重审 | G2 只校验 `brief_id` 不校验 `version`；G3 不绑 `content_revision`；G4 `IGNORE/MODIFY` 可带 OPEN ERROR；pre-gate 失败仍进 Gate |
| 幂等 | 顺序重复由 waiting 校验拒绝（409）；并发由任务锁拒绝（409）；幂等键 = `task + gate + action + payload`，G4 加 revision 兜底 | 幂等键无 TTL；崩溃窗口可能卡住；Gate 恢复会短暂回到 WAITING |

HITL 的插入点是 4 个 Gate，回流靠 `content_revision` 与审核报告版本：改稿升版本，旧报告标 `STALE`，G4 校验不一致就拒绝。已知的版本保护缺口（G2/G3、G4 的 `IGNORE/MODIFY`、pre-gate 失败路由）已在文档中标出，不能把“有 Gate”说成“所有状态迁移都被版本锁死”。详见 [docs/20](docs/20_多Agent编排与人工审批机制.md)。

### 3. 失败迭代：从 Trace 到补丁的闭环

当前是**半自动闭环**：失败可见、样本可导出、检索改动可回归；自动分类/聚类/补丁生成还没有做。已实现的原语是 `run_event`（节点/Gate/工具事件）、`review_issue`、bad case JSON/CSV、`eval_case/eval_result`（`--persist` 可选）、Agent 业务指令版本与上游配置回滚。

| 阶段 | 已实现 | 待实现 |
|---|---|---|
| 发现 | 节点/工具/审核事件；bad case API；离线评测失败明细 | 自动错误分类 |
| 记录 | `task_id`/node/status/summary；`REVISION` 内容版本；CSV | 统一 `error_type`/`trace_id`；人工编辑计数 |
| 归因 | 人工读事件与评测 `missing`；6 条去背图案例 | 自动聚类/相似案例 |
| 生成 | 人工改 Agent 指令；同义词表尚未上线 | 自动规则/Prompt 补丁 |
| 验证 | 固定评测集 + `--gate`；内存消融 | 自动回归/审批/灰度/回滚 |

目标闭环如下。当前已实现的是 A 的原料（Trace/事件/人工改版）和 E 的检索回归；B/C/D/F/G/H/I 仍是设计或人工环节，D 现在由人维护，不是自动生成。

```mermaid
flowchart LR
    A["Trace / 事件 / 人工改版"] --> B["特征提取：节点 / 错误类型 / query"]
    B --> C["失败分类与聚类"]
    C --> D["候选补丁：同义词 / 阈值 / Prompt / 规则"]
    D --> E["固定评测集离线回归"]
    E -->|通过| F["人工审批"]
    E -->|失败| C
    F --> G["灰度"]
    G --> H["上线门禁"]
    H --> I["合并 / 回滚"]
```

用「去背图」走一遍：评测失败 → 人工分类为词表缺失 + BM25 长度归一化 → 内存消融补同义词/查询改写 → 6 条回到第 1、Recall 0.95→1.0、NDCG 0.8781→0.9281 → 全量回归发现 hashing+补词表仍只有 0.9667 → 候选同义词表需人工确认、版本化、在保留集验证。当前没有自动补丁，也没有真正的 holdout；`REVISION` 是 `content_revision > 0` 的候选，不等于人工改写。详见 [docs/23](docs/23_Agent失败分析与持续迭代.md)。

### 4. 评测与门禁：离线评估、基线与 CI

| 层 | 数据 | 指标/判定 | 入口 | 门禁 |
|---|---|---|---|---|
| 素材检索 | 216 素材 / 120 query | Recall/Precision/NDCG/MRR/HitRate | `retrieval_eval --extended` | `--gate` + CI |
| 场景检索 | 25 条（五场景各 5） | 分场景通过率/负向拒答 | `--labeled` | 无 CI 门禁 |
| 工具检索 | 46 qrels（含 5 负向） | 五指标/负向 | `tool_search_eval` | 可选 `--min-recall`，需 MCP |
| 生成质量 | 20 条 RAGAS 案例 | Faithfulness/AnswerCorrectness | `ragas_eval` | 需 live，可选 `--min-faithfulness`，未接 CI |
| 任务级 | 单任务或已完成任务汇总 | 六项检查/通过率 | `/api/eval/task/{task_id}`、`/api/eval/tasks-overview` | 无 CI 门禁 |
| 线上 | 本地演示库 | 完成率/错误率/P95 | `/api/eval/online` | 无门禁 |

当前只有素材扩展集接入了 **CI 质量检查**。基线更新没有内置审批，`run_gate()` 只打印基线的 `config`，不强制校验配置一致性。是否阻止合并取决于仓库的分支保护；没有自动发布、灰度对比或成本门禁。

评测集边界同样要讲清楚：扩展集只覆盖 4/9 类素材、单标签、先按 `product_id` 过滤到 9 条；生产 `need_spec` 用 `IMAGE_SPEC`，扩展集用 `IMAGE_SIZE`，生产规格图需求没有被覆盖；24 条同义 query 属于 120 条评测集，不是 holdout。失败案例、参数扫描、门禁计算与纯 embedding 证据边界见下方「检索评测（可复现）」与 [docs/22](docs/22_RAG评测体系与实验分析.md)。

### 5. 可观测性与成本：当前能看到什么

| 维度 | 已实现 | 数据源/口径 | 边界 |
|---|---|---|---|
| 请求 | `X-Request-ID` + JSON 日志 | `observability.py`；路由模板 | 日志 `path` 不含真实 `task_id` |
| 节点 | `run_event` | `task_id`/node/event/status/summary | 无 `request_id`；`input_summary` 恒 NULL；子图无 STARTED/耗时 |
| 工具 | MCP 审计 | tool/status/duration/param summary | 无 `request_id`/`task_id`；窗口最多 5000 条 |
| 指标 | 进程 P50/P95；`/metrics` | 最近 500 条/路由；Prometheus 仅计数 | 无 P99/histogram；重启清零；多实例不聚合 |
| 看板 | `/online` | 调用量/错误率/P95/任务完成率/bad case | 本地演示；47 次中 46 次为工具评测 |
| Token/成本 | Amazon A/B 链路 | `payload_json` 的 usage | 主链路 usage 丢弃；无 `llm_usage`/价格表/单任务成本 |
| 告警 | 无 | — | 无阈值/通知/去重/落表 |

ID 关系是分层的：`request_id` 只关联 HTTP 日志，`run_event` 只有 `task_id`，MCP 审计只有用户/工具/时间/参数摘要，三者没有共同主键；所以现在不是“统一链路追踪”，只能按时间/用户/参数近似关联。Token 只在 Amazon A/B 链路记录，主链路 usage 被丢弃；单任务成本、预算、告警、自动化率/人工介入率/重试率都还没有实现。

改进设计已经写在 [docs/24](docs/24_Agent可观测性与成本治理.md)：新增 `llm_usage` 表（`request_id/task_id/node/profile/model/prompt_version/tokens/cost`）、给 `run_event` 补 `trace_id/error_type`、让 MCP 审计落 `request_id/task_id`、再补告警规则与成本看板。本机 2026-12-29 的只读快照（183 任务、完成率 89.62%、MCP 7 天 47 次/0% 错误/P95 2214ms）见下方「线上监控与 bad case 回流」；它是本地演示数据，不是生产监控。

五项能力里，工序契约主链和检索评测门禁有代码、测试与实验证据；编排、失败迭代、可观测性是部分实现；自动迭代、灰度、成本与告警等仍是设计。详细证据和限制见 [docs/19](docs/19_Agent工序拆解与契约设计.md) 至 [docs/24](docs/24_Agent可观测性与成本治理.md) 的对应章节。

## 达人营销（CreatorFlow）

入口：运营工作台侧栏「达人营销」（http://127.0.0.1:5173/creators），从选品页带入当前商品，也可直接填商品名称、品类与目标市场。

| 环节 | Agent | 说明 |
|---|---|---|
| 商品理解 | 商品理解 Agent | 按配置的关键词规则从标题提取卖点特征，给出目标人群推测 |
| 达人匹配 | 达人匹配 Agent | 基础分 + 品类 32 + 市场 15 + 视频形式 3 + 互动率 × 1.5 + 转化率 × 3 + 合作反馈，最高 100 分 |
| 达人分析 | 达人分析 Agent | 基于模拟达人目录、内容形式与目标市场给出表现估算、拍摄角度与市场提示 |
| 智能建联 | 智能建联 Agent | 用邀约模板生成英文草稿，绑定当前配置版本，人工审批通过后仅模拟发送 |

- 数据源为 32 位模拟达人的 `creator_catalog.json`，页面与运行结果均标注「模拟数据」，不代表真实投放或实时达人平台数据。
- 规则（权重、特征关键词、邀约模板）由 MCP 管理台「Agent 管理」版本化配置，修改后生成新版本，旧草稿的审批会被拒绝；配置接口 `GET|PUT /api/mcp/creator-config` 仅内网可调。
- 各环节可单独开关模型辅助，模型建议只作为参考展示，评分、排序与审批仍由确定性规则和服务端控制。

## 检索评测（可复现）

**给定商品和查询，正确素材能否进入前五，排在第几？** 这是本节的评测目标。固定语料直接传给 `LocalHybridBackend.search()`，不跑需求生成、技能层重排、占位或人工审批。所以 Recall@5 为 95% 不代表 95% 的图片能直接上架。

| 想验证什么 | 用哪套数据 | 看什么 |
|---|---|---|
| 本地演示是否仍能检索 | [工作台评测页](frontend/src/pages/EvalPage.tsx#L122-L129) → [summary](backend/app/eval/summary.py#L44) → `evaluate()`，20 条查询配当前 SQLite 素材 | 结果会随本地库变化，不是下面的 CI 数字 |
| 算法改动是否退化 | `--extended`，固定 [216 条语料](backend/app/eval/retrieval_corpus_ext.json) 与 [120 条查询](backend/app/eval/retrieval_cases_ext.json) | 五项指标逐条计算后取平均，与版本化基线比 |
| 同义词、边界和无关请求怎么办 | `--labeled`，[25 条场景样本](backend/app/eval/retrieval_cases_labeled.json) | 正向要求期望 ID 全命中，负向要求最高分小于 0.1；包含扩展集旧错题，不能当独立盲测 |

[生成脚本](backend/scripts/build_retrieval_eval_set.py#L118-L163) 用公开候选标题和轮换属性构造素材元数据，按查询目标类型反查 `expected_ids`。例如 `sn_12094089939` 的「米白PP 树脂宠物卫生 去背图」标为 `ext_sn_12094089939_image_white_bg`。这是规则生成的相关性标签，不是对 216 张真实图片做过人工验收。**复跑只读现成数据，不需要执行生成脚本。**

```powershell
cd backend
py -3.11 -m app.eval.retrieval_eval --extended                    # 词法 / hashing 对比
py -3.11 -m app.eval.retrieval_eval --extended --sweep            # top_k × dense_weight 参数扫描，输出 CSV
py -3.11 -m app.eval.retrieval_eval --extended --gate             # 与基线比，超容差或低于红线退出码 1
py -3.11 -m app.eval.retrieval_eval --extended --export-mteb data/logs/mteb
py -3.11 -m app.eval.retrieval_eval --labeled                    # 25 条场景样本，不写业务库
```

<details>
<summary>可选：保存场景结果，或单独评工具与生成（后两项可能产生外部费用）</summary>

```powershell
# 在 backend 目录执行；先确认依赖、模型配置和费用
py -3.11 -m app.eval.retrieval_eval --labeled --persist
py -3.11 -m app.eval.tool_search_eval --top-k 5
py -3.11 -m app.eval.ragas_eval
```

工具评测只查 `search_tools` 的候选，不执行被召回的业务工具。生成评测让模型判断已保存的回答是否有上下文支持、是否符合参考答案。中台初始化失败或裁判不可用时对应脚本可能 `SKIP` 并退出 0；跳过不是通过。MTEB 命令只导出语料、查询和相关性映射，没有执行公共基准。

</details>

**评测集**：24 个真实候选 × 9 类素材 = 216 条；120 条 query（每商品 5 条，24 条英文，24 条刻意避开标签词的同义改写）；每条 query 1 个期望素材 ID。检索前按 `product_id` 过滤到 9 条候选，所以它评的是「同一商品内素材类型是否排对」，不是跨商品全局检索。这是扩展评测集口径；生产 fixture 是 6 类（含 `IMAGE_SPEC`），与扩展集的 `IMAGE_SIZE` 未对齐。

| 配置（120 query，Top-5） | Recall@5 | Precision@5 | NDCG@5 | MRR | HitRate@5 |
|---|---|---|---|---|---|
| 词法 weighted（无 Key） | 0.9500 | 0.1900 | 0.8781 | 0.8542 | 0.9500 |
| 词法 rrf | 0.9500 | 0.1900 | 0.8781 | 0.8542 | 0.9500 |
| 词法 wrrf | 0.9500 | 0.1900 | 0.8166 | 0.7708 | 0.9500 |
| hashing 256 维 | 0.9417 | 0.1883 | 0.8987 | 0.8843 | 0.9417 |
| DashScope embedding（历史记录，无落盘产物） | 1.0000 | — | 0.9732 | 0.9639 | — |
| embedding + gte-rerank（历史记录） | 1.0000 | — | 0.9788 | 0.9715 | — |

### 怎样读这五个数

假设返回 `[A, B, C, D, E]`，只有 C 相关。按 [score_ranking](backend/app/eval/retrieval_eval.py#L50-L79)，这一条对五项均值的贡献如下：

| 指标 | 计算 | 业务含义 |
|---|---|---|
| Recall@5 召回率 | 命中 1 / 应找 1 = 1 | 有没有漏掉需要的图 |
| Precision@5 精确率 | 命中 1 / 实际返回 5 = 0.2 | 候选中有多少相关；若只返回三条且命中，则为 1/3 |
| NDCG@5 归一化折损累计增益 | 第 3 名贡献 `1/log₂(3+1)`，理想值为 1，结果 0.5 | 所有相关图是否靠前 |
| MRR 平均倒数排名 | 首个相关结果在第 3 名，贡献 1/3 | 多快能看到第一张相关图 |
| HitRate@5 命中率 | 至少命中一条，贡献 1 | 是否完全没有找到相关图 |

词法加权基线中，目标排第 1 至第 5 名的查询数分别为 **96、6、6、6、0**，另有 6 条没进前五。单标签下 Recall 和 HitRate 都是 `114/120 = 0.95`；每次返回五条，Precision 是 `114/(120×5) = 0.19`。换 Hashing 后首位命中增至 102 条，但前五漏掉 7 条。**更常排第一和更少漏图是两个不同目标。**

**6 条失败案例**：120 条里有 6 条未命中，全部是「去背图」同义 query，目标白底图排第 9，第一名是信息图（`IMAGE_INFO`，标签中同时有“卖点图/信息图”）。以 `sn_12094089939` 为例：语料标签没有「去背图」，该 query 唯一命中的共享词是「宠物」；此时 BM25 的长度归一化让标签最多的白底图（60 token）垫底。其余 5 条白底图是 62–76 token、数值略异，均排第 9；含「宠物用品」的 3 条还会命中 `物用/用品`。内存消融显示：语料侧补同义词或查询侧改写，都能把 6 条拉回第 1，Recall 0.95→1.0、NDCG 0.8781→0.9281。没有直接改评测数据或算法。

**参数扫描**（离线 hashing）：

| top_k | 最佳 dense_weight | Recall@k | Precision@k | NDCG@k | MRR |
|---|---|---|---|---|---|
| 3 | 0.7 | 0.9250 | 0.3083 | 0.8919 | 0.8806 |
| 5 | 0.9 | 0.9417 | 0.1883 | 0.8992 | 0.8850 |
| 10 | 0.9 | 1.0000 | 0.1111 | 0.9185 | 0.8933 |

`top_k=10` 能到 Recall 1.0，但 9 条候选全返回、Precision 失去区分度，默认仍保留 `top_k=5`。精排候选数 5/10/20 的扫描代码已接，需 `--upgrade` 且有 Key 时才实跑。

- **回归检查**：[CI](.github/workflows/ci.yml#L3-L29) 在 PR、推送到 main 或手动触发时执行 [run_gate()](backend/app/eval/retrieval_eval.py#L469-L504)，只重算词法 weighted。五项均须达到 [基线](backend/app/eval/retrieval_baseline.json) 减 0.02（绝对差），Recall@5 还必须 ≥ 0.93。例如 112/120 = 0.9333 满足召回线，111/120 = 0.9250 则失败并退出 1；其他指标也要单独过线。上次本机复跑 `GATE PASS`，退出码 0。
- **场景样本**：25 条覆盖 normal / ambiguity / boundary / regression / negative 各 5 条，每条带 `goal`；负向样本按「命中分数都低于 0.1」判正确拒答。本次复跑词法 0.68、hashing 0.72；regression 从 0% 提到 40%，但 hashing 的 ambiguity 从 60% 掉到 40%，说明 hashing 稠密层（词法哈希，不是语义模型）有噪声代价。
- **工具检索**：46 条 qrels（含 5 条负向），通过真实 MCP `search_tools` 调用；2026-12-14 落盘明细（46 条）Recall@5 1.0、Precision@5 0.2341、NDCG@5 0.9469、MRR 0.9289；12/28 MCP 审计又见 46 次 `search_tools` 复跑，但未另存新明细。负向 0/5 暴露 `embedding-min-score=0.2` 过松。评测目录只有 13 个工具，指标接近饱和，定位是回归基线而不是能力上限。
- **生成侧 RAGAS**：20 条 Listing 卖点案例，历史记录 Faithfulness 0.8852、AnswerCorrectness 0.9215；裁判模型为 `deepseek-chat`，response 生成模型未单独记录，存在自评风险，指标用于版本对比而非绝对值。
- **结果落库**：`--persist` 写入 `eval_case` / `eval_result`，`GET /api/eval/history` 看历史运行，`GET /api/eval/tasks-overview` 看任务通过率与失败类型分布。
- **边界**：120 条 query 只覆盖 9 类素材中的 4 类（白底/场景/`IMAGE_SIZE`/细节），其余 5 类没有评测；生产 `need_spec` 用的是 `IMAGE_SPEC`，未被扩展集覆盖。灰度发布、线上质量抽样与自动回流仍未接入，bad case 可导出候选清单，人工确认后再合并进评测集。


## 线上监控与 bad case 回流

页面在运营工作台「系统 → 线上监控」（http://127.0.0.1:5173/online ），也可直接调接口：

- `GET /api/eval/online?days=7`：任务侧（总量、完成率、失败率、窗口新增、Gate 分布、未处理审核问题）+ MCP 审计侧（调用量、错误率、P50/P95/P99、每日调用、Top 工具）；中台不可用时返回 `mcp.available=false`，不影响任务侧。
- `GET /api/eval/bad-cases` 与 `/api/eval/bad-cases/export`：把内容改版（REVISION，未区分人工/自动）、失败任务、未处理审核问题整理成候选评测样本，CSV 带 BOM，可直接用 Excel 打开。
- 本地演示库 2026-12-29 复核：任务 183 个、完成率 89.62%、失败率 0.55%、未处理审核问题 2 条；MCP 近 7 天 47 次调用（其中 46 次为 12/28 工具评测）、错误率 0%、P50 1201ms / P95 2214ms / P99 15741ms。样本受评测流量影响，不代表生产分布。

![线上监控：调用量 / 错误率 / P95 / 任务完成率](<docs/screenshots/online_monitor.png>)

## 架构与业务链路

完整架构（分层、模块职责、关键链路、取舍、已知边界）见 [docs/13_系统架构说明.md](docs/13_系统架构说明.md)。


FastAPI 提供任务/Gate/素材/审核 API；LangGraph 父图编排 4 个业务 Agent 和 4 个 Gate；只有素材匹配是独立 RAG 子图；SQLite 存业务数据和 Checkpoint；前端用 React + AntD 做工作台；MCP 平台用 Spring Boot 做工具治理，通过 `/api/mcp/*` 调用 Python 业务服务。两层网关各管一段：业务侧由 nginx 业务网关（8020）轮询两个 FastAPI 实例，MCP 侧由粘滞网关（8192）把同一 `Mcp-Session-Id` 固定到同一 MCP 实例。

```text
选品洞察 → G1 选题确认 → 产品方案/成本 → G2 方案确认
→ Listing 创作 → 素材匹配 RAG 子图 → G3 素材任务
→ 合规审核 → G4 内容审核 → 内容包导出
```

## Mock / Live 切换

仓库默认聊天模型为 **Mock**。如需离线复现检索，请使用上面的 `--extended` 命令，不加 `--upgrade`；聊天模型开关不控制 MCP 中台的外部服务。

| 方式 | 操作 | 生效方式 |
|---|---|---|
| 保持 Mock | `backend/.env` 里 `YF_MODEL_MODE=mock` | 确定性模板，零成本 |
| 平台配置（推荐） | 管理台「上游 API → model」填 `base_url / api_key / model_name` 并启用 | 30 秒内生效，换 Key/模型不用重启 |
| 本地覆盖 | `backend/.env` 或 `.env.local` 填 `YF_MODEL_MODE=live` + `YF_MODEL_*` | 平台不可用时回退到 env |
| 检查当前状态 | `GET /api/amazon/llm/status`（可加 `?profile=advice` / `listing` / `material` / `compliance`），返回 `mode`、`source=platform/env`、模型名与 `available` | — |
| 单 Agent 独立模型 | 管理台「Agent 管理」→ 选 Agent →「编辑原上游」，保存为 `model_<profile>` 独立配置；留空则跟随项目默认模型 | 约 30 秒同步，仅对当前 Agent 生效；切换服务地址必须重新填写密钥 |

G1/G3/G4 与 Listing/素材/合规的建议层按 `model_advice` / `model_listing` / `model_material` / `model_compliance` 逐级回退：项目配置 → default 项目 → `backend/.env`。

## 技术选型与取舍

| 选择 | 原因 | 代价 / 后续 |
|---|---|---|
| FastAPI + LangGraph | Gate、断点恢复、失败重试、可单测 | 状态机与契约维护成本更高 |
| SQLite 本地库 | clone 即跑，演示记录可整套入库 | 多实例写并发有限，生产换 MySQL/PG |
| MCP 中台统一治理 | 鉴权、审计、截断只做一次；另提供请求配置通道的共享限流 | 多一跳网络与运维成本 |
| 检索三段可替换：BM25 + 向量层 + 精排 | 素材 RAG 与工具检索同一套思路；默认零 Key 可跑，配 Key 切 DashScope embedding / gte-rerank | 语义与精排质量依赖外部服务，需关注延迟与费用 |
| 本地存储 + 可切 TOS | 离线可演示，素材随仓库提供 | 多实例需共享存储 |
| 内存锁默认、Redis 可选 | 单机零依赖，多实例一个开关 | 需要运维保障 Redis |

## 已完成 / 未完成

**已完成**：4 Agent + 4 Gate 主线、素材 RAG 子图、证据链与内容包导出、Amazon 上架包与 Listing Studio（合规检查 / 商品交付清单）、达人营销工作台（CreatorFlow 4 个达人 Agent，模拟数据）、React 工作台与 Vue 管理台、MCP 管理台「Agent 管理」（版本化执行规则、模型来源切换、业务指令）、MCP 工具治理（Token/角色/域 scope、审计、结果截断、逻辑分区、混合检索、call_tool）、离线 Tool 治理（定时扫描 + 相似度召回 + 规则判断 + 人工审核）、配置历史与回滚、项目维度、演示记录随仓库、Redis 锁与请求配置共享限流、一键 bootstrap 与全栈 Compose、检索三段可替换（素材 RAG 与工具检索均支持 hashing / OpenAI 兼容 embedding 与 DashScope 精排）。

**未完成 / 边界**：真实 Connector（供应商、Amazon SP-API、知虾全量字段）、真向量库（Milvus）、TOS 对象存储启用、MCP 协议会话跨实例（需粘滞路由）、其余治理 Job 场景（审计归档、配额巡检）、配置发布审批、配额与成本统计。

## 文档索引

- [系统架构说明（含 AI 参与与人工检查）](docs/13_系统架构说明.md) · [评测框架](docs/18_评测框架.md) · [Tool 数量治理方案](docs/16_Tool数量治理方案.md)
- [Agent 工序拆解与契约设计](docs/19_Agent工序拆解与契约设计.md) · [多 Agent 编排与人工审批机制](docs/20_多Agent编排与人工审批机制.md)
- [RAG 检索架构与技术选型](docs/21_RAG检索架构与技术选型.md) · [RAG 评测体系与实验分析](docs/22_RAG评测体系与实验分析.md)
- [Agent 失败分析与持续迭代](docs/23_Agent失败分析与持续迭代.md) · [Agent 可观测性与成本治理](docs/24_Agent可观测性与成本治理.md)
- [演示脚本](docs/03_演示脚本.md) · [10 分钟现场演示脚本](docs/14_10分钟演示脚本.md) · [团队协作与权限](docs/11_团队协作与权限.md) · [多实例部署](docs/12_多实例部署.md)
- [项目计划与步骤](docs/00_项目计划书_步骤书.md) · [能力覆盖矩阵](docs/01_JD覆盖矩阵.md) · [功能清单](docs/04_功能清单.md)

## 开发过程

分阶段实施记录（Phase 1–13）、每阶段的验收点与当时的取舍，见 [项目计划与步骤](docs/00_项目计划书_步骤书.md)；当前能力与边界见上方「已完成 / 未完成」。

## Amazon 单品上架包（最小闭环）

面向 Amazon FBA 运营的「选品之后」工具：输入商品、卖点、规格、关键词、评论和广告数据，
一次生成 Listing、合规结论、关键词覆盖、差评归因、广告动作和评测指标，人工审核后导出上架包。

- 页面：http://localhost:5173/amazon
- API：`POST /api/amazon/build`；示例输入：`GET /api/amazon/sample`
- CSV 导入：评论 / 广告 / 库存报表直接上传，支持中英文表头，多行广告自动汇总
- 库存补货：覆盖天数 / 补货点 / 建议补货量 / 断货日期
- 运行记录：每次生成落 `amazon_run`，支持回看与人工审核留痕
- 大模型 A/B：DeepSeek 生成两版 Listing，对比合规/关键词覆盖/Token；Key 放 `backend/.env`（已 gitignore）
- RAG 知识库：10 条政策/SOP，生成时带出处，可在「知识库」tab 查看
- 图片合规：主图上传检查尺寸、比例、白底、主体占比、格式；文字/Logo 标为人工确认
- 图片素材库：本地上传 / 淘宝抖音 URL 导入，记录来源与哈希；demo 默认可用，不做授权拦截
- 命令行：`cd backend && py -3.11 scripts/amazon_demo.py`
- 产物：`data/reports/amazon_package_YYYYMMDD.json/.md`
- 当前是模板生成 + 规则校验；输入可替换为 SP-API / 领星 / 积加导出

![Amazon 单品上架包](./docs/screenshots/amazon_listing.png)

![评论 / 广告 CSV 导入](./docs/screenshots/amazon_csv.png)

![库存补货与审核历史](./docs/screenshots/amazon_inventory.png)

![审核历史](./docs/screenshots/amazon_history.png)

![图片合规](./docs/screenshots/amazon_image.png)

![图片素材库](./docs/screenshots/amazon_image_library.png)

详见 [Amazon 上架包 MVP](docs/10_Amazon上架包MVP.md)。

## 使用顺序

导航已按这个顺序排：**任务 → 选品 → 上架 → 复盘 → 系统**，默认落地任务中心。

0. **任务中心（商品任务）**：总控/收件箱，看运行中、待确认、已完成，也是新建任务入口。
1. **选品采集**：Priceza 候选池，挑出值得做的品。
2. **合格判定**：三关校验（价格带/品牌/IP/Listing 结构），决定做不做。
3. **Amazon 上架**：Listing、合规、评论、广告、库存，生成并审核上架包。
4. **评测与诊断**：看指标、复盘，决定下一轮改什么。

`系统` 只保留规则库 / Agent 编排 / MCP 工具台；商品任务和素材库归到「上架」，评测与诊断归到「复盘」。

![导航顺序](./docs/screenshots/nav.png)

## 文档

- [项目计划书与实施步骤](docs/00_项目计划书_步骤书.md)
- [能力覆盖矩阵](docs/01_JD覆盖矩阵.md)
- [参考项目分析](docs/02_参考项目分析.md)
- [演示脚本](docs/03_演示脚本.md)
- [功能清单](docs/04_功能清单.md)
- [RAG 参考与改造清单](docs/05_RAG参考与改造清单.md)
- [真实化改造方案（4 周）](docs/06_真实化改造方案.md)
- [技能与插件选型](docs/07_技能与插件选型.md)
- [东南亚数据源调研](docs/08_数据源调研.md)
- [插件短名单（含核实记录）](docs/09_插件短名单.md)
- [Amazon 上架包 MVP](docs/10_Amazon上架包MVP.md)
- [Agent 工序拆解与契约设计](docs/19_Agent工序拆解与契约设计.md)
- [多 Agent 编排与人工审批机制](docs/20_多Agent编排与人工审批机制.md)
- [RAG 检索架构与技术选型](docs/21_RAG检索架构与技术选型.md)
- [RAG 评测体系与实验分析](docs/22_RAG评测体系与实验分析.md)
- [Agent 失败分析与持续迭代](docs/23_Agent失败分析与持续迭代.md)
- [Agent 可观测性与成本治理](docs/24_Agent可观测性与成本治理.md)
- [参考项目清单](references/README.md)

## 单位经济（Phase 12 第一块，已完成）

```powershell
cd backend
py -3.11 -m unittest discover -s tests -t . -v   # 全量 235 个单测
py -3.11 scripts/cost_report.py             # 生成 Markdown + JSON + SVG 成本瀑布
```

- 画像：`data/profiles/TH.json`（费率/税/汇率/物流/假设，每个数字带来源与置信度）
- 引擎：`backend/app/pricing/landed_cost.py`（计费重、到岸成本、毛利、盈亏价、敏感性）
- 报告：`data/reports/cost_report_YYYYMMDD.md` + `cost_waterfall_YYYYMMDD.svg`
- API：`GET /api/cost/estimate?product_cost_cny=48&weight_g=2800&volume_cm3=20000&selling_price_local=790`、`GET /api/cost/demo`

## 前端设计（5180 原型 → React，已完成）

React 工作台已把 `prototype/selection-ops/` 的设计层搬过来，两个前端现在是同一套视觉语言：

- `frontend/src/design.css`：原型 tokens、侧栏/顶栏、卡片、表格、标签、抽屉、动效
- `frontend/src/design-overrides.css`：AntD 对齐（按钮、表格、Alert、Steps、Tabs、输入框）
- `frontend/src/App.tsx`：原型侧栏/顶栏（品牌、WORKBENCH/SYSTEM 分组、状态胶囊、头像、来源卡）
- `frontend/src/ops/ui.tsx`：`PageHead` 改为原型 `.page-head / .eyebrow / .page-sub`

访问 `5173` 和 `5180` 现在看起来是同一套设计；React 版已包含 `/materials`（素材库与匹配），`5180` 的 `materials.html` 仅作为设计参考冻结保留，不再加新功能。

![React 工作台：5180 设计层已移植](./docs/screenshots/react_tasks.png)

![素材库：React 移植版](./docs/screenshots/react_materials.png)

## 真实候选与合格判定（Phase 12 第二块，已完成）

- 数据：**101 条泰国候选**（81 条 Priceza 公开商品 + 20 条知虾 Shopee 商品；价格、标题、店铺、商品链接），原始 HTML 在 `data/raw/priceza/`，结构化数据在 `data/candidates/th_home_storage.jsonl`，每条带 `source_url / fetched_at / content_hash / confidence`
- 采集：`cd backend && py -3.11 scripts/collect_priceza.py`（公开页、低频、只采 4 个类目页；不登录、不绕验证码）
- 候选 API：`GET /api/candidates?site=TH&limit=100`、`GET /api/candidates/meta`
- 合格判定：`GET /api/qualification/{candidate_id}`，三关（选品准入 / 素材合格 / 上架合规）由后端确定性计算；月销、评分未采集时标 `pending`，不假装通过
- 人工判定：`POST /api/qualification/{candidate_id}/decision`（approved / rejected）落 `candidate_decision` 表；`DELETE` 可撤销
- 前端：`选品采集` 页读真实候选（月销/评分显示「—」），`合格判定` 页调后端；`mock.js` 仍用于部分页面的初始/失败回退与演示，主数据走 API
- 图片：候选缩略图走后端代理 `GET /api/candidates/{id}/image`，避免 Priceza 防盗链；选品表和合格判定队列都能看到真实商品图
- 素材库：卡片用候选图做演示映射；它还不是正式素材资产库，授权/来源仍以 Amazon 图片库为准
- 合格判定 Demo：真实模式下队列为空时自动放入 3 个 Priceza 示例候选，方便直接看三关内容；正式使用应手动从选品页「准入」

![选品采集：真实候选缩略图](./docs/screenshots/selection_images.png)

![合格判定：三关内容](./docs/screenshots/qualification_content.png)

## 任务详情页布局

- 顶部只保留任务标题、状态、进度 `3/10` 和操作按钮
- 内容收进 7 个 tab：**概览与 Gate / Listing / 素材 / 审核 / Agent 轨迹 / 证据与事件 / 内容包**
- Steps 和 Gate 不再单独占首屏，而是放进「概览与 Gate」
- 内容包从 Modal 改成独立 tab，可加载 JSON/Markdown、下载
- 「审核」tab 显示机器审核摘要、改写字段和审核流程；0 问题表示 PASSED，不是没做；人工内容审核在 G4
- 「概览与 Gate」新增 **Agent 协作（本任务）**：节点 → Agent → 技能 → 状态 → 最近事件
- 新增 **Agent 决策（人工只看结果）**：选品/方案/Listing/素材/合规各自产出什么、依据、人工只需点哪个 Gate

![Agent 决策](<docs/screenshots/agent_decisions.png>)
- 新增 **中断与恢复（Checkpoint）**：线程 ID、当前 Gate、恢复次数、GATE_WAITING → RESUME_REQUESTED → RESUMED 时间线

![任务详情：中断与恢复](<docs/screenshots/task_resume.png>)

![任务详情：Agent 协作](<docs/screenshots/task_agents.png>)

![任务详情：审核 tab](<docs/screenshots/task_review_tab.png>)

![任务详情：Agent 轨迹](<docs/screenshots/task_agent_trace.png>)

![任务详情：七个 tab](<docs/screenshots/task_detail_tabs.png>)

## 评测与人工确认

**评测**不再是一打开就刷一堆数字：

1. 先在「评测与诊断」选择要评的任务；
2. 点「运行评测」；
3. 返回评测对象、评测时间、口径和逐项检查（证据链 / Listing 结构 / Lint / 合规 / Gate）。

页面的检索表由 `/api/eval/summary` 在本地库上运行 20 条小集；固定的 216 条素材 / 120 条查询需用 `--extended` 运行。评论归因和广告诊断使用示例商品 `prod_box_001`。

![评测：先选对象再运行](<docs/screenshots/eval_scope.png>)

**人工确认**有三个入口：

- 任务列表顶部「有 N 个任务在等你确认」
- Agent 编排页「人工确认点（HITL）」：G1-G4 各自确认什么 + 当前待确认任务
- 任务详情「概览与 Gate」：具体确认按钮

![Agent 编排：HITL 与待确认任务](<docs/screenshots/agents_hitl.png>)

## MCP 工具台

8190 的管理台（本地 dev 模式为 5174）是独立的 Spring/Vue 治理端，需要 MySQL、管理员登录和初始化的工具/API 数据。
`scripts\bootstrap.ps1` 或 `docker compose` 会自动建库并导入演示记录；库没初始化时页面显示“没有公开 API”。

主应用侧新增 `/mcp`：直接读 FastAPI 工具目录，展示 16 个已授权工具（10 个业务 + 6 个平台；`BUSINESS_TOOLS` 元数据登记 11 个，含 demo Token 未授权的 `amazon_product_search`），带业务域、Scope、风险级别和标签；搜索框支持多词 AND 与中文连写词（「竞品价格」会命中竞品快照、供应商报价等）。

![MCP 工具目录](<docs/screenshots/mcp_tools.png>)

![MCP 工具搜索：竞品价格](<docs/screenshots/mcp_tool_search.png>)

四层 Tool 数量治理（对应 [架构说明](docs/13_系统架构说明.md)）：

| 层 | 实现 |
|---|---|
| ① Server 业务域隔离 | `/mcp/{domain}` 逻辑分区，`McpDomainFilter` 重写并记录域，跨域调用直接拒绝 |
| ② Scope 权限隔离 | Token → 角色工具上限 ∩ Token 勾选 ∩ `domain:*` 收窄，确定性规则不用 LLM |
| ③ Tool Discovery | `search_tools`：BM25 + 稠密层 + 可选 DashScope 精排；`call_tool` 做渐进式披露与动态取 Schema |
| ④ 离线治理 | 定时 Job 扫工具目录 → 相似度召回 → 规则判断 → 建议落库 → 管理台「Tool 治理」页人工忽略/待合并 |

④ 只产出建议、不自动合并（语义相似不代表功能相同）。管理台「Tool 治理」页支持手动触发扫描，默认每天 03:00 跑一次，可用 `BEAR_GOVERNANCE_ENABLED` / `BEAR_GOVERNANCE_CRON` / `BEAR_GOVERNANCE_THRESHOLD` 调整；多实例下靠 `ClusterLock` 保证同一轮只有一个实例执行。

镜像构建默认走 `mcp-platform/Dockerfile`（mvn 打包 + 前端 dist 一起进 jar）。Maven 依赖拉不动时可用 `scripts/rebuild_mcp_image.ps1` 应急：从现有镜像取出 jar，清掉旧静态资源换成新 dist 后重打包构建，需要宿主机 Node 18+ / npm 与 Docker，不需要 JDK / Maven，产物标签为 `qingyi-mcp-platform:prebuilt`。

## RAG 子图（LangGraph）

素材匹配不是独立 RAG 平台，而是父图里的一个 LangGraph 子图：

```text
START → analyze_material_needs → match_materials → finalize_materials → END
```

内部检索：need 分析 → BM25 + 词频余弦混合召回 Top20 → weighted / RRF / WRRF → 精排候选 20 → 技能层取 Top5 → 阈值 0.75 → 兜底图。

任务详情「素材」tab 直接展示子图节点和状态；这不是 Microsoft GraphRAG，没有实体关系图/社区摘要。

![RAG 子图](<docs/screenshots/rag_graph.png>)

### 检索三段可替换（素材 RAG）

BM25 是本地基础路径；外部向量服务失败回退词频余弦，精排失败保留融合顺序。子图自身发生异常仍可能终止任务。见[素材知识库与 RAG](#素材知识库与-rag)。

| 层 | 实现 | 配置 |
|---|---|---|
| 稀疏 | BM25（语料统计，始终可用） | `fusion_mode` / `fusion_dense_weight` |
| 稠密 | `none` 词频余弦 / `hashing` 离线确定性 / `openai` OpenAI 兼容 embedding | `YF_EMBEDDING_PROVIDER`、`YF_EMBEDDING_BASE_URL/MODEL/API_KEY` |
| 精排 | `none` 融合分 / `dashscope` 百炼 gte-rerank | `YF_RERANK_PROVIDER`、`YF_RERANK_MODEL/API_KEY` |

精排只改排序与 `rerank_score`，不改融合分，避免 0.75 合格阈值漂移；`/health` 会返回当前 `embedding_provider` 与 `rerank_provider`。

```powershell
cd backend
py -3.11 scripts/build_retrieval_eval_set.py                 # 生成 216 素材 / 120 query 扩展集
py -3.11 -m app.eval.retrieval_eval                          # 20 条 fixture 集（回归）
py -3.11 -m app.eval.retrieval_eval --extended               # 216 素材 / 120 query
py -3.11 -m app.eval.retrieval_eval --extended --upgrade     # 额外跑在线 embedding / rerank
```

20 条小集（回归）：weighted 词法 Recall@5 1.0 / NDCG@5 0.9591 / MRR 0.95；hashing NDCG@5 0.9662。

扩展集（24 个真实候选 × 9 类素材 = 216 素材，120 条中英文 query，含 24 条刻意避开标签词的同义词 query；其中只有 4 类素材被 query 覆盖）：

| 配置 | Recall@5 | NDCG@5 | MRR |
|---|---|---|---|
| 词法 weighted | 0.95 | 0.8781 | 0.8542 |
| hashing 离线 | 0.9417 | 0.8987 | 0.8843 |
| DashScope embedding（历史记录，无落盘产物） | 1.0 | 0.9732 | 0.9639 |
| embedding + gte-rerank（历史记录） | 1.0 | 0.9788 | 0.9715 |

真实 DashScope 工作空间实测（`text-embedding-v3` + `gte-rerank-v2`）：

- **工具检索**：4 条自然语言 query 的 Top1 全对；其中「有没有便宜一点的替代货源」与工具标签没有词面重合，仍召回 `supplier_quote`。热请求约 0.3–0.4s，冷启动首次约 3s（含 13 个工具文档向量化）。
- **素材 RAG**：历史记录里 20 条小集的纯 embedding 为 Recall@5 0.975 / NDCG@5 0.9438（无落盘产物）；扩到 216 素材 / 120 query 后 NDCG@5 0.8781 → 0.9788 是 `embedding+gte-rerank` 的历史结果。两组语料、query 和 DB 状态不同，不能据此得出「语料上量后语义层才有收益」的因果结论，这是待验证假设。
- 当前运行中的本机实例 `/health` 返回 `embedding_provider=openai`、`rerank_provider=dashscope`（`.env` 环境状态）；仓库默认仍是 `none`，可一键切回；`/health` 会返回当前两层。

## 候选驱动任务（不再固定 fixture）

选品页每一行新增「建任务」：

```text
选品候选 → POST /api/tasks (candidate_id)
         → selection_insight 用候选生成机会卡
         → product_brief / listing_creation 用候选字段
         → G1 → G2 → G3 → G4 → 内容包
```

任务详情会显示：

- `候选任务` 标签
- `候选来源：suning_public_search · sn_xxx`
- 机会卡标题/价格来自候选，不再固定 HomeNest

![候选驱动任务](<docs/screenshots/candidate_task.png>)

旧任务保留 fixture 行为；新建任务才走候选。候选 Listing 目前是草稿，卖点/规格仍需人工补充。

## 国内宠物候选池

为了不再受 Amazon/Chewy 反爬限制，补了一份**真实国内宠物候选**：

- 来源：苏宁公开搜索页（宠物梳子 / 狗狗梳子 / 宠物用品）
- 数量：24 条
- 字段：标题、品牌、类目、人民币价格、店铺、评论数、图片、商品链接
- 数据集：`data/candidates/cn_pet_suning.jsonl` / `.csv`
- 页面：`选品采集` 同一个候选池按**站点分类**（泰国 101 = 81 Priceza + 20 知虾 Shopee / 中国 24），宠物只是类目，不是独立池
- 独立页 `/cn-pet` 已移除，旧链接重定向到 `/selection`

![选品采集：站点分类](<docs/screenshots/selection_sites.png>)

注意：这份数据只做选品/供应链参考；三关判定仍按 Priceza 泰国价格带（THB）建模，**没有接人民币成本和国内平台规则**。

## 快速开始

### 方式一：本地脚本（推荐开发用）

```powershell
# 首次（clone 后）：探测工具链 + 装依赖 + 建库 + 恢复演示数据 + 启动全部服务
.\scripts\bootstrap.ps1 -Start
# 想重建 MCP 数据库（会清空 yf_listing_mcp）：.\scripts\bootstrap.ps1 -Reset

# 日常：全部服务 后端 8010 + 前端 5173 + MCP 平台 8190 + MCP 管理台 5174
.\scripts\dev.ps1 start

# 只看状态 / 只重启后端和前端 / 全部停止
.\scripts\dev.ps1 status
.\scripts\dev.ps1 restart -Only backend,frontend
.\scripts\dev.ps1 stop
```

脚本用 WMI 拉起独立进程，日志固定在 `data/logs/{服务名}.out.log`，关掉终端也不会退出；
已在运行的端口会自动跳过。MCP 平台需要 JDK17 + Maven，缺失时只跳过该服务并提示，其余服务照常启动。

`status` 的健康列口径：后端 / 前端 / 管理台要求 2xx；MCP 平台根路径返回 404 属正常，
拿到任意 HTTP 响应即视为可达（显示为 `404（可达）`），与 `/api/mcp-platform/status` 一致。

仓库自带演示记录，clone 后首次启动会自动恢复：

- `data/demo/app.db`：6 条精选任务（黄金演示的 G1 任务、COMPLETED 成果页 + 4 条示例）
- `data/demo/checkpoints.db`：这些任务的 LangGraph 断点，可继续执行
- `data/objects/`：演示素材图片（占位图 + 上传图）

重新导出当前数据：`py -3.11 scripts/demo_records.py export --latest 20`；MCP 管理台的审计与配置历史见 [mysql-demo-records.sql](mcp-platform/docs/mysql-demo-records.sql)。

多实例/Redis：MCP 平台设 `BEAR_CLUSTER_BACKEND=redis`，后端设 `YF_LOCK_BACKEND=redis`，会话需粘滞路由；单机可跑 `scripts/multi_instance_demo.ps1` 起第二套实例，配合 `scripts/nginx_sticky_demo.ps1` 验证粘滞，详见 [多实例部署](docs/12_多实例部署.md)。

### 方式二：Docker 全栈（一条命令）

```powershell
docker compose up --build
# 前端 5173 / 业务网关 8020 / 后端实例 8010 + 8011 / MCP 平台 8190 / MySQL 3307 / Redis 6380
```

- 业务后端跑两个实例（8010 / 8011），前端与 MCP 中台统一经 `business-gateway:8020` 轮询进入，响应头 `X-Upstream` 可看请求实际落到哪台；两个实例共用 `./data` 与 Redis 任务锁（`YF_LOCK_BACKEND=redis`）；

- MySQL 容器首次启动自动建库并导入 `mysql-init.sql` + `mysql-demo-records.sql`，不再手工执行 SQL；
- MySQL / Redis 端口错开到 3307 / 6380，避免和本机已有实例冲突（容器内仍走服务名 3306 / 6379）；
- MCP 平台内置 Vue 管理台，直接开 http://127.0.0.1:8190/ ；
- 后端探活管理台走容器网络（`YF_MCP_CONSOLE_PROBE_URL=http://mcp-platform:8190`），浏览器仍打开 `127.0.0.1:8190`；
- 业务数据落在宿主机 `./data`，MySQL / Redis / MCP 本地对象存储走命名卷，容器重建不丢；
- 重置数据库：`docker compose down -v` 后再 `up`；
- 国内网络下官方 PyPI 偶发返回空索引，可覆盖后端 pip 源：`$env:PIP_INDEX_URL='https://mirrors.aliyun.com/pypi/simple/'; docker compose build backend`；
- 生产部署务必覆盖 `MYSQL_ROOT_PASSWORD`、`YF_AUTH_SECRET` 与 `YF_AUTH_DEFAULT_PASSWORD`。

### 方式三：容器里只跑后端

```powershell
docker build -t qingyi-backend .\backend
docker run --rm -p 8010:8000 -v "${PWD}/data:/data" qingyi-backend
```

打开：

- 任务工作台：http://127.0.0.1:5173/tasks
- 选品采集：http://127.0.0.1:5173/selection
- 达人营销：http://127.0.0.1:5173/creators
- 内容创作：http://127.0.0.1:5173/content
- 合格判定：http://127.0.0.1:5173/qualification
- 规则库：http://127.0.0.1:5173/rules
- Agent 编排：http://127.0.0.1:5173/agents
- 评测页：http://127.0.0.1:5173/eval
- 健康检查：http://127.0.0.1:8010/health
- 指标（Prometheus）：http://127.0.0.1:8010/metrics
- 指标（人看）：http://127.0.0.1:8010/api/system/metrics（需登录）
- 接口文档：http://127.0.0.1:8010/docs
- MCP Server：http://127.0.0.1:8190/mcp
- MCP 工具台：http://127.0.0.1:5173/mcp（FastAPI 工具目录，16 个工具）
- 独立 Vue 管理台：http://127.0.0.1:8190（本地 dev 模式 5174；MySQL `yf_listing_mcp` 已初始化；写入 2 条公开 API 能力：`demo_clock`（MOCK）与 `qingyi_product_search`（HTTP GET `/api/mcp/products`）；本地 demo 账号 `demo-admin / admin123`）

> `5180` 是早期静态原型网关（含 `/admin/` 与 `/api` 代理），已冻结为设计参考，不参与主链路，也不再纳入统一启动脚本。

## 登录与权限

主平台所有 `/api/*` 业务接口默认需要登录（`/health`、`/metrics`、`/docs`、登录接口、MCP 服务间接口与 `/reports/` 静态产物除外）。

- 首次启动且库里没有账号时，自动创建管理员 `admin / qingyi123`（可用 `YF_AUTH_DEFAULT_PASSWORD` 覆盖），**上线前必须改掉**。
- 令牌是 HS256 JWT，默认 12 小时，同时支持两种携带方式：
  - 浏览器：`HttpOnly` Cookie（`yf_token`），所以素材图片、下载、导出这些 `<img>` / `window.open` 请求也能带上身份；
  - 脚本/第三方：`Authorization: Bearer <token>`。
- 角色：`ADMIN`（账号管理）/ `OPERATOR`（日常运营）/ `REVIEWER`（审核）。
- 相关接口：`POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`、`GET|POST /api/auth/users`（仅 ADMIN）。
- 前端未登录自动渲染登录页；任一接口返回 401 时由 axios 拦截器派发事件，统一切回登录态。

## 可观测性

- 访问日志是单行 JSON，字段含 `request_id / method / path / status / duration_ms / user`，写入 `data/logs/backend.out.log`。
- 请求 ID 优先沿用调用方传入的 `X-Request-ID`，并在响应头原样返回，便于前后端对齐一次请求。
- `/metrics` 输出 Prometheus 文本（按路由模板聚合，避免任务 ID 造成标签爆炸）；`/api/system/metrics` 输出各路由 P50/P95 与 5xx 计数。
- 指标是进程内统计，多副本部署时应替换为 Prometheus 客户端并把锁换成 Redis。

## 测试

```powershell
scripts\test.ps1                 # 后端单测 + 前端 typecheck/test/build
scripts\test.ps1 -Only backend   # 只跑后端

scripts\smoke.ps1                # 运行中的服务：API 矩阵 + 页面冒烟
scripts\smoke.ps1 -ApiOnly       # 只跑 API（约 60 项检查，允许 SKIP）
py -3.11 scripts\smoke_api.py --skip-mcp   # CI 模式：不依赖 MCP 平台
```

等价的手动命令：

```powershell
cd backend
python -m unittest discover -s tests -t .     # 235 条，约 2 分钟；-t . 让测试库走临时目录
cd ..\frontend
npm run typecheck; npm test; npm run build
```

测试覆盖：口令哈希与 JWT 校验、鉴权中间件与角色越权、任务主链路（建任务 → G1 → G2 → 内容编辑 → 审核过期 → 重新审核）、重复 Gate 提交冲突、任务级并发锁、列表分页、检索 embedding/精排与 MCP 会话恢复。CI 见 `.github/workflows/ci.yml` 与 `.github/workflows/smoke.yml`；页面冒烟用 Playwright，未安装时本地自动 SKIP。

### 候选任务的真实市场数据

候选/手工任务默认用内置试用样本（3 个竞品、14 条评论）。要换成真实数据，把采集结果放到 `data/inputs/market/<candidate_id>.json`（找不到再按商品名前 40 个字符匹配）：

```json
{
  "competitors": [
    {"id": "c1", "asin": "B000", "price": 25.9, "rating": 4.2, "review_count": 120,
     "bullets": ["Folds flat"], "snapshot_date": "2026-11-30"}
  ],
  "reviews": [
    {"competitor_id": "c1", "rating": 2, "title": "Flimsy", "body": "The frame bends when full."}
  ]
}
```

有导入就用导入，缺失或格式不对时回退试用样本；卖点依据里会写明「本地导入」还是「试用样本」。


> 素材库页面保留（`/materials`、`/materials/task`）；素材数据同时用于合格判定第二关，数据引擎与管理台能力保留。

MCP 初始化、Token 和工具说明见 [mcp-platform/README-YF.md](mcp-platform/README-YF.md)。

Agent 已通过 `app/services/mcp_client.py` 接入 MCP ToolProvider：

```text
GET  /api/mcp-platform/tools                 # Agent 视角的工具目录（business_tools 元数据 11 个；demo Token 实际可见业务工具 10 个）
POST /api/mcp-platform/tools/{name}/call     # 调用指定工具，body: {"arguments": {...}}
GET  /api/mcp-platform/demo                  # 6 个工具端到端演示
GET  /api/mcp-platform/tools/search?q=竞品价格&limit=5  # Tool Discovery TopN
```

工具目录带 `domain / scopes / tags / risk_level` 元数据，MCP 平台提供 `search_tools` 工具；当工具数量增长时先检索 TopN，再按需获取 Schema 调用。

默认 `YF_MODEL_MODE=mock`，不需要 API Key，也不会请求外网。端口用 8010 是为了避开本机已有的 8000 服务。

## 选品数据源

选品/合格/内容/素材主数据走 FastAPI（候选来自 `/api/candidates` 与 CN 候选接口）；`frontend/public/ops/mock.js` 仍随 `index.html` 加载，作为部分页面的初始/失败回退与演示数据，合格判定页不读 `mock.js`。字段按知虾结构预留：itemid、价格、月销、历史销量、评分、评价数、店铺、站点、类目、关键词、7 日趋势、`image`。

知虾 MCP 授权完成后，把真实商品图 URL 和字段写入同一结构，页面会自动优先展示 `product.image`，无需改 UI。

## 环境变量

复制 `backend/.env.example` 为 `backend/.env`，按需修改：

```ini
YF_MODEL_MODE=mock              # mock | live
YF_MODEL_BASE_URL=              # OpenAI 兼容地址，如 MiMo/Qwen
YF_MODEL_API_KEY=
YF_MODEL_NAME=
YF_PROJECT=default              # 按项目管理台里的上游/模型配置
YF_RETRIEVAL_BACKEND=local      # local | milvus
YF_MILVUS_URI=http://127.0.0.1:19530
YF_OBJECT_STORE=local           # local | tos
YF_MCP_PLATFORM_URL=http://127.0.0.1:8190/mcp
YF_MCP_PLATFORM_TOKEN=yf_mcp_dev_token
YF_MCP_PLATFORM_TIMEOUT=20
YF_LOCK_BACKEND=memory          # memory | redis（多实例）
YF_REDIS_URL=redis://127.0.0.1:6379/0
# 检索升级（默认关闭，保持词法基线）
YF_EMBEDDING_PROVIDER=none      # none | hashing | openai
YF_EMBEDDING_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
YF_EMBEDDING_MODEL=text-embedding-v3
YF_EMBEDDING_API_KEY=
YF_RERANK_PROVIDER=none         # none | dashscope
YF_RERANK_MODEL=gte-rerank-v2
YF_RERANK_API_KEY=
```

MCP 中台（`mcp-platform/src/main/resources/application.yml`，完整示例见 `mcp-platform/deploy/.env.example`）：

```ini
BEAR_MYSQL_URL=jdbc:mysql://127.0.0.1:3306/yf_listing_mcp?useUnicode=true&characterEncoding=utf8&useSSL=false&serverTimezone=Asia/Shanghai
BEAR_MYSQL_USERNAME=root
BEAR_MYSQL_PASSWORD=root
BEAR_CLUSTER_BACKEND=memory     # memory | redis（多实例锁与共享限流）
BEAR_REDIS_HOST=127.0.0.1
BEAR_REDIS_PORT=6379
BEAR_TOOL_RESULT_MAX_CHARS=8000 # 工具结果截断
# search_tools 的稠密检索层：none（仅词法）| hashing（离线确定性，默认）| openai（兼容 /embeddings）
BEAR_TOOL_EMBEDDING_PROVIDER=hashing
BEAR_TOOL_EMBEDDING_BASE_URL=https://api.openai.com/v1
BEAR_TOOL_EMBEDDING_MODEL=text-embedding-3-small
BEAR_TOOL_EMBEDDING_API_KEY=
# 工具检索精排：none | dashscope（百炼原生 /rerank；Key 留空回退 embedding Key）
BEAR_TOOL_RERANK_PROVIDER=none
BEAR_TOOL_RERANK_MODEL=gte-rerank-v2
BEAR_TOOL_RERANK_API_KEY=
```

`search_tools` 的返回里带 `retrieval.dense_backend`（本次实际使用的稠密层）与 `embedding_fallback`；
embedding 服务不可用时自动退回词频余弦，不会让检索整体失败。

多实例切换与 Redis key 约定见 [多实例部署](docs/12_多实例部署.md)。

## 目录

```text
backend/        FastAPI + LangGraph + SQLite
frontend/       React + AntD 工作台
mcp-platform/   Spring Boot MCP + MySQL + Vue 管理台
docs/           计划书、能力矩阵、参考分析
references/     已下载的参考项目
data/           数据库、对象存储、fixtures
```

## 参考项目

见 [references/README.md](references/README.md)。重点：

- `AI-Cross-Border-Ecommerce-Agent-Toolkit`：7 个 Agent SOP + 确定性脚本 + ProductBrief 契约。
- `nexscope-ai/Amazon-Skills` / `eCommerce-Skills`：Amazon 与跨平台业务规则。
- `anthropics/commerce-agents`：Gate、staged change、HITL 写操作。
- `amzn/selling-partner-agentic-toolkit`：官方 Listing 合规 Gate（只参考）。
- `wimoor-erp`：ERP 领域模型。
- `kangise/ecommerce-ai-skills`：电商 Ontology 与平台约束。
- `1688-cli`：供应商调研与审批边界。

## 合规说明

- 本项目只做合法合规的运营提效，不实现刷单、诱导评价、虚假举报、参数虚标等灰产动作。
- 评测与演示素材中的图片/文本多为合成或占位；候选池包含从苏宁、Priceza 公开搜索页采集的公开商品标题、价格、店铺名与链接，仅作选品演示，不代表授权店铺数据或平台承诺；不包含真实买家账号、对话或私有业务数据。
- 平台规则会变化，规则表带 `verified` 日期，发布前需复核。
