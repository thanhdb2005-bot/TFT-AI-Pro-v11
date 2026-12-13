"""Đóng gói TFT-AI-Pro v11 thành 1 tệp .exe độc lập (Portable, Vanguard-Safe 100%, loại bỏ hoàn toàn pyautogui).

Hỗ trợ 2 phiên bản:
- `--variant full` (mặc định): Đầy đủ OpenCV Template Matching + RapidOCR offline + Gemini Vision-LLM (~130-180 MB).
- `--variant lite`: Siêu nhẹ, chỉ dùng mss + Pillow + Gemini Vision-LLM + Overlay + Voice (~25-35 MB, RAM thấp, khởi động cực nhanh).
- `--noconsole`: Ẩn cửa sổ dòng lệnh đen khi chạy trực tiếp từ biểu tượng Desktop.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import List

BASE_DIR = Path(__file__).resolve().parent.parent

HIDDEN_IMPORTS = [
    "core.anvil_solver",
    "core.board_strength",
    "core.brain",
    "core.brain_router",
    "core.cdragon_sync",
    "core.config",
    "core.items_intel",
    "core.leak_detector",
    "core.llm_client",
    "core.lobby_scout",
    "core.match_history",
    "core.matchmaking",
    "core.memory",
    "core.meta_fetcher",
    "core.models",
    "core.odds_calc",
    "core.presets",
    "core.profiles",
    "core.quota_guard",
    "core.replay_sandbox",
    "core.set19_mechanics",
    "core.state_ledger",
    "core.tactical_engine",
    "core.team_planner",
    "core.validator",
    "core.vanguard_guard",
    "controller.agent_loop",
    "controller.hotkeys",
    "controller.input_driver",
    "controller.scouter",
    "vision.asset_downloader",
    "vision.capture",
    "vision.coords",
    "vision.debug_snapshot",
    "vision.dpi",
    "vision.image_encoder",
    "vision.lifecycle",
    "vision.ocr_reader",
    "vision.window_tracker",
    "ui.clickthrough_overlay",
    "ui.voice_assistant",
    "ui.web_dashboard",
    "ui.windows_overlay",
    "tools.calibrate_wizard",
    "tools.paste_api_key",
    "PIL.ImageTk",
]

ALWAYS_EXCLUDE = [
    "pyautogui",
    "pyscreeze",
    "pytweening",
    "mouseinfo",
    "pygetwindow",
    "pymsgbox",
    "pyrect",
    "pydirectinput",
    "keyboard",
    "pynput",
    "matplotlib",
    "scipy",
    "pandas",
    "pytest",
    "IPython",
    "jupyter",
]

LITE_EXTRA_EXCLUDE = [
    "cv2",
    "numpy",
    "rapidocr_onnxruntime",
    "onnxruntime",
    "shapely",
    "pyclipper",
    "pytesseract",
]


def build_pyinstaller_cmd(variant: str = "full", noconsole: bool = False) -> List[str]:
    v = variant.strip().lower()
    if v not in ("full", "lite"):
        raise ValueError(f"Variant không hợp lệ: {variant}")

    sep = os.pathsep
    exe_name = "TFT-AI-Pro-v11-Lite" if v == "lite" else "TFT-AI-Pro-v11-Full"
    data_dir = BASE_DIR / "data"

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", exe_name,
        "--distpath", str(BASE_DIR / "dist"),
        "--workpath", str(BASE_DIR / "build" / f"pyi_{v}"),
        "--specpath", str(BASE_DIR / "build"),
        "--paths", str(BASE_DIR),
        "--add-data", f"{data_dir / 'config.json'}{sep}data",
        "--add-data", f"{data_dir / 'custom_meta.json'}{sep}data",
        "--add-data", f"{data_dir / 'loot_tables.json'}{sep}data",
        "--add-data", f"{data_dir / 'set19_unlockables.json'}{sep}data",
    ]
    if noconsole:
        cmd.append("--noconsole")

    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])

    if v == "full":
        cmd.extend(["--hidden-import", "vision.template_matcher"])
        for pkg in ("rapidocr_onnxruntime", "onnxruntime", "shapely", "pyclipper"):
            cmd.extend(["--collect-all", pkg])
        cmd.extend(["--collect-submodules", "cv2"])

    excludes = list(ALWAYS_EXCLUDE) + (LITE_EXTRA_EXCLUDE if v == "lite" else [])
    for ex in excludes:
        cmd.extend(["--exclude-module", ex])

    cmd.append(str(BASE_DIR / "main.py"))
    return cmd


def main() -> int:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    ap = argparse.ArgumentParser(description="Đóng gói TFT-AI-Pro v11 thành file .exe độc lập")
    ap.add_argument("--variant", choices=["full", "lite", "both"], default="full")
    ap.add_argument("--noconsole", action="store_true", help="Ẩn cửa sổ CMD khi mở .exe")
    ap.add_argument("--print-only", action="store_true", help="Chỉ in lệnh PyInstaller không chạy")
    args = ap.parse_args()

    variants = ["lite", "full"] if args.variant == "both" else [args.variant]
    sub_env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    for v in variants:
        cmd = build_pyinstaller_cmd(variant=v, noconsole=args.noconsole)
        print(f"\n=== ĐANG ĐÓNG GÓI PHIÊN BẢN: {v.upper()} ===")
        print("Lệnh:", " ".join(cmd))
        if not args.print_only:
            rc = subprocess.call(cmd, cwd=str(BASE_DIR), env=sub_env)
            if rc != 0:
                print(f"[LỖI] Đóng gói bản {v.upper()} thất bại (exit code {rc}).")
                return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
