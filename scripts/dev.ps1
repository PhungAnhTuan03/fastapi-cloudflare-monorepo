$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$apiRoot = Join-Path $root "apps/api"
$apiPython = Join-Path $apiRoot ".venv/Scripts/python.exe"

if (!(Test-Path $apiPython)) {
    throw "FastAPI environment was not found. Run npm run sync:api first."
}

$api = Start-Process -FilePath $apiPython `
    -ArgumentList @("-m", "uvicorn", "entry:app", "--app-dir", "src", "--host", "127.0.0.1", "--port", "8791") `
    -WorkingDirectory $apiRoot `
    -WindowStyle Hidden `
    -PassThru

try {
    $env:PUBLIC_API_BASE_URL = "http://127.0.0.1:8791"
    $env:ASTRO_TELEMETRY_DISABLED = "1"
    $env:XDG_CONFIG_HOME = Join-Path $root ".wrangler-xdg"
    npm --workspace apps/web run dev
}
finally {
    if ($api -and -not $api.HasExited) {
        Stop-Process -Id $api.Id -Force
    }
}
