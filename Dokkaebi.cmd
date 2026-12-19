@echo off
setlocal
cd /d "%~dp0"
if not "%~1"=="" set "OPENULTRON_HOME=%~1"
if not defined OPENULTRON_HOME set /p "OPENULTRON_HOME=OpenUltron folder: "
if not defined OPENULTRON_HOME goto fail
if not exist "%OPENULTRON_HOME%\.venv\Scripts\python.exe" goto fail
"%OPENULTRON_HOME%\.venv\Scripts\python.exe" -X utf8 -m cueglide.ultron || goto fail
exit /b 0
:fail
echo Check your OpenUltron installation, Tk and uiautomation. See README.ko.md.
pause
exit /b 1
