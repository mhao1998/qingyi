# 启动 MCP 平台（Spring Boot + MySQL）
# 前置：先启动 Python Agent（.\start.ps1，端口 8010），并初始化 yf_listing_mcp 数据库。
# 用法：cd D:\workspace\yf-listing-agent; .\start-mcp.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Mcp = Join-Path $Root "mcp-platform"

if (-not $env:JAVA_HOME -and (Test-Path "D:\03-JDK17")) {
    $env:JAVA_HOME = "D:\03-JDK17"
}
if (-not $env:BEAR_MYSQL_PASSWORD) {
    # 本地演示默认密码；生产请通过环境变量注入
    $env:BEAR_MYSQL_PASSWORD = "root"
}
if (-not $env:YF_AGENT_BASE_URL) {
    $env:YF_AGENT_BASE_URL = "http://127.0.0.1:8010"
}
if (-not $env:BEAR_MCP_DEMO_TOKEN) {
    $env:BEAR_MCP_DEMO_TOKEN = "yf_mcp_dev_token"
}
if (-not $env:SERVER_PORT) {
    # 8090 可能被 Hyper-V 保留；本地默认使用 8190
    $env:SERVER_PORT = "8190"
}

$mvn = if (Get-Command mvn -ErrorAction SilentlyContinue) {
    "mvn"
} else {
    "D:\develop\apache-maven-3.8.8\bin\mvn.cmd"
}
$repoArgs = @()
if (Test-Path "D:\develop\maven-repo") {
    $repoArgs += "-Dmaven.repo.local=D:\develop\maven-repo"
}

Write-Host "启动 MCP 平台 http://127.0.0.1:8190/mcp ..."
Write-Host "Token: $env:BEAR_MCP_DEMO_TOKEN"
Write-Host "业务数据源: $env:YF_AGENT_BASE_URL"
Push-Location $Mcp
try {
    & $mvn "-DskipTests" @repoArgs "spring-boot:run"
} finally {
    Pop-Location
}
