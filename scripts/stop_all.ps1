$ErrorActionPreference = 'Continue'

$Root = Split-Path -Parent $PSScriptRoot
$LogsDir = Join-Path $Root 'logs'
$stopped = $false
$killed = @{}

function Stop-ProcessTree([int]$ProcessId) {
  if (-not $ProcessId) { return }
  & taskkill.exe /PID $ProcessId /T /F 2>$null | Out-Null
}

foreach ($name in @('vite', 'backend')) {
  $pidFile = Join-Path $LogsDir "$name.pid"
  if (-not (Test-Path $pidFile)) { continue }

  $tracked = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($tracked) {
    $process = Get-Process -Id ([int]$tracked) -ErrorAction SilentlyContinue
    if ($process) {
      Stop-ProcessTree $process.Id
      $killed[[string]$process.Id] = $true
      Write-Host "Dihentikan: $name (PID $tracked)"
      $stopped = $true
    }
  }

  Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

# Orphaned child processes can keep the ports after the tracked launcher exits.
$ports = @(5173)
$envFile = Join-Path $Root 'App\.env'
$foundPort = $false
if (Test-Path $envFile) {
  $match = Select-String -Path $envFile -Pattern '^\s*APP_PORT\s*=\s*(\d+)' -ErrorAction SilentlyContinue |
    Select-Object -First 1
  if ($match) {
    $ports += [int]$match.Matches[0].Groups[1].Value
    $foundPort = $true
  }
}
if (-not $foundPort) { $ports += 5067 }
$ports = $ports | Select-Object -Unique

foreach ($port in $ports) {
  $listeners = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
  foreach ($listener in @($listeners)) {
    $ownerId = [int]$listener.OwningProcess
    if (-not $ownerId -or $ownerId -le 4) { continue }
    if ($killed.ContainsKey([string]$ownerId)) { continue }

    Stop-ProcessTree $ownerId
    $killed[[string]$ownerId] = $true
    Write-Host "Dihentikan: proses yatim pada port $port (PID $ownerId)"
    $stopped = $true
  }
}

if (-not $stopped) {
  Write-Host 'Tidak ada proses yang tercatat di logs\*.pid.'
}

Start-Sleep -Milliseconds 400
