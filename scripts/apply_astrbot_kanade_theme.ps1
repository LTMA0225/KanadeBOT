#Requires -Version 5.1
param(
    [switch]$Restore,
    [switch]$PatchWebUi,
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

if ($Restore) {
    if (Test-Path $IndexBak) {
        Copy-Item $IndexBak $IndexHtml -Force
        Remove-Item $IndexBak -Force -ErrorAction SilentlyContinue
        Write-Host "[KanadeTheme] 已恢复原始 AstrBot WebUI index.html" -ForegroundColor Green
    } elseif (Test-Path $IndexHtml) {
        $html = [System.IO.File]::ReadAllText($IndexHtml, [System.Text.Encoding]::UTF8)
        $html = $html -replace '(?m)^\s*<link rel="stylesheet" href="/assets/kanade-light-theme\.css"\s*/?>\r?\n?', ''
        [System.IO.File]::WriteAllText($IndexHtml, $html, (New-Object System.Text.UTF8Encoding($false)))
        Write-Host "[KanadeTheme] 已移除 kanade-light-theme.css 引用" -ForegroundColor Green
    }
    exit 0
}

# 1. 安装离线宵崎奏浅色 T2I 模板（对桌面版与命令行版均完全安全）
if (Test-Path $T2iTpl) {
    $T2iDir = Join-Path $AstrBotDataDir "t2i_templates"
    New-Item -ItemType Directory -Force -Path $T2iDir | Out-Null
    Copy-Item $T2iTpl (Join-Path $T2iDir "kanade_light.html") -Force
    Write-Host "[KanadeTheme] 已安装 T2I 浅色模板 -> $T2iDir\kanade_light.html" -ForegroundColor Cyan
}

# 2. 清理 dcs_whosin 旧渲染图缓存，确保下次 /j 与 /b50 立即输出新版卡片
$ImgCache = Join-Path $AstrBotDataDir "plugin_data\astrbot_plugin_dcs_whosin\image_cache"
if (Test-Path $ImgCache) {
    Get-ChildItem $ImgCache -Filter '*.png' -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    Write-Host "[KanadeTheme] 已清理旧渲染缓存：$ImgCache"
}

# 3. WebUI 补丁仅在显式传入 -PatchWebUi 时执行
#    注意：AstrBot Desktop (Tauri) 启动时会校验 webui\index.html 的 SHA-256，桌面版请勿直接修改 index.html；
#    桌面版用户可在浏览器通过 Stylus 等扩展加载 theme\astrbot_webui\kanade-light-theme.css。
if ($PatchWebUi) {
    if (-not (Test-Path $IndexHtml)) {
        throw "未找到 AstrBot WebUI 入口文件：$IndexHtml（可通过 -AstrBotWebUiDir 指定路径）"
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
    Write-Host "[KanadeTheme] 已为非 Tauri 版 AstrBot WebUI 应用浅色主题。" -ForegroundColor Cyan
} else {
    Write-Host "[KanadeTheme] 提示：AstrBot Desktop 4.28+ 会校验 webui\index.html 摘要，已跳过直接改动 index.html；" -ForegroundColor Yellow
    Write-Host "              仅启用 T2I 模板与插件卡片主题（如需为自部署 CLI/Docker 版 WebUI 打补丁，请加 -PatchWebUi）。" -ForegroundColor Yellow
}
