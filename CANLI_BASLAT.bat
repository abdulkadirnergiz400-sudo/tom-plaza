@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
where py >nul 2>nul
if errorlevel 1 (echo Python bulunamadi. & pause & exit /b 1)
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -c "import yaml" >nul 2>nul
if errorlevel 1 .venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe tom_live.py
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Islem basarisiz. Yukaridaki hata mesajina bakiniz.
pause
exit /b 1
