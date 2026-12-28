# Agent 工序拆解与契约设计

> 本文说明：一条跨境商品从「市场机会」走到「上架包」，被拆成了哪些工序、每个工序由谁执行、输入输出是什么、失败怎么兜底。
> 核心工序产物（OpportunityCard、ProductBrief、ListingDraft、MaterialNeed/Match、ReviewIssue、ComplianceReport）使用 `backend/app/domain/schemas.py` 的 Pydantic 模型；State 中仍有 `selection_advice`、`error_summary`、Gate `reason` 等自由文本，不作为下游事实输入。候选路径的 `supplier_comparison` 目前是占位 dict，不是 `SupplierComparison`。

## 0. 一页结论

| 结论 | 证据 | 等级 |
|---|---|---|
| 4 个 Agent 角色 + 4 个人工 Gate；只有素材匹配是独立 LangGraph 子图。选品洞察角色在父图里对应 `selection_insight` 与 `product_brief` 两个节点 | `backend/app/graph/parent_graph.py` | L1 |
| 核心工序产物是 Pydantic 模型；State 中的 `selection_advice` / `error_summary` / Gate `reason` 是自由文本，不作为下游事实输入 | `backend/app/domain/schemas.py`、`state.py` | L1 |
| Gate 审批由人工完成；评分、排序、Lint、合规校验、Gate 校验与路由都是确定性代码，模型只做建议与工具选择 | `nodes.py`、`skills/*`、`gates.py` | L1 |
| 节点失败置 `FAILED`；素材单 need 低分重试/兜底。但只有 `listing_creation` 与 `material_matching` 的失败会直接 END，pre-gate 节点失败会进入下一个 Gate 并挂起（已知缺口） | `nodes.py`、`skills/material/tools.py`、`parent_graph.py` | L1（含缺口） |
| 证据校验只对 Listing Claim 生效；OpportunityCard / ProductBrief 的 `evidence_ids` 未做存在性校验，也没有 Brief 与商品事实的自动比对，G2 主要靠人工确认 | `evidence_service.py`、`gates.py` | L3 |
| 供应商打样：fixture 路径在 `build_brief()` 内比价；候选路径不做比价；`sampling_task` 表只有 schema 与级联，没有写入/读取路径；没有独立打样节点 | `product_strategy.py`、`sampling_task` 表 | L3 |
| 在售复盘有 API 与技能，但不在主图内 | `skills/ops/*`、`main.py` `/api/ops/*` | L3 |
| 候选驱动的机会卡评分是固定值，不是模型评估 | `nodes.py` `_candidate_selection()` | L2 |
| 「多 Agent」是职责拆分 + 共享状态，不是多个自由对话 Agent 协商 | `parent_graph.py`、`state.py` | L1 |

## 1. 业务链路与真实实现边界

对外描述的全链路是：

```text
市场机会 → 选品立项 → 产品方案 → 供应商与打样 → Listing 生成
→ 素材匹配 → IP 与合规审核 → 上架包导出 → 在售复盘
```

代码里的真实落点：

| 阶段 | 实现位置 | 是否在主图 | 说明 |
|---|---|---|---|
| 市场机会 / 选品立项 | `selection_insight` 节点 + `skills/selection/*` | 是 | 输出机会卡，G1 选题 |
| 产品方案 | `product_brief` 节点 + `product_strategy` | 是 | 输出 ProductBrief，G2 确认 |
| 供应商与打样 | fixture 路径在 `product_strategy.build_brief()` 内比价；候选路径不做比价；`sampling_task` 表无写入 | 否（嵌在方案里） | 没有独立「打样」节点，也没有真实供应商 API |
| Listing 生成 | `listing_creation` 节点 + `skills/listing/*` | 是 | 模板生成 + Lint + 证据校验 |
| 素材匹配 | `material_matching` 子图 | 是（子图） | RAG + 重试 + 兜底，G3 逐 need 确认 |
| IP 与合规审核 | `compliance_review` 节点 + `skills/compliance/*` | 是 | 规则/证据/IP/语义/图片，G4 终审 |
| 上架包导出 | `package_service` / `platform_export` / Amazon MVP | 否（finalize 后由 API 触发） | `finalize` 置 COMPLETED 后，`GET /api/tasks/{id}/package` 在 `can_export` 通过时调用 `build_package()` |
| 在售复盘 | `skills/ops/ad_diagnosis`、`review_analysis` | 否 | 独立 API 与页面，不在 LangGraph 内 |

这张表是后续所有「工序契约」的边界：**不要把不在图里的阶段写成已编排**。

## 2. 为什么需要多 Agent

### 2.1 单 Agent 的四个具体问题

| 问题 | 在本项目的表现 | 拆开后的处理 |
|---|---|---|
| 上下文膨胀 | 机会卡、竞品、评论、方案、Listing、素材、审核规则全塞一个 Prompt，模型会丢约束 | 每个工序只拿自己需要的字段（`state.py` 只放跨节点结果） |
| 工具冲突 | 选品要市场数据，Listing 要关键词，素材要检索，合规要规则；工具语义不同 | 每个 Agent 有独立工具集与权限（`agent_router.py` 的 `skills`） |
| 错误传播 | 方案里的容量写错，Listing、素材、审核全部跟着错 | Listing 规格一致性与证据校验能拦一部分；Brief 与商品事实没有自动比对，G2 主要靠人工，不能保证上游错误全被拦住 |
| 不可评测 | 端到端只有一个「看起来行不行」 | 每个工序可单独跑测试与评测（`backend/tests/`、`app/eval/`） |
| 不可干预 | 模型一次生成全部，人工只能整体接受/拒绝 | 4 个 Gate 分别放行；驳回终止当前任务，G1–G3 的 MODIFY 可继续，但没有回退到上一工序的边 |

### 2.2 但这不是「多个自主 Agent 互相商量」

- 没有 Agent 间自由对话、没有投票、没有辩论；
- 编排是固定的 LangGraph 边，条件是确定性函数（`route_after_gate`、`route_after_listing`）；
- 每个「Agent」是一个节点 + 一组技能 + 一个可选的模型建议层；
- 真正的模型自主性只有两处：工具选择（`tool_runner`）与素材重试查询（`tool_agent`）。

这样做的代价是灵活性低，收益是可测试、可审计、可回滚。

## 3. 哪些步骤适合 Agent，哪些必须确定性

| 步骤 | 适合谁 | 原因 |
|---|---|---|
| 从竞品/评论里提炼卖点与痛点 | 规则 + 可选模型建议 | 需要归纳，但结论必须能落到证据 |
| 机会评分（需求/竞争/利润） | 确定性公式 | 分数要可复算、可比较，不能每次模型给出不同值 |
| 供应商比价 | 确定性排序 | 价格、MOQ、交期是可计算字段 |
| Listing 文案 | 模板 + 规则 + 可选模型工具 | 平台字段格式固定，先保证结构正确 |
| 素材检索 | 确定性检索 + 可选模型改写查询 | 排序要可解释，模型只负责「换个说法再试」 |
| 合规判定 | 确定性规则 + 证据校验 | 审核结论必须可追溯，不能由模型拍板 |
| Gate 审批 | 人工 | 业务责任，不可自动化 |
| 内容包导出 | 确定性代码 | 字段、顺序、格式必须稳定 |

一句话：**模型负责「说什么」，代码负责「能不能用」**。

## 4. 四个业务 Agent 的职责边界

| Agent | 节点 | 输入 | 输出 | 可调用能力 | 明确不做 |
|---|---|---|---|---|---|
| 选品洞察 | `selection_insight` | 候选/商品、竞品快照、评论、供应商报价 | `opportunity_candidates[]` | 市场分析、竞品分析、评论归因、产品策略 | 不做最终立项（G1）；候选任务的机会分是固定值 |
| Listing 创作 | `listing_creation` | ProductBrief、关键词、平台规则 | `listing_draft` | 关键词分层、文案模板、Lint、规格一致性、证据校验、可选工具自查 | 不改产品事实；不跳过 Lint |
| 素材匹配 | `material_matching`（子图） | Listing 草稿、ProductBrief | `material_matches[]`、`material_task_id` | need 分析、混合召回、精排、去重/MMR、重试、兜底图 | 不决定「能不能用」（G3）；不跨商品取图 |
| 合规审核 | `compliance_review` | Listing、Brief、规则、证据、图片 | `review_issues[]`、`compliance_report` | 规则、规格、证据、IP、语义、图片、局部重写、可选工具升级 | 不做最终放行（G4）；不自动发布 |

说明：这是按业务角色列的 4 个 Agent。父图里「选品洞察」对应 `selection_insight` 与 `product_brief` 两个节点：前者出机会卡，后者产出产品方案；`finalize` 与 4 个 Gate 是独立的执行/人工节点。

### 4.1 工具与权限

| 控制点 | 实现 |
|---|---|
| Agent 可调用哪些本地工具 | `tool_runner` 接收一个显式 `tools` 字典，只有字典里的工具能被选择；模型选了字典外的名字直接结束 |
| 技能/意图路由 | `agent_router.INTENTS` 只用于 `/api/agents/intents` 与 `/api/agents/route` 的意图路由、能力展示与审计，**不 gate 实际技能调用**；实际技能由节点硬编码导入，模型工具白名单由 `tool_runner` 的显式 `tools` 字典控制；INTENTS 只有 selection / content / material / compliance，不含 ops |
| MCP 工具权限 | Token → 角色工具上限 ∩ Token 勾选 ∩ `domain:*`；跨域调用在 `McpToolsCallFilter` 拒绝 |
| 审批权限 | `GATE_ROLES`：G1–G3 为 ADMIN/OPERATOR，G4 只允许 REVIEWER/ADMIN；逐 need 素材确认是另一条入口，其 `reviewer` 目前取请求体、无角色校验/任务锁（待补） |
| 模型是否启用 | 每个 Agent 的 `agent_policies.enabled` 可关闭，关闭后立即退回纯规则路径 |
| 工具结果 | MCP 侧截断（默认 8000 字符），审计只存 500 字符摘要 |

这张表说明：模型没有「任意调用工具」的能力，工具集合是服务端注入的白名单；权限也不在 Prompt 里，而在 Token/角色/Gate 三层代码里。


## 5. 原子任务怎么拆

项目用的四条标准：

1. **有单一、可校验的产物**：机会卡 / ProductBrief / ListingDraft / MaterialMatch / ReviewIssue；
2. **有稳定的幂等键**：`draft_{task}_r{rev}`、`need_{task}_r{rev}_{need}`、`match_{task}_r{rev}_{need}`、`review_{task}_r{rev}`；Brief 只存在 state 与 `product_brief_history`，没有以 `brief_id` 为主键的落库写入；
3. **失败影响面可控**：单个 need 低分只重试该 need；节点失败置 `FAILED`、不重跑上游，但 pre-gate 节点失败仍会进入下一个 Gate（已知缺口）；
4. **能独立插入人工决策**：G1 选题、G2 方案、G3 素材、G4 内容。

反例（没有拆成原子任务）：

- 「供应商与打样」：fixture 路径只有比价；`sampling_task` 表无写入，也没有「发起打样 → 收样 → 质检 → 结论」的工序；
- 「在售复盘」：有诊断技能，但没有「监控 → 归因 → 迭代建议 → 回写选品标准」的闭环编排。

## 6. 工序契约表

| 工序 | 执行主体 | 输入 | 输出 | 工具/技能 | 校验规则 | 失败处理 | 源码 |
|---|---|---|---|---|---|---|---|
| 市场机会 | 选品洞察 Agent | 候选、竞品快照、评论 | `OpportunityCard[]` | `market_research`、`competitor_analysis`、`review_insight` | Pydantic 字段范围；`evidence_ids` 至少 1 个（不校验存在性）；评分公式 | 节点异常 → `status=FAILED`，写 `NODE_FAILED`（仍会进入 G1 挂起） | `graph/nodes.py`、`skills/selection/*` |
| 选品立项 | 人工 G1 | 机会卡、`opportunity_id` | Gate 记录 | — | `opportunity_id` 必须属于本轮候选 | 驳回 → `REJECTED`，流程结束 | `graph/gates.py` |
| 产品方案 | 选品洞察/方案节点 | 选中的机会、商品事实、报价、规则 | `ProductBrief`、供应商比价 | `product_strategy`、`supplier_quote` | `ensure_ready_for_listing()` 六个阻塞字段；`break_even ≤ target_price` | 缺字段 → 节点失败；改价接口校验不得低于盈亏价；G2 只校验 `brief_id`，不校验 `version` | `skills/selection/product_strategy.py`、`nodes.py` |
| 方案确认 | 人工 G2 | Brief、`brief_id` | Gate 记录 | — | `brief_id` 必须与当前方案一致（不校验 `version`；旧页面可批准新版本） | 驳回结束；改价写历史 `product_brief_history` | `gates.py`、`main.py` |
| Listing 生成 | Listing 创作 Agent | Brief、关键词、规则 | `ListingDraft` | `keyword_research`、`listing_creative`、`listing_lint`、`spec_consistency`、`validate_claims`、可选 `tool_runner` | 标题/五点数量/字符/禁词/语言/关键词覆盖/规格一致/证据 | Lint ERROR → `LINT_FAILED`，条件边结束 | `nodes.py`、`skills/listing/*` |
| 素材匹配 | 素材匹配子图 | 草稿、Brief | `MaterialNeed[]`、`MaterialMatch[]` | `need_analysis`、`LocalHybridBackend`、`material/rerank`、`image_fallback` | 类型偏好、0.75 阈值、去重/MMR、单 need 幂等 | 单 need 最多 3 次总尝试 → 兜底图；子图节点异常 → `FAILED` → END（整任务失败） | `skills/material/*` |
| 素材确认 | 人工 G3 | `material_task_id`、逐 need 审核 | Gate 记录 | — | 每个 need 必须 `APPROVED`；不校验 `content_revision`（旧确认可能跨版本复用） | 有未确认/驳回 → 拒绝恢复并返回 need 列表 | `gates.py` |
| 合规审核 | 合规审核 Agent | Listing、Brief、规则、证据、图片 | `ReviewIssue[]`、`compliance_report` | 规则、规格、证据、IP、语义、图片、`rewriter`、可选工具 | ERROR/WARNING 分级；规则快照；最多 3 轮局部重写 | 仍有 ERROR → `draft.status=LINT_FAILED`、`review_status=ERROR`；仍会进入 G4；`APPROVE` 会被 OPEN ERROR 拒绝 | `skills/compliance/*` |
| 内容终审 | 人工 G4 | 当前审核报告、`content_revision` | Gate 记录 | — | `APPROVE`：报告版本=当前内容版本且无 OPEN ERROR；`IGNORE` 需理由；`IGNORE`/`MODIFY` 可带 OPEN ERROR 并作为最终审批导出 | 版本不符 → 拒绝；改稿 → 旧报告 `STALE` | `gates.py`、`service.py` |
| 内容包导出 | 系统 | 当前状态、证据、审核、素材 | JSON / Markdown / 平台字段 | `package_service`、`platform_export` | `can_export` 需当前版本 G4 最终审批（APPROVED/IGNORED/MODIFIED）；IGNORE/MODIFY 即使有 OPEN ERROR 也能通过 | 无审批 → 拒绝导出 | `services/package_service.py` |
| 在售复盘 | 运营诊断（独立） | 广告/评论/指标快照 | 诊断建议 | `ad_diagnosis`、`review_analysis` | 只读建议，不改账户 | 数据缺失 → 返回缺口 | `skills/ops/*` |

## 7. 输入输出 Schema

### 7.1 机会卡（节选）

```json
{
  "opportunity_id": "opp_sn_12346932072",
  "product_id": "sn_12346932072",
  "product_name": "狗狗梳子猫咪梳毛刷泰迪专用宠物去浮毛撸猫毛用品脱毛清理工具",
  "category": "Pet Supplies > Grooming",
  "platform": "amazon",
  "site": "CN",
  "score": {"demand": 6.0, "competition": 5.0, "profit": 7.0,
            "differentiation": 5.0, "supply": 5.0, "ip_risk": 8.0, "overall": 6.5},
  "price_band": "¥11-¥14",
  "estimated_margin": 0.35,
  "evidence_ids": ["ev_task_xxx_candidate_sn_12346932072"],
  "risks": ["候选数据仅含标题/价格/类目", "缺竞品与评论证据", "卖点与规格需人工补充"],
  "recommended_action": "WATCH"
}
```

注意：候选任务的 `score` 是固定值（`_candidate_selection()`），只用于演示流程，不代表真实评估；fixture 任务才会按市场/竞品/评论/利润公式计算。字段以 `OpportunityCard` 为准。

### 7.2 产品方案（节选）

```json
{
  "brief_id": "brief_task_xxx_candidate_v1",
  "task_id": "task_xxx",
  "product_name": "狗狗梳子猫咪梳毛刷…",
  "category": "Pet Supplies > Grooming",
  "platform": "amazon",
  "target_market": "CN",
  "target_locale": "en-US",
  "target_user": "…",
  "usage_scenarios": ["…"],
  "core_selling_point": "…（候选页信息，核心卖点待供应商确认）",
  "secondary_points": ["…", "…", "…"],
  "spec_table": {"来源": "候选商品页"},
  "package_content": ["1 x 商品"],
  "forbidden_words": ["best", "#1", "100%"],
  "usage_scope_confirmed": ["…"],
  "cost_breakdown": {"product": 4.38, "shipping": 1.25, "commission": 1.88,
                     "fba": 0, "ads": 1.25, "returns": 0, "tax": 0},
  "target_price": 12.5,
  "break_even_price": 8.75,
  "target_margin": 0.35,
  "moq": 100,
  "lead_time_days": 15,
  "ip_status": {"trademark": "UNKNOWN", "patent": "UNKNOWN",
                "copyright": "UNKNOWN", "design": "UNKNOWN",
                "risk_level": "UNKNOWN", "notes": ""},
  "evidence_ids": ["…"]
}
```

`ensure_ready_for_listing()` 会拦截缺 `core_selling_point / secondary_points<3 / spec_table / forbidden_words / usage_scope_confirmed / package_content` 的方案。

> 注意：上例按售价比例估算成本，分项四舍五入后合计 8.76，而 `break_even_price` 是 8.75，存在 0.01 的舍入差。`ProductBrief` 只校验 `break_even_price ≤ target_price`，没有校验「分项合计 = 盈亏价」；这是当前实现的一个小口径缺口。

### 7.3 素材需求与匹配（节选）

```json
{
  "need_id": "need_hero",
  "excerpt": "狗狗梳子猫咪梳毛刷…",
  "query": "狗狗梳子… white background product photo front view",
  "preferred_asset_types": ["IMAGE_WHITE_BG"]
}
```

```json
{
  "need_id": "need_hero",
  "asset_type": "IMAGE_WHITE_BG",
  "material_id": "mat_xxx",
  "rerank_score": 0.82,
  "status": "MATCHED",
  "candidates": [{"material_id": "mat_xxx", "asset_type": "IMAGE_WHITE_BG", "score": 0.87, "tags": ["…"]}]
}
```

- `status` 只有 `MATCHED` / `FALLBACK`；
- `candidates` 最多 5 条，供 G3 人工换图；
- 兜底时 `asset_type=GENERATED_IMAGE`、`material_id` 指向生成的 SVG。

### 7.4 审核问题（节选）

```json
{
  "issue_id": "issue_TITLE_TOO_LONG_ab12cd34",
  "issue_type": "RULE",
  "level": "ERROR",
  "target_field": "title",
  "responsible_node": "listing_creation",
  "message": "标题 213 字符，超过平台上限 200。",
  "suggestion": "",
  "evidence_ids": [],
  "rule_id": "amazon.us.listing.title.max_length",
  "status": "OPEN"
}
```

### 7.5 Gate 恢复入参

```json
{
  "gate_code": "G3",
  "action": "APPROVE",
  "operator": "operator_a",
  "reason": "素材已逐项确认",
  "payload": {"material_task_id": "mt_task_xxx_r1"}
}
```

`GateResumePayload` 会校验：REJECT/IGNORE 必填 reason；G1/G2/G3 只在 APPROVE 时分别必带 `opportunity_id` / `brief_id` / `material_task_id`；G4 的版本与 OPEN ERROR 校验在 `validate_gate_resume()` 中执行。

## 8. 如何防止模型输出错误字段、无效 JSON 与虚构数据

| 风险 | 机制 | 位置 |
|---|---|---|
| 字段缺失/类型错 | Pydantic 模型 + `model_validate`；节点内直接抛错 | `schemas.py`、`nodes.py` |
| JSON 不合法 | `llm._strip_json()` 取第一个 `{` 到最后一个 `}`；失败抛 `LLMError` | `amazon/llm.py` |
| 选了不存在的工具 | `tool_runner.choose()` 校验工具名，不在集合内直接 finish | `services/tool_runner.py` |
| 模型输出无法解析 | `tool_runner` 捕获异常，写 `TOOL_ERROR` 并结束循环 | 同上 |
| 虚构事实 | Claim 必须绑证据；`INFERENCE` 不得进入最终 Listing；每条 claim 至少一条 `OWN_FACT` | `services/evidence_service.py` |
| 把竞品能力写成自有 | 自有 claim 中出现竞品品牌名 → ERROR | 同上 |
| 规格与方案不一致 | `spec_consistency.check()` 比对标题/五点/描述中的数值 | `skills/listing/spec_consistency.py` |
| 平台字段超限 | `listing_lint` 按规则表校验字符/字节/条数 | `skills/listing/listing_lint.py` |
| 文案含医疗/绝对化表述 | `semantic_review` 规则（注意：是确定性规则，不是 LLM） | `skills/compliance/semantic_review.py` |
| 模型建议越权 | 建议层只写 `*_advice` 字段，不改变 Gate/导出状态 | `agent_profiles.suggest()` |

补充：Listing 主文案本身是模板生成（`listing_creative.create()`），不是模型自由生成。模型还参与：`tool_runner` 工具选择、`tool_agent` 素材查询改写、`selection_advice`（`agent_profiles.suggest`）、`/content/preview` 的 Listing 预览，以及 gate / brief / material advice（profile=advice，只读）。默认 `YF_MODEL_MODE=mock` 时这些都不调用模型。这也决定了「虚构字段」的主要风险不在文案生成，而在**上游事实缺失时用占位值硬填**——所以项目用 `ensure_ready_for_listing()` 直接拦截。

## 9. 冲突处理与失败兜底

| 场景 | 处理 |
|---|---|
| 方案改价低于盈亏价 | API 拒绝（`test_update_brief_rejects_price_below_break_even`） |
| Listing 有 ERROR | 节点置 `LINT_FAILED`，条件边结束，不进入素材/审核 |
| 素材单 need 低于阈值 | 最多 3 次总尝试（首轮 + 最多 2 次重试/模型查询变体）→ 占位图；其他 need 不受影响 |
| 合规重写 3 轮仍有 ERROR | 保留问题，`review_status=ERROR`，可升级人工；仍进入 G4，`APPROVE` 会被 OPEN ERROR 拒绝，`IGNORE`/`MODIFY` 可带错误并作为最终审批导出 |
| G3 有未确认 need | 拒绝恢复，返回 need 列表；当前没有专门测试覆盖；G3 不校验 `content_revision` |
| 改稿后旧审核 | G4：`current_review_run_id()` 返回 None，G4 拒绝；旧报告标记 `STALE`。G3 素材确认按 `(task_id, need_id)` 保存，不随内容版本失效 |
| 重复提交 Gate | 顺序重复在 `get_waiting_gate()` 被拒（409）；并发由任务锁拒绝（409 TaskBusy）；幂等键是崩溃/极端并发兜底，不是常规重复提交的第一道拦截（`test_duplicate_gate_resume_rejected` 断言 409） |
| 节点异常 | `_node_event` 捕获，写 `NODE_FAILED` + `error_summary`，状态 `FAILED`；但只有 listing / 素材子图会直接 END，pre-gate 节点失败仍会进入下一个 Gate 挂起 |
| 外部检索失败 | 逐级回退词法，不阻塞出素材 |
| MCP 会话失效 | 重建一次会话并重试 |

上游错误如何避免传播：

1. **证据绑定**：仅 Listing `Claim` 强制校验证据；OpportunityCard / ProductBrief 的 `evidence_ids` 未做存在性校验，也没有 Brief 与商品事实的自动比对；
2. **版本绑定**：G4 审核报告带 `content_revision`，内容变了报告失效；G3 素材确认未绑定版本，旧确认可能跨版本复用；
3. **Gate 绑定**：G1 校验机会 ID；G2 校验 `brief_id`（不校验 `version`，旧页面可批准新版本）；G3 校验 `material_task_id` 与逐 need 审核（不校验 `content_revision`）；G4 校验审核报告版本；
4. **失败即停**：`route_after_listing` 与 `route_after_gate` 在 FAILED/REJECTED 时直接结束；但 `selection_insight` / `product_brief` / `compliance_review` 到下一个 Gate 是无条件边，节点失败后仍会进入 Gate 挂起（已知缺口）。

## 10. 数据生产工序如何实现

| 工序 | 实现 | 现状 |
|---|---|---|
| 采集 | `scripts/collect_suning_pet.py`、`backend/scripts/collect_priceza.py`；公开页、低频、不登录、不绕验证码 | 已实现（小样本） |
| 解析 | BeautifulSoup 解析 HTML → JSONL/CSV | 已实现 |
| 清洗 | 价格区间、宠物关键词、无关词跳过、类目/品牌正则 | 已实现 |
| 去重 | 按商品 `id` 去重；Priceza 数据带 `content_hash`；图片无感知哈希去重 | 部分实现 |
| 切片 | 素材级（一条素材一篇文档）；规则一条一 chunk | 已实现 |
| 标注 | 素材 `tags`、`asset_type`；Listing need；人工 `material_review` | 已实现（规则/人工，无模型标注） |
| 质检 | 图片尺寸/白底/数量（`image_lint`）、Listing Lint、规格一致、证据校验 | 已实现 |
| 审核 | 合规规则 + IP + 语义 + 图片 + G3/G4 人工 | 已实现（IP/语义为规则模拟） |

## 11. 一件真实商品贯穿

用候选 `sn_12346932072`（宠物梳子，12.5 元）走一遍：

1. **市场机会**：候选任务生成机会卡，`score` 为固定值，`recommended_action=WATCH`，风险写明「缺竞品与评论证据」；
2. **G1 选题**：运营提交 `opportunity_id=opp_sn_12346932072`，后端校验属于本轮候选；
3. **产品方案**：从标题解析规格（该标题无容量/尺寸，`spec_table` 只写「来源：候选商品页」）；成本按售价比例估算；`ensure_ready_for_listing()` 要求卖点/禁词/包装等齐全后才放行；
4. **G2 方案**：确认 brief；改价接口会校验不得低于盈亏价，G2 只校验 `brief_id`、不校验 `version`；
5. **Listing**：关键词来自候选（没有关键词时用标题兜底），模板生成标题/五点/描述；Lint 检查字符、禁词、五点数量、规格一致；
6. **素材匹配**：拆 4 个 need；主图 need 查询 `white background product photo front view`；若商品素材库中没有白底图，低于 0.75 → 重试 → 占位图；
7. **G3 素材**：运营逐个 need 确认；有未确认项时 Gate 拒绝；
8. **合规审核**：规则/证据/IP/语义/图片检查；可局部重写 3 轮；
9. **G4 内容**：`APPROVE` 要求报告版本 = 当前 `content_revision` 且无 OPEN ERROR；`IGNORE` 需理由，`IGNORE`/`MODIFY` 可带 OPEN ERROR 并作为最终审批导出；
10. **导出**：`build_package()` 输出 Brief、Listing、素材清单、审核问题、证据、事件。

这个例子同时暴露两个真实缺口：候选标题没有规格 → 方案只能写「待补充」；素材库没有该商品的白底图 → 只能兜底。它们不是 bug，而是「数据不足时系统不假装通过」的设计。

## 12. 局限

1. 供应商/打样、在售复盘没有编排成工序；
2. 候选任务的机会卡评分是固定值，不能用于真实选品判断；
3. Listing 主文案是模板，不是模型创作；模型还用于 `/content/preview` 预览和 gate/brief/material advice（只读），Amazon A/B 是另一条独立链路；
4. IP 初筛与语义审核是规则模拟，不是真实商标/专利检索或 LLM 审核；
5. 没有完整多语言本地化；候选模板在 `target_locale` 以 `en` 开头时用英文模板、否则用中文候选模板，非候选模板固定英文，`listing_preview` 的模型 prompt 会按 locale 生成；
6. 没有并发派单：素材 4 个 need 串行处理；
7. 另有 LLM 长度截断的一次重试、embedding/rerank 失败后的冷却回退；但没有节点级统一超时/退避/重试框架。

## 13. 源码索引

| 内容 | 位置 |
|---|---|
| 契约模型 | `backend/app/domain/schemas.py` |
| 共享状态 | `backend/app/graph/state.py` |
| 父图 | `backend/app/graph/parent_graph.py` |
| 节点 | `backend/app/graph/nodes.py` |
| Gate | `backend/app/graph/gates.py` |
| 证据校验 | `backend/app/services/evidence_service.py` |
| 选品技能 | `backend/app/skills/selection/*` |
| Listing 技能 | `backend/app/skills/listing/*` |
| 合规技能 | `backend/app/skills/compliance/*` |
| 素材技能 | `backend/app/skills/material/*` |
| 数据采集 | `scripts/collect_suning_pet.py`、`scripts/normalize_cn_pet.py` |
| 内容包 | `backend/app/services/package_service.py` |

## 14. 常见追问与回答

**Q1：为什么不做成一个 Agent 加很多工具？**
工具一多，模型选错概率上升，且一次失败会污染整条链；拆开后每个节点只拿必要字段，失败可局部重试，Gate 也能分段插入。

**Q2：多个 Agent 之间怎么共享上下文？**
共享 `ListingTaskState` 的少量字段（选中的商品、Brief、草稿、素材匹配、审核报告）。最终 `material_matches` 会带 `rerank_score` 与最多 5 条 `candidates`；top20 召回与 attempts 留在子图，不进父状态。

**Q3：模型到底参与了什么？**
模型参与：选品/方案/关卡建议（`agent_profiles.suggest`）、Listing 自查与合规工具选择（`tool_runner`）、素材重试查询改写（`tool_agent`）、`/content/preview` 预览，以及 gate/brief/material advice（只读）。评分、排序、Lint、合规校验、Gate 校验与路由都是代码；默认 mock 模式不调用模型。

**Q4：候选任务的机会分为什么是固定值？**
因为候选只有标题/价格/类目，没有竞品与评论证据；固定值只用于演示流程，风险字段已写明「缺竞品与评论证据」。真实评分要走 fixture 数据或补数据源。

**Q5：Listing 文案是模型写的吗？**
不是。主文案是模板 + 关键词计划生成；模型还用于工具自查、`/content/preview` 预览和独立的 Amazon A/B 链路。这样做的原因是平台字段格式固定、需要可复现。

**Q6：如果上游 Listing 写错了，下游怎么发现？**
规格一致性检查会比对草稿里的数值与 `spec_table`；证据校验会发现没有证据的声明；G4 会校验审核报告版本。注意：如果 `spec_table` 本身就是错的，规格一致性也发现不了，G2 主要靠人工确认；三层都过了仍可能错。

**Q7：素材失败会不会阻塞整条任务？**
need 级低分不会阻塞：单 need 最多 3 次总尝试后兜底，其他 need 继续。但子图节点抛异常时会 `status=FAILED`，父图条件边结束，整任务 FAILED，不进入 G3。

**Q8：为什么供应商比价不算一个 Agent？**
它是有确定输入的排序问题（价格/MOQ/交期），不需要模型；做成 Agent 只会增加不确定性与成本。
