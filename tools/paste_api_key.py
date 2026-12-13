"""Công cụ dán API Key từ Clipboard vào data/config.json an toàn (tránh lỗi cú pháp dấu ngoặc trên Windows CMD/PowerShell)."""

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import get_config_file, load_config, save_config


def read_clipboard() -> str:
    # Ưu tiên Tkinter (có sẵn cùng Python trên Windows, không cần tiến trình phụ)
    try:
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        txt = r.clipboard_get()
        r.destroy()
        if txt and txt.strip():
            return txt.strip()
    except Exception:
        pass

    # Dự phòng PowerShell trên Windows
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except Exception:
        pass
    return ""


def main(argv: Optional[List[str]] = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description="Dán nhanh API Key từ Clipboard vào data/config.json")
    ap.add_argument("key", nargs="?", default="", help="API Key truyền trực tiếp (bỏ trống để đọc từ Clipboard)")
    ap.add_argument("--paste-key", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--api-key", dest="opt_key", default="", help="API Key tùy chọn")
    ns, _ = ap.parse_known_args(raw_args)
    key = (ns.opt_key or ns.key or "").strip()
    if not key:
        key = read_clipboard()
    if not key:
        print("[LỖI] Clipboard đang trống! Hãy bấm Sao chép (Copy) API Key trên Google AI Studio trước rồi chạy lại.")
        return 1
    if len(key) < 20 or "\n" in key or " " in key:
        print("[CẢNH BÁO] Chuỗi trong Clipboard có vẻ không phải API Key hợp lệ (quá ngắn hoặc chứa dấu cách/xuống dòng).")
        return 1

    cfg = load_config()
    cfg["llm_api_key"] = key
    save_config(cfg)
    masked = f"{key[:4]}...{key[-4:]}"
    print(f"[THÀNH CÔNG] Đã lưu API Key ({masked}) vào {get_config_file()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
