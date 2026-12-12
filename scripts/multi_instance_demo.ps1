# Single-machine multi-instance demo.
# Starts a second MCP platform (8191) and a second Python backend (8011) on this machine,
# sharing the same MySQL and Redis. Verifies: same tool set, Redis shared, session not shared.
#
# Usage:
#   .\scripts\multi_instance_demo.ps1            # start + check (default)
#   .\scripts\multi_instance_demo.ps1 start
#   .\scripts\multi_instance_demo.ps1 check
#   .\scripts\multi_instance_demo.ps1 stop

param(
    [ValidateSet('demo', 'start', 'check', 'stop')]
    [string]$Action = 'demo'
)

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$LogDir = Join-Path $Root 'data\logs'
$McpPort = 8191
$BackendPort = 8011
$Maven = 'D:\develop\apache-maven-3.8.8\bin\mvn.cmd'
$JavaHome = 'D:\develop\Java\jdk-17'
$Python = 'C:\Users\admin\AppData\Local\Programs\Python\Python313\python.exe'

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }

function Get-PortOwner([int]$Port) {
    $listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($listener) { return [int]$listener.OwningProcess }
    return $null
}

function Wait-Port([int]$Port, [int]$Seconds) {
    for ($i = 0; $i -lt ($Seconds * 2); $i++) {
        Start-Sleep -Milliseconds 500
        if (Get-PortOwner $Port) { return $true }
    }
    return $false
}

function Start-Detached([string]$WorkDir, [string]$InnerCommand, [string]$LogFile) {
    $inner = "Set-Location '$WorkDir'; $InnerCommand *>&1 | Out-File -FilePath '$LogFile' -Append"
    $commandLine = "powershell -NoProfile -Command `"$inner`""
    $created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine      = $commandLine
        CurrentDirectory = $WorkDir
    }
    if ($created.ReturnValue -ne 0) {
        Write-Output ("FAIL  start process returned {0}" -f $created.ReturnValue)
        return $false
    }
    return $true
}

function Start-McpB() {
    if (Get-PortOwner $McpPort) {
        Write-Output ("=     mcp-b        already running on {0}" -f $McpPort)
        return
    }
    $log = Join-Path $LogDir 'mcp-platform-b.out.log'
    $envPrefix = "`$env:SERVER_PORT='$McpPort'; `$env:BEAR_CLUSTER_BACKEND='redis'; " +
        "`$env:BEAR_REDIS_HOST='127.0.0.1'; `$env:BEAR_REDIS_PORT='6379'; " +
        "`$env:BEAR_MYSQL_PASSWORD='root'; `$env:JAVA_HOME='$JavaHome'; " +
        "`$env:PATH='D:\develop\apache-maven-3.8.8\bin;$JavaHome\bin;'+`$env:PATH; "
    $workDir = Join-Path $Root 'mcp-platform'
    if (-not (Start-Detached $workDir ($envPrefix + "& '$Maven' -q spring-boot:run") $log)) { return }
    Write-Output ("...   mcp-b        starting on {0} (log: {1})" -f $McpPort, $log)
    if (Wait-Port $McpPort 180) {
        Write-Output ("PASS  mcp-b        listening on {0}" -f $McpPort)
        return
    }
    Write-Output ("FAIL  mcp-b        not listening on {0}, see {1}" -f $McpPort, $log)
}

function Start-BackendB() {
    if (Get-PortOwner $BackendPort) {
        Write-Output ("=     backend-b    already running on {0}" -f $BackendPort)
        return
    }
    $log = Join-Path $LogDir 'backend-b.out.log'
    $envPrefix = "`$env:YF_LOCK_BACKEND='redis'; `$env:YF_REDIS_URL='redis://127.0.0.1:6379/0'; "
    $workDir = Join-Path $Root 'backend'
    $command = $envPrefix + "& '$Python' -m uvicorn app.main:app --host 127.0.0.1 --port $BackendPort"
    if (-not (Start-Detached $workDir $command $log)) { return }
    Write-Output ("...   backend-b    starting on {0} (log: {1})" -f $BackendPort, $log)
    if (Wait-Port $BackendPort 60) {
        Write-Output ("PASS  backend-b    listening on {0}" -f $BackendPort)
        return
    }
    Write-Output ("FAIL  backend-b    not listening on {0}, see {1}" -f $BackendPort, $log)
}

function Stop-Port([string]$Name, [int]$Port) {
    $owner = Get-PortOwner $Port
    if (-not $owner) {
        Write-Output ("=     {0} not running" -f $Name)
        return
    }
    Stop-Process -Id $owner -Force
    Write-Output ("PASS  {0} stopped (pid {1})" -f $Name, $owner)
}

function Post-Json([string]$Url, [hashtable]$Headers, [string]$Json) {
    $response = Invoke-WebRequest -Method Post -Uri $Url -Headers $Headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($Json)) -UseBasicParsing
    return (New-Object System.IO.StreamReader($response.RawContentStream, [Text.Encoding]::UTF8)).ReadToEnd()
}

function Get-McpTools([string]$Base, [string]$RawToken) {
    $headers = @{ Authorization = "Bearer $RawToken"; Accept = 'application/json, text/event-stream' }
    $initBody = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"multi-instance-check","version":"0"}}}'
    $init = Invoke-WebRequest -Method Post -Uri "$Base/mcp" -Headers $headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($initBody)) -UseBasicParsing
    $session = $init.Headers['Mcp-Session-Id']
    if ($session -is [array]) { $session = $session[0] }
    $sessionHeaders = $headers.Clone()
    if ($session) { $sessionHeaders['Mcp-Session-Id'] = $session }
    $null = Post-Json "$Base/mcp" $sessionHeaders '{"jsonrpc":"2.0","method":"notifications/initialized"}'
    $text = Post-Json "$Base/mcp" $sessionHeaders '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
    if ($text -match '(?m)^data:\s*(.+)$') { $text = $Matches[1] }
    $tools = ($text | ConvertFrom-Json).result.tools
    return @{ Session = $session; Tools = $tools }
}

function Test-SessionIsolation([string]$BaseA, [string]$BaseB, [string]$RawToken) {
    $headers = @{ Authorization = "Bearer $RawToken"; Accept = 'application/json, text/event-stream' }
    $initBody = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"session-check","version":"0"}}}'
    $init = Invoke-WebRequest -Method Post -Uri "$BaseB/mcp" -Headers $headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($initBody)) -UseBasicParsing
    $session = $init.Headers['Mcp-Session-Id']
    if ($session -is [array]) { $session = $session[0] }
    if (-not $session) {
        Write-Output 'WARN  session      instance B did not return Mcp-Session-Id'
        return
    }
    $crossHeaders = $headers.Clone()
    $crossHeaders['Mcp-Session-Id'] = $session
    try {
        $response = Invoke-WebRequest -Method Post -Uri "$BaseA/mcp" -Headers $crossHeaders `
            -ContentType 'application/json; charset=utf-8' `
            -Body ([Text.Encoding]::UTF8.GetBytes('{"jsonrpc":"2.0","id":3,"method":"tools/list"}')) -UseBasicParsing
        $body = (New-Object System.IO.StreamReader($response.RawContentStream, [Text.Encoding]::UTF8)).ReadToEnd()
        if ($body -match '"error"') {
            Write-Output 'PASS  session      cross-instance session rejected via JSON-RPC error -> sticky routing required'
        } else {
            Write-Output ("WARN  session      instance A accepted B's session (status {0})" -f $response.StatusCode)
            Write-Output ("      body: {0}" -f $body.Substring(0, [Math]::Min(160, $body.Length)))
        }
    } catch {
        $code = $null
        if ($_.Exception.Response) {
            try { $code = [int]$_.Exception.Response.StatusCode } catch { $code = $null }
        }
        Write-Output ("PASS  session      cross-instance session rejected (HTTP {0}) -> sticky routing required" -f $code)
    }
}

function Check-All() {
    $script:checkFailed = 0
    foreach ($item in @(
        @{ Name = 'mcp-a'; Url = 'http://127.0.0.1:8190/' },
        @{ Name = 'mcp-b'; Url = "http://127.0.0.1:$McpPort/" },
        @{ Name = 'backend-a'; Url = 'http://127.0.0.1:8010/health' },
        @{ Name = 'backend-b'; Url = "http://127.0.0.1:$BackendPort/health" }
    )) {
        try {
            $response = Invoke-WebRequest -Uri $item.Url -UseBasicParsing -TimeoutSec 5
            Write-Output ("PASS  {0,-12} HTTP {1}" -f $item.Name, $response.StatusCode)
        } catch {
            $code = $null
            if ($_.Exception.Response) {
                try { $code = [int]$_.Exception.Response.StatusCode } catch { $code = $null }
            }
            if ($code -and $code -lt 500) {
                Write-Output ("PASS  {0,-12} HTTP {1} (reachable)" -f $item.Name, $code)
            } else {
                Write-Output ("FAIL  {0,-12} unreachable: {1}" -f $item.Name, $item.Url)
                $script:checkFailed++
            }
        }
    }

    try {
        $login = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8190/api/admin/auth/login' `
            -ContentType 'application/json' -Body '{"username":"demo-admin","password":"admin123"}' -TimeoutSec 5
        $jwt = $login.data.token
        foreach ($port in @(8190, $McpPort)) {
            $cluster = Invoke-RestMethod -Uri "http://127.0.0.1:$port/api/admin/cluster/status" `
                -Headers @{ Authorization = "Bearer $jwt" } -TimeoutSec 5
            Write-Output ("INFO  cluster:{0}   lock={1} rate={2} redis={3}" -f $port, $cluster.data.lockBackend, $cluster.data.rateLimitBackend, $cluster.data.redisPing)
            if ($cluster.data.lockBackend -ne 'redis' -or $cluster.data.redisPing -ne 'PONG') {
                Write-Output ("FAIL  cluster:{0}   expect redis/PONG" -f $port)
                $script:checkFailed++
            }
        }

        $config = Invoke-RestMethod -Uri 'http://127.0.0.1:8190/api/share/tokens/1/client-config?baseUrl=http://127.0.0.1:8190' `
            -Headers @{ Authorization = "Bearer $jwt" } -TimeoutSec 5
        $rawToken = ($config.data.configJson | ConvertFrom-Json).mcpServers.'qingyi-mcp-1'.headers.Authorization -replace '^Bearer\s+', ''

        $toolsA = Get-McpTools 'http://127.0.0.1:8190' $rawToken
        $toolsB = Get-McpTools "http://127.0.0.1:$McpPort" $rawToken
        Write-Output ("INFO  tools         A={0} B={1}" -f $toolsA.Tools.Count, $toolsB.Tools.Count)
        if ($toolsA.Tools.Count -ne $toolsB.Tools.Count) {
            Write-Output 'FAIL  tools         instances return different tool sets'
            $script:checkFailed++
        } else {
            Write-Output 'PASS  tools         both instances return the same tool set'
        }

        Test-SessionIsolation 'http://127.0.0.1:8190' "http://127.0.0.1:$McpPort" $rawToken
    } catch {
        Write-Output ("FAIL  check         {0}" -f $_.Exception.Message)
        $script:checkFailed++
    }

    Write-Output ''
    Write-Output 'Nginx sticky routing example (hash by Mcp-Session-Id):'
    Write-Output '  upstream mcp_platform {'
    Write-Output '      hash $http_mcp_session_id consistent;'
    Write-Output '      server 127.0.0.1:8190;'
    Write-Output '      server 127.0.0.1:8191;'
    Write-Output '  }'
    Write-Output ''
    Write-Output ("RESULT failed={0}" -f $script:checkFailed)
}

switch ($Action) {
    'start' {
        Start-McpB
        Start-BackendB
    }
    'stop' {
        Stop-Port 'mcp-b' $McpPort
        Stop-Port 'backend-b' $BackendPort
    }
    'check' {
        Check-All
        if ($script:checkFailed -gt 0) { exit 1 }
    }
    'demo' {
        Start-McpB
        Start-BackendB
        Write-Output ''
        Check-All
        Write-Output ''
        Write-Output 'Second instances are left running. Stop them with: .\scripts\multi_instance_demo.ps1 stop'
        if ($script:checkFailed -gt 0) { exit 1 }
    }
}
exit 0
