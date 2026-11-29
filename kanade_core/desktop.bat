@echo off
setlocal
set "ROOT=%~dp0"
if exist "%ROOT%.venv\Scripts\pythonw.exe" (
  start "" "%ROOT%.venv\Scripts\pythonw.exe" "%ROOT%desktop.py"
  exit /b 0
)
if exist "%LOCALAPPDATA%\AstrBot\backend\python\pythonw.exe" (
  start "" "%LOCALAPPDATA%\AstrBot\backend\python\pythonw.exe" "%ROOT%desktop.py"
  exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
  start "" pythonw "%ROOT%desktop.py"
  exit /b 0
)
echo Python not found. Install Python 3.10+ or create .venv.
pause
