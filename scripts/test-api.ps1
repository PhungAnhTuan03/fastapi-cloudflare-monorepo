$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$apiRoot = Join-Path $root "apps/api"
$python = Join-Path $apiRoot ".venv/Scripts/python.exe"
$testDb = Join-Path $apiRoot ".test-data.db"
$testUploads = Join-Path $apiRoot ".test-uploads"
$serverOut = Join-Path $apiRoot ".test-server.out.log"
$serverErr = Join-Path $apiRoot ".test-server.err.log"
$portProbe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, 0)
$portProbe.Start()
$testPort = $portProbe.LocalEndpoint.Port
$portProbe.Stop()

$env:APP_DB_PATH = $testDb
$env:APP_UPLOAD_DIR = $testUploads
$env:TEST_API_URL = "http://127.0.0.1:$testPort"
$testPassed = $false

function Stop-TestServer {
    $listeners = Get-NetTCPConnection -LocalPort $testPort -State Listen -ErrorAction SilentlyContinue
    foreach ($listener in $listeners) {
        Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}

Remove-Item -LiteralPath $testDb -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $testUploads -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $serverOut,$serverErr -Force -ErrorAction SilentlyContinue
$server = Start-Process -FilePath $python `
    -ArgumentList @("-m", "uvicorn", "entry:app", "--app-dir", "src", "--host", "127.0.0.1", "--port", "$testPort") `
    -WorkingDirectory $apiRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput $serverOut `
    -RedirectStandardError $serverErr `
    -PassThru

try {
    & $python -m unittest discover -s (Join-Path $apiRoot "tests") -p "test_*.py"
    if ($LASTEXITCODE -ne 0) {
        throw "API unit tests failed."
    }
    $ready = $false
    for ($attempt = 0; $attempt -lt 20; $attempt += 1) {
        Start-Sleep -Milliseconds 500
        try {
            $health = Invoke-RestMethod -Uri "$env:TEST_API_URL/health" -TimeoutSec 2
            if ($health.status -eq "ok") {
                $ready = $true
                break
            }
        }
        catch {}
    }
    if (!$ready) {
        throw "FastAPI test server did not start."
    }
    & $python (Join-Path $apiRoot "tests/smoke_api.py")
    if ($LASTEXITCODE -ne 0) {
        Get-Content -LiteralPath $serverOut,$serverErr -ErrorAction SilentlyContinue
        throw "API smoke tests failed."
    }
    $testPassed = $true
}
finally {
    if ($server -and -not $server.HasExited) {
        Stop-Process -Id $server.Id -Force
    }
    Stop-TestServer
    Remove-Item -LiteralPath $testDb -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $testUploads -Recurse -Force -ErrorAction SilentlyContinue
    if ($testPassed) {
        Remove-Item -LiteralPath $serverOut,$serverErr -Force -ErrorAction SilentlyContinue
    }
}
