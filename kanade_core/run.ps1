param([int]$Port = 6201)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $root
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py)) {
    $py = Join-Path $env:LOCALAPPDATA 'astrbot\backend\python\python.exe'
}
if (-not (Test-Path -LiteralPath $py)) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $py = $cmd.Source }
}
if (-not $py -or -not (Test-Path -LiteralPath $py)) {
    Write-Host 'Python not found. Install Python 3.10+ or create .venv.' -ForegroundColor Red
    exit 1
}
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
Write-Host ''
Write-Host '  Kanade Core' -ForegroundColor Magenta
Write-Host "  Dashboard : http://127.0.0.1:$Port" -ForegroundColor Gray
Write-Host "  OneBot WS : ws://127.0.0.1:$Port/onebot/ws" -ForegroundColor Gray
Write-Host ''
& $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port --app-dir $root
