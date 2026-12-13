"""Công cụ căn chỉnh tọa độ trực quan cho Windows & Android.

Chụp 1 ảnh màn hình TFT hiện tại, vẽ đè toàn bộ khung OCR (Stage, Gold, HP, Level, Shop, Augment)
và các điểm click (Bench, Board 4x7, Đồ chờ) rồi xuất ra data/calibration_preview.png để bạn kiểm tra độ khớp.
Đồng thời xuất file data/coords.json để bạn chỉnh tọa độ (tỷ lệ 0.0 -> 1.0) nếu màn hình có tỷ lệ lạ.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import DATA_DIR, load_config
from vision.capture import ScreenCapture
from vision.coords import CoordMapper
from vision.dpi import enable_windows_dpi_awareness
from vision.window_tracker import WindowTracker


def main(argv=None):
    raw_args = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description="Kiểm tra & căn chỉnh tọa độ màn hình TFT")
    ap.add_argument("--calibrate", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--platform", choices=["windows", "android_adb", "android_local", "android_apk"], default=None)
    ap.add_argument("--image", default="", help="Dùng ảnh chụp màn hình có sẵn thay vì chụp trực tiếp")
    args, _ = ap.parse_known_args(raw_args)

    from PIL import Image, ImageDraw

    enable_windows_dpi_awareness()
    cfg = load_config()
    plat = args.platform or cfg.get("platform", "windows")
    profile = "android_wide" if "android" in plat else "windows_16_9"
    mapper = CoordMapper(profile)
    coord_file = mapper.save_default_template()

    if args.image:
        img = Image.open(args.image).convert("RGB")
    else:
        cap = ScreenCapture(plat, cfg.get("adb_path", "adb"), cfg.get("adb_serial", ""), window_tracker=WindowTracker())
        img = cap.grab()
        if img is None:
            print("Không chụp được màn hình. Hãy mở game TFT hoặc kiểm tra kết nối ADB (adb devices).")
            sys.exit(1)

    w, h = img.size
    mapper.update_resolution(w, h)
    draw = ImageDraw.Draw(img)

    # Vẽ các vùng OCR (màu xanh lá)
    for name in mapper.data["ocr_regions"]:
        x1, y1, x2, y2 = mapper.box_px(name)
        draw.rectangle([x1, y1, x2, y2], outline="#22c55e", width=3)
        draw.text((x1 + 3, max(0, y1 - 14)), name, fill="#22c55e")

    # Vẽ điểm click shop, bench, items (màu vàng)
    for i in range(5):
        x, y = mapper.shop_px(i)
        draw.ellipse([x - 8, y - 8, x + 8, y + 8], outline="#f59e0b", width=3)
    for i in range(9):
        x, y = mapper.bench_px(i)
        draw.ellipse([x - 7, y - 7, x + 7, y + 7], outline="#38bdf8", width=3)
    for i in range(10):
        x, y = mapper.item_px(i)
        draw.ellipse([x - 6, y - 6, x + 6, y + 6], outline="#e879f9", width=3)

    # Vẽ lưới 4x7 ô lục giác bàn đấu (màu đỏ)
    for r in range(4):
        for c in range(7):
            x, y = mapper.board_px(r, c)
            draw.ellipse([x - 9, y - 9, x + 9, y + 9], outline="#ef4444", width=3)
            draw.text((x - 10, y - 6), f"{r},{c}", fill="#ffffff")

    out = DATA_DIR / "calibration_preview.png"
    img.save(out)
    print(f"Đã lưu ảnh kiểm tra tọa độ ({w}x{h}): {out}")
    print(f"File tọa độ có thể chỉnh tay: {coord_file}")


if __name__ == "__main__":
    main()
