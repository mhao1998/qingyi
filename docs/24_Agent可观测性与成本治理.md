# Agent 可观测性与成本治理

> 本文区分「已经能看到的」与「还没有的」：访问日志、请求 ID、节点事件、MCP 审计、在线看板已实现；Token 成本核算、告警、自动化率指标尚未实现。
> 数据来源全部是本地代码与表结构，不引用生产环境数字。

## 0. 一页结论

| 能力 | 现状 | 证据 | 等级 |
|---|---|---|---|
| 请求 ID 串联 | 已实现：沿用 `X-Request-ID`，响应头回传 | `observability.py`、`main.py` 中间件 | L1 |
| 结构化访问日志 | 已实现：单行 JSON，含 method/path/status/duration/user | `JsonFormatter` | L1 |
| 进程内指标 | 已实现：按路由模板计数、P50/P95/max、5xx | `Metrics` | L1 |
| Prometheus 端点 | 已实现：只输出请求计数与存活 | `/metrics` | L1 |
| 节点级事件 | 已实现：开始/结束/失败 + 耗时 + 摘要 | `run_event` | L1 |
| 工具决策/调用 | 已实现：`TOOL_DECISION` / `TOOL_CALL` | `tool_runner.py` | L1 |
| MCP 调用审计 | 已实现：工具、参数/响应摘要、状态、耗时 | `mcp_audit_log` | L1 |
| 在线看板 | 已实现：调用量/错误率/P95/任务完成率/bad case | `/online` 页 | L1 |
| Token 采集 | 部分：只有 Amazon A/B 链路记录 usage | `amazon/llm.py`、`pipeline.py` | L3 |
| 单任务成本核算 | 未实现 | — | L5 |
| Prompt 版本追踪 | 未实现：Prompt 模板无版本；Agent 业务指令有 `revision` 且会注入调用，但未与调用绑定，调用日志也不记录 | — | L5 |
| 异常告警 | 未实现 | — | L5 |
| 重试率/人工介入率/自动化率 | 未实现（原始事件分散在 `run_event`；`task_gate` 是覆盖式当前状态，不是流水） | `run_event` / `task_gate` | L3 |
| 跨服务 trace | 部分：无统一 trace_id，MCP 审计无 request_id | `mcp_audit_log` 表结构 | L3 |

## 1. ID 体系与关联

| ID | 生成位置 | 作用 | 能否跨服务 |
|---|---|---|---|
| `request_id` | `new_request_id()`，沿用上游 `X-Request-ID` | 一次 HTTP 请求的日志关联 | 否（MCP 审计不存） |
| `task_id` | 建任务时生成 | 业务主键，Checkpoint `thread_id` | 否（当前未传给 MCP；审计表也无 `task_id` 列） |
| `route_id` | `agent_router.route()` | Agent 路由审计 | 否（独立 JSONL） |
| `review_run_id` | `review_{task}_r{rev}` | 审核报告与问题关联 | 否 |
| `run_id`（评测） | `dataset:variant:timestamp` | 评测历史 | 否 |
| `material_task_id` | `mt_{task}_r{rev}` | 素材任务 | 否 |

真实的关联方式：

```text
HTTP 访问日志：request_id + 路由模板 path + user（不含真实 task_id）
run_event：task_id + node + event_type（不含 request_id）
review：review_run_id + review_issue
MCP 审计：user + tool_name + 时间 + 参数摘要（无 request_id/task_id）
```

结论：**分层可查，但 HTTP ↔ 业务 ↔ MCP 之间没有共同主键，只能按时间 / 用户 / 参数近似关联**。没有 W3C traceparent、没有 OpenTelemetry。若要做真正的链路追踪，需要给访问日志补真实 `task_id`、给 `run_event` 补 `request_id`，并让 MCP 客户端透传请求标识、审计表落库。

## 2. 访问日志与进程内指标

### 2.1 访问日志

`JsonFormatter` 输出：

```json
{"ts":"2026-12-28T15:47:30.356+00:00","level":"INFO","logger":"qingyi","msg":"request",
 "request_id":"e7087f5de25c","event":"request","method":"POST","path":"/api/auth/login",
 "status":200,"duration_ms":86.4,"user":"admin"}
```

- `path` 用路由模板（如 `/api/tasks/{task_id}/state`），避免任务 ID 造成标签爆炸；
- 401/500 也会被记录（中间件在最外层）；
- 日志写 `data/logs/backend.out.log`（`scripts/backend.ps1` 重定向；容器日志走 `docker logs`）。

### 2.2 进程内指标

`Metrics`：

| 能力 | 实现 | 局限 |
|---|---|---|
| 请求计数 | `(method, path, status) → count` | 进程内，重启清零 |
| 延迟 | 每个 `(method, path)` 保留最近 500 条，超过删前 100 | 近似分位，不是全量 |
| P50/P95 | `_percentile()` 取最近 500 条 | 没有 P99 |
| 5xx | 按状态码前缀统计 | 无错误类型 |
| 路由上限 | 超过 300 条路由整体清空 | 长尾会丢历史 |

`/metrics` 只输出：

```text
qingyi_up 1
qingyi_http_requests_total{method="GET",path="/health",status="200"} 12
```

没有 histogram、没有 summary、没有业务指标。`/api/system/metrics` 返回人看的 JSON（总请求、5xx、各路由 P50/P95/max）。

## 3. Agent 节点与工具事件

`run_event` 表字段：`task_id / node / event_type / status / input_summary / output_summary / error / duration_ms / created_at`。

注意：`input_summary` 当前没有任何写入方（恒为 NULL）；实际使用的是 `output_summary` 与 `error`。素材子图只写 `COMPLETED` / `FAILED`，没有 `NODE_STARTED`，也没有 `duration_ms`。

| 事件 | 写入位置 | 内容 |
|---|---|---|
| `RUN_STARTED` | `service.start()` | 任务启动 |
| `NODE_STARTED` / `NODE_COMPLETED` / `NODE_FAILED` | `_node_event` | 节点耗时、结果摘要（截断 500）、异常 |
| `GATE_WAITING` / `GATE_RESUMED` | `execute_gate()` | Gate 等待/恢复，幂等 |
| `GATE_RESUME_REQUESTED` | `service.resume()` | 谁在什么时候请求恢复 |
| `TOOL_DECISION` | `tool_runner.choose()` | 模型选了哪个工具、理由、是否非法 |
| `TOOL_CALL` | `tool_runner.run()`、素材检索 | 工具名/参数/结果摘要/失败原因 |
| `CONTENT_EDITED` | 内容编辑接口 | 新版本、Lint 数、审核过期 |
| `RE_REVIEWED` | `rereview()` | 重审结果 |

此外还有 `TOOL_ERROR`、`REVIEW_ESCALATED`、`MATERIAL_REVIEW`、`BRIEF_UPDATED`、`AMAZON_RUN_LINKED`、`TASK_CANCELLED` 等事件，完整清单以 `repository.record_event` 的调用点为准。

局限：

- 没有 `trace_id`、没有 `request_id`；
- 没有 `model` / `prompt_version` / token 字段；
- `output_summary` 是字符串，不可结构化聚合；
- 子图节点用 `node` 名区分（`material_need_analysis` / `material_rerank` / `material_finalize`），但没有父子层级字段。

## 4. MCP 调用审计

`mcp_audit_log`：

| 字段 | 内容 |
|---|---|
| `user_id / user_name` | Token 对应用户 |
| `tool_name` | 工具名（截断 128） |
| `request_params` | 参数摘要（截断 500） |
| `response_summary` | 响应摘要（截断 500） |
| `status` | `SUCCESS` / `ERROR` |
| `error_message` | 错误信息（截断 500） |
| `duration_ms` | 耗时 |

写入点：`McpToolsCallFilter`（跨域 / 权限 / 内置工具 / 异常）、`DynamicToolService`（动态工具）、`McpPromptsFilter` / `McpResourcesFilter` / `PromptRuntimeTools`（Prompt / Resource）。

聚合接口：`GET /api/internal/audit-metrics?days=7`（`X-Internal-Token`）：

- 调用量、成功数、错误率；
- P50/P95/P99（最近秩法）；
- 每日调用、Top5 工具；
- `sampled` 标记：`findSince` 取窗口内最近 5000 条（只含 `id / create_time / tool_name / status / duration_ms` 五列）；`total >= 5000` 时为 true，表示**结果被截断**，不是全量。

缺失：

- 没有 `request_id` / `trace_id` / `task_id`；
- 没有 Token 维度成本；
- 没有按工具/用户的分位与错误率；
- 没有慢调用明细（只有 Top 工具）。

## 5. 看板

### 5.1 线上监控页

`frontend/src/pages/OnlinePage.tsx`：

- 四张指标卡：MCP 调用量、错误率、P95、全量任务完成率；
- 每日调用量（MCP 不可用时回退「每日新增任务」）；
- Top5 高频工具；
- 任务状态 / Gate 状态 / 未处理审核问题；
- bad case 列表 + CSV 导出。

数据接口：`GET /api/eval/online?days=7`、`GET /api/eval/bad-cases`。

### 5.2 评测页

`frontend/src/pages/EvalPage.tsx`：

- 任务级六项检查（证据链/结构/Lint/合规/规则/Gate）；
- 任务通过率与失败类型分布（`/api/eval/tasks-overview`）；
- 最近评测运行（`/api/eval/history`）；
- 检索五项指标（来自 `/api/eval/summary`）。

## 6. Token 与成本

### 6.1 已采集

| 链路 | 采集内容 | 位置 |
|---|---|---|
| Amazon A/B 生成 | `prompt_tokens / completion_tokens / total_tokens`；`eval.token_cost = total_tokens` | `amazon/llm.py`、`amazon/pipeline.py` |
| 主图/Listing 建议层 | `llm.chat()` 返回 usage，但调用方用 `_usage` 丢弃 | `gate_advice.py`、`brief_advice.py`、`material_advice.py`、`tool_runner.py` |
| 素材检索 | embedding/rerank 调用次数未记录 | — |
| MCP 工具 | 只有耗时，没有 token/费用 | — |

补充：`listing_preview.py`、`agent_profiles.py`、`skills/material/tool_agent.py`、`ragas_eval.py` 也会丢弃 usage；`llm.chat()` 在重试时会覆盖第一次的 usage；Amazon run 只把 token 写进 `payload_json`，没有模型名或独立列。

### 6.2 没有的

- 没有模型价格表（输入/输出单价）；
- 没有按任务/商品/节点聚合的 token 与费用；
- 没有 embedding/rerank 调用量计费；
- 没有预算与配额；
- 没有「单次上架包成本」指标。

因此文档不能声称「单任务成本 X 元」；只能说明 token 字段在 Amazon 链路存在。

### 6.3 建议的核算模型

```text
单次 LLM 调用成本 =
  prompt_tokens/1e6 × input_price
+ completion_tokens/1e6 × output_price

单任务成本 =
  Σ LLM 调用成本
+ Σ embedding 调用量（按 token 或次数）
+ Σ rerank 调用量（按次数）
+ 基础设施分摊（可选）
```

需要新增一张 `llm_usage` 表：

| 字段 | 说明 |
|---|---|
| `id` | 主键 |
| `request_id` | 关联 HTTP 请求 |
| `task_id` / `node` | 归属 |
| `profile` | Agent 维度 |
| `model` / `model_source` | 实际使用的模型与来源（platform/env） |
| `prompt_version` | Prompt 模板版本 |
| `prompt_tokens` / `completion_tokens` | 用量 |
| `latency_ms` | 耗时 |
| `unit_price_in/out` | 快照单价 |
| `cost` | 计算值 |
| `created_at` | 时间 |

并补：

- embedding/rerank 的调用日志（provider、model、doc 数、耗时、是否回退）；
- 成本看板：按天/任务/节点的 P50/P95 成本；
- 预算告警：单任务超阈值、日累计超阈值。

### 6.4 现有代码改造点

| 位置 | 改造 |
|---|---|
| `llm.chat()` | 返回 usage 后写 `llm_usage`，不要只返回给调用方 |
| `tool_runner` / `*_advice` | 把 `_usage` 落库 |
| `OpenAIEmbeddingProvider.embed()` | 记录 batch 大小、耗时、是否命中缓存 |
| `DashScopeReranker.rerank()` | 记录候选数、耗时、是否回退 |
| `run_event` | 增加 `model / prompt_version / usage` 可空字段，或单独表关联 |

## 7. 业务指标：哪些能算，哪些不能

| 指标 | 定义 | 现状 |
|---|---|---|
| 调用量 | MCP 审计条数 | 已实现 |
| 错误率 | 非 SUCCESS / 总数 | 已实现 |
| P50/P95/P99（MCP） | 审计耗时 | 已实现 |
| P50/P95（后端） | 进程内最近 500 条 | 已实现 |
| 任务完成率 | COMPLETED / 总任务 | 已实现 |
| 失败率 | FAILED / 总任务 | 已实现 |
| Gate 分布 | `task_gate` 按状态计数 | 已实现 |
| 审核通过率 | G4 APPROVED / G4 决策数 | **未单独暴露**。`task_gate` 每个任务每个 Gate 只保留当前状态（覆盖式），可算当前状态分布；按次决策通过率需从 `run_event` 的 `GATE_RESUMED` 聚合，或新增 gate 决策流水表 |
| 人工介入率 | 有 Gate 操作的任务 / 完成任务 | **未实现** |
| 自动化率 | 无 `CONTENT_EDITED`、无 `MATERIAL_REVIEW`、无 `BRIEF_UPDATED`、4 个 Gate 一次通过 / 完成任务 | **未实现** |
| 重试率 | 素材检索 `attempt > 1` 次数 / attempt 总数，或 `TOOL_ERROR` 与 `TOOL_CALL(FAILED)` 分开统计 | **未实现**（无聚合；素材检索尝试以 `RUNNING` 记录，不能直接当失败） |
| 单任务成本 | 见 §6 | **未实现** |
| 端到端 P95 | 任务创建到完成 | **未实现** |

口径公式（便于后续实现时统一）：

```text
MCP 成功率      = SUCCESS / total
MCP 错误率      = (total - SUCCESS) / total
重试率          = 素材检索 attempt>1 次数 / attempt 总数（或 TOOL_ERROR 与 TOOL_CALL(FAILED) 分开统计）
人工介入率      = 有 Gate 操作的任务数 / 完成任务数
自动化率        = 无 CONTENT_EDITED / MATERIAL_REVIEW / BRIEF_UPDATED 且 4 个 Gate 一次通过的任务数 / 完成任务数
G4 审核通过率   = G4 APPROVED|IGNORED|MODIFIED / G4 决策总数
单任务成本      = Σ LLM 调用成本 + Σ embedding/rerank 调用成本
```

注意：这些公式里只有 MCP 成功率/错误率当前有接口直接返回；任务完成率/失败率/Gate 分布虽由 `/api/eval/online` 返回，但不在这组公式里。其余需要新增查询、事件字段或决策流水表，不能从现有页面直接读到；`content_revision` 也不能当“人工改写”标志。


## 8. 告警

当前没有：

- 没有阈值规则、没有通知渠道（邮件/飞书/Webhook）；
- 没有异常基线（错误率突增、P95 突增、任务卡在 Gate 超时）；
- 没有告警去重/抑制。

建议最小实现：

1. 数据源：`/api/internal/audit-metrics`、`task_metrics`、`run_event`；
2. 规则：错误率 > 5%、P95 > 2s、Gate 等待 > 24h、失败率 > 2%；
3. 通知：飞书 Webhook（项目已在 Feishu MCP 侧有集成基础，但未接告警）；
4. 去重：同一规则 10 分钟内只发一次；
5. 记录：告警事件落表，可回看。

## 9. 局限

1. 指标是进程内近似值，重启丢失，多实例不聚合；
2. `/metrics` 没有 histogram，Prometheus 无法直接算分位；
3. 没有 trace_id，跨服务只能近似关联；
4. 没有 model/prompt 版本绑定，无法回答「哪版 Prompt 导致」；
5. Token 只在 Amazon 链路采集，主链路丢弃；
6. 没有成本、预算、告警；
7. 自动化率/人工介入率没有口径与实现；
8. MCP 审计 500 字符截断，复杂参数可能丢失；
9. MCP 指标窗口内最多 5000 条，超出截断（`sampled=true`）；不是全量，`mcp_audit_log` 也没有 `create_time` 索引。

## 10. 下一步

| 优先级 | 事项 | 验收 |
|---|---|---|
| P0 | `llm_usage` 表 + `llm.chat()` 落库 | 能按任务汇总 token |
| P0 | `run_event` 增加 `trace_id` / `error_type` | 跨节点、跨服务可关联 |
| P1 | 成本快照与单任务成本看板 | 页面显示每任务费用 |
| P1 | 重试率/人工介入率/自动化率口径与接口 | 指标卡可解释 |
| P1 | 告警规则 + 飞书通知 | 错误率突增 5 分钟内通知 |
| P2 | Prometheus histogram + 多实例聚合 | Grafana 可直接查 P95 |
| P2 | Prompt 版本与调用绑定 | 可回滚、可归因 |

## 11. 常见追问与回答

**Q1：一个请求怎么串起来？**
HTTP 层用 `request_id`，业务层用 `task_id`，审核用 `review_run_id`；但跨到 MCP 没有统一 trace，只能按时间 + 工具 + 参数近似关联。

**Q2：P95 怎么算的？**
后端取每个路由最近 500 条耗时排序取分位；MCP 取审计窗口内最近 5000 条耗时排序，最近秩法。两者口径不同，不能直接比较。

**Q3：为什么没有 P99？**
后端指标只实现了 P50/P95/max；MCP 有 P99。缺口已记录。

**Q4：Token 成本能算到单任务吗？**
当前不能。只有 Amazon A/B 链路记录 token；主链路 LLM 调用的 usage 被丢弃，embedding/rerank 也没有计量。

**Q5：自动化率怎么定义？**
建议：无 `CONTENT_EDITED`、无 `MATERIAL_REVIEW`、无 `BRIEF_UPDATED`，且 4 个 Gate 一次通过的任务 / 完成任务。注意 `task_gate` 只保留当前状态，要判断“一次通过”需从 `run_event` 的 `GATE_RESUMED` 聚合或新增决策流水。当前没有实现，不能对外报数。

**Q6：怎么发现某个节点变慢？**
`run_event` 的 `duration_ms` 可按 node 聚合（当前没有现成接口，需要自己写查询）；访问日志只有 HTTP 层耗时。

**Q7：告警怎么接？**
当前没有。建议先用 `/api/internal/audit-metrics` + 定时任务算阈值，再接飞书 Webhook。

**Q8：为什么指标不持久化？**
为了零依赖与演示简单，指标放在进程内。生产应换 Prometheus 客户端 + 远端存储，这是明确边界。
