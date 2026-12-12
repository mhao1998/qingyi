# 演示前自检：端口、模型模式、演示任务、管理台登录。
# 用法：py 环境已就绪，在仓库根目录执行 .\scripts\demo_check.ps1
# 全部 PASS 再开始；WARN 可继续，FAIL 需要先修复。

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
$failed = 0
$warned = 0

function Check-Http([string]$name, [string]$url) {
    try {
        $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
        Write-Output ("PASS  {0,-12} HTTP {1}" -f $name, $response.StatusCode)
    } catch {
        $code = $null
        if ($_.Exception.Response) {
            try { $code = [int]$_.Exception.Response.StatusCode } catch { $code = $null }
        }
        if ($code -and $code -lt 500) {
            Write-Output ("PASS  {0,-12} HTTP {1} (reachable)" -f $name, $code)
        } else {
            Write-Output ("FAIL  {0,-12} unreachable: {1}" -f $name, $url)
            $script:failed++
        }
    }
}

Check-Http 'backend' 'http://127.0.0.1:8010/health'
Check-Http 'frontend' 'http://127.0.0.1:5173/'
Check-Http 'mcp-platform' 'http://127.0.0.1:8190/'
Check-Http 'admin-web' 'http://127.0.0.1:5174/'

$backendUser = 'admin'
$backendPass = 'qingyi123'
foreach ($envName in @('backend\.env', 'backend\.env.local')) {
    $envPath = Join-Path $root $envName
    if (-not (Test-Path $envPath)) { continue }
    Get-Content $envPath -Encoding UTF8 | ForEach-Object {
        if ($_ -match '^\s*YF_AUTH_DEFAULT_USERNAME\s*=\s*(.+?)\s*$') {
            $backendUser = $Matches[1].Trim('"', "'")
        } elseif ($_ -match '^\s*YF_AUTH_DEFAULT_PASSWORD\s*=\s*(.+?)\s*$') {
            $backendPass = $Matches[1].Trim('"', "'")
        }
    }
}

$webSession = New-Object Microsoft.PowerShell.Commands.WebRequestSession
try {
    $loginBody = @{ username = $backendUser; password = $backendPass } | ConvertTo-Json -Compress
    $null = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8010/api/auth/login' `
        -ContentType 'application/json' -Body $loginBody -WebSession $webSession -TimeoutSec 5
    $model = Invoke-RestMethod -Uri 'http://127.0.0.1:8010/api/amazon/llm/status?profile=advice' `
        -WebSession $webSession -TimeoutSec 5
    if ($model.mode -eq 'live' -and -not $model.available) {
        Write-Output ("WARN  model        mode=live but unavailable (source={0})" -f $model.source)
        $script:warned++
    } else {
        Write-Output ("PASS  model        mode={0} source={1} model={2}" -f $model.mode, $model.source, $model.model)
    }
} catch {
    Write-Output ("WARN  model        backend login/status failed: {0}" -f $_.Exception.Message)
    $script:warned++
}

$py = @'
import json, sqlite3
conn = sqlite3.connect(r"data/demo/app.db")
rows = conn.execute("select id, status from listing_task").fetchall()
print(json.dumps({
    "count": len(rows),
    "golden": [r[0] for r in rows if r[0] in ("task_dcc624dcefe1", "task_f2b356a1ff12")],
}, ensure_ascii=False))
'@
try {
    $info = ($py | py -3.11 - | ConvertFrom-Json)
    if ($info.count -ge 2 -and $info.golden.Count -eq 2) {
        Write-Output ("PASS  demo-tasks   count={0}, golden=2" -f $info.count)
    } else {
        Write-Output ("FAIL  demo-tasks   count={0}, golden={1} (run demo_records.py restore)" -f $info.count, $info.golden.Count)
        $script:failed++
    }
} catch {
    Write-Output 'FAIL  demo-tasks   data/demo/app.db unreadable'
    $script:failed++
}

try {
    $login = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8190/api/admin/auth/login' `
        -ContentType 'application/json' -Body '{"username":"demo-admin","password":"admin123"}' -TimeoutSec 5
    $jwt = $login.data.token
    $cluster = Invoke-RestMethod -Uri 'http://127.0.0.1:8190/api/admin/cluster/status' `
        -Headers @{ Authorization = "Bearer $jwt" } -TimeoutSec 5
    Write-Output 'PASS  admin-login  demo-admin ok'
    Write-Output ("INFO  cluster      lock={0} rate={1} redis={2}" -f $cluster.data.lockBackend, $cluster.data.rateLimitBackend, $cluster.data.redisPing)
    if ($cluster.data.lockBackend -eq 'redis' -and $cluster.data.redisPing -ne 'PONG') {
        Write-Output 'WARN  cluster      redis backend enabled but ping failed'
        $script:warned++
    }
} catch {
    Write-Output 'WARN  admin-login  failed (skip admin console in demo)'
    $script:warned++
}

Write-Output ''
Write-Output ("RESULT failed={0} warned={1}" -f $failed, $warned)
Pop-Location
if ($failed -gt 0) { exit 1 }
exit 0
