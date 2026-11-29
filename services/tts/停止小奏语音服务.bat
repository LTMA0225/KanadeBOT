@echo off
chcp 65001 >nul
echo 正在停止小奏本地语音服务...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { $_.CommandLine -match 'tts_server\.py|serve2\.py' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
echo 已停止语音进程。注意：若需永久暂停开机/定时保活，请在任务计划程序中禁用 KanadeLocalTTSWatchdog。
pause
