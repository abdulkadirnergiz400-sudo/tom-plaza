@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Sanal ortam eksik. docs\WINDOWS_TR.md adimlarini izleyin.
    exit /b 1
)
".venv\Scripts\python.exe" -E -s -B -X utf8 -m mas.tasks.first_review
exit /b %errorlevel%
