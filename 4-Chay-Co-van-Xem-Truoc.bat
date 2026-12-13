@echo off
chcp 65001 >nul
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo Khoi dong Che do Co van Vanguard-Safe Pro (Overlay Mui ten 1-2-3 + Giong noi, 0%% rui ro ban)...
"%PY%" main.py --platform windows --mode advisor --profile vanguard_safe_pro --dry-run
pause
