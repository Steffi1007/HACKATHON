param(
    [ValidateSet('experiment','scenario','video')][string]$Mode = 'experiment',
    [ValidateSet('A','B','US1','US2')][string]$Source = 'A',
    [ValidateRange(1,65535)][int]$Port = 8000,
    [switch]$Demo,
    [switch]$Lan,
    [switch]$OfflineMap
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
$worker = $null
$stopFile = $null
$previousControls = $env:PARKAI_DEMO_CONTROLS
$previousStyle = $env:PARKAI_MAP_STYLE
$previousStopFile = $env:PARKAI_WORKER_STOP_FILE
try {
    $python = (Resolve-Path '.venv/Scripts/python.exe').Path
    if (!(Test-Path 'apps/web/dist/index.html')) { throw 'Lancez scripts/setup.ps1 pour compiler ParkAI.' }
    if ($Demo -and $Lan) { throw 'Les commandes de démonstration sont réservées au lancement local.' }
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Le port $Port est déjà utilisé. Arrêtez l’instance active ou choisissez un autre port."
    }
    $env:PARKAI_DEMO_CONTROLS = if ($Demo) { '1' } else { '0' }
    if ($OfflineMap) { $env:PARKAI_MAP_STYLE = 'offline' }
    & $python -c "from importlib.util import find_spec; raise SystemExit(0 if find_spec('cv2') and find_spec('torch') else 1)"
    $visionAvailable = $LASTEXITCODE -eq 0
    if (!$visionAvailable -and $Mode -ne 'scenario') {
        throw 'Installez le groupe vision avec scripts/setup.ps1 -Vision ou lancez -Mode scenario.'
    }
    $action = if ($Mode -eq 'video') { "{'action': 'source', 'source': '$Source'}" } else { "{'action': '$Mode'}" }
    & $python -c "from apps.api.store import init_db, command; init_db(); command($action)"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    if ($visionAvailable -and ($Demo -or $Mode -ne 'scenario')) {
        $runtimePath = if ($env:PARKAI_RUNTIME) { $env:PARKAI_RUNTIME } else { 'data/runtime' }
        $runtimePath = (New-Item -ItemType Directory -Force $runtimePath).FullName
        $stopFile = Join-Path $runtimePath "stop-$([guid]::NewGuid().ToString('N'))"
        $env:PARKAI_WORKER_STOP_FILE = $stopFile
        $worker = Start-Process -FilePath $python -ArgumentList '-m','workers.vision' -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimePath 'worker.stdout.log') -RedirectStandardError (Join-Path $runtimePath 'worker.stderr.log')
    }
    $bind = if ($Lan) { '0.0.0.0' } else { '127.0.0.1' }
    Write-Host "ParkAI · http://127.0.0.1:$Port"
    & $python -m uvicorn apps.api.main:app --host $bind --port $Port --no-proxy-headers
} finally {
    if ($worker -and !$worker.HasExited) {
        [IO.File]::WriteAllText($stopFile, 'stop')
        if ($worker.WaitForExit(5000)) { Remove-Item -LiteralPath $stopFile }
    }
    $env:PARKAI_WORKER_STOP_FILE = $previousStopFile
    $env:PARKAI_DEMO_CONTROLS = $previousControls
    $env:PARKAI_MAP_STYLE = $previousStyle
    Pop-Location
}
