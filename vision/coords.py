"""Tọa độ chuẩn hóa theo tỷ lệ màn hình (0.0 -> 1.0) với lưới bàn đấu hình thang phối cảnh 3D chuẩn TFT.

- Hàng 0 (hàng trước/xa camera) hẹp hơn, Hàng 3 (hàng sau/gần camera) rộng hơn -> khớp chính xác 2 góc Carry (3,0) và (3,6).
- Hỗ trợ nội suy toàn bộ ~60 tọa độ chỉ từ 10 điểm click qua tools/calibrate_wizard.py (Click-to-Calibrate).
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from core.config import COORD_FILE, DATA_DIR


def _build_trapezoid_board_grid(
    top_left: Tuple[float, float],
    top_right: Tuple[float, float],
    bottom_left: Tuple[float, float],
    bottom_right: Tuple[float, float],
    stagger: float = 0.020,
) -> List[List[Tuple[float, float]]]:
    """Tạo lưới 4 hàng x 7 cột theo phối cảnh hình thang 3D thực tế của bàn đấu TFT."""
    grid: List[List[Tuple[float, float]]] = []
    for r in range(4):
        tr = r / 3.0
        lx = top_left[0] + (bottom_left[0] - top_left[0]) * tr
        ly = top_left[1] + (bottom_left[1] - top_left[1]) * tr
        rx = top_right[0] + (bottom_right[0] - top_right[0]) * tr
        ry = top_right[1] + (bottom_right[1] - top_right[1]) * tr
        row_pts = []
        # Các hàng lẻ (row 1, 3) dịch lệch nửa ô lục giác
        offset = stagger * (0.92 + 0.16 * tr) if (r % 2 == 1) else 0.0
        for c in range(7):
            tc = c / 6.0
            x = lx + (rx - lx) * tc + offset
            y = ly + (ry - ly) * tc
            row_pts.append((round(x, 4), round(y, 4)))
        grid.append(row_pts)
    return grid


def build_profile_from_calibration_points(
    base_profile: Dict[str, Any],
    board_tl: Tuple[float, float],
    board_tr: Tuple[float, float],
    board_bl: Tuple[float, float],
    board_br: Tuple[float, float],
    shop_first: Tuple[float, float],
    shop_last: Tuple[float, float],
    bench_first: Tuple[float, float],
    bench_last: Tuple[float, float],
    item_first: Tuple[float, float],
    item_last: Tuple[float, float],
) -> Dict[str, Any]:
    """Nội suy toàn bộ lưới 4x7 hình thang + 5 ô Shop + 9 ô Hàng chờ + 10 ô Đồ chờ chỉ từ 10 điểm click."""
    prof = json.loads(json.dumps(base_profile))
    pts = prof["points"]
    ocr = prof["ocr_regions"]

    pts["board"] = _build_trapezoid_board_grid(board_tl, board_tr, board_bl, board_br)

    # 5 ô Shop + vùng OCR tên tướng ngay dưới chân thẻ shop
    shop_pts = []
    for i in range(5):
        t = i / 4.0
        sx = round(shop_first[0] + (shop_last[0] - shop_first[0]) * t, 4)
        sy = round(shop_first[1] + (shop_last[1] - shop_first[1]) * t, 4)
        shop_pts.append([sx, sy])
        ocr[f"shop_{i}"] = [round(max(0.0, sx - 0.048), 4), round(min(1.0, sy + 0.036), 4), round(min(1.0, sx + 0.048), 4), round(min(1.0, sy + 0.072), 4)]
    pts["shop_click"] = shop_pts

    # 9 ô Hàng chờ (Bench)
    pts["bench"] = [
        [
            round(bench_first[0] + (bench_last[0] - bench_first[0]) * (i / 8.0), 4),
            round(bench_first[1] + (bench_last[1] - bench_first[1]) * (i / 8.0), 4),
        ]
        for i in range(9)
    ]

    # 10 ô Kho đồ (Items Bench)
    pts["items_bench"] = [
        [
            round(item_first[0] + (item_last[0] - item_first[0]) * (i / 9.0), 4),
            round(item_first[1] + (item_last[1] - item_first[1]) * (i / 9.0), 4),
        ]
        for i in range(10)
    ]
    return prof


PROFILES: Dict[str, Dict[str, Any]] = {
    # Windows PC 16:9 (1920x1080, 2560x1440, 1280x720) — Lưới bàn đấu phối cảnh hình thang 3D
    "windows_16_9": {
        "ocr_regions": {
            "stage": [0.425, 0.008, 0.485, 0.042],
            "gold": [0.445, 0.810, 0.495, 0.848],
            "level": [0.145, 0.812, 0.215, 0.848],
            "hp": [0.915, 0.165, 0.965, 0.215],
            "shop_0": [0.248, 0.955, 0.345, 0.988],
            "shop_1": [0.352, 0.955, 0.449, 0.988],
            "shop_2": [0.456, 0.955, 0.553, 0.988],
            "shop_3": [0.560, 0.955, 0.657, 0.988],
            "shop_4": [0.664, 0.955, 0.761, 0.988],
            "augment_0": [0.195, 0.300, 0.365, 0.610],
            "augment_1": [0.415, 0.300, 0.585, 0.610],
            "augment_2": [0.635, 0.300, 0.805, 0.610],
            "traits_panel": [0.004, 0.165, 0.125, 0.660],
            "encounter_banner": [0.240, 0.080, 0.760, 0.240],
        },
        "points": {
            "buy_xp": [0.185, 0.880],
            "reroll": [0.185, 0.945],
            "accept_match": [0.500, 0.715],
            "play_again": [0.440, 0.840],
            "find_match": [0.440, 0.840],
            "sell_zone": [0.500, 0.920],
            "shop_click": [
                [0.296, 0.915],
                [0.400, 0.915],
                [0.504, 0.915],
                [0.608, 0.915],
                [0.712, 0.915],
            ],
            "augment_click": [
                [0.280, 0.500],
                [0.500, 0.500],
                [0.720, 0.500],
            ],
            "augment_reroll_click": [
                [0.280, 0.655],
                [0.500, 0.655],
                [0.720, 0.655],
            ],
            "bench": [[round(0.225 + i * 0.068, 4), 0.745] for i in range(9)],
            "items_bench": [[0.155, round(0.680 - i * 0.042, 4)] for i in range(10)],
            "board": _build_trapezoid_board_grid(
                top_left=(0.315, 0.415),
                top_right=(0.685, 0.415),
                bottom_left=(0.270, 0.648),
                bottom_right=(0.730, 0.648),
                stagger=0.022,
            ),
            "orb_sweep": [[0.32, 0.48], [0.50, 0.46], [0.68, 0.48], [0.62, 0.62], [0.38, 0.62], [0.50, 0.55]],
        },
    },

    # Android Mobile (20:9 / 19.5:9 ngang) — Lưới bàn đấu hình thang 3D
    "android_wide": {
        "ocr_regions": {
            "stage": [0.430, 0.015, 0.510, 0.065],
            "gold": [0.455, 0.805, 0.525, 0.855],
            "level": [0.055, 0.815, 0.145, 0.865],
            "hp": [0.905, 0.145, 0.965, 0.215],
            "shop_0": [0.185, 0.925, 0.305, 0.985],
            "shop_1": [0.315, 0.925, 0.435, 0.985],
            "shop_2": [0.445, 0.925, 0.565, 0.985],
            "shop_3": [0.575, 0.925, 0.695, 0.985],
            "shop_4": [0.705, 0.925, 0.825, 0.985],
            "augment_0": [0.165, 0.250, 0.355, 0.670],
            "augment_1": [0.405, 0.250, 0.595, 0.670],
            "augment_2": [0.645, 0.250, 0.835, 0.670],
            "traits_panel": [0.008, 0.140, 0.155, 0.660],
            "encounter_banner": [0.220, 0.080, 0.780, 0.260],
        },
        "points": {
            "shop_toggle": [0.920, 0.910],
            "buy_xp": [0.095, 0.840],
            "reroll": [0.095, 0.935],
            "accept_match": [0.500, 0.720],
            "play_again": [0.500, 0.860],
            "find_match": [0.860, 0.900],
            "sell_zone": [0.920, 0.820],
            "shop_click": [
                [0.245, 0.900],
                [0.375, 0.900],
                [0.505, 0.900],
                [0.635, 0.900],
                [0.765, 0.900],
            ],
            "augment_click": [
                [0.260, 0.520],
                [0.500, 0.520],
                [0.740, 0.520],
            ],
            "augment_reroll_click": [
                [0.260, 0.715],
                [0.500, 0.715],
                [0.740, 0.715],
            ],
            "bench": [[round(0.205 + i * 0.073, 4), 0.755] for i in range(9)],
            "items_bench": [[0.065, round(0.680 - i * 0.052, 4)] for i in range(10)],
            "board": _build_trapezoid_board_grid(
                top_left=(0.295, 0.395),
                top_right=(0.705, 0.395),
                bottom_left=(0.252, 0.658),
                bottom_right=(0.748, 0.658),
                stagger=0.024,
            ),
            "orb_sweep": [[0.30, 0.48], [0.50, 0.45], [0.70, 0.48], [0.62, 0.62], [0.38, 0.62], [0.50, 0.54]],
        },
    },
}


class CoordMapper:
    def __init__(self, profile_name: str = "windows_16_9", width: int = 1920, height: int = 1080):
        self.profile_name = profile_name
        self.width = width
        self.height = height
        self.data = self._load_profile(profile_name)

    def _load_profile(self, profile_name: str) -> Dict[str, Any]:
        base = PROFILES.get(profile_name, PROFILES["windows_16_9"])
        if COORD_FILE.exists():
            try:
                user_all = json.loads(COORD_FILE.read_text(encoding="utf-8"))
                if profile_name in user_all:
                    return user_all[profile_name]
            except Exception:
                pass
        return base

    def update_resolution(self, width: int, height: int) -> None:
        self.width = max(1, int(width))
        self.height = max(1, int(height))

    def to_px(self, nx: float, ny: float) -> Tuple[int, int]:
        return int(round(nx * self.width)), int(round(ny * self.height))

    def box_px(self, key: str) -> Tuple[int, int, int, int]:
        x1, y1, x2, y2 = self.data["ocr_regions"][key]
        return (
            int(round(x1 * self.width)),
            int(round(y1 * self.height)),
            int(round(x2 * self.width)),
            int(round(y2 * self.height)),
        )

    def point_px(self, key: str) -> Tuple[int, int]:
        nx, ny = self.data["points"][key]
        return self.to_px(nx, ny)

    def shop_px(self, slot: int) -> Tuple[int, int]:
        nx, ny = self.data["points"]["shop_click"][slot]
        return self.to_px(nx, ny)

    def augment_px(self, index_1based: int) -> Tuple[int, int]:
        idx = max(0, min(2, index_1based - 1))
        nx, ny = self.data["points"]["augment_click"][idx]
        return self.to_px(nx, ny)

    def augment_reroll_px(self, index_1based: int) -> Tuple[int, int]:
        idx = max(0, min(2, index_1based - 1))
        pts = self.data["points"].get("augment_reroll_click") or [
            [0.280, 0.655], [0.500, 0.655], [0.720, 0.655]
        ]
        nx, ny = pts[idx]
        return self.to_px(nx, ny)

    def bench_px(self, slot: int) -> Tuple[int, int]:
        idx = max(0, min(8, slot))
        nx, ny = self.data["points"]["bench"][idx]
        return self.to_px(nx, ny)

    def item_px(self, slot: int) -> Tuple[int, int]:
        idx = max(0, min(9, slot))
        nx, ny = self.data["points"]["items_bench"][idx]
        return self.to_px(nx, ny)

    def board_px(self, row: int, col: int) -> Tuple[int, int]:
        r = max(0, min(3, row))
        c = max(0, min(6, col))
        nx, ny = self.data["points"]["board"][r][c]
        return self.to_px(nx, ny)

    def save_profile(self, prof_data: Dict[str, Any]) -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        all_data = dict(PROFILES)
        if COORD_FILE.exists():
            try:
                loaded = json.loads(COORD_FILE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    all_data.update(loaded)
            except Exception:
                pass
        all_data[self.profile_name] = prof_data
        COORD_FILE.write_text(json.dumps(all_data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.data = prof_data
        return COORD_FILE

    def save_default_template(self) -> Path:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        COORD_FILE.write_text(json.dumps(PROFILES, ensure_ascii=False, indent=2), encoding="utf-8")
        return COORD_FILE
