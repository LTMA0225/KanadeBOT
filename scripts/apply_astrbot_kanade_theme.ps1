#Requires -Version 5.1
param(
    [switch]$Restore,
    [string]$AstrBotWebUiDir = (Join-Path $env:LOCALAPPDATA "AstrBot\webui"),
    [string]$AstrBotDataDir  = (Join-Path $env:USERPROFILE ".astrbot\data")
)

$ErrorActionPreference = "Stop"
$RepoRoot   = Split-Path -Parent $PSScriptRoot
$ThemeCss   = Join-Path $RepoRoot "theme\astrbot_webui\kanade-light-theme.css"
$ThemeBg    = Join-Path $RepoRoot "assets\bg.jpg"
$T2iTpl     = Join-Path $RepoRoot "theme\t2i_templates\kanade_light.html"
$IndexHtml  = Join-Path $AstrBotWebUiDir "index.html"
$IndexBak   = Join-Path $AstrBotWebUiDir "index.html.bak_original"
$LinkTag    = '    <link rel="stylesheet" href="/assets/kanade-light-theme.css" />'

if (-not (Test-Path $IndexHtml)) {
    throw "未找到 AstrBot WebUI 入口文件：$IndexHtml（可通过 -AstrBotWebUiDir 指定路径）"
}

if ($Restore) {
    if (Test-Path $IndexBak) {
        Copy-Item $IndexBak $IndexHtml -Force
        Write-Host "[KanadeTheme] 已恢复原始 AstrBot WebUI index.html" -ForegroundColor Green
    } else {
        $html = [System.IO.File]::ReadAllText($IndexHtml, [System.Text.Encoding]::UTF8)
        $html = $html -replace '(?m)^\s*<link rel="stylesheet" href="/assets/kanade-light-theme\.css"\s*/?>\r?\n?', ''
        [System.IO.File]::WriteAllText($IndexHtml, $html, (New-Object System.Text.UTF8Encoding($false)))
        Write-Host "[KanadeTheme] 已移除 kanade-light-theme.css 引用" -ForegroundColor Green
    }
    exit 0
}

if (-not (Test-Path $IndexBak)) {
    Copy-Item $IndexHtml $IndexBak -Force
    Write-Host "[KanadeTheme] 已备份原始 index.html -> index.html.bak_original"
}

$AssetsDir = Join-Path $AstrBotWebUiDir "assets"
New-Item -ItemType Directory -Force -Path $AssetsDir | Out-Null
Copy-Item $ThemeBg  (Join-Path $AssetsDir "kanade-bg.jpg") -Force
Copy-Item $ThemeCss (Join-Path $AssetsDir "kanade-light-theme.css") -Force

$html = [System.IO.File]::ReadAllText($IndexHtml, [System.Text.Encoding]::UTF8)
if ($html -notmatch 'kanade-light-theme\.css') {
    $html = $html -replace '</head>', "$LinkTag`r`n  </head>"
    [System.IO.File]::WriteAllText($IndexHtml, $html, (New-Object System.Text.UTF8Encoding($false)))
}

if (Test-Path $T2iTpl) {
    $T2iDir = Join-Path $AstrBotDataDir "t2i_templates"
    New-Item -ItemType Directory -Force -Path $T2iDir | Out-Null
    Copy-Item $T2iTpl (Join-Path $T2iDir "kanade_light.html") -Force
    Write-Host "[KanadeTheme] 已安装 T2I 浅色模板 -> $T2iDir\kanade_light.html"
}

Write-Host "[KanadeTheme] 宵崎奏「晨光音盒」统一浅色主题已成功启用到 AstrBot WebUI！刷新浏览器或重启 AstrBot 即可生效。" -ForegroundColor Cyan
