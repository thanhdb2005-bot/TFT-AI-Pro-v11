@echo off
chcp 65001 >nul
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo === TRINH CAN CHINH TOA DO TRUC QUAN 4 DIEM (CLICK-TO-CALIBRATE) ===
echo Hay mo game TFT (Che do Khong vien / Cua so) roi click lan luot 10 diem tren anh chup.
"%PY%" tools\calibrate_wizard.py
pause
