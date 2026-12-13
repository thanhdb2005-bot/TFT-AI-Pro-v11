@echo off
chcp 65001 >nul
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

echo ============================================================
echo   DONG GOI TFT-AI-PRO V11 THANH FILE .EXE DOC LAP (WINDOWS)
echo   (100%% Vanguard-Safe — tu loai bo pyautogui/keyboard/pynput)
echo ============================================================
echo   [1] Ban LITE .exe (Sieu nhe ~25-35 MB, chi dung Vision-LLM)
echo   [2] Ban FULL .exe (Day du OpenCV + RapidOCR offline + Vision)
echo   [3] Dong goi CA HAI ban (Lite + Full)
echo   [4] Ban FULL an cua so den (--noconsole)
echo ============================================================
set /p CH=Chon [1-4] (mac dinh 2): 
if "%CH%"=="" set "CH=2"

"%PY%" -m pip show pyinstaller >nul 2>&1
if errorlevel 1 "%PY%" -m pip install pyinstaller

if "%CH%"=="1" "%PY%" tools\build_exe.py --variant lite
if "%CH%"=="2" "%PY%" tools\build_exe.py --variant full
if "%CH%"=="3" "%PY%" tools\build_exe.py --variant both
if "%CH%"=="4" "%PY%" tools\build_exe.py --variant full --noconsole

echo.
echo Kiem tra file thanh pham trong thu muc: dist\
echo Luu y: Khi chay .exe, du lieu (API Key, cache, lich su) duoc luu ben vung tai thu muc data\ ngay canh file .exe!
pause
