@echo off
chcp 65001 >nul
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo Luu y: Bat USB Debugging tren dien thoai Android (hoac gia lap) truoc khi chay.
adb devices
echo.
"%PY%" main.py --platform android_adb --mode advisor
pause
