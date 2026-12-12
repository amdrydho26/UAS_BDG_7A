param(
  [switch]$Dev
)

$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$AppDir = Join-Path $Root 'App'
$LogsDir = Join-Path $Root 'logs'

$port = '5067'
$envFile = Join-Path $AppDir '.env'
if (Test-Path $envFile) {
  foreach ($line in Get-Content $envFile) {
    if ($line -match 'APP_PORT\s*=\s*(\d+)') {
      $port = $Matches[1]
    }
  }
}

$venvPython = Join-Path $AppDir '.venv\Scripts\python.exe'
if (Test-Path $venvPython) {
  $pythonExe = $venvPython
} else {
  $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
  if (-not $pythonCommand) {
    throw 'Python tidak ditemukan di PATH.'
  }
  $pythonExe = $pythonCommand.Source
}

$monitorArgs = @(
  (Join-Path $Root 'scripts\monitor.py'),
  '--url', "http://127.0.0.1:$port",
  '--interval', '5',
  '--status-interval', '15',
  '--neo4j-port', '7687',
  '--log', (Join-Path $LogsDir 'monitor.log')
)

if ($Dev) {
  $monitorArgs += @('--frontend-url', 'http://127.0.0.1:5173')
}

& $pythonExe @monitorArgs
