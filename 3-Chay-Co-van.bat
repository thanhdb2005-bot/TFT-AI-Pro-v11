@echo off
chcp 65001 >nul
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
"%PY%" main.py --platform windows --mode advisor --profile pc_advisor_lite
pause
