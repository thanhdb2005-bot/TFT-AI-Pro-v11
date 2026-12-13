#!/data/data/com.termux/files/bash
set -e
echo "=== Cai dat TFT-AI-Pro v11 tren Android (Termux du phong) ==="
echo "Luu y: Neu ban da build file .apk tu thu muc android_app/, ban KHONG can dung Termux!"
pkg update -y && pkg upgrade -y
pkg install -y python python-pillow python-numpy tesseract android-tools unzip
pip install requests pytesseract

echo ""
echo "Cai dat xong! Chay lenh sau:"
echo "  python main.py --update-meta"
echo "  python main.py --platform android_local --mode advisor --no-overlay"
