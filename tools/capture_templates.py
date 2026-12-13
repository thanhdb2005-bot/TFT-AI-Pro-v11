"""Công cụ cắt nhanh mẫu ảnh thực tế trong trận (Bench / Board / Items) vào data/assets/custom_champions/ & custom_items/.

Tại sao công cụ này hữu ích?
- Kho đồ (10 ô) & Chân dung Shop (5 ô) là ảnh 2D nên khớp trực tiếp với icon Riot Data Dragon rất chính xác.
- Riêng tướng đang đứng trên bàn đấu/hàng chờ là mô hình 3D góc nghiêng; nếu bạn muốn nhận diện tướng trên bàn/hàng chờ
  đạt độ chính xác gần như tuyệt đối, chỉ cần chụp 1 ảnh màn hình trận đấu và cắt các ô tướng chủ lực bằng công cụ này.

Ví dụ dùng:
  python tools/capture_templates.py --kind bench --slot 0 --name Qiyana
  python tools/capture_templates.py --kind board --row 0 --col 3 --name Ekko
  python tools/capture_templates.py --kind item --slot 0 --name "B.F. Sword"
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import load_config
from vision.asset_downloader import DataDragonAssetManager
from vision.capture import ScreenCapture
from vision.coords import CoordMapper


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", name.strip()).strip("_") or "sample"


def main():
    ap = argparse.ArgumentParser(description="Cắt mẫu ảnh thực tế trong trận cho OpenCV Template Matching")
    ap.add_argument("--kind", required=True, choices=["board", "bench", "item"])
    ap.add_argument("--name", required=True, help="Tên chuẩn tiếng Anh (vd: Qiyana, Ekko, B.F. Sword)")
    ap.add_argument("--slot", type=int, default=0, help="Chỉ số ô bench (0..8) hoặc item (0..9)")
    ap.add_argument("--row", type=int, default=0, help="Hàng trên bàn đấu (0=trước .. 3=sau)")
    ap.add_argument("--col", type=int, default=3, help="Cột trên bàn đấu (0..6)")
    ap.add_argument("--platform", choices=["windows", "android_adb", "android_local"], default=None)
    ap.add_argument("--image", default="", help="Đường dẫn ảnh chụp có sẵn (bỏ trống = chụp trực tiếp)")
    args = ap.parse_args()

    from PIL import Image

    cfg = load_config()
    plat = args.platform or cfg.get("platform", "windows")
    mapper = CoordMapper("android_wide" if "android" in plat else "windows_16_9")

    if args.image:
        img = Image.open(args.image).convert("RGB")
    else:
        img = ScreenCapture(plat, cfg.get("adb_path", "adb"), cfg.get("adb_serial", "")).grab()
        if img is None:
            print("Không chụp được màn hình.")
            sys.exit(1)

    w, h = img.size
    mapper.update_resolution(w, h)
    mgr = DataDragonAssetManager()

    if args.kind == "item":
        cx, cy = mapper.item_px(args.slot)
        r = max(14, int(h * 0.020))
        crop = img.crop((cx - r, cy - r, cx + r, cy + r))
        out_dir = mgr.custom_item_dir
    elif args.kind == "bench":
        cx, cy = mapper.bench_px(args.slot)
        rw, rh = max(20, int(w * 0.026)), max(20, int(h * 0.044))
        crop = img.crop((cx - rw, cy - rh, cx + rw, cy + rh))
        out_dir = mgr.custom_champ_dir
    else:
        cx, cy = mapper.board_px(args.row, args.col)
        rw, rh = max(22, int(w * 0.028)), max(22, int(h * 0.048))
        crop = img.crop((cx - rw, cy - rh, cx + rw, cy + rh))
        out_dir = mgr.custom_champ_dir

    # Tạo tên không trùng (vd Qiyana__1.png, Qiyana__2.png)
    base = _slug(args.name)
    idx = 1
    while (out_dir / f"{base}__{idx}.png").exists():
        idx += 1
    dest = out_dir / f"{base}__{idx}.png"
    crop.save(dest)
    print(f"Đã lưu mẫu OpenCV thực tế ({crop.size[0]}x{crop.size[1]}): {dest}")


if __name__ == "__main__":
    main()
