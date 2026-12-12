# YF MCP Platform

从 `bear-mcp-single` 复制而来的 MCP 能力治理平台，接入 YF-LISTING 的 6 个跨境业务工具。

## 端口与地址

| 服务 | 地址 |
|---|---|
| MCP Server | http://127.0.0.1:8190/mcp |
| MCP 管理台（开发） | http://127.0.0.1:5174 |
| Python Agent | http://127.0.0.1:8010 |

默认演示 Token：`yf_mcp_dev_token`。

## 前置条件

仓库根目录执行一次即可（会探测 Python / JDK17 / Maven / MySQL，装依赖、建库、导入演示记录）：

```powershell
.\scripts\bootstrap.ps1
```

重复执行是幂等的：库已有表就跳过导入，`-Reset` 才会重建。手工初始化等价于：

```powershell
$mysql = "D:\develop\mysql8.4.3\main\bin\mysql.exe"   # 换成本机 mysql 客户端路径
& $mysql -u root -proot -e "CREATE DATABASE IF NOT EXISTS yf_listing_mcp DEFAULT CHARACTER SET utf8mb4"
Get-Content -Raw mcp-platform\docs\mysql-init.sql | & $mysql -u root -proot --default-character-set=utf8mb4 yf_listing_mcp
Get-Content -Raw mcp-platform\docs\mysql-demo-records.sql | & $mysql -u root -proot --default-character-set=utf8mb4 yf_listing_mcp
```

演示记录包含模块账号、配置变更历史、工具调用审计（不含 Token 与 API Key）；模块 Token 仍需要
`py -3.11 scripts/team_setup.py` 重新签发（明文只打印一次）。

JDK17 与 Maven 由 `dev.ps1` 自动查找（环境变量优先，其次常见安装目录与系统 PATH），找不到时只跳过本服务。

## 启动

```powershell
cd D:\workspace\yf-listing-agent
.\start-mcp.ps1
```

管理台：

```powershell
cd D:\workspace\yf-listing-agent\mcp-platform\admin-web
npm install
npm run dev -- --host 127.0.0.1 --port 5174
```

## Agent 模型接入（上游 API → model）

管理台左侧「上游 API」里维护 `model` 这一行即可换模型，保存后业务服务 30 秒内生效，无需重启：

1. 协议选 `OPENAI（兼容 chat/completions）`；
2. 模型服务地址填到版本路径，例如 `https://api.deepseek.com/v1`、`https://dashscope.aliyuncs.com/compatible-mode/v1`；
3. 模型名填供应商的模型 ID，例如 `deepseek-chat`、`qwen-plus`；
4. 粘贴 API Key 后点「测试连接」（会真实发一次 chat 探活），通过再保存。

每个 Agent 还能单独覆盖模型：`model_listing`（Listing 自查）、`model_material`（素材检索决策）、`model_compliance`（合规收尾）、`model_advice`（Gate 与选片建议）。这几行把地址留空即表示跟随默认 `model`，填上地址/模型名/Key 就只影响对应 Agent，保存后 30 秒内生效。后端 `GET /api/system/models` 会返回每个 profile 当前用的模型、来源以及是否跟随默认。

上游配置支持项目维度：每行带 `project_key`（默认 `default`），同一项目内上游标识唯一，不同项目可各配一套 `model`。业务服务用 `YF_PROJECT` 选择项目，找不到时自动回退 `default`。

Python 后端 `backend/app/amazon/llm.py` 每次调用前读 `upstream.current("model")`：平台有配置就用平台（`source=platform`），平台不可用或地址为空时回退 `backend/.env` 的 `YF_MODEL_BASE_URL / YF_MODEL_API_KEY / YF_MODEL_NAME`。`GET /api/amazon/llm/status` 返回当前模型与配置来源。

## call_tool 元工具与结果截断

- 平台额外暴露 `call_tool(toolName, arguments)`：客户端只需认识这一个入口，就能按需调用其他已授权工具，适合在 `initialize` 时只缓存一次 `tools/list` 的 MCP 客户端。内部会再次校验「角色资格 + Token 选择」，并禁止递归调用自身。
- 工具结果超过 `bear.tool.result-max-chars`（默认 8000，可用环境变量 `BEAR_TOOL_RESULT_MAX_CHARS` 调整）时保留首尾并标注原始长度；JSON-RPC 响应只截断 `result.content[].text` 与 `error.message`，不破坏协议结构。

## 逻辑分区：/mcp/{domain}

物理上仍是同一个实例，只是按业务域拆成多个 MCP 端点，减少 `tools/list` 的 Schema 占用与误选：

| 端点 | 可见工具 |
|---|---|
| `/mcp` 或 `/mcp/all` | 当前 Token 的全部工具（含动态工具） |
| `/mcp/catalog` | `product_search`、`competitor_snapshot`、`review_sample` |
| `/mcp/compliance` | `platform_rule_search`、`listing_validate` |
| `/mcp/market` | Shopee / Amazon 市场类工具 |
| `/mcp/sourcing` | `supplier_quote` |
| `/mcp/platform` | `search_tools`、`call_tool` |

- 复用 `/mcp` 的鉴权、Session 与审计；`tools/call` 跨域会被拒绝并落审计（`ERROR`）。
- 未知域返回 404：`{"error":"unknown_mcp_domain","domain":"x"}`。
- 动态工具没有业务域归属，只有在 Token 未配置域 scope 时才可见。

## Token 业务域 Scope

Token 的 `permissions` 是 JSON 数组，除 `mcp:tools:read` / `mcp:tools:call` 外支持 `domain:<业务域>`：

```json
["mcp:tools:read", "mcp:tools:call", "domain:compliance", "domain:platform"]
```

- 没有任何 `domain:*` 条目 = 不限制业务域（老 Token 行为不变）。
- 一旦配置，`tools/list`、`tools/call`、`search_tools`、`call_tool` 全部按域收敛：跨域工具看不到、也调不动。
- 动态工具与未登记在工具目录里的工具没有域归属，配了域 scope 的 Token 无法使用。
- 管理台「Token → 访问范围」用多选配置；`scripts/team_setup.py` 会为四个模块 Token 写好域 scope 并收敛已有 Token。

## 多实例部署（P2）

默认 `memory`，单机不依赖 Redis。多实例时：

- MCP 平台设 `BEAR_CLUSTER_BACKEND=redis`，锁与限流走 Redis；`GET /api/admin/cluster/status` 可自检
- Python Agent 设 `YF_LOCK_BACKEND=redis`，任务写锁跨实例互斥
- `Mcp-Session-Id` 必须粘滞路由，协议会话不跨实例；实例重启后客户端重新 `initialize`
- 对象存储需共享（TOS 或共享盘），配置与上线清单见 [docs/12_多实例部署](../docs/12_多实例部署.md)

## 工具清单

平台工具：

- `hello`
- `current_time`
- `system_info`
- `calculate`
- `search_tools`：按自然语言检索业务工具。BM25 稀疏分 + 可替换稠密层，weighted / rrf / wrrf 可配；支持 `domain` 限定，返回 TopN 的 domain / scopes / tags / risk_level / bm25_score / cosine_score，并在 `retrieval` 里说明本次用的 `dense_backend`
  - 融合配置：`bear.tool.search.fusion-mode`（默认 `weighted`）、`bear.tool.search.dense-weight`（默认 `0.7`）、`bear.tool.search.rrf-k`（默认 `60`）
  - 稠密层：`bear.tool.search.embedding-provider` = `none`（仅词法）/ `hashing`（离线确定性，默认）/ `openai`（OpenAI 兼容 `/embeddings`）
  - 语义层配置：`BEAR_TOOL_EMBEDDING_BASE_URL`、`BEAR_TOOL_EMBEDDING_API_KEY`、`BEAR_TOOL_EMBEDDING_MODEL`、`BEAR_TOOL_EMBEDDING_TIMEOUT_MS`；词面完全没命中时用 `BEAR_TOOL_EMBEDDING_MIN_SCORE`（默认 0.2）挡住向量噪声
  - 失败策略：无 Key、超时、非 2xx 时自动回退词频余弦，`retrieval.embedding_fallback=true`；hashing 是词法特征的定长表示，不做同义词泛化，语义召回需要切 `openai`
  - 精排层：`bear.tool.search.rerank-provider` = `none`（默认）/ `dashscope`（百炼原生 `/rerank`，默认 `gte-rerank-v2`）；Key 留空回退 embedding Key，失败保留融合排序，`retrieval.rerank_backend` 标明本次是否真的精排
  - 精排只改顺序与 `rerank_score`，不改 `score`；候选数用 `bear.tool.search.rerank-candidate-k`（默认 10）控制
- `call_tool`：按名称调用其他已授权工具

业务工具（对接 Python Agent `/api/mcp/*`）：

| 工具 | 作用 | 数据来源 |
|---|---|---|
| `product_search` | 按关键词搜索商品 | `/api/mcp/products` |
| `competitor_snapshot` | 竞品价格/评分/卖点快照 | `/api/mcp/competitors` |
| `review_sample` | 评论样本，用于差评归因 | `/api/mcp/reviews` |
| `supplier_quote` | 供应商报价/MOQ/交期 | `/api/mcp/suppliers` |
| `platform_rule_search` | 平台规则查询 | `/api/mcp/platform-rules` |
| `listing_validate` | 标题/五点/Search Terms 校验 | `/api/mcp/listing-validate` |

## 调用示例

```powershell
$base = "http://127.0.0.1:8190/mcp"
$headers = @{
  Authorization = "Bearer yf_mcp_dev_token"
  Accept = "application/json, text/event-stream"
}

# 1) initialize
$init = @{
  jsonrpc = "2.0"; id = 0; method = "initialize"
  params = @{ protocolVersion = "2025-06-18"; capabilities = @{}; clientInfo = @{ name = "demo"; version = "0.1" } }
} | ConvertTo-Json -Depth 10
$r = Invoke-WebRequest -Method Post -Uri $base -Headers $headers -ContentType "application/json" -Body $init
$session = ($r.Headers["Mcp-Session-Id"] | Select-Object -First 1)
$headers["Mcp-Session-Id"] = $session

# 2) tools/call
$call = @{
  jsonrpc = "2.0"; id = 2; method = "tools/call"
  params = @{ name = "product_search"; arguments = @{ query = "storage box"; limit = 3 } }
} | ConvertTo-Json -Depth 10
$r = Invoke-WebRequest -Method Post -Uri $base -Headers $headers -ContentType "application/json" -Body $call
$r.Content
```

## Agent 侧接入（ToolProvider）

Python Agent 通过 `backend/app/services/mcp_client.py` 以 Streamable HTTP 调用 MCP 平台，
配置项为 `YF_MCP_PLATFORM_URL`、`YF_MCP_PLATFORM_TOKEN`、`YF_MCP_PLATFORM_TIMEOUT`。

```powershell
# 工具目录：共 11 个授权工具，business=true 为 6 个业务工具
Invoke-RestMethod http://127.0.0.1:8010/api/mcp-platform/tools

# Tool Discovery：按任务描述检索 TopN，返回 domain / scopes / risk_level
Invoke-RestMethod 'http://127.0.0.1:8010/api/mcp-platform/tools/search?q=竞品价格&limit=5'

# 单工具调用
$body = '{"arguments":{"query":"storage box","limit":3}}'
Invoke-RestMethod -Method Post -ContentType 'application/json' `
  -Uri 'http://127.0.0.1:8010/api/mcp-platform/tools/product_search/call' -Body $body

# 6 个工具端到端演示
Invoke-RestMethod http://127.0.0.1:8010/api/mcp-platform/demo
```

链路：Python Agent → MCP 平台（鉴权/治理/审计）→ Python `/api/mcp/*` → SQLite/fixtures。

## 安全说明

- 仓库不保存真实 MySQL 密码、飞书 Secret、TOS/Volcengine Key，全部通过环境变量注入。
- `start-mcp.ps1` 里的 `BEAR_MYSQL_PASSWORD=root` 仅用于本机演示，生产必须覆盖。
- Token 在数据库中只保存 SHA-256 哈希。
- 业务工具只读；`listing_validate` 只做校验，不写平台。

## 与原始项目的差异

- 数据库改为 `yf_listing_mcp`。
- 新增 6 个业务工具和对应的 Token/角色授权。
- 新增 `mcp_dynamic_tool` 的 3 个 JSON 字段，修复旧初始化脚本与 Mapper 不一致。
- 清理硬编码密钥，默认只保留本地开发配置。
