@echo off
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
py -3.11 -m pip install -r requirements.txt pyinstaller pillow || goto end
py -3.11 build.py
:end
pause
