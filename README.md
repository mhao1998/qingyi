# qingyi · 跨境商品开发与 Listing 运营多 Agent 平台

[![CI](https://github.com/mhao1998/qingyi/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mhao1998/qingyi/actions/workflows/ci.yml)
[![Smoke](https://github.com/mhao1998/qingyi/actions/workflows/smoke.yml/badge.svg?branch=main)](https://github.com/mhao1998/qingyi/actions/workflows/smoke.yml)

覆盖「市场机会 → 选品立项 → 产品方案 → 供应商/打样 → Listing/素材 → IP/合规 → 上架 → 在售复盘」全链路的多 Agent 协作平台：业务 Agent 负责产出，人工只在 4 个 Gate 做放行。

技术栈：`FastAPI + LangGraph`（业务编排 / 4 个 Gate / 素材 RAG 子图）· `React + Ant Design`（运营工作台）· `Spring Boot + MySQL + Redis`（MCP 工具中台）· `Vue 3`（治理管理台）· Docker Compose 一键起全栈。

## 一件商品怎样走完上架流程

以一款宠物饮水机为例。运营先选定商品、确认产品方案，系统再生成商品详情页文案（Listing）并匹配素材。**如果运营在审核后把容量从 2 L 改成 3 L，之前的审核还算数吗？** 这个问题贯穿了整个工作流。

[演示视频](#演示视频) · [工作台截图](#打开后先看这四屏) · [技术架构](#架构与业务链路) · [评测方法](docs/18_评测框架.md) · [开发计划](#下一步开发计划)

```mermaid
flowchart LR
    A[选品洞察] --> B{G1 选题}
    B --> C[产品方案与成本]
    C --> D{G2 方案}
    D --> E[文案与素材检索]
    E --> F{G3 素材}
    F --> G[合规审核]
    G --> H{G4 内容}
    H -->|通过| I[导出上架包]
    H -->|改稿后重审| G
```

四个菱形表示需要人工确认的关卡。图中展示批准主线和改稿重审，下面按实际业务问题展开。

<details>
<summary><strong>01　任务怎么拆？</strong>　我把生成、检索和审核拆开，让每一步都能单独检查。</summary>

选品阶段会给出多个候选，运营选定其中一个，产品方案节点才知道该围绕哪个商品工作。到了 G1，后端会核对提交的 `opportunity_id` 是否属于本轮候选。即使前端传来了一个真实存在的旧 ID，也不能直接通过。

我用 **LangGraph** 的节点表示工序，用条件边决定继续还是结束。父图用 `ListingTaskState` 传递跨步骤需要的结果，例如选中的商品、当前审核状态和内容版本。素材召回的候选列表、重试次数留在子流程里，后续节点不用翻整段对话来猜上一步选了什么。

[工作流连线](backend/app/graph/parent_graph.py) · [共享状态字段](backend/app/graph/state.py) · [审批入参校验](backend/app/graph/gates.py)

</details>

<details>
<summary><strong>02　人工隔天才审批怎么办？</strong>　我保存任务进度，等人确认后从暂停处继续。</summary>

产品方案做好后，流程走到 G2，调用 `interrupt()` 等待确认。我把任务 ID 当作 `thread_id`，用 SQLite 的 `SqliteSaver` 保存检查点。运营回来点通过时，后端先检查任务在等哪一关、提交的方案 ID 对不对，再用 `Command(resume=...)` 把决定交回工作流。

**如果连续点两次通过呢？** 已经离开这一关的请求会被拒绝。恢复流程还会用任务、关卡、动作和提交内容摘要组成幂等键，G4 额外带上内容版本。同一个键已被占用时，返回当前状态，避免再推进一次。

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

系统可以导出人工改写、失败任务和未处理审核问题。它们是待复核的候选，人工改写也可能只是风格偏好。复核后再把有明确预期的案例放进回归集。

[节点事件](backend/app/graph/nodes.py) · [运行统计与样本导出](backend/app/eval/online.py) · [监控测试](backend/tests/test_online_eval.py)

</details>

### 系统分工与工具调用

```mermaid
flowchart TB
    A[React 运营工作台] --> B[FastAPI 任务接口]
    B --> C[LangGraph 主流程]
    C --> D[(SQLite 业务状态与检查点)]
    C --> E[素材检索子图]
    C --> F[工具决策与执行]
    F --> G[Spring Boot MCP 中台]
    H[Vue 管理台] --> G
    G --> I[(MySQL 配置与审计)]
    G --> J[业务工具 API]
```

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
| Demo 视频（3 分 12 秒，浏览器实际交互） | 在线播放见上方「演示视频」；完整分镜脚本与检查点：[docs/17_Demo视频脚本.md](docs/17_Demo视频脚本.md) |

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
- **Tool 治理**：定时扫描工具快照，向量相似度召回 + 规则判定；示例里 `product_search` 与 `product_search_v2` 相似度 0.9238 被判为疑似重复，合并与下线仍由人工确认。
- **调用审计**：每次 Tool / Prompt / Resource 调用的入参、返回摘要、状态与耗时，可按名称、类型、用户检索。
- **Agent 管理**：按「业务流程 / 公共能力 / 达人营销」列出项目内全部 Agent，逐个查看当前执行规则、技能与依赖、关联 API；可配置模型来源（跟随项目默认 / 该 Agent 独立上游配置）、是否允许模型辅助、业务指令（≤1200 字），带配置版本号防并发覆盖。达人营销 Agent 还可查看商品特征规则、匹配权重与邀约模板。

## 核心能力

1. **业务主线 + 4 个 Gate**：选品洞察 → 产品方案/成本 → Listing 创作 → 素材匹配 → 合规审核 → 上架包导出；G1–G4 人工放行，任务中断可从 checkpoint 恢复，同一动作重复提交幂等。
2. **素材匹配 RAG 子图**：BM25 + 稠密向量 + 精排三段可替换（`none` / `hashing` / OpenAI 兼容 embedding / DashScope rerank）；扩展评测集 216 素材 / 120 query 上 Recall@5 1.0、NDCG@5 0.9788。
3. **MCP 工具中台四层治理**：业务域隔离（`/mcp/{domain}`）→ Token/角色/域 scope → `search_tools` 混合检索 + 渐进式披露 → 离线定时去重治理；带审计、结果截断与限流。
4. **工程化交付**：Docker Compose 七服务；业务侧双实例 + nginx 网关轮询，MCP 侧粘滞网关支持多实例；GitHub Actions 跑后端单测与 API/UI 冒烟。
5. **达人营销工作台**：`/creators`（CreatorFlow）串联商品理解 → 达人匹配 → 达人分析 → 智能建联 4 个达人 Agent，当前为模拟数据与确定性规则，邀约草稿人工批准后才记录为模拟发送。

## 技术亮点

1. **Agent 编排与可靠性**：LangGraph 父图承载 4 个业务 Agent + 4 个 Gate，素材匹配是独立子图；Gate 中断后按 `thread_id` 从 Checkpoint 恢复，同一动作重复提交幂等；任务级并发锁支持单机内存与多实例 Redis 两种后端。
2. **版本化 Agent 配置（乐观锁）**：每条 Agent 策略带 `revision`，保存时比对版本后在 `BEGIN IMMEDIATE` 事务内写入新版本，冲突返回 409；配置变更即生成新版本，旧版本产出的草稿审批时被拒绝。
3. **模型路由与降级**：按 Agent 维度独立配置 `model_<profile>` → 项目默认 `model` → `.env` 逐级回退，上游元数据缓存约 30 秒，换 Key/模型无需重启；`YF_MODEL_MODE=mock` 时全部走确定性模板，零外网请求。
4. **AI 与确定性规则的边界**：模型只做建议与工具选择，评分、排序、合规判定、Gate 审批全部由规则和服务端执行；单个 Agent 可在管理台关闭模型辅助，立即退回纯规则路径。
5. **内网鉴权与密钥保护**：管理台调业务配置接口只走 `X-Internal-Token`（常量时间比较，未配置令牌返回 503）；上游 API 密钥加密存储、仅回显掩码，修改服务地址却未重新填写密钥直接 400。
6. **可替换检索 + 可复现评测**：素材 RAG 与 `search_tools` 共用 BM25 + 稠密向量 + 精排三段，任一层不可用自动回退；五项指标、参数扫描、回归门槛、MTEB 导出均可离线复现。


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

评测不只报一个分数，离线部分可以自己跑：五项指标（Recall@5 / Precision@5 / NDCG@5 / MRR / HitRate@5）、参数扫描、回归门槛、MTEB 三件套导出，全部不依赖 Key。

```powershell
cd backend
py -3.11 -m app.eval.retrieval_eval --extended                    # 词法 / hashing 对比
py -3.11 -m app.eval.retrieval_eval --extended --sweep            # top_k × dense_weight 参数扫描，输出 CSV
py -3.11 -m app.eval.retrieval_eval --extended --gate             # 与基线比，超容差或低于红线退出码 1
py -3.11 -m app.eval.retrieval_eval --extended --export-mteb data/logs/mteb
py -3.11 -m app.eval.tool_search_eval --top-k 5                  # 需 MCP 中台在跑，评 search_tools
py -3.11 -m app.eval.ragas_eval                                  # 需 live 模型，Mock 模式自动 SKIP
py -3.11 -m app.eval.retrieval_eval --labeled --persist          # 25 条场景样本（含负向），结果落库
```

- 场景样本：25 条覆盖 normal / ambiguity / boundary / regression / negative 各 5 条，每条带 `goal`；负向样本按「命中分数都低于 0.1」判正确拒答。实测词法 68%、hashing 72% 通过，regression 从 0% 提到 40%，但 hashing 的 ambiguity 从 60% 掉到 40%，说明语义层有噪声代价。
- 工具检索样本同样带场景：46 条（含 5 条负向），当前正负向整体通过率 0.8913；负向 0/5 暴露 `embedding-min-score=0.2` 过松，无关查询也会召回工具。
- 结果落库：`--persist` 写入 `eval_case` / `eval_result`，`GET /api/eval/history` 看历史运行，`GET /api/eval/tasks-overview` 看任务通过率与失败类型分布。

- 门槛规则：相对基线（`retrieval_baseline.json`）各指标允许下降 2%，且 Recall@5 不得低于 0.93；CI 里作为独立步骤跑。
- 最近一次扫描（离线 hashing）：`top_k=5` 最佳 NDCG 0.8992（dense_weight 0.9），`top_k=10` 最佳 NDCG 0.9185、Recall@5 1.0；默认配置仍保留 `top_k=5`，避免把更多候选塞进上下文。
- 工具检索 qrels：40 条 query / 13 个静态工具，当前配置（DashScope embedding + gte-rerank）Recall@5 1.0、NDCG@5 0.9456、MRR 0.9271；13 个工具下指标接近饱和，定位是回归基线而不是能力上限，可用 `--min-recall` 当门槛。
- 生成侧 RAGAS：20 条 Listing 卖点案例（reference 人工写、response 由项目模型基于上下文生成），当前 Faithfulness 0.8852、AnswerCorrectness 0.9215；同一模型自评存在乐观偏差，指标用于版本对比而非绝对值。
- 灰度发布、线上质量抽样与自动回流仍未接入；bad case 已能导出候选清单，人工确认后再合并进评测集。

## 线上监控与 bad case 回流

页面在运营工作台「系统 → 线上监控」（http://127.0.0.1:5173/online ），也可直接调接口：

- `GET /api/eval/online?days=7`：任务侧（总量、完成率、失败率、窗口新增、Gate 分布、未处理审核问题）+ MCP 审计侧（调用量、错误率、P50/P95/P99、每日调用、Top 工具）；中台不可用时返回 `mcp.available=false`，不影响任务侧。
- `GET /api/eval/bad-cases` 与 `/api/eval/bad-cases/export`：把人工改写、失败任务、未处理审核问题整理成候选评测样本，CSV 带 BOM，可直接用 Excel 打开。
- 近 7 天实测：MCP 235 次调用、错误率 10.21%、P95 469ms；任务完成率 89.07%、失败率 0.55%、未处理审核问题 2 条。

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

默认是 **Mock**，不请求外网，测试也强制 Mock。

| 方式 | 操作 | 生效方式 |
|---|---|---|
| 保持 Mock | `backend/.env` 里 `YF_MODEL_MODE=mock` | 确定性模板，零成本 |
| 平台配置（推荐） | 管理台「上游 API → model」填 `base_url / api_key / model_name` 并启用 | 30 秒内生效，换 Key/模型不用重启 |
| 本地覆盖 | `backend/.env` 或 `.env.local` 填 `YF_MODEL_MODE=live` + `YF_MODEL_*` | 平台不可用时回退到 env |
| 检查当前状态 | `GET /api/amazon/llm/status`（可加 `?profile=advice|listing|material|compliance`），返回 `mode`、`source=platform/env`、模型名与 `available` | — |
| 单 Agent 独立模型 | 管理台「Agent 管理」→ 选 Agent →「编辑原上游」，保存为 `model_<profile>` 独立配置；留空则跟随项目默认模型 | 约 30 秒同步，仅对当前 Agent 生效；切换服务地址必须重新填写密钥 |

G1/G3/G4 与 Listing/素材/合规的建议层按 `model_advice` / `model_listing` / `model_material` / `model_compliance` 逐级回退：项目配置 → default 项目 → `backend/.env`。

## 技术选型与取舍

| 选择 | 原因 | 代价 / 后续 |
|---|---|---|
| FastAPI + LangGraph | Gate、断点恢复、失败重试、可单测 | 状态机与契约维护成本更高 |
| SQLite 本地库 | clone 即跑，演示记录可整套入库 | 多实例写并发有限，生产换 MySQL/PG |
| MCP 中台统一治理 | 鉴权、审计、限流、截断只做一次 | 多一跳网络与运维成本 |
| 检索三段可替换：BM25 + 向量层 + 精排 | 素材 RAG 与工具检索同一套思路；默认零 Key 可跑，配 Key 切 DashScope embedding / gte-rerank | 语义与精排质量依赖外部服务，需关注延迟与费用 |
| 本地存储 + 可切 TOS | 离线可演示，素材随仓库提供 | 多实例需共享存储 |
| 内存锁默认、Redis 可选 | 单机零依赖，多实例一个开关 | 需要运维保障 Redis |

## 已完成 / 未完成

**已完成**：4 Agent + 4 Gate 主线、素材 RAG 子图、证据链与内容包导出、Amazon 上架包与 Listing Studio（合规检查 / 商品交付清单）、达人营销工作台（CreatorFlow 4 个达人 Agent，模拟数据）、React 工作台与 Vue 管理台、MCP 管理台「Agent 管理」（版本化执行规则、模型来源切换、业务指令）、MCP 工具治理（Token/角色/域 scope、审计、结果截断、逻辑分区、混合检索、call_tool）、离线 Tool 治理（定时扫描 + 相似度召回 + 规则判断 + 人工审核）、配置历史与回滚、项目维度、演示记录随仓库、Redis 锁与共享限流、一键 bootstrap 与全栈 Compose、检索三段可替换（素材 RAG 与工具检索均支持 hashing / OpenAI 兼容 embedding 与 DashScope 精排）。

**未完成 / 边界**：真实 Connector（供应商、Amazon SP-API、知虾全量字段）、真向量库（Milvus）、TOS 对象存储启用、MCP 协议会话跨实例（需粘滞路由）、其余治理 Job 场景（审计归档、配额巡检）、配置发布审批、配额与成本统计。

## 文档索引

- [系统架构说明（含 AI 参与与人工检查）](docs/13_系统架构说明.md) · [评测框架](docs/18_评测框架.md) · [Tool 数量治理方案](docs/16_Tool数量治理方案.md)
- [演示脚本](docs/03_演示脚本.md) · [10 分钟现场演示脚本](docs/14_10分钟演示脚本.md) · [团队协作与权限](docs/11_团队协作与权限.md) · [多实例部署](docs/12_多实例部署.md)
- [项目计划与步骤](docs/00_项目计划书_步骤书.md) · [JD 覆盖矩阵](docs/01_JD覆盖矩阵.md) · [功能清单](docs/04_功能清单.md)

## 开发过程

分阶段实施记录（Phase 1–13）、每阶段的验收点与当时的取舍，见 [项目计划与步骤](docs/00_项目计划书_步骤书.md)；当前能力与边界见上方「已完成 / 未完成」。

## Amazon 单品上架包（最小闭环）

面向 Amazon FBA 岗位的「选品之后」工具：输入商品、卖点、规格、关键词、评论和广告数据，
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
- [JD 覆盖矩阵](docs/01_JD覆盖矩阵.md)
- [参考项目分析](docs/02_参考项目分析.md)
- [演示脚本](docs/03_演示脚本.md)
- [功能清单](docs/04_功能清单.md)
- [RAG 参考与改造清单](docs/05_RAG参考与改造清单.md)
- [真实化改造方案（4 周）](docs/06_真实化改造方案.md)
- [技能与插件选型](docs/07_技能与插件选型.md)
- [东南亚数据源调研](docs/08_数据源调研.md)
- [插件短名单（含核实记录）](docs/09_插件短名单.md)
- [Amazon 上架包 MVP](docs/10_Amazon上架包MVP.md)
- [参考项目清单](references/README.md)

## 单位经济（Phase 12 第一块，已完成）

```powershell
cd backend
py -3.11 -m unittest discover -s tests -t . -v   # 111 个单测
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

- 数据：**81 条 Priceza 泰国公开商品**（价格、标题、店铺、商品链接），原始 HTML 在 `data/raw/priceza/`，结构化数据在 `data/candidates/th_home_storage.jsonl`，每条带 `source_url / fetched_at / content_hash / confidence`
- 采集：`cd backend && py -3.11 scripts/collect_priceza.py`（公开页、低频、只采 4 个类目页；不登录、不绕验证码）
- 候选 API：`GET /api/candidates?site=TH&limit=100`、`GET /api/candidates/meta`
- 合格判定：`GET /api/qualification/{candidate_id}`，三关（选品准入 / 素材合格 / 上架合规）由后端确定性计算；月销、评分未采集时标 `pending`，不假装通过
- 人工判定：`POST /api/qualification/{candidate_id}/decision`（approved / rejected）落 `candidate_decision` 表；`DELETE` 可撤销
- 前端：`选品采集` 页读真实候选（月销/评分显示「—」），`合格判定` 页调后端；`mock.js` 只保留给内容创作页做演示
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

检索指标来自扩展评测集（216 条素材 / 120 条 query，含同义词 query）；评论归因和广告诊断目前是示例商品 `prod_box_001`，页面上已标注。

![评测：先选对象再运行](<docs/screenshots/eval_scope.png>)

**人工确认**有三个入口：

- 任务列表顶部「有 N 个任务在等你确认」
- Agent 编排页「人工确认点（HITL）」：G1-G4 各自确认什么 + 当前待确认任务
- 任务详情「概览与 Gate」：具体确认按钮

![Agent 编排：HITL 与待确认任务](<docs/screenshots/agents_hitl.png>)

## MCP 工具台

8190 的管理台（本地 dev 模式为 5174）是独立的 Spring/Vue 治理端，需要 MySQL、管理员登录和初始化的工具/API 数据。
`scripts\bootstrap.ps1` 或 `docker compose` 会自动建库并导入演示记录；库没初始化时页面显示“没有公开 API”。

主应用侧新增 `/mcp`：直接读 FastAPI 工具目录，展示 16 个工具（10 个业务 + 6 个平台），带业务域、Scope、风险级别和标签；搜索框支持多词 AND 与中文连写词（「竞品价格」会命中竞品快照、供应商报价等）。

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

内部检索：need 分析 → BM25 + 词频余弦混合召回 Top20 → weighted / RRF / WRRF → 精排 Top5 → 阈值 0.75 → 兜底图。

任务详情「素材」tab 直接展示子图节点和状态；这不是 Microsoft GraphRAG，没有实体关系图/社区摘要。

![RAG 子图](<docs/screenshots/rag_graph.png>)

### 检索三段可替换（素材 RAG）

内部检索拆成可独立替换的三层，任意一层不可用都会自动回退，不阻塞出素材：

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

扩展集（24 个真实候选 × 9 类素材 = 216 素材，120 条中英文 query，含 24 条刻意避开标签词的同义词 query）：

| 配置 | Recall@5 | NDCG@5 | MRR |
|---|---|---|---|
| 词法 weighted | 0.95 | 0.8781 | 0.8542 |
| hashing 离线 | 0.9417 | 0.8987 | 0.8843 |
| DashScope embedding | 1.0 | 0.9732 | 0.9639 |
| embedding + gte-rerank | 1.0 | 0.9788 | 0.9715 |

真实 DashScope 工作空间实测（`text-embedding-v3` + `gte-rerank-v2`）：

- **工具检索**：4 条自然语言 query 的 Top1 全对；其中「有没有便宜一点的替代货源」与工具标签没有词面重合，仍召回 `supplier_quote`。热请求约 0.3–0.4s，冷启动首次约 3s（含 13 个工具文档向量化）。
- **素材 RAG**：20 条小集上语义层略低于词法（Recall@5 0.975 / NDCG@5 0.9438）；扩到 216 素材 / 120 query 后明显反超（NDCG@5 0.8781 → 0.9788）。说明小语料词法足够，素材库上量后语义层才有收益。
- 因此本机默认启用 `openai + dashscope`，仓库默认仍可一键切回 `none`；`/health` 会返回当前两层。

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
- 页面：`选品采集` 同一个候选池按**站点分类**（泰国 81 / 中国 24），宠物只是类目，不是独立池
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
- MCP 工具台：http://127.0.0.1:5173/mcp（FastAPI 工具目录，8 个工具）
- 独立 Vue 管理台：http://127.0.0.1:8190（本地 dev 模式 5174；MySQL `yf_listing_mcp` 已初始化；写入 2 个公开 HTTP API：候选池元信息、模型状态；本地 demo 账号 `demo-admin / admin123`）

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
scripts\smoke.ps1 -ApiOnly       # 只跑 API（61 项检查，允许 SKIP）
py -3.11 scripts\smoke_api.py --skip-mcp   # CI 模式：不依赖 MCP 平台
```

等价的手动命令：

```powershell
cd backend
python -m unittest discover -s tests -t .     # 216 条，约 11 秒；-t . 让测试库走临时目录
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


> 素材库页面已按反馈移除；素材数据仍用于合格判定第二关，数据引擎与管理台能力保留。

MCP 初始化、Token 和工具说明见 [mcp-platform/README-YF.md](mcp-platform/README-YF.md)。

Agent 已通过 `app/services/mcp_client.py` 接入 MCP ToolProvider：

```text
GET  /api/mcp-platform/tools                 # Agent 视角的工具目录（6 个业务工具 business=true）
POST /api/mcp-platform/tools/{name}/call     # 调用指定工具，body: {"arguments": {...}}
GET  /api/mcp-platform/demo                  # 6 个工具端到端演示
GET  /api/mcp-platform/tools/search?q=竞品价格&limit=5  # Tool Discovery TopN
```

工具目录带 `domain / scopes / tags / risk_level` 元数据，MCP 平台提供 `search_tools` 工具；当工具数量增长时先检索 TopN，再按需获取 Schema 调用。

默认 `YF_MODEL_MODE=mock`，不需要 API Key，也不会请求外网。端口用 8010 是为了避开本机已有的 8000 服务。

## 选品数据源

React 选品/内容/素材/合格页面当前读取 `frontend/public/ops/mock.js` 的本地 Shopee 快照，字段按知虾结构预留：itemid、价格、月销、历史销量、评分、评价数、店铺、站点、类目、关键词、7 日趋势、`image`。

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
docs/           计划书、JD 矩阵、参考分析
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
- 示例数据均为合成数据，不包含真实店铺、账号、买家信息或未授权品牌词。
- 平台规则会变化，规则表带 `verified` 日期，发布前需复核。
