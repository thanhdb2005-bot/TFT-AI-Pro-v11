@echo off
chcp 65001 >nul
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo === TU DONG DAN API KEY TU CLIPBOARD VAO data\config.json ===
echo Hay dam bao ban da Sao chep (Copy) API Key tu Google AI Studio truoc khi tiep tuc.
pause
"%PY%" tools\paste_api_key.py
pause
