# MCP 中台 Tool 数量治理方案

> 问题：接入的 MCP Server 与 Tool 持续增长后，Schema 占用大量 Context、相似工具干扰选择、权限边界不清、长期出现重复与能力重叠。
> 结论：用**运行时治理 + 离线治理**四层漏斗收敛，而不是一次性把所有工具暴露给 Agent。

![四层治理架构](screenshots/tool_governance_arch.png)

## 一、四层体系

| 层级 | 核心方案 | 解决的问题 |
|---|---|---|
| ① Server | 按业务域拆分（一个服务、多个 `/mcp/{domain}` 逻辑端点） | 业务范围隔离，第一层减少工具数量 |
| ② Scope | Token / 角色 / 域权限，确定性规则，不用 LLM | 访问权限隔离与租户边界 |
| ③ Discovery | BM25 + Vector + Reranker，渐进式披露 | 运行时从剩余工具里找最相关的 |
| ④ Governance | 相似度召回 + LLM/规则判断 + 人工审核 | 防止 Registry 长期膨胀、重复、能力重叠 |

```text
用户任务 / Agent 查询
        │
   ┌────┴────┐
自研 Agent   Cursor / Codex
Tool Router   search_tools
   └────┬────┘
        ↓
   MCP 中台运行时
        │
 ① Server 业务域隔离
        │
 ② Scope 权限隔离
        │
 ③ Tool Discovery
        │
 第三方 MCP / Tool Registry ····· ④ 离线治理（定时 → 相似 → Judge → 人工）
        │
   Tool Call / 结果
```

## 二、两类 Agent 的差异

- **自研 Agent**：能控制运行时，Routing / Retrieval 放在 Agent 侧，先筛选再调 LLM。
- **Cursor / Codex**：无法控制其内部 Tool Selection，只能由中台提供 `search_tools`，通过渐进式披露间接收敛暴露范围；拿到少量工具后再动态取 Schema 调用。
- **限流边界**：共享限流目前用于「请求配置」通道（`RequestConfigService` + `RateLimitStore`），不在 `tools/call` 主路径；工具调用的治理靠鉴权、域隔离、结果截断与审计。

## 三、本项目落地对照

| 层 | 实现 | 位置 |
|---|---|---|
| ① Server | `/mcp/{domain}` 重写回 `/mcp` 并记录业务域，`tools/list` 只暴露该域、`tools/call` 拒绝跨域 | `gateway/McpDomainFilter`、`McpToolsListFilter`、`McpToolsCallFilter` |
| ② Scope | Token → 角色工具上限 ∩ Token 勾选 ∩ `domain:*`，三道取交集 | `McpToolsListFilter`、`mcp_role_tool` / `mcp_user_tool_selection` |
| ③ Discovery | `search_tools`：BM25 + 稠密层（none/hashing/OpenAI 兼容）+ 可选 DashScope 精排；`call_tool` 动态取 Schema | `core/tools/ToolCatalogTools`、`retrieval/*` |
| ④ Governance | 定时 Job（`ClusterLock` 保单实例）+ 工具快照 + embedding 相似度召回 + 规则判断 + 建议落库 + 管理台人工忽略 | `core/governance/*`、`AdminToolGovernanceController`、管理台「Tool 治理」页 |

**④ 的实现取舍**：

- 只产出建议，不自动合并或删除：语义相似不代表功能完全相同，最终由人工判断。
- 相似度优先用真实 embedding（`EmbeddingProvider`，可切 hashing / OpenAI 兼容），不可用时回退中英文分词 Jaccard，保证没有 Key 也能跑。
- 同一轮先清掉未处理的旧建议再写新建议；已人工忽略的记录通过唯一键保留，不会被后续扫描覆盖。
- 多实例下 `ClusterLock.tryLock("governance:tool-dedup")` 失败就直接跳过本轮，不排队、不重试。

**实测**：

| 场景 | 结果 |
|---|---|
| 16 个工具（13 静态 + 3 动态）扫描 | 用 `embedding:openai`，阈值 0.82，命中 1 对候选 |
| 本机 `embedding:openai` 扫描得到 `product_search` 与 `product_search_v2` | 相似度 0.9238，判定 `LIKELY_DUPLICATE`（工具名互为前缀）；不是预置 finding，默认 `hashing` 结果不同 |
| 人工标记忽略后再扫 | 候选仍为 1 对，但 `inserted=0`，已忽略记录保留为 `IGNORED` |
| 无 Key 环境 | 自动回退 `lexical`（分词 Jaccard），链路仍可跑通 |

## 四、边界

- 相似度召回目前是 O(n²) 两两比较，工具规模到千级需要换向量索引（Milvus）与近邻检索；
- Judge 目前是规则实现，LLM 语义判定留了扩展点，等真实模型接入后再替换；
- 治理只做"发现问题 + 人工决策"，工具合并/下线/别名映射仍属后续生命周期管理。
