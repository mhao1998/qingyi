# Nginx sticky-routing demo for two MCP instances (8190 / 8191) on one machine.
# Nginx listens on 8192 and routes by Mcp-Session-Id.
#
# Usage:
#   .\scripts\nginx_sticky_demo.ps1          # start nginx + check (default)
#   .\scripts\nginx_sticky_demo.ps1 start
#   .\scripts\nginx_sticky_demo.ps1 check
#   .\scripts\nginx_sticky_demo.ps1 stop

param(
    [ValidateSet('demo', 'start', 'check', 'stop')]
    [string]$Action = 'demo'
)

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
$Nginx = 'D:\develop\nginx-1.22.0\nginx.exe'
$Conf = Join-Path $Root 'mcp-platform\deploy\nginx-sticky.conf'
$Prefix = Join-Path $Root 'data\nginx'
$LogDir = Join-Path $Prefix 'logs'
$Port = 8192

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Force -Path $LogDir | Out-Null }
foreach ($dir in @('temp', 'temp\client_body_temp', 'temp\proxy_temp', 'temp\fastcgi_temp',
        'temp\uwsgi_temp', 'temp\scgi_temp')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $Prefix $dir) | Out-Null
}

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

function HeaderValue($Headers, [string]$Name) {
    $value = $Headers[$Name]
    if ($value -is [array]) { return $value[0] }
    return $value
}

function Read-Body($Response) {
    return (New-Object System.IO.StreamReader($Response.RawContentStream, [Text.Encoding]::UTF8)).ReadToEnd()
}

function Post-Json([string]$Url, [hashtable]$Headers, [string]$Json) {
    $response = Invoke-WebRequest -Method Post -Uri $Url -Headers $Headers `
        -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($Json)) -UseBasicParsing
    return @{ Response = $response; Body = (Read-Body $response) }
}

function Start-Stack {
    if (-not (Get-PortOwner 8191)) {
        Write-Output '...   starting second MCP instance on 8191'
        & (Join-Path $Root 'scripts\multi_instance_demo.ps1') start | Out-Host
    }
    if (Get-PortOwner $Port) {
        Write-Output ("=     nginx        already listening on {0}" -f $Port)
        return
    }
    if (-not (Test-Path $Nginx)) {
        Write-Output ("FAIL  nginx        not found: {0}" -f $Nginx)
        return
    }
    $pidFile = Join-Path $LogDir 'nginx.pid'
    if ((Test-Path $pidFile) -and -not (Get-Process nginx -ErrorAction SilentlyContinue)) {
        Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    }
    $commandLine = '"{0}" -p "{1}" -c "{2}"' -f $Nginx, $Prefix, $Conf
    $created = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
        CommandLine      = $commandLine
        CurrentDirectory = $Prefix
    }
    if ($created.ReturnValue -ne 0) {
        Write-Output ("FAIL  nginx        start returned {0}" -f $created.ReturnValue)
        return
    }
    if (Wait-Port $Port 15) {
        Write-Output ("PASS  nginx        listening on {0} -> 8190/8191" -f $Port)
    } else {
        Write-Output ("FAIL  nginx        not listening, see {0}" -f (Join-Path $LogDir 'error.log'))
    }
}

function Stop-Stack {
    if (-not (Get-PortOwner $Port)) {
        Write-Output '=     nginx        not running'
        return
    }
    & $Nginx -p $Prefix -c $Conf -s quit 2>&1 | Out-Null
    Start-Sleep -Seconds 2
    $owner = Get-PortOwner $Port
    if ($owner) { Stop-Process -Id $owner -Force }
    Write-Output 'PASS  nginx        stopped'
}

function Check-Stack {
    $script:checkFailed = 0
    $base = "http://127.0.0.1:$Port"
    try {
        $login = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8190/api/admin/auth/login' `
            -ContentType 'application/json' -Body '{"username":"demo-admin","password":"admin123"}' -TimeoutSec 5
        $jwt = $login.data.token
        $config = Invoke-RestMethod -Uri 'http://127.0.0.1:8190/api/share/tokens/1/client-config?baseUrl=http://127.0.0.1:8190' `
            -Headers @{ Authorization = "Bearer $jwt" } -TimeoutSec 5
        $rawToken = ($config.data.configJson | ConvertFrom-Json).mcpServers.'qingyi-mcp-1'.headers.Authorization -replace '^Bearer\s+', ''
    } catch {
        Write-Output ("FAIL  login        {0}" -f $_.Exception.Message)
        $script:checkFailed++
        return
    }

    $headers = @{ Authorization = "Bearer $rawToken"; Accept = 'application/json, text/event-stream' }
    $initBody = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"nginx-sticky-check","version":"0"}}}'

    # 找两个能落到不同实例的客户端 Key，让演示能同时看到 8190 与 8191
    $byUpstream = @{}
    foreach ($i in 1..8) {
        $probeHeaders = $headers.Clone()
        $probeHeaders['X-Sticky-Key'] = "demo-client-$i"
        try {
            $probe = Post-Json "$base/mcp" $probeHeaders '{"jsonrpc":"2.0","id":99,"method":"tools/list"}'
            $upstream = HeaderValue $probe.Response.Headers 'X-Upstream'
        } catch {
            $upstream = $null
            if ($_.Exception.Response) {
                $upstream = HeaderValue $_.Exception.Response.Headers 'X-Upstream'
            }
        }
        if ($upstream -and -not $byUpstream.ContainsKey($upstream)) {
            $byUpstream[$upstream] = "demo-client-$i"
        }
        if ($byUpstream.Count -ge 2) { break }
    }
    $clientKeys = @($byUpstream.Values)
    foreach ($upstream in $byUpstream.Keys) {
        Write-Output ("INFO  client-key   {0} -> {1}" -f $byUpstream[$upstream], $upstream)
    }
    while ($clientKeys.Count -lt 2) {
        $clientKeys += "demo-client-$($clientKeys.Count + 1)"
    }

    foreach ($round in @(1, 2)) {
        $clientHeaders = $headers.Clone()
        $clientHeaders['X-Sticky-Key'] = $clientKeys[$round - 1]
        try {
            $init = Post-Json "$base/mcp" $clientHeaders $initBody
            $session = HeaderValue $init.Response.Headers 'Mcp-Session-Id'
            $upstream = HeaderValue $init.Response.Headers 'X-Upstream'
            if (-not $session) {
                Write-Output ("FAIL  session{0}     no Mcp-Session-Id via nginx" -f $round)
                $script:checkFailed++
                continue
            }
            $sessionHeaders = $clientHeaders.Clone()
            $sessionHeaders['Mcp-Session-Id'] = $session
            $null = Post-Json "$base/mcp" $sessionHeaders '{"jsonrpc":"2.0","method":"notifications/initialized"}'

            $upstreams = @()
            $count = 0
            foreach ($i in @(1, 2, 3)) {
                $list = Post-Json "$base/mcp" $sessionHeaders '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
                $text = $list.Body
                if ($text -match '(?m)^data:\s*(.+)$') { $text = $Matches[1] }
                $parsed = $text | ConvertFrom-Json
                $count = $parsed.result.tools.Count
                $upstreams += (HeaderValue $list.Response.Headers 'X-Upstream')
            }
            $unique = $upstreams | Select-Object -Unique
            Write-Output ("INFO  session{0}     init={1} calls={2} tools={3}" -f $round, $upstream, ($upstreams -join ','), $count)
            if ($unique.Count -eq 1 -and $count -gt 0) {
                Write-Output ("PASS  sticky{0}      all 3 calls hit {1}" -f $round, $unique[0])
            } else {
                Write-Output ("FAIL  sticky{0}      calls hit different upstreams: {1}" -f $round, ($upstreams -join ','))
                $script:checkFailed++
            }
        } catch {
            Write-Output ("FAIL  session{0}     {1}" -f $round, $_.Exception.Message)
            $script:checkFailed++
        }
    }

    Write-Output ''
    Write-Output ("RESULT failed={0}" -f $script:checkFailed)
}

switch ($Action) {
    'start' { Start-Stack }
    'stop' { Stop-Stack }
    'check' {
        Check-Stack
        if ($script:checkFailed -gt 0) { exit 1 }
    }
    'demo' {
        Start-Stack
        Write-Output ''
        Check-Stack
        Write-Output ''
        if (Get-PortOwner $Port) {
            Write-Output 'Nginx is left running on 8192. Stop with: .\scripts\nginx_sticky_demo.ps1 stop'
        }
        if ($script:checkFailed -gt 0) { exit 1 }
    }
}
exit 0
