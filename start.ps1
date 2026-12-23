# Starts the UEBA backend (127.0.0.1:8000) and frontend (localhost:3000).
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'

if (-not (Test-Path $python)) {
    python -m venv (Join-Path $root 'backend\.venv')
    & $python -m pip install --quiet -r (Join-Path $root 'backend\requirements.txt')
}
if (-not (Test-Path (Join-Path $root 'frontend\node_modules'))) {
    npm install --prefix (Join-Path $root 'frontend')
}
if (-not (Test-Path (Join-Path $root 'backend\data\model.joblib'))) {
    Push-Location (Join-Path $root 'backend')
    try { & $python train.py } finally { Pop-Location }
}

$api = Start-Process -FilePath $python -PassThru -NoNewWindow `
    -WorkingDirectory (Join-Path $root 'backend') `
    -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000'
try {
    npm run dev --prefix (Join-Path $root 'frontend')
}
finally {
    # /T also stops the child process the venv launcher creates.
    if (-not $api.HasExited) { taskkill /PID $api.Id /T /F | Out-Null }
}
