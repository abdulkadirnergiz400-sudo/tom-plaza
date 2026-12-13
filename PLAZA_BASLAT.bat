@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
start "" .venv\Scripts\pythonw.exe tom_plaza.py
exit /b
:fail
echo Kurulum basarisiz. Python ve internet baglantisini kontrol edin.
pause
