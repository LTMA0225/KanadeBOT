@echo off
chcp 65001 >nul
echo 正在使用官方宵崎奏 Live2D 重新渲染全部 18 组动作 GIF 动图...
"D:\New Folder\node.exe" "D:\kzj_live2d\render_gifs.js" %*
echo.
echo 完成！输出目录：D:\kzj_live2d\assets\motions
echo 预览接触表：D:\kzj_live2d\assets\previews\all_motions_sheet.png
pause
