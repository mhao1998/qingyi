# qingyi 统一启动编排：后端 / 前端 / MCP 平台 / MCP 管理台
# 用法：
#   .\scripts\dev.ps1 start          启动全部（已在跑的跳过）
#   .\scripts\dev.ps1 status         看端口与健康状态
#   .\scripts\dev.ps1 stop           停止全部
#   .\scripts\dev.ps1 restart -Only backend,frontend
#
# 设计要点：服务用 WMI 拉成独立进程并写固定日志文件，不挂在当前终端下，
# 所以重启不会产生「后台任务失败」之类的噪音，也可以关掉终端继续跑。

param(
  [ValidateSet('start', 'stop', 'restart', 'status')]
  [string]$Action = 'start',
  [string[]]$Only = @()
)

$ErrorActionPreference = 'Stop'
# 支持 -Only backend,frontend 与 -Only backend -Only frontend 两种写法
$Only = @($Only | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$Root = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $Root 'data\logs'

# 工具链位置不再写死：环境变量优先，其次常见安装目录，最后回退到系统 PATH。
# 路径含空格时返回 & '...' 形式，直接拼进启动命令。
function Resolve-PythonCommand {
  if ($env:YF_PYTHON -and (Test-Path $env:YF_PYTHON)) { return "& '$env:YF_PYTHON'" }
  $py = Get-Command py -ErrorAction SilentlyContinue
  if ($py) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
      & py -3.11 --version *> $null
      $pyOk = $LASTEXITCODE -eq 0
    } catch {
      $pyOk = $false
    } finally {
      $ErrorActionPreference = $previous
    }
    if ($pyOk) { return 'py -3.11' }
  }
  $python = Get-Command python -ErrorAction SilentlyContinue
  if ($python) { return "& '$($python.Source)'" }
  return 'python'
}

function Resolve-JavaHome {
  $candidates = @()
  if ($env:JAVA_HOME) { $candidates += $env:JAVA_HOME }
  $candidates += @('D:\develop\Java\jdk-17', 'C:\Program Files\Java\jdk-17')
  foreach ($pattern in @('C:\Program Files\Java\jdk-17*', 'C:\Program Files\Eclipse Adoptium\jdk-17*',
      'C:\Program Files\Microsoft\jdk-17*', 'D:\develop\Java\jdk-*')) {
    $candidates += @(Get-Item $pattern -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
  }
  foreach ($path in $candidates) {
    if ($path -and (Test-Path (Join-Path $path 'bin\java.exe'))) { return $path }
  }
  # 系统 PATH 里有 java 时，按 bin 目录反推 JAVA_HOME；转发器（javapath）反推不到就问 JVM
  $java = Get-Command java -ErrorAction SilentlyContinue
  if ($java) {
    $home = Split-Path -Parent (Split-Path -Parent $java.Source)
    if (Test-Path (Join-Path $home 'bin\java.exe')) { return $home }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
      $settings = (& $java.Source -XshowSettings:properties -version 2>&1 | Out-String)
      if ($settings -match 'java\.home = ([^\r\n]+)') {
        $runtimeHome = $matches[1].Trim()
        if (Test-Path (Join-Path $runtimeHome 'bin\java.exe')) { return $runtimeHome }
      }
    } finally {
      $ErrorActionPreference = $previous
    }
  }
  return ''
}

function Resolve-MavenBin {
  $candidates = @()
  if ($env:MAVEN_HOME) { $candidates += (Join-Path $env:MAVEN_HOME 'bin') }
  if ($env:M2_HOME) { $candidates += (Join-Path $env:M2_HOME 'bin') }
  $candidates += @('D:\develop\apache-maven-3.8.8\bin')
  foreach ($pattern in @('C:\Program Files\apache-maven-*', 'D:\develop\apache-maven-*')) {
    $candidates += @(Get-Item $pattern -ErrorAction SilentlyContinue | ForEach-Object { Join-Path $_.FullName 'bin' })
  }
  foreach ($path in $candidates) {
    if ($path -and (Test-Path (Join-Path $path 'mvn.cmd'))) { return $path }
  }
  return ''
}

$PythonCommand = Resolve-PythonCommand
$JavaHome = Resolve-JavaHome
$MavenBin = Resolve-MavenBin
$MavenReady = [bool]$MavenBin -or [bool](Get-Command mvn -ErrorAction SilentlyContinue)

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }

$McpEnv = @{
  BEAR_MYSQL_PASSWORD  = $(if ($env:BEAR_MYSQL_PASSWORD) { $env:BEAR_MYSQL_PASSWORD } else { 'root' })
  BEAR_CLUSTER_BACKEND = $(if ($env:BEAR_CLUSTER_BACKEND) { $env:BEAR_CLUSTER_BACKEND } else { 'memory' })
  BEAR_REDIS_HOST      = $(if ($env:BEAR_REDIS_HOST) { $env:BEAR_REDIS_HOST } else { '127.0.0.1' })
  BEAR_REDIS_PORT      = $(if ($env:BEAR_REDIS_PORT) { $env:BEAR_REDIS_PORT } else { '6379' })
  BEAR_TOOL_EMBEDDING_PROVIDER = $(if ($env:BEAR_TOOL_EMBEDDING_PROVIDER) { $env:BEAR_TOOL_EMBEDDING_PROVIDER } else { 'hashing' })
}
# WMI 拉起的新进程不保证继承当前 shell 的用户环境变量，检索相关配置显式透传
foreach ($key in @('BEAR_TOOL_EMBEDDING_BASE_URL', 'BEAR_TOOL_EMBEDDING_MODEL', 'BEAR_TOOL_EMBEDDING_API_KEY',
    'BEAR_TOOL_RERANK_PROVIDER', 'BEAR_TOOL_RERANK_URL', 'BEAR_TOOL_RERANK_MODEL', 'BEAR_TOOL_RERANK_API_KEY')) {
  $value = [Environment]::GetEnvironmentVariable($key)
  if ($value) { $McpEnv[$key] = $value }
}
$BackendEnv = @{
  YF_LOCK_BACKEND = $(if ($env:YF_LOCK_BACKEND) { $env:YF_LOCK_BACKEND } else { 'memory' })
  YF_REDIS_URL    = $(if ($env:YF_REDIS_URL) { $env:YF_REDIS_URL } else { 'redis://127.0.0.1:6379/0' })
}
foreach ($key in @('YF_EMBEDDING_PROVIDER', 'YF_EMBEDDING_BASE_URL', 'YF_EMBEDDING_MODEL', 'YF_EMBEDDING_API_KEY',
    'YF_RERANK_PROVIDER', 'YF_RERANK_URL', 'YF_RERANK_MODEL', 'YF_RERANK_API_KEY')) {
  $value = [Environment]::GetEnvironmentVariable($key)
  if ($value) { $BackendEnv[$key] = $value }
}
$ToolchainPath = @()
if ($MavenBin) { $ToolchainPath += $MavenBin }
if ($JavaHome) {
  $McpEnv['JAVA_HOME'] = $JavaHome
  $ToolchainPath += (Join-Path $JavaHome 'bin')
}
if ($ToolchainPath.Count -gt 0) { $McpEnv['PATH_PREPEND'] = ($ToolchainPath -join ';') }

$Services = @(
  @{
    Name    = 'backend'
    Port    = 8010
    WorkDir = Join-Path $Root 'backend'
    Command = "$PythonCommand -m uvicorn app.main:app --host 127.0.0.1 --port 8010"
    Health  = 'http://127.0.0.1:8010/health'
    # 多实例：YF_LOCK_BACKEND=redis 时任务锁走 Redis；默认 memory 不依赖 Redis
    Env     = $BackendEnv
  },
  @{
    Name    = 'frontend'
    Port    = 5173
    WorkDir = Join-Path $Root 'frontend'
    Command = 'npm run dev'
    Health  = 'http://127.0.0.1:5173/'
  },
  @{
    Name        = 'mcp-platform'
    Port        = 8190
    WorkDir     = Join-Path $Root 'mcp-platform'
    Command     = 'mvn -q spring-boot:run'
    Health      = 'http://127.0.0.1:8190/'
    # Spring 根路径返回 404 属正常：拿到任意 HTTP 响应就说明进程在服务
    HealthMode  = 'any'
    WaitSeconds = 150
    # MySQL 口令默认取本机演示值 root，可用环境变量 BEAR_MYSQL_PASSWORD 覆盖；
    # JAVA_HOME / Maven 由上面的解析函数定位，找不到时跳过该服务并给出提示
    Env         = $McpEnv
  },
  @{
    Name    = 'mcp-admin'
    Port    = 5174
    WorkDir = Join-Path $Root 'mcp-platform\admin-web'
    Command = 'npm run dev'
    Health  = 'http://127.0.0.1:5174/'
  }
)

function Get-Selected {
  if ($Only.Count -eq 0) { return $Services }
  $unknown = $Only | Where-Object { $_ -notin $Services.Name }
  if ($unknown) { throw "未知服务：$($unknown -join ', ')；可选：$($Services.Name -join ', ')" }
  return $Services | Where-Object { $_.Name -in $Only }
}

function Restore-DemoRecords {
  # clone 后首次启动：仓库自带的演示任务与断点复制到运行目录
  $demoDb = Join-Path $Root 'data\demo\app.db'
  $appDb = Join-Path $Root 'data\app.db'
  if (-not (Test-Path $demoDb) -or (Test-Path $appDb)) { return }
  Copy-Item $demoDb $appDb
  $demoCheckpoints = Join-Path $Root 'data\demo\checkpoints.db'
  $checkpoints = Join-Path $Root 'data\checkpoints.db'
  if ((Test-Path $demoCheckpoints) -and -not (Test-Path $checkpoints)) {
    Copy-Item $demoCheckpoints $checkpoints
  }
  Write-Output '演示记录  已从 data\demo 恢复（精选演示任务 + 断点）'
}

function Get-PortOwner([int]$Port) {
  $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Select-Object -First 1
  if ($listener) { return [int]$listener.OwningProcess }
  return $null
}

function Get-Health($svc) {
  # 判定口径与后端 /api/mcp-platform/status 一致：
  #   ok  ：探活地址要 2xx/3xx 才算健康
  #   any ：拿到任意 HTTP 响应就算活着（Spring 根路径 404 属正常）
  $mode = if ($svc.HealthMode) { $svc.HealthMode } else { 'ok' }
  $code = $null
  try {
    $code = [int](Invoke-WebRequest -Uri $svc.Health -TimeoutSec 4 -UseBasicParsing).StatusCode
  } catch {
    # Invoke-WebRequest 遇到 4xx/5xx 会抛异常，状态码在 Exception.Response 里
    if ($_.Exception.Response) {
      try { $code = [int]$_.Exception.Response.StatusCode } catch { $code = $null }
    }
  }
  if ($null -eq $code) { return @{ Ok = $false; Text = 'unreachable' } }
  if ($code -lt 400) { return @{ Ok = $true; Text = "$code" } }
  if ($mode -eq 'any') { return @{ Ok = $true; Text = "$code（可达）" } }
  return @{ Ok = $false; Text = "HTTP $code" }
}

function Show-Status {
  foreach ($svc in (Get-Selected)) {
    $owner = Get-PortOwner $svc.Port
    if (-not $owner) {
      Write-Output ("{0,-13} 端口 {1,-5} 未运行" -f $svc.Name, $svc.Port)
      continue
    }
    $probe = Get-Health $svc
    Write-Output ("{0,-13} 端口 {1,-5} pid {2,-6} 健康 {3}" -f $svc.Name, $svc.Port, $owner, $probe.Text)
  }
}

function Start-Service2($svc) {
  if (Get-PortOwner $svc.Port) {
    Write-Output ("{0,-13} 已在运行，跳过" -f $svc.Name)
    return
  }
  if ($svc.Name -eq 'mcp-platform' -and -not $MavenReady) {
    Write-Output ("{0,-13} 未找到 Maven，跳过；先运行 scripts\bootstrap.ps1 或安装 Maven" -f $svc.Name)
    return
  }
  if ($svc.Name -eq 'backend') { Restore-DemoRecords }
  $logFile = Join-Path $LogDir ("{0}.out.log" -f $svc.Name)
  $envPrefix = ''
  if ($svc.Env) {
    foreach ($key in $svc.Env.Keys) {
      if ($key -eq 'PATH_PREPEND') { continue }
      $envPrefix += "`$env:$key='$($svc.Env[$key])'; "
    }
    if ($svc.Env['PATH_PREPEND']) {
      $envPrefix += "`$env:PATH='$($svc.Env['PATH_PREPEND']);'+`$env:PATH; "
    }
  }
  $inner = "Set-Location '$($svc.WorkDir)'; $envPrefix$($svc.Command) *>&1 | Out-File -FilePath '$logFile' -Append"
  $commandLine = "powershell -NoProfile -Command `"$inner`""
  $created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine      = $commandLine
    CurrentDirectory = $svc.WorkDir
  }
  if ($created.ReturnValue -ne 0) {
    Write-Output ("{0,-13} 启动失败，WMI 返回 {1}" -f $svc.Name, $created.ReturnValue)
    return
  }
  $waitSeconds = if ($svc.WaitSeconds) { $svc.WaitSeconds } else { 20 }
  for ($i = 0; $i -lt ($waitSeconds * 2); $i++) {
    Start-Sleep -Milliseconds 500
    if (Get-PortOwner $svc.Port) { break }
  }
  $owner = Get-PortOwner $svc.Port
  if ($owner) {
    Write-Output ("{0,-13} 已启动 pid {1}，日志 {2}" -f $svc.Name, $owner, $logFile)
  } else {
    Write-Output ("{0,-13} {1} 秒内未监听 {2}，请看日志 {3}" -f $svc.Name, $waitSeconds, $svc.Port, $logFile)
  }
}

function Stop-Service2($svc) {
  $owner = Get-PortOwner $svc.Port
  if (-not $owner) {
    Write-Output ("{0,-13} 未运行" -f $svc.Name)
    return
  }
  Stop-Process -Id $owner -Force
  for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 250
    if (-not (Get-PortOwner $svc.Port)) { break }
  }
  Write-Output ("{0,-13} 已停止 pid {1}" -f $svc.Name, $owner)
}

switch ($Action) {
  'start' { foreach ($svc in (Get-Selected)) { Start-Service2 $svc } }
  'stop' { foreach ($svc in (Get-Selected)) { Stop-Service2 $svc } }
  'restart' { foreach ($svc in (Get-Selected)) { Stop-Service2 $svc }; foreach ($svc in (Get-Selected)) { Start-Service2 $svc } }
  'status' { Show-Status }
}
