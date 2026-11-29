$ErrorActionPreference = 'SilentlyContinue'
$procs = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -eq 'python.exe' -and $_.CommandLine -match 'uvicorn\s+app\.main:app'
}
if (-not $procs) {
    Write-Host 'Kanade Core is not running.' -ForegroundColor Yellow
    exit 0
}
foreach ($p in $procs) {
    Write-Host "Stopping PID $($p.ProcessId)..." -ForegroundColor Gray
    Stop-Process -Id $p.ProcessId -Force
}
Write-Host 'Kanade Core stopped.' -ForegroundColor Green
