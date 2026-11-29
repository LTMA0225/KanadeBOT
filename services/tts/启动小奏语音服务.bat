@echo off
chcp 65001 >nul
echo 正在拉起小奏低显存常驻语音服务 (127.0.0.1:9880)...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Enable-ScheduledTask -TaskName KanadeLocalTTSWatchdog -ErrorAction SilentlyContinue | Out-Null; Start-ScheduledTask -TaskName KanadeLocalTTSWatchdog -ErrorAction SilentlyContinue"
powershell -NoProfile -ExecutionPolicy Bypass -File "D:\AstrBot_TTS\kanade-tts-watchdog.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $h = Invoke-RestMethod http://127.0.0.1:9880/health -TimeoutSec 5; Write-Host ('[OK] 小奏语音服务在线 | voice=' + $h.voice + ' | 显存=' + $h.vram.alloc_mb + ' MB') -ForegroundColor Green } catch { Write-Host '[FAIL] 服务未就绪，请查看 D:\AstrBot_TTS\tts_server.err.log' -ForegroundColor Red }"
pause
