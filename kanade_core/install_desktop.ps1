$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop 'Kanade Core.lnk'
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($shortcutPath)
$sc.TargetPath = Join-Path $root 'desktop.bat'
$sc.WorkingDirectory = $root
$sc.WindowStyle = 7
$sc.Description = 'Kanade Core · 音游窝 Bot 桌面控制台'
$sc.IconLocation = "$env:SystemRoot\System32\shell32.dll,220"
$sc.Save()
Write-Host "已创建桌面快捷方式：$shortcutPath" -ForegroundColor Green
