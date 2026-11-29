# 小奏本地语音服务看门狗（常驻后台，低显存模式）
# 由计划任务 KanadeLocalTTSWatchdog 运行：登录 Windows 时一次，之后每 5 分钟巡检一次。
# 同时由 DCSBot 看门狗（DCStreamBotWatchdog）协同拉起，无需管理员权限。
# 要求：Windows PowerShell 5.1 及以上；本文件须保存为 UTF-8 with BOM。

$ErrorActionPreference = 'SilentlyContinue'

$TtsRoot = 'D:\AstrBot_TTS'
$PythonExe = Join-Path $TtsRoot 'venv\Scripts\python.exe'
$ServerScript = Join-Path $TtsRoot 'tts_server.py'
$HealthUrl = 'http://127.0.0.1:9880/health'
$StdOutLog = Join-Path $TtsRoot 'tts_server.log'
$StdErrLog = Join-Path $TtsRoot 'tts_server.err.log'
$WatchdogLog = Join-Path $TtsRoot 'watchdog.log'

function Write-TtsLog([string]$Msg) {
    try {
        $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Msg
        Add-Content -LiteralPath $WatchdogLog -Value $line -Encoding UTF8
        $item = Get-Item -LiteralPath $WatchdogLog -ErrorAction SilentlyContinue
        if ($item -and $item.Length -gt 1048576) {
            $tail = Get-Content -LiteralPath $WatchdogLog -Tail 300 -Encoding UTF8
            Set-Content -LiteralPath $WatchdogLog -Value $tail -Encoding UTF8
        }
    } catch { }
}

function Rotate-LogFile([string]$Path, [int]$MaxBytes = 2097152) {
    try {
        $item = Get-Item -LiteralPath $Path -ErrorAction SilentlyContinue
        if ($item -and $item.Length -gt $MaxBytes) {
            $tail = Get-Content -LiteralPath $Path -Tail 200 -Encoding UTF8
            Set-Content -LiteralPath $Path -Value $tail -Encoding UTF8
        }
    } catch { }
}

function Get-TtsHealth([int]$TimeoutSec = 3) {
    try {
        $resp = Invoke-RestMethod -Uri $HealthUrl -Method Get -TimeoutSec $TimeoutSec
        if ($resp -and $resp.ready) { return $resp }
    } catch { }
    return $null
}

# 1. 快速健康检查：服务已就绪则静默退出，零额外日志
$health = Get-TtsHealth 3
if ($null -ne $health) {
    exit 0
}

# 2. 校验程序文件是否存在
if (-not (Test-Path -LiteralPath $PythonExe) -or -not (Test-Path -LiteralPath $ServerScript)) {
    Write-TtsLog "缺少运行文件：$PythonExe 或 $ServerScript"
    exit 1
}

# 3. 清理卡死或残留的旧 tts_server.py / serve2.py 进程（防止显存泄漏或端口占用）
Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'tts_server\.py|serve2\.py' } |
    ForEach-Object {
        Write-TtsLog "清理残留旧进程 PID=$($_.ProcessId): $($_.CommandLine)"
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }

Start-Sleep -Milliseconds 800

# 4. 轮转超大日志，防止长期常驻膨胀
Rotate-LogFile $StdOutLog 2097152
Rotate-LogFile $StdErrLog 2097152

# 5. 以隐藏窗口启动低显存常驻服务（CUDAGraph=0 防止 RTX 3050 4GB 卡死）
Write-TtsLog '小奏语音服务(9880)未响应，正在后台拉起...'
$env:CUDAGraph = '0'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUNBUFFERED = '1'

$proc = Start-Process -FilePath $PythonExe `
    -ArgumentList @($ServerScript, '--host', '127.0.0.1', '--port', '9880') `
    -WorkingDirectory $TtsRoot `
    -WindowStyle Hidden `
    -RedirectStandardOutput $StdOutLog `
    -RedirectStandardError $StdErrLog `
    -PassThru

if (-not $proc) {
    Write-TtsLog '启动进程失败（Start-Process 返回空）。'
    exit 1
}

# 6. 等待最多 45 秒直至模型预热就绪
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 1
    $h = Get-TtsHealth 2
    if ($null -ne $h) {
        $vram = if ($h.vram -and $null -ne $h.vram.alloc_mb) { "$($h.vram.alloc_mb) MB" } else { '未知' }
        Write-TtsLog "小奏语音服务已就绪 (launcher PID=$($proc.Id), voice=$($h.voice), 显存=$vram)"
        exit 0
    }
}

Write-TtsLog "警告：等待 45 秒后 9880 仍未就绪，请检查 $StdErrLog"
exit 1