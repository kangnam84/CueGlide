@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv .venv || python -m venv .venv || goto fail
)
".venv\Scripts\python.exe" -c "import tkinter, uiautomation" 2>nul || (
    ".venv\Scripts\python.exe" -m pip install "uiautomation==2.0.29" || goto fail
)
".venv\Scripts\python.exe" -X utf8 -m cueglide.hud || goto fail
exit /b 0
:fail
echo Install Python 3.11-3.13 with Tk and check your network connection.
pause
exit /b 1

