# 多 Agent 编排与人工审批机制

> 本文只描述 `backend/app/graph/` 里的真实实现：父图、素材子图、4 个 Gate、Checkpoint、幂等、状态校验。
> 未实现的并发调度、统一超时框架、跨实例 Checkpoint 会在文中明确标出。

## 0. 一页结论

| 结论 | 证据 | 等级 |
|---|---|---|
| 父图 10 个节点、6 条条件边，主链路串行 | `parent_graph.py` | L1 |
| 素材匹配是唯一子图，3 个节点，不单独挂 Checkpointer | `skills/material/subgraph.py` | L1 |
| Checkpoint 用 SQLite `SqliteSaver`，`thread_id = task_id` | `graph/service.py` | L1 |
| Gate 用 `interrupt()` 挂起，`Command(resume=...)` 恢复 | `gates.py`、`service.py` | L1 |
| 顺序重复审批由 waiting 校验拒绝（409）；并发重复由任务锁拒绝（409）；「任务+关卡+动作+载荷摘要（G4 加版本）」幂等键是崩溃/极端并发的兜底 | `service.py`、`main.py` | L1 |
| 改稿升版本、旧审核 `STALE`、G4 校验报告版本 | `main.py`、`gates.py` | L1 |
| 任务级并发锁：内存 / Redis 两种后端 | `locks.py` | L1 |
| 没有任务派单队列、没有并发调度、没有节点级超时/退避 | 父图按边串行；素材 4 个 need 用列表推导串行；没有队列/Worker | L5 |
| Gate 节点恢复时从头重跑：先 upsert WAITING + record_event_once，再 interrupt、校验、upsert 最终状态；无外部副作用，但重跑会有短暂 WAITING 状态 | `gates.py` 文件头注释与 `execute_gate` | L1 |

## 1. 为什么选 LangGraph

| 方案 | 优点 | 在本项目的问题 |
|---|---|---|
| 单条 Prompt 链 | 实现最快 | 无法中断等待人工、无法断点恢复、失败只能整链重跑 |
| 自己写状态机 + 数据库 | 完全可控 | 中断/恢复、状态合并、幂等都要自己实现，测试成本高 |
| LangGraph | 原生 `interrupt` / Checkpoint / 条件边；节点可单测 | 引入框架依赖，State 需要可序列化，恢复语义要理解清楚 |

项目需要的三件事恰好是 LangGraph 的原生能力：

1. **人工 Gate**：流程跑到一半停下来，等人确认后继续；
2. **断点恢复**：运营隔天回来点通过，不能从头再跑；
3. **可测试**：每个节点是普通函数，可直接喂 State 断言输出。

需要付出的代价：

- State 必须是可 JSON 序列化的（`state.py` 文件头明确要求）；
- 恢复时节点会**从头重跑**，所以节点内不能有非幂等的外部写操作；
- Checkpoint 存在 SQLite，多实例共享需要共享存储（当前未做跨实例恢复）。

## 2. 父图与子图

### 2.1 父图

`build_parent_graph(checkpointer)`（[parent_graph.py](../backend/app/graph/parent_graph.py)）：

```mermaid
flowchart LR
    S([START]) --> A[selection_insight]
    A --> G1{gate_g1}
    G1 -->|continue| B[product_brief]
    G1 -->|end| E([END])
    B --> G2{gate_g2}
    G2 -->|continue| C[listing_creation]
    G2 -->|end| E
    C -->|continue| M[material_matching 子图]
    C -->|end| E
    M -->|continue| G3{gate_g3}
    M -->|end| E
    G3 -->|continue| D[compliance_review]
    G3 -->|end| E
    D --> G4{gate_g4}
    G4 -->|continue| F[finalize]
    G4 -->|end| E
    F --> E
```

菱形是 Gate 节点，`end` 表示驳回或失败。

父图职责：

- 决定工序顺序；
- 维护跨工序共享状态；
- 在 4 个 Gate 暂停/恢复；
- 不关心素材召回细节（子图内部）。

### 2.2 子图

素材子图（[subgraph.py](../backend/app/skills/material/subgraph.py)）：

```text
START → analyze_material_needs → match_materials → finalize_materials → END
```

- 子图不挂 Checkpointer，跨请求恢复由父图负责；
- 父图还接收 `current_node`；`material_matches` 每项带 `rerank_score` 与最多 5 条 `candidates`（供 G3 换图），这些会进入父状态；
- top20 召回候选、attempts 留在子图内部，避免父状态进一步膨胀。

### 2.3 为什么只有素材是子图

- 素材内部有「需求分析 → 召回 → 精排 → 兜底」的独立流程，且可能单独重跑某个 need；
- 选品/Listing/合规都是一个节点内完成，没有独立的可复用子流程；
- 把合规也拆子图会增加状态同步成本，当前收益不明显。

## 3. State 设计

`ListingTaskState`（[state.py](../backend/app/graph/state.py)）只放跨节点必须共享的结果：

| 分组 | 字段 | 说明 |
|---|---|---|
| 任务输入 | `task_id / platform / site / locale / category / mode / product_name / product_id / candidate / selection_advice / competitor_asins` | 建任务时写入；`selection_advice` 是建议文本 |
| 运行状态 | `status / current_node / content_revision / gate_status / last_gate / error_summary` | 前端与路由用 |
| 选品 | `opportunity_candidates / selected_opportunity / shopee_market` | 机会卡与选中项 |
| 方案 | `product_brief / supplier_comparison` | 产品方案与比价 |
| Listing | `listing_draft / listing_self_check / amazon_run` | 草稿与自查；`amazon_run` 由 `/api/tasks/{id}/amazon-runs` 写，不是图内节点 |
| 素材 | `material_task_id / material_matches` | 只放最终匹配 |
| 审核 | `review_issues / review_status / review_escalated / compliance_report` | 审核结果 |

不放进去的：

- 素材召回候选列表（子图内部）；
- 重试次数、工具调用步骤（`run_event`）；
- 大段竞品评论（技能内部读取，不写 State）。

控制上下文长度的方式：

1. State 只保留结构化结果，不保留原始文本；
2. 节点事件 `output_summary` 由调用方截断到 500 字符（`_node_event` / `_event` 取 `str(result)[:500]`）；`record_event` 本身不截断，Gate 的 `message` 也未截断；
3. 工具结果落库前截断（MCP `ToolResultLimiter`，默认 8000 字符）；
4. Prompt 只取当前节点需要的字段（如 Listing 只拿 Brief + 关键词 + 规则）。

## 4. 节点与条件边

### 4.1 节点实现方式

- 普通节点用 `@_node_event("name")` 装饰：记录 `NODE_STARTED` / `NODE_COMPLETED` / `NODE_FAILED`，异常转成 `status=FAILED`，不向上抛；
- Gate 节点**不能**套这个装饰器，否则 `interrupt()` 会被当成异常捕获（代码注释明确说明）；
- 子图节点自己写 `_event()`，因为父图装饰器不会进入子图。

### 4.2 条件边

| 条件边 | 判定 | 源码 |
|---|---|---|
| `route_after_gate` | `status in (REJECTED, FAILED)` → end，否则 continue | `gates.py` |
| `route_after_listing` | `status=FAILED` 或 `draft.status=LINT_FAILED` → end | `gates.py` |
| 子图 `_route` | `status=FAILED` → end | `subgraph.py` |

没有动态路由、没有模型决定下一个节点；路由是纯函数，可单测。

## 5. 任务派发、串行与并发

### 5.1 真实调度方式

- 建任务：`POST /api/tasks` 写 `listing_task`；
- 启动：`POST /api/tasks/{id}/run` 调 `ListingWorkflowService.start()`；
- 没有任务队列、没有 Worker 池、没有定时调度；
- 请求线程同步执行图，直到遇到 Gate 或结束。

### 5.2 哪些串行、哪些并行

| 环节 | 串行/并行 | 说明 |
|---|---|---|
| 父图节点 | 串行 | LangGraph 顺序边 |
| 素材 4 个 need | **串行** | `matching.match()` 用列表推导逐个 `match_one()` |
| 合规重写 | 串行 | 最多 3 轮，每轮基于上一轮结果 |
| 多个任务 | 可并行提交 | 但同一任务被锁互斥 |

**没有实现并行召回/并行 need 匹配**。素材只有 4 个 need，串行成本可接受；如果 need 增多，应改为线程池/异步并保留单 need 幂等。

### 5.3 并发控制

`locks.py`：

- `MemoryLockBackend`：进程内 `threading.Lock`，非阻塞；
- `RedisLockBackend`：`SET key token NX PX ttl`，释放用 Lua 校验 token；
- 锁的粒度是任务：`task:{task_id}`；
- 获取失败返回 409（`TaskBusy`）。

使用位置（`main.py`）：启动、Gate 恢复、内容编辑、方案编辑、重新审核、导出。

单测：`test_concurrent_run_is_rejected` 是手工占锁后验证 `/run` 返回 409，不是两个真实并发请求；真实并发/双跑没有测试。Redis 两例在默认端口无 Redis 时 skip；本机用 Compose 的 `6380` 复跑时 4/4 通过。

### 5.4 超时与重试

| 环节 | 超时 | 重试 |
|---|---|---|
| LLM 请求 | 90s | 仅在「内容为空且 finish_reason=length」时放大预算重试一次 |
| MCP 客户端 | 20s | 会话失效重建一次；其他错误不重试 |
| embedding | 8s | 失败回退词法，冷却 30s |
| rerank | 8s | 失败保持融合分，冷却 30s |
| 素材匹配 | — | 最多 3 次查询变体 |
| 节点级 | **无统一超时** | **无退避/重试框架** |

这是明确的缺口：如果某个节点卡在外部调用，只能依赖各客户端自己的超时；没有「节点超时 → 标记失败 → 人工重试」的统一机制。

## 6. Checkpoint 与断点续跑

### 6.1 保存

```python
conn = sqlite3.connect(settings.checkpoints_path, check_same_thread=False)
saver = SqliteSaver(conn)
graph = build_parent_graph(saver)   # 必须是持久化实现
```

- `thread_id = task_id`，一个任务一条线程；
- 状态、待执行节点、中断信息都存在 `data/checkpoints.db`；
- 删除任务时 `purge()` 删除 `writes` 与 `checkpoints` 中该线程的数据。

### 6.2 恢复

```mermaid
sequenceDiagram
    participant U as 运营
    participant API as FastAPI
    participant S as WorkflowService
    participant G as LangGraph
    participant DB as SQLite

    G->>DB: 跑到 gate_g2，interrupt() 挂起
    G-->>API: 返回当前状态（next=gate_g2）
    API-->>U: WAITING_GATE，等待确认
    U->>API: POST /gates/G2/resume {brief_id, APPROVE}
    API->>API: 角色校验 + 任务锁
    API->>S: resume(task_id, G2, payload)
    S->>DB: 查 waiting gate 是否为 G2
    S->>G: get_state() 取当前 values
    S->>S: validate_gate_resume() + 幂等键
    S->>G: Command(resume=payload)
    G->>G: 从 gate_g2 开头重跑，interrupt 返回 payload
    G->>DB: 写 Gate 状态 + 事件，继续 product_brief 下游
    S-->>API: 最新状态
    API-->>U: 200
```

关键语义：

1. 恢复时 LangGraph 会**从头重跑 Gate 节点**：先 upsert WAITING + `record_event_once`，再 `interrupt` 取 resume 值、校验、upsert 最终状态。这里没有外部副作用，写库是幂等的，但重跑会有短暂的 WAITING 状态；
2. `start()` 如果发现 `snapshot.values` 非空，直接返回当前状态，不会重跑链路；
3. `resume()` 先检查 `get_waiting_gate()` 与请求 Gate 是否一致，不一致拒绝；
4. 恢复成功后 `_after_invoke()` 根据 `get_waiting_gate()` 把任务状态改成 `WAITING_GATE` 或结果状态。

### 6.3 断点续跑的边界

- 只支持「同一进程/同一 SQLite 文件」恢复；多实例共享 Checkpoint 未实现；
- 子图不单独保存 Checkpoint，恢复粒度是父图 Gate；
- 如果 Gate 恢复过程中进程崩溃，幂等键已写入但图未推进，重试会直接返回当前状态（可能卡住），需要人工清理 `idempotency_key`；另一个窗口是 Gate 状态已写 APPROVED 但图未完成，任务可能停在 RUNNING，重试会在 waiting 校验被拒。两种都需要按 `task_gate` 与 `run_event` 人工修复（已知风险）；
- Checkpoint 表结构由 LangGraph 管理，没有迁移脚本。

## 7. 幂等：避免重复执行与重复审批

### 7.1 Gate 恢复幂等

`service.resume()`：

```text
payload_key = json.dumps(payload.payload, sort_keys=True)
digest = sha1(payload_key)[:12]
idem_key = f"gate:{task_id}:{gate_code}:{action}:{digest}"
G4 追加 ":r{content_revision}"

if not reserve_idempotency(idem_key):
    return 当前状态          # 已经恢复过，不重复执行
try:
    graph.invoke(Command(resume=...))
except:
    release_idempotency(idem_key)   # 失败释放，允许重试
    raise
```

- 同一任务、同一关卡、同一动作、同一载荷 → 只执行一次；
- G4 额外带内容版本：改稿后同一「批准」动作可以重新审批新版本；
- 载荷不同（例如换了 `brief_id`）会生成不同 key，但此时 Gate 已不在 WAITING，`get_waiting_gate()` 会先拒绝。

### 7.2 事件幂等

Gate 节点恢复会重跑，`record_event_once()` 用 `task_id:gate[:r]` 作为 key，避免重复写 `GATE_WAITING` / `GATE_RESUMED`。

### 7.3 业务写幂等

| 写操作 | 幂等方式 |
|---|---|
| `task_gate` | `ON CONFLICT(task_id, gate_code) DO UPDATE` |
| `material_need` | id = `need_{task}_r{rev}_{need_id}` |
| `material_match` | id = `match_{task}_r{rev}_{need_id}` |
| `listing_draft` | id = `draft_{task}_r{rev}` |
| `review_run` | id = `review_{task}_r{rev}` |
| `compliance_report` | 同 review_run id，`ON CONFLICT DO UPDATE` |
| `evidence_item` | `ON CONFLICT(id) DO UPDATE` |
| 素材任务 | `ON CONFLICT(id) DO UPDATE` |

## 8. 四个 Gate 的业务含义

| Gate | 名称 | 谁审批 | 审什么 | 服务端校验 |
|---|---|---|---|---|
| G1 | 选题确认 | ADMIN / OPERATOR | 选哪个机会、为什么 | `opportunity_id` 必须属于本轮 `opportunity_candidates` |
| G2 | 方案确认 | ADMIN / OPERATOR | 卖点、规格、成本、目标价 | `APPROVE` 时 `brief_id` 必须等于当前 `product_brief.brief_id`；改价下限在 `PUT /brief` 校验（不在 G2 resume）；`brief_id` 不随编辑变化、`version` 每次编辑 +1，G2 目前不校验 `version`（旧页面可批准新版本） |
| G3 | 素材任务 | ADMIN / OPERATOR | 每个 need 的素材是否合格 | `material_task_id` 匹配；所有 need 的 `material_review.status=APPROVED`；当前不校验 `content_revision`，旧确认可能跨版本复用 |
| G4 | 内容审核 | ADMIN / REVIEWER | 合规结论、文案、图片 | `APPROVE` 要求当前 review run 的 OPEN ERROR=0；`IGNORE` 必须填 reason，`MODIFY` 也可用；`IGNORE`/`MODIFY` 不要求 OPEN ERROR=0，且都会被 `has_current_final_approval` 视为最终审批（可导出）。G1–G3 不允许 IGNORE |

角色权限代码：`main.py` 的 `GATE_ROLES`。仅在 `auth_enabled=True` 时用登录身份覆盖请求体里的 `operator`；`test_operator_identity_is_not_spoofable` 目前只断言 200/事件/WAITING，未断言落库审批人。逐 need 素材确认的 `reviewer` 仍取请求体，且无角色校验/任务锁（待补）。

## 9. 驳回、改稿与回流

### 9.1 驳回

`execute_gate()`：

- `REJECT` → `gate_status=REJECTED`，`status=REJECTED`，`error_summary=reason`；
- `route_after_gate` 看到 REJECTED → END；
- 任务不能继续，也不能被 `rereview()`（已拒绝的任务直接拒绝）。

### 9.2 改稿后重审

```mermaid
stateDiagram-v2
    [*] --> RUNNING
    RUNNING --> WAITING_GATE: 到达 G1/G2/G3/G4
    WAITING_GATE --> RUNNING: APPROVE / MODIFY
    WAITING_GATE --> REJECTED: REJECT
    WAITING_GATE --> REVIEW_STALE: 修改内容（G4 前）
    REVIEW_STALE --> WAITING_GATE: 重新审核
    RUNNING --> COMPLETED: finalize
    RUNNING --> FAILED: listing Lint ERROR / 子图异常；pre-gate 异常会进 Gate
    COMPLETED --> REVIEW_STALE: 已批准后再改稿
    REVIEW_STALE --> WAITING_GATE: 重新审核（新版本）
```

`PUT /api/tasks/{id}/content`：

1. 校验 `expected_revision`（乐观锁），防止旧页面覆盖新版本；
2. `content_revision += 1`，重跑 Lint/规格校验；
3. 旧 `compliance_report` 标记 `stale=True`，写 `stale_since / stale_reason`；
4. 状态置 `REVIEW_STALE`，`review_status=STALE`；
5. 记录 `CONTENT_EDITED` 事件。

`POST /api/tasks/{id}/re-review`（`service.rereview()`）：

- 已可导出 → 直接返回；
- 正在等 G3 → 把状态推回 `gate_g3`；
- 素材已确认 → 从 `gate_g3` 之后继续，重新跑合规审核；
- 素材未确认 → 从 `listing_creation` 继续；
- 已取消/拒绝 → 拒绝。

### 9.3 为什么旧审核不会继续生效

三层：

1. `current_review_run_id()` 检查 `review_status == STALE`、`report.stale`、`report.content_revision == state.content_revision`，任一不符返回 None；
2. G4 `validate_gate_resume()` 在恢复图之前就拒绝（`当前 Listing 版本需要重新审核`）；
3. `has_current_final_approval()` 导出前再校验一次 Gate 载荷里的 `content_revision` 是否等于当前版本。该函数接受 `APPROVED` / `IGNORED` / `MODIFIED`；`IGNORED` / `MODIFIED` 即使有 OPEN ERROR 也可导出。

注意：G3 素材确认按 `(task_id, need_id)` 保存，不绑定 `content_revision`。G3 等待时改稿再 `rereview` 会直接回 G3，不重跑素材，旧确认可能跨版本复用；这是当前实现的缺口。

对应测试：

- `test_content_edit_marks_review_stale_then_rereview`
- `test_g4_requires_current_review_and_reopens_after_approved_content_changes`

## 10. 状态污染、越权与错误迁移

| 风险 | 防护 |
|---|---|
| 前端伪造 `opportunity_id` | G1 从 State 的候选列表反查，不在列表直接拒绝 |
| 前端伪造 `brief_id` | G2 与 State 当前 Brief 比对 |
| 前端伪造 `material_task_id` | G3 与 State 比对 |
| 旧页面提交旧版本 | 内容编辑 `expected_revision` 可选（不传就不校验）；G4 payload 的 `content_revision` 也可选，主要绑定是当前 review run；G2 无版本保护、G3 不绑 `content_revision` |
| 越权审批 | `GATE_ROLES`；G4 仅 REVIEWER/ADMIN；`test_reviewer_cannot_resume_operator_gate`。逐 need 素材确认是独立入口，当前无角色校验（待补） |
| 冒签审批人 | 审批人由登录身份覆盖，忽略请求体 `operator` |
| 重复推进 | waiting 校验 + 任务锁；幂等键是崩溃/极端并发兜底 |
| 并发写同一任务 | 任务锁（内存/Redis） |
| 错误状态迁移 | 没有「任意设置状态」的公开接口；所有迁移都在节点/Gate/编辑接口内 |
| 子图失败污染父状态 | 子图只返回 `material_matches` 或 FAILED，父图条件边结束 |
| State 不可序列化 | `state.py` 要求所有值可 JSON 序列化；Pydantic `model_dump(mode="json")` |

仍然存在的风险：

- `status` 字段是字符串，没有数据库级枚举约束；
- `task_gate` 没有「只能从 WAITING 迁移」的数据库约束，靠代码保证；
- 管理员可以直接改数据库，这不在应用层防护范围内。

## 11. 测试证据

| 行为 | 测试 |
|---|---|
| 重复 Gate 提交被拒 | `test_api.py::test_duplicate_gate_resume_rejected` |
| 改稿后审核过期并重审 | `test_api.py::test_content_edit_marks_review_stale_then_rereview` |
| 已批准后再改稿需重审 | `test_api.py::test_g4_requires_current_review_and_reopens_after_approved_content_changes` |
| 并发启动被拒 | `test_api.py::test_concurrent_run_is_rejected` |
| 审核角色不能操作 G1–G3 | `test_api.py::test_reviewer_cannot_resume_operator_gate` |
| 审批人不可冒签 | `test_api.py::test_operator_identity_is_not_spoofable` |
| 方案改价不得低于盈亏价 | `test_api.py::test_update_brief_rejects_price_below_break_even` |
| 任务锁 Redis 语义 | `test_locks_redis.py`（默认端口无 Redis 时 skip；本机 Compose 6380 上 4/4 通过） |
| MCP 会话恢复 | `test_mcp_session.py` |

本次本机运行：`Ran 235 tests, OK (skipped=2)`；2 个 skip 是默认 `6379` 无 Redis，改用 Compose `6380` 后 4 条 Redis 锁用例全部通过。

## 12. 局限

1. 没有任务派单/队列/Worker，启动是同步调用；
2. 没有并行调度，素材 need 串行；
3. 没有节点级超时、退避、死信队列；
4. 幂等键在崩溃后不会自动释放，可能卡住恢复；
5. Checkpoint 只支持单机 SQLite，多实例共享未实现；
6. 子图不持久化，恢复粒度只到父图 Gate；
7. 没有「撤销审批」；驳回后只能新建任务；
8. 状态机没有数据库级约束，靠代码与测试保证；
9. `rereview` 的 `update_state(as_node=...)` 依赖对 LangGraph 语义的理解，属于高维护成本点。

## 13. 下一步

| 优先级 | 事项 | 验收 |
|---|---|---|
| P0 | 节点级超时与失败重试（带退避、最大次数） | 单测模拟超时，任务进入 FAILED 可重试 |
| P0 | 幂等键加 TTL / 启动清理 | 崩溃后可恢复 |
| P1 | 素材 need 并行匹配 | 4 need 并发，结果顺序稳定 |
| P1 | 多实例共享 Checkpoint（Postgres/Redis） | 两实例交替恢复同一任务 |
| P2 | 任务队列（Redis Stream/MQ） | 启动异步化，可观测排队时长 |
| P2 | 审批撤销与二次确认 | 审计可追溯 |

## 14. 常见追问与回答

**Q1：为什么 Gate 恢复要重跑节点？会不会重复写？**
LangGraph 的恢复语义如此。因此 Gate 节点恢复时会先 upsert WAITING + `record_event_once`，再 `interrupt` 取 resume 值、校验、upsert 最终状态；不创建外部副作用，重复执行结果一致，但重跑会有短暂的 WAITING 状态。

**Q2：连续点两次通过会怎样？**
第一次恢复后 Gate 已离开 WAITING；第二次请求在 `get_waiting_gate()` 处被拒（409）；并发请求由任务锁拒绝（409）；只有 gate 仍处于 WAITING、但幂等键已写入的崩溃/极端并发场景，才会返回当前状态。

**Q3：改稿后旧审核为什么不能复用？**
审核报告绑定 `content_revision`，改稿后版本不一致，`current_review_run_id()` 返回 None，G4 直接拒绝；旧报告标记 `STALE`。G3 的逐 need 素材确认是例外：它不绑定 `content_revision`，旧确认可能跨版本复用。

**Q4：G3 为什么要求每个 need 都确认？**
素材是逐张使用的，只要有一张没确认，导出就可能带错图；G3 的校验会返回未确认的 need 列表，要求先处理。但 G3 当前不校验 `content_revision`，改稿后旧确认不会自动失效。

**Q5：多实例部署会怎样？**
业务 API 无状态，可轮询；但进程内有 `_service` 单例与内存锁后端。任务锁可切 Redis；Checkpoint 仍在 SQLite，跨实例恢复不保证。多实例需要 Redis 锁 + 共享 Checkpoint（未实现）；MCP 会话必须粘滞路由。

**Q6：为什么不用消息队列？**
当前是单机演示与低频任务，同步执行足够；引入 MQ 会增加部署与幂等复杂度。缺口已记录在「下一步」。

**Q7：状态字段是字符串，怎么防止写错？**
应用层只有固定入口会写状态，且测试覆盖主要迁移；数据库层没有枚举约束，这是已知边界。

**Q8：如果运营在 G2 改了价，方案版本怎么变？**
方案编辑走独立接口，写 `product_brief_history`；`version` 每次编辑 +1，`brief_id` 不变。G2 只校验 `brief_id`，不校验 `version`，所以旧页面可以批准新版本，需补 `brief_version` 校验。改价不得低于盈亏价在 PUT 接口校验，不在 G2 resume。
