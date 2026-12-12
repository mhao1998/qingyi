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

1. Python Agent 已启动：`.\start.ps1`（端口 8010）。
2. MySQL 已启动，数据库已初始化：

```powershell
$mysql = "D:\develop\mysql8.4.3\main\bin\mysql.exe"
& $mysql -u root -proot -e "CREATE DATABASE IF NOT EXISTS yf_listing_mcp DEFAULT CHARACTER SET utf8mb4"
$sql = [System.IO.File]::ReadAllText("D:\workspace\yf-listing-agent\mcp-platform\docs\mysql-init.sql", [System.Text.Encoding]::UTF8)
$sql | & $mysql -u root -proot --default-character-set=utf8mb4 yf_listing_mcp
```

3. JDK17 与 Maven：本机默认 `D:\03-JDK17`、`D:\develop\apache-maven-3.8.8`。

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

## 工具清单

平台工具：

- `hello`
- `current_time`
- `system_info`
- `calculate`
- `search_tools`：按自然语言检索业务工具，返回 TopN 的 domain / scopes / tags / risk_level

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
