"""Trình Căn chỉnh Trực quan 4 Điểm (Click-to-Calibrate Wizard — 100% Vanguard-Safe).

Chỉ cần click đúng 10 điểm mốc ngay trên ảnh chụp màn hình game TFT của bạn:
1-4) 4 góc bàn đấu (Trên-Trái, Trên-Phải, Dưới-Trái, Dưới-Phải -> tạo lưới hình thang 3D chuẩn)
5-6) Thẻ Shop #1 và Thẻ Shop #5
7-8) Hàng chờ ô #1 và ô #9
9-10) Kho đồ ô dưới cùng (#1) và trên cùng (#10)
Hệ thống tự tính nội suy toàn bộ ~60 tọa độ còn lại và lưu thẳng vào data/coords.json!
"""

import argparse
import sys
from pathlib import Path
from typing import List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.config import load_config
from vision.capture import ScreenCapture
from vision.coords import CoordMapper, PROFILES, build_profile_from_calibration_points
from vision.dpi import enable_windows_dpi_awareness
from vision.window_tracker import WindowTracker

STEPS = [
    "1/10: Click tâm ô Bàn đấu TRÊN-TRÁI (hàng 0, cột 0)",
    "2/10: Click tâm ô Bàn đấu TRÊN-PHẢI (hàng 0, cột 6)",
    "3/10: Click tâm ô Bàn đấu DƯỚI-TRÁI (hàng 3, cột 0)",
    "4/10: Click tâm ô Bàn đấu DƯỚI-PHẢI (hàng 3, cột 6)",
    "5/10: Click tâm thẻ Shop #1 (ngoài cùng bên trái)",
    "6/10: Click tâm thẻ Shop #5 (ngoài cùng bên phải)",
    "7/10: Click tâm ô Hàng chờ #1 (ngoài cùng bên trái)",
    "8/10: Click tâm ô Hàng chờ #9 (ngoài cùng bên phải)",
    "9/10: Click tâm ô Kho đồ #1 (dưới cùng bên trái)",
    "10/10: Click tâm ô Kho đồ #10 (trên cùng bên trái)",
]


def main(argv: Optional[List[str]] = None) -> int:
    enable_windows_dpi_awareness()
    raw_args = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description="Trình Căn chỉnh Tọa độ trực quan (Click-to-Calibrate)")
    ap.add_argument("--calibrate", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--platform", choices=["windows", "android_adb", "android_local", "android_apk"], default=None)
    ap.add_argument("--image", default="", help="Dùng ảnh chụp màn hình TFT có sẵn")
    args, _ = ap.parse_known_args(raw_args)

    import tkinter as tk
    from PIL import Image, ImageTk

    cfg = load_config()
    plat = args.platform or cfg.get("platform", "windows")
    profile = "android_wide" if "android" in plat else "windows_16_9"
    mapper = CoordMapper(profile)

    if args.image:
        img = Image.open(args.image).convert("RGB")
    else:
        cap = ScreenCapture(plat, cfg.get("adb_path", "adb"), cfg.get("adb_serial", ""), window_tracker=WindowTracker())
        img = cap.grab()
        if img is None:
            print("Không chụp được màn hình TFT. Hãy mở game TFT (hoặc truyền --image <đường_dẫn_ảnh>).")
            return 1

    orig_w, orig_h = img.size
    scale = min(1.0, 1280.0 / orig_w, 720.0 / orig_h)
    disp_w, disp_h = int(orig_w * scale), int(orig_h * scale)
    disp_img = img.resize((disp_w, disp_h))

    root = tk.Tk()
    root.title("TFT-AI-Pro v11 — Click-to-Calibrate Wizard")
    root.configure(bg="#0b1120")

    lbl = tk.Label(root, text=STEPS[0], fg="#38bdf8", bg="#0b1120", font=("Segoe UI", 12, "bold"), pady=8)
    lbl.pack(fill="x")

    canvas = tk.Canvas(root, width=disp_w, height=disp_h, cursor="crosshair", highlightthickness=0)
    canvas.pack()
    tk_img = ImageTk.PhotoImage(disp_img)
    canvas.create_image(0, 0, anchor="nw", image=tk_img)

    pts: List[Tuple[float, float]] = []

    def on_click(ev):
        nx = round(max(0.0, min(1.0, ev.x / float(disp_w))), 4)
        ny = round(max(0.0, min(1.0, ev.y / float(disp_h))), 4)
        pts.append((nx, ny))
        canvas.create_oval(ev.x - 6, ev.y - 6, ev.x + 6, ev.y + 6, outline="#22c55e", width=3)
        canvas.create_text(ev.x + 12, ev.y - 10, text=str(len(pts)), fill="#fde047", font=("Segoe UI", 10, "bold"))
        if len(pts) < len(STEPS):
            lbl.config(text=STEPS[len(pts)])
        else:
            prof_new = build_profile_from_calibration_points(
                PROFILES[profile],
                pts[0], pts[1], pts[2], pts[3],
                pts[4], pts[5], pts[6], pts[7], pts[8], pts[9],
            )
            saved = mapper.save_profile(prof_new)
            lbl.config(text=f"HOÀN TẤT! Đã lưu lưới 3D hình thang & toàn bộ tọa độ vào {saved}", fg="#4ade80")
            root.after(1600, root.destroy)

    canvas.bind("<Button-1>", on_click)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
