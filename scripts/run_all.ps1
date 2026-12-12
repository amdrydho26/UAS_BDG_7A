[CmdletBinding()]
param(
  [switch]$Dev,
  [switch]$NoBuild,
  [switch]$NoBrowser,
  [switch]$NoMonitor
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$AppDir = Join-Path $Root 'App'
$FrontendDir = Join-Path $Root 'frontend'
$LogsDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null

$backendProcess = $null
$viteProcess = $null

function Write-Step([string]$Message) {
  Write-Host ''
  Write-Host "==> $Message" -ForegroundColor Cyan
}

function Read-AppPort {
  $port = '5067'
  $envFile = Join-Path $AppDir '.env'
  if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile) {
      if ($line -match 'APP_PORT\s*=\s*(\d+)') {
        $port = $Matches[1]
      }
    }
  }
  return $port
}

function Test-Port([string]$HostName, [int]$Port) {
  try {
    $client = New-Object System.Net.Sockets.TcpClient
    $async = $client.BeginConnect($HostName, $Port, $null, $null)
    $connected = $async.AsyncWaitHandle.WaitOne(800)
    if ($connected) {
      $client.EndConnect($async)
    }
    $client.Close()
    return $connected
  } catch {
    return $false
  }
}

function Test-Http([string]$Url) {
  try {
    $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 3
    return $response.StatusCode -ge 200 -and $response.StatusCode -lt 400
  } catch {
    return $false
  }
}

function Wait-Http([string]$Url, [int]$TimeoutSeconds, [System.Diagnostics.Process]$Process) {
  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  while ((Get-Date) -lt $deadline) {
    if ($Process -and $Process.HasExited) {
      return $false
    }
    if (Test-Http $Url) {
      return $true
    }
    Start-Sleep -Milliseconds 700
  }
  return $false
}

function Stop-Tree([int]$ProcessId) {
  if (-not $ProcessId) { return }
  try {
    & taskkill.exe /PID $ProcessId /T /F 2>$null | Out-Null
  } catch {
    # Process may already be gone.
  }
}

function Stop-All {
  foreach ($process in @($viteProcess, $backendProcess)) {
    try {
      if ($process -and -not $process.HasExited) {
        Stop-Tree $process.Id
      }
    } catch {
      # Ignore teardown races.
    }
  }

  foreach ($name in @('vite', 'backend')) {
    $pidFile = Join-Path $LogsDir "$name.pid"
    if (Test-Path $pidFile) {
      Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
    }
  }
}

$port = Read-AppPort
$baseUrl = "http://127.0.0.1:$port"
$frontendUrl = 'http://127.0.0.1:5173'

Write-Host ''
Write-Host '  UAS Basis Data Graf · GraphRAG' -ForegroundColor Cyan
Write-Host "  Backend target: $baseUrl" -ForegroundColor DarkGray

if (-not (Test-Port '127.0.0.1' 7687)) {
  Write-Host '[!] Neo4j tidak terdeteksi di 127.0.0.1:7687.' -ForegroundColor Yellow
  Write-Host '    Nyalakan Neo4j Desktop/service. Sistem tetap berjalan dan monitor akan menunjukkan statusnya.' -ForegroundColor DarkGray
}

Write-Step 'Menyiapkan Python backend'
$venvPython = Join-Path $AppDir '.venv\Scripts\python.exe'
$pythonExe = $null

if (Test-Path $venvPython) {
  $pythonExe = $venvPython
} else {
  $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
  if (-not $pythonCommand) {
    throw 'Python tidak ditemukan di PATH. Install Python 3.10+ terlebih dahulu.'
  }

  & $pythonCommand.Source -c "import flask, neo4j, groq, dotenv, fastembed, openpyxl; assert 'TRUSTED_HOSTS' in flask.Flask.default_config" 2>$null
  if ($LASTEXITCODE -eq 0) {
    $pythonExe = $pythonCommand.Source
    Write-Host '[OK] Dependency Python sistem sudah lengkap; memakai Python sistem.' -ForegroundColor Green
  } else {
    Write-Host 'Dependency Python belum lengkap; membuat App\.venv...' -ForegroundColor Yellow
    & $pythonCommand.Source -m venv (Join-Path $AppDir '.venv')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) {
      throw 'Gagal membuat virtual environment di App\.venv.'
    }
    $pythonExe = $venvPython
  }
}

if ($pythonExe -eq $venvPython) {
  $requirements = Join-Path $AppDir 'requirements.txt'
  $marker = Join-Path $AppDir '.venv\.requirements-installed'
  $needsInstall = -not (Test-Path $marker)

  & $venvPython -c "import flask, neo4j, groq, dotenv, fastembed, openpyxl; assert 'TRUSTED_HOSTS' in flask.Flask.default_config" 2>$null
  if ($LASTEXITCODE -ne 0) {
    $needsInstall = $true
  }

  if (-not $needsInstall -and (Test-Path $marker) -and (Test-Path $requirements)) {
    $needsInstall = (Get-Item $requirements).LastWriteTime -gt (Get-Item $marker).LastWriteTime
  }

  if ($needsInstall) {
    Write-Step 'Memasang dependency Python ke App\.venv'
    & $venvPython -m pip install -r $requirements
    if ($LASTEXITCODE -ne 0) {
      throw 'Gagal memasang requirements Python.'
    }
    Set-Content -LiteralPath $marker -Value (Get-Date -Format o)
  }
}

Write-Step 'Menyiapkan frontend React'
$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $npmCommand) {
  $npmCommand = Get-Command npm -ErrorAction SilentlyContinue
}
if (-not $npmCommand) {
  throw 'npm tidak ditemukan di PATH. Install Node.js terlebih dahulu.'
}
$npmExe = $npmCommand.Source

if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
  Write-Host 'node_modules belum ada; menjalankan npm ci...' -ForegroundColor Yellow
  Push-Location $FrontendDir
  try {
    & $npmExe ci
    if ($LASTEXITCODE -ne 0) {
      throw 'npm ci gagal.'
    }
  } finally {
    Pop-Location
  }
}

if (-not $Dev -and -not $NoBuild) {
  Write-Step 'Membangun frontend React'
  Push-Location $FrontendDir
  try {
    & $npmExe run build
    if ($LASTEXITCODE -ne 0) {
      throw 'Build frontend gagal.'
    }
  } finally {
    Pop-Location
  }
}

$distIndex = Join-Path $FrontendDir 'dist\index.html'
if (-not $Dev -and -not (Test-Path $distIndex)) {
  throw 'frontend\dist\index.html tidak ditemukan. Jalankan npm run build di folder frontend.'
}

# Stop a previous instance tracked by this launcher before starting again.
if (Test-Path (Join-Path $LogsDir 'backend.pid')) {
  Write-Host 'Menghentikan instance backend sebelumnya...' -ForegroundColor DarkGray
  $stopScript = Join-Path $PSScriptRoot 'stop_all.ps1'
  if (Test-Path $stopScript) {
    & $stopScript
  } else {
    Stop-All
  }
  Start-Sleep -Milliseconds 600
}

if (Test-Port '127.0.0.1' ([int]$port)) {
  throw "Port $port sudah dipakai proses lain. Hentikan proses tersebut atau ubah APP_PORT di App\.env."
}

$backendOut = Join-Path $LogsDir 'backend.log'
$backendErr = Join-Path $LogsDir 'backend-error.log'
Remove-Item $backendOut, $backendErr -ErrorAction SilentlyContinue

try {
  Write-Step "Menjalankan backend Flask di $baseUrl"
  $backendProcess = Start-Process -FilePath $pythonExe `
    -ArgumentList 'app.py' `
    -WorkingDirectory $AppDir `
    -RedirectStandardOutput $backendOut `
    -RedirectStandardError $backendErr `
    -PassThru -WindowStyle Hidden
  Set-Content -LiteralPath (Join-Path $LogsDir 'backend.pid') -Value $backendProcess.Id

  if (-not (Wait-Http "$baseUrl/api/health" 90 $backendProcess)) {
    Write-Host '[X] Backend tidak merespons. Lihat logs\backend.log dan logs\backend-error.log.' -ForegroundColor Red
    if (Test-Path $backendErr) {
      Get-Content $backendErr -Tail 25 | ForEach-Object { Write-Host "    $_" -ForegroundColor Red }
    }
    throw 'Backend gagal start.'
  }
  Write-Host "[OK] Backend aktif: $baseUrl" -ForegroundColor Green

  if ($Dev) {
    $viteOut = Join-Path $LogsDir 'vite.log'
    $viteErr = Join-Path $LogsDir 'vite-error.log'
    Remove-Item $viteOut, $viteErr -ErrorAction SilentlyContinue

    Write-Step "Menjalankan Vite dev server di $frontendUrl"
    $viteProcess = Start-Process -FilePath $env:ComSpec `
      -ArgumentList '/c npm run dev -- --host 127.0.0.1 --port 5173' `
      -WorkingDirectory $FrontendDir `
      -RedirectStandardOutput $viteOut `
      -RedirectStandardError $viteErr `
      -PassThru -WindowStyle Hidden
    Set-Content -LiteralPath (Join-Path $LogsDir 'vite.pid') -Value $viteProcess.Id

    if (-not (Wait-Http $frontendUrl 60 $viteProcess)) {
      Write-Host '[X] Vite tidak merespons. Lihat logs\vite.log dan logs\vite-error.log.' -ForegroundColor Red
      if (Test-Path $viteErr) {
        Get-Content $viteErr -Tail 25 | ForEach-Object { Write-Host "    $_" -ForegroundColor Red }
      }
      throw 'Vite gagal start.'
    }
    Write-Host "[OK] Frontend dev aktif: $frontendUrl" -ForegroundColor Green
  }

  $openUrl = if ($Dev) { $frontendUrl } else { $baseUrl }
  if (-not $NoBrowser) {
    Start-Process $openUrl
  }

  if ($NoMonitor) {
    Write-Host ''
    Write-Host "Sistem berjalan. Buka $openUrl" -ForegroundColor Green
    Write-Host 'Tekan Ctrl+C untuk menghentikan backend.' -ForegroundColor DarkGray
    while ($true) {
      Start-Sleep -Seconds 2
      if ($backendProcess.HasExited) {
        throw 'Backend berhenti tak terduga.'
      }
    }
  } else {
    $monitorArgs = @(
      (Join-Path $Root 'scripts\monitor.py'),
      '--url', $baseUrl,
      '--interval', '5',
      '--status-interval', '15',
      '--neo4j-port', '7687',
      '--log', (Join-Path $LogsDir 'monitor.log')
    )
    if ($Dev) {
      $monitorArgs += @('--frontend-url', $frontendUrl)
    }

    Write-Host ''
    Write-Host 'Menjalankan monitoring. Tekan Ctrl+C untuk menghentikan seluruh sistem.' -ForegroundColor DarkGray
    & $pythonExe @monitorArgs
  }
} finally {
  Stop-All
  Write-Host ''
  Write-Host 'Sistem dihentikan.' -ForegroundColor DarkGray
}
