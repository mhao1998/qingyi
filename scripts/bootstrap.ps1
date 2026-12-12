# qingyi bootstrap: one command from clone to a runnable local stack.
#
# Usage:
#   .\scripts\bootstrap.ps1                  # check toolchain, install deps, init MySQL, restore demo data
#   .\scripts\bootstrap.ps1 -Start           # bootstrap then start every service (scripts\dev.ps1 start)
#   .\scripts\bootstrap.ps1 -Reset           # drop and recreate the MCP database, then load demo records
#   .\scripts\bootstrap.ps1 -SkipInstall     # env check + database only
#   .\scripts\bootstrap.ps1 -SkipAdminWeb    # skip mcp-platform/admin-web npm install
#
# Environment overrides (all optional):
#   YF_PYTHON              python.exe to use (default: py -3.11, then python on PATH)
#   JAVA_HOME, MAVEN_HOME  JDK 17 / Maven locations (default: PATH and common install dirs)
#   YF_MYSQL_CLIENT        mysql.exe path (default: PATH and common install dirs)
#   BEAR_MYSQL_HOST        default 127.0.0.1
#   BEAR_MYSQL_PORT        default 3306
#   BEAR_MYSQL_USERNAME    default root
#   BEAR_MYSQL_PASSWORD    default root
#   MYSQL_DATABASE         default yf_listing_mcp

param(
  [switch]$Start,
  [switch]$Reset,
  [switch]$SkipInstall,
  [switch]$SkipAdminWeb
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot

$MySqlHost = $(if ($env:BEAR_MYSQL_HOST) { $env:BEAR_MYSQL_HOST } else { '127.0.0.1' })
$MySqlPort = $(if ($env:BEAR_MYSQL_PORT) { $env:BEAR_MYSQL_PORT } else { '3306' })
$MySqlUser = $(if ($env:BEAR_MYSQL_USERNAME) { $env:BEAR_MYSQL_USERNAME } else { 'root' })
$MySqlPassword = $(if ($env:BEAR_MYSQL_PASSWORD) { $env:BEAR_MYSQL_PASSWORD } else { 'root' })
$MySqlDatabase = $(if ($env:MYSQL_DATABASE) { $env:MYSQL_DATABASE } else { 'yf_listing_mcp' })

function Write-Step([string]$Text) {
  Write-Output ''
  Write-Output "== $Text"
}

# Native tools often print version banners to stderr. Under ErrorActionPreference=Stop
# PowerShell would treat that as a terminating error, so probe with a local override.
function Invoke-NativeText([string]$Exe, [string[]]$Arguments) {
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    return ((& $Exe @Arguments 2>&1) | Out-String).Trim()
  } finally {
    $ErrorActionPreference = $previous
  }
}

function Find-FirstFile([string[]]$Candidates) {
  foreach ($path in $Candidates) {
    if ($path -and (Test-Path $path)) { return (Resolve-Path $path).Path }
  }
  return ''
}

function Find-Python {
  if ($env:YF_PYTHON) {
    if (-not (Test-Path $env:YF_PYTHON)) { throw "YF_PYTHON does not exist: $env:YF_PYTHON" }
    return @{ Exe = $env:YF_PYTHON; Args = @() }
  }
  if (Get-Command py -ErrorAction SilentlyContinue) {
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
    if ($pyOk) { return @{ Exe = 'py'; Args = @('-3.11') } }
  }
  $python = Get-Command python -ErrorAction SilentlyContinue
  if ($python) { return @{ Exe = $python.Source; Args = @() } }
  throw 'Python 3.10+ not found. Install Python 3.11 or set YF_PYTHON.'
}

function Invoke-Python([string[]]$Arguments) {
  $all = @($script:Python.Args) + $Arguments
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    & $script:Python.Exe @all
    $exitCode = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previous
  }
  if ($exitCode -ne 0) { throw "python command failed: $($Arguments -join ' ')" }
}

function Find-JavaHome {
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
  $java = Get-Command java -ErrorAction SilentlyContinue
  if ($java) {
    $home = Split-Path -Parent (Split-Path -Parent $java.Source)
    if (Test-Path (Join-Path $home 'bin\java.exe')) { return $home }
    # javapath style shims cannot be reversed; ask the JVM for java.home
    $settings = Invoke-NativeText $java.Source @('-XshowSettings:properties', '-version')
    if ($settings -match 'java\.home = ([^\r\n]+)') {
      $runtimeHome = $matches[1].Trim()
      if (Test-Path (Join-Path $runtimeHome 'bin\java.exe')) { return $runtimeHome }
    }
  }
  return ''
}

function Find-MavenBin {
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

function Find-MySqlClient {
  if ($env:YF_MYSQL_CLIENT) { return $env:YF_MYSQL_CLIENT }
  $candidates = @(
    'D:\develop\mysql8.4.3\main\bin\mysql.exe',
    'C:\Program Files\MySQL\MySQL Server 8.4\bin\mysql.exe',
    'C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe'
  )
  $candidates += @(Get-Item 'C:\Program Files\MySQL\MySQL Server 8*\bin\mysql.exe' -ErrorAction SilentlyContinue |
    ForEach-Object { $_.FullName })
  $found = Find-FirstFile $candidates
  if ($found) { return $found }
  $mysql = Get-Command mysql -ErrorAction SilentlyContinue
  if ($mysql) { return $mysql.Source }
  return ''
}

function Invoke-MySqlQuery([string]$Query) {
  $env:MYSQL_PWD = $MySqlPassword
  $previous = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    $output = (& $script:MySqlClient -h $MySqlHost -P $MySqlPort -u $MySqlUser `
        --default-character-set=utf8mb4 -N -B -e $Query 2>&1) -join "`n"
    $exitCode = $LASTEXITCODE
  } finally {
    $ErrorActionPreference = $previous
    Remove-Item Env:\MYSQL_PWD -ErrorAction SilentlyContinue
  }
  if ($exitCode -ne 0) { throw $output }
  return $output
}

function Import-MySqlFile([string]$File) {
  # Feed SQL through process stdin so PowerShell does not re-encode Chinese text
  if (-not (Test-Path $File)) { throw "SQL file not found: $File" }
  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = $script:MySqlClient
  $psi.Arguments = "-h $MySqlHost -P $MySqlPort -u $MySqlUser --default-character-set=utf8mb4 --database=$MySqlDatabase"
  $psi.UseShellExecute = $false
  $psi.RedirectStandardInput = $true
  $psi.RedirectStandardOutput = $true
  $psi.RedirectStandardError = $true
  $utf8 = New-Object System.Text.UTF8Encoding($false)
  $psi.StandardOutputEncoding = $utf8
  $psi.StandardErrorEncoding = $utf8
  $psi.EnvironmentVariables['MYSQL_PWD'] = $MySqlPassword
  $process = [System.Diagnostics.Process]::Start($psi)
  # .NET Framework 没有 StandardInputEncoding，直接把 UTF-8 字节写进 stdin
  $stderrTask = $process.StandardError.ReadToEndAsync()
  $stdoutTask = $process.StandardOutput.ReadToEndAsync()
  $writer = New-Object System.IO.StreamWriter($process.StandardInput.BaseStream, $utf8)
  try {
    $writer.Write((Get-Content -Raw -Encoding UTF8 $File))
  } finally {
    $writer.Close()
  }
  $process.WaitForExit()
  $stderr = $stderrTask.Result
  if ($process.ExitCode -ne 0) {
    throw "MySQL import failed ($([System.IO.Path]::GetFileName($File))): $stderr"
  }
}

# ---------------------------------------------------------------- 1. toolchain
Write-Step 'toolchain'
$script:Python = Find-Python
$pythonVersion = Invoke-NativeText $script:Python.Exe (@($script:Python.Args) + @('--version'))
Write-Output "python    $pythonVersion  ($($script:Python.Exe) $($script:Python.Args -join ' '))"

$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node) { throw 'Node.js 18+ not found. Install Node and re-run bootstrap.' }
$nodeVersion = Invoke-NativeText 'node' @('--version')
$nodeMajor = [int](($nodeVersion.TrimStart('v') -split '\.')[0])
if ($nodeMajor -lt 18) { throw "Node.js 18+ required, found $nodeVersion" }
Write-Output "node      $nodeVersion"

$JavaHome = Find-JavaHome
if ($JavaHome) {
  $env:JAVA_HOME = $JavaHome
  $javaBanner = Invoke-NativeText (Join-Path $JavaHome 'bin\java.exe') @('-version')
  if ($javaBanner -match 'java version "([^"]+)"') {
    $javaVersion = "java version $($matches[1])"
  } else {
    $javaVersion = ($javaBanner -split "`r?`n")[0]
  }
  Write-Output "jdk       $javaVersion  ($JavaHome)"
} else {
  Write-Output 'jdk       NOT FOUND (MCP platform will be skipped)'
}

$MavenBin = Find-MavenBin
if ($MavenBin) {
  $env:PATH = "$MavenBin;$JavaHome\bin;$env:PATH"
  $mvnBanner = Invoke-NativeText (Join-Path $MavenBin 'mvn.cmd') @('-v')
  $mvnVersion = ($mvnBanner -split "`r?`n")[0]
  Write-Output "maven     $mvnVersion  ($MavenBin)"
} else {
  Write-Output 'maven     NOT FOUND (MCP platform will be skipped)'
}

$script:MySqlClient = Find-MySqlClient
if ($script:MySqlClient) {
  Write-Output "mysql     $script:MySqlClient"
} else {
  Write-Output 'mysql     client NOT FOUND (database init skipped)'
}

# ---------------------------------------------------------------- 2. dependencies
Write-Step 'dependencies'
if ($SkipInstall) {
  Write-Output 'skipped (-SkipInstall)'
} else {
  Write-Output 'python    pip install -r backend/requirements.txt'
  Push-Location (Join-Path $Root 'backend')
  try {
    Invoke-Python @('-m', 'pip', 'install', '--disable-pip-version-check', '-q', '-r', 'requirements.txt')
  } finally {
    Pop-Location
  }

  $npmTargets = @('frontend')
  if (-not $SkipAdminWeb) { $npmTargets += 'mcp-platform\admin-web' }
  foreach ($target in $npmTargets) {
    $dir = Join-Path $Root $target
    if (Test-Path (Join-Path $dir 'node_modules')) {
      Write-Output "npm       $target already installed"
      continue
    }
    Write-Output "npm       install in $target"
    Push-Location $dir
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
      & npm install --no-audit --no-fund --loglevel=error
      $npmExit = $LASTEXITCODE
    } finally {
      $ErrorActionPreference = $previous
      Pop-Location
    }
    if ($npmExit -ne 0) { throw "npm install failed in $target" }
  }
}

$envFile = Join-Path $Root 'backend\.env'
$envExample = Join-Path $Root 'backend\.env.example'
if (-not (Test-Path $envFile) -and (Test-Path $envExample)) {
  Copy-Item $envExample $envFile
  Write-Output 'config    backend\.env created from .env.example'
}

# ---------------------------------------------------------------- 3. database
Write-Step 'database'
$initSql = Join-Path $Root 'mcp-platform\docs\mysql-init.sql'
$demoSql = Join-Path $Root 'mcp-platform\docs\mysql-demo-records.sql'

if (-not $script:MySqlClient) {
  Write-Output "skipped: mysql client not found. Install MySQL 8 client or set YF_MYSQL_CLIENT."
} else {
  $reachable = $true
  try {
    Invoke-MySqlQuery 'SELECT 1' | Out-Null
  } catch {
    $reachable = $false
    Write-Output "skipped: cannot connect to $MySqlHost`:$MySqlPort as $MySqlUser"
    Write-Output '         start MySQL 8, then re-run; or set BEAR_MYSQL_HOST/PORT/USERNAME/PASSWORD'
  }
  if ($reachable) {
    Invoke-MySqlQuery "CREATE DATABASE IF NOT EXISTS ``$MySqlDatabase`` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci" | Out-Null
    $tableCount = 0
    $countText = (Invoke-MySqlQuery "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$MySqlDatabase'") -join ''
    if ($countText.Trim() -match '^\d+$') { $tableCount = [int]$countText.Trim() }

    if ($Reset -or $tableCount -eq 0) {
      if ($Reset) {
        Write-Output "reset     dropping and recreating tables in $MySqlDatabase"
      } else {
        Write-Output "init      $MySqlDatabase is empty, importing mcp-platform/docs/mysql-init.sql"
      }
      Import-MySqlFile $initSql
      Import-MySqlFile $demoSql
      Write-Output 'init      schema + demo records loaded'
    } else {
      Write-Output "skip      $MySqlDatabase already has $tableCount tables (-Reset to rebuild)"
    }
  }
}

# ---------------------------------------------------------------- 4. demo data
Write-Step 'demo data'
$demoDb = Join-Path $Root 'data\demo\app.db'
$appDb = Join-Path $Root 'data\app.db'
$dataDir = Join-Path $Root 'data'
if (-not (Test-Path $dataDir)) { New-Item -ItemType Directory -Force -Path $dataDir | Out-Null }
if ((Test-Path $demoDb) -and -not (Test-Path $appDb)) {
  Copy-Item $demoDb $appDb
  Write-Output 'restore   data\app.db from data\demo (6 demo tasks)'
} else {
  Write-Output 'skip      data\app.db already exists'
}
$demoCheckpoints = Join-Path $Root 'data\demo\checkpoints.db'
$checkpoints = Join-Path $Root 'data\checkpoints.db'
if ((Test-Path $demoCheckpoints) -and -not (Test-Path $checkpoints)) {
  Copy-Item $demoCheckpoints $checkpoints
  Write-Output 'restore   data\checkpoints.db from data\demo'
}

# ---------------------------------------------------------------- 5. next steps
Write-Step 'ready'
Write-Output 'workbench   http://127.0.0.1:5173   (admin / qingyi123)'
Write-Output 'mcp admin   http://127.0.0.1:5174   (demo-admin / admin123)'
Write-Output 'mcp server  http://127.0.0.1:8190/mcp   (token yf_mcp_dev_token)'
Write-Output 'api docs    http://127.0.0.1:8010/docs'
Write-Output ''
Write-Output 'start services:  .\scripts\dev.ps1 start'
Write-Output 'check status:    .\scripts\dev.ps1 status'
Write-Output 'docker stack:    docker compose up --build'

if ($Start) {
  Write-Step 'start services'
  & (Join-Path $PSScriptRoot 'dev.ps1') start
}
