@echo off
chcp 65001 >nul
echo === CAI DAT TFT-AI-PRO V11 (VANGUARD-SAFE EDITION — CHI DOC MAN HINH) ===
if not exist ".venv\Scripts\python.exe" (
    echo Dang tao moi truong ao .venv sach se...
    python -m venv .venv
)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
echo.
echo [HOAN TAT] Da cai xong (KHONG cai pyautogui/input injection -> 100%% an toan voi Riot Vanguard!).
echo Tiep theo chay: 2-Cap-nhat-Meta.bat va 6-Dan-API-Key-Tu-Clipboard.bat
pause
