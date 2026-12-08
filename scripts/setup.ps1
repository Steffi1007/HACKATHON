param([switch]$Vision, [switch]$Browsers)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    if ($Vision) { uv sync --locked --group vision } else { uv sync --locked }
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    npm --prefix apps/web ci --no-audit --no-fund
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    npm --prefix apps/web run build
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    if ($Browsers) {
        & 'apps/web/node_modules/.bin/playwright.cmd' install chromium webkit
        if ($LASTEXITCODE) { exit $LASTEXITCODE }
    }
    if ($Vision) {
        if (Test-Path -LiteralPath '../ParkAI_videos_et_zones.zip' -PathType Leaf) {
            uv run --no-sync python -m ml.assets videos
            if ($LASTEXITCODE) { exit $LASTEXITCODE }
        } elseif (!(Test-Path -LiteralPath 'data/raw/videos/parking_1920_1080.mp4' -PathType Leaf) -or
                  !(Test-Path -LiteralPath 'data/raw/videos/parking_cctv.mp4' -PathType Leaf)) {
            throw 'Ajoutez les deux clips parisiens dans data/raw/videos ou placez ParkAI_videos_et_zones.zip à côté du dépôt. Voir le README.'
        }
    }
    uv run --no-sync python -c "from apps.api.store import init_db; init_db()"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
