"""Module nhận diện ảnh Tướng (bàn đấu 4x7, hàng chờ 9 ô, Shop 5 ô) & Trang bị (kho đồ 10 ô + đồ đang gắn)
bằng OpenCV Template Matching đa tỷ lệ (TM_CCOEFF_NORMED) kết hợp đối chiếu Histogram màu HSV và nhận diện cấp sao (1★/2★/3★).

- Tự co giãn kích thước mẫu theo độ phân giải thực tế của Windows (16:9) và Android (20:9 / 19.5:9).
- Hoạt động an toàn ngay cả khi máy chưa cài opencv-python (tự hạ cấp gọn về OCR-only không báo lỗi).
"""

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

from core.meta_fetcher import MetaHub
from core.models import GameState, ShopSlot, UnitState
from .asset_downloader import DataDragonAssetManager
from .coords import CoordMapper


def _pil_to_bgr(pil_img) -> Optional["np.ndarray"]:
    if pil_img is None or np is None or cv2 is None:
        return None
    arr = np.array(pil_img.convert("RGB"))
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def _crop_bgr(bgr: "np.ndarray", x1: int, y1: int, x2: int, y2: int) -> Optional["np.ndarray"]:
    h, w = bgr.shape[:2]
    ax1 = max(0, min(w - 1, int(x1)))
    ay1 = max(0, min(h - 1, int(y1)))
    ax2 = max(ax1 + 1, min(w, int(x2)))
    ay2 = max(ay1 + 1, min(h, int(y2)))
    roi = bgr[ay1:ay2, ax1:ax2]
    return roi if roi.size > 0 else None


def _hsv_hist(bgr: "np.ndarray") -> "np.ndarray":
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [16, 12], [0, 180, 0, 256])
    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)
    return hist


def _read_image_unicode(path: Path) -> Optional["np.ndarray"]:
    """Đọc ảnh hỗ trợ đường dẫn tiếng Việt có dấu trên Windows (tránh lỗi cv2.imread)."""
    if cv2 is None or np is None:
        return None
    try:
        buf = np.fromfile(str(path), dtype=np.uint8)
        img = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return None


class TemplateBank:
    """Bộ nhớ đệm các mẫu OpenCV (BGR + HSV Histogram) đã nạp sẵn để so khớp cực nhanh (<30ms/khung)."""

    def __init__(self, asset_mgr: Optional[DataDragonAssetManager] = None):
        self.asset_mgr = asset_mgr or DataDragonAssetManager()
        self.champions: Dict[str, List[Tuple["np.ndarray", "np.ndarray"]]] = {}
        self.items: Dict[str, List[Tuple["np.ndarray", "np.ndarray"]]] = {}
        self._resized_cache: Dict[Tuple[int, int], "np.ndarray"] = {}
        self.loaded = False

    def reload(self) -> Tuple[int, int]:
        self.champions.clear()
        self.items.clear()
        self._resized_cache.clear()
        if cv2 is None or np is None:
            self.loaded = False
            return 0, 0

        champ_paths, item_paths = self.asset_mgr.list_templates()

        def _load_group(src: Dict[str, List[Path]], dst: Dict[str, List[Tuple["np.ndarray", "np.ndarray"]]], crop_border: float = 0.08):
            for name, paths in src.items():
                entries = []
                for p in paths:
                    img = _read_image_unicode(p)
                    if img is None or img.shape[0] < 12 or img.shape[1] < 12:
                        continue
                    # Cắt nhẹ viền ngoài (icon Data Dragon hay có khung viền vuông khác viền tròn/lục giác trong game)
                    if crop_border > 0:
                        hh, ww = img.shape[:2]
                        dh, dw = int(hh * crop_border), int(ww * crop_border)
                        if hh - 2 * dh >= 10 and ww - 2 * dw >= 10:
                            img = img[dh:hh - dh, dw:ww - dw]
                    entries.append((img, _hsv_hist(img)))
                if entries:
                    dst[name] = entries

        _load_group(champ_paths, self.champions, crop_border=0.08)
        _load_group(item_paths, self.items, crop_border=0.10)
        self.loaded = True
        return len(self.champions), len(self.items)

    def get_resized(self, tmpl_bgr: "np.ndarray", sz: int) -> "np.ndarray":
        key = (id(tmpl_bgr), sz)
        cached = self._resized_cache.get(key)
        if cached is not None:
            return cached
        resized = cv2.resize(tmpl_bgr, (sz, sz), interpolation=cv2.INTER_AREA)
        if len(self._resized_cache) < 2500:
            self._resized_cache[key] = resized
        return resized


class VisualTemplateMatcher:
    """Bộ nhận diện OpenCV cho:
    1) Kho trang bị (10 ô) & Đồ đang gắn trên tướng
    2) Shop (5 thẻ tướng) kết hợp hỗ trợ OCR
    3) Hàng chờ (9 ô) & Bàn đấu (lưới 4x7) kèm phát hiện cấp sao (1★/2★/3★)
    """

    def __init__(
        self,
        meta: MetaHub,
        coords: CoordMapper,
        config: Optional[Dict[str, Any]] = None,
        asset_mgr: Optional[DataDragonAssetManager] = None,
    ):
        self.meta = meta
        self.coords = coords
        self.cfg = config or {}
        self.bank = TemplateBank(asset_mgr)
        if cv2 is not None:
            self.bank.reload()

    def is_ready(self) -> bool:
        return cv2 is not None and np is not None and self.bank.loaded and (bool(self.bank.champions) or bool(self.bank.items))

    # -------------------------------------------------------------- So khớp 1 vùng ROI với cả ngân hàng mẫu
    def match_roi(
        self,
        roi_bgr: "np.ndarray",
        bank_dict: Dict[str, List[Tuple["np.ndarray", "np.ndarray"]]],
        target_sizes: Tuple[int, ...],
        threshold: float = 0.65,
        hist_weight: float = 0.20,
    ) -> Optional[Tuple[str, float]]:
        """Trả về (tên_khớp_nhất, điểm_tin_cậy_0_1) hoặc None nếu dưới ngưỡng."""
        if roi_bgr is None or cv2 is None or not bank_dict:
            return None
        rh, rw = roi_bgr.shape[:2]
        if rh < 10 or rw < 10:
            return None

        # Kiểm tra nhanh xem ô có trống/đồng màu không (độ lệch chuẩn thấp = ô trống)
        if float(np.std(roi_bgr)) < 11.0:
            return None

        best_name = ""
        best_score = -1.0

        for name, variants in bank_dict.items():
            for tmpl_bgr, tmpl_hist in variants:
                for sz in target_sizes:
                    if sz > rh or sz > rw or sz < 10:
                        continue
                    resized = self.bank.get_resized(tmpl_bgr, sz)
                    try:
                        res = cv2.matchTemplate(roi_bgr, resized, cv2.TM_CCOEFF_NORMED)
                        _, max_val, _, max_loc = cv2.minMaxLoc(res)
                    except Exception:
                        continue

                    if max_val < threshold - 0.12:
                        continue

                    # Kết hợp đối chiếu Histogram màu HSV tại chính vị trí khớp tốt nhất để chống nhầm đồ/tướng khác màu
                    score = float(max_val)
                    if hist_weight > 0:
                        mx, my = max_loc
                        patch = roi_bgr[my:my + sz, mx:mx + sz]
                        if patch.shape[0] == sz and patch.shape[1] == sz:
                            h_sim = float(cv2.compareHist(_hsv_hist(patch), tmpl_hist, cv2.HISTCMP_CORREL))
                            h_sim = max(0.0, min(1.0, h_sim))
                            score = (1.0 - hist_weight) * float(max_val) + hist_weight * h_sim

                    if score > best_score:
                        best_score = score
                        best_name = name

        if best_score >= threshold and best_name:
            return best_name, round(best_score, 3)
        return None

    # -------------------------------------------------------------- Phát hiện cấp sao (1★/2★/3★) qua huy hiệu màu HSV
    def detect_star_level(self, bgr: "np.ndarray", cx: int, cy: int, unit_w: int, unit_h: int) -> int:
        """Phân tích dải huy hiệu sao & thanh máu phía trên đầu tướng (Đồng = 1★, Bạc/Xanh nhạt = 2★, Vàng = 3★).
        Trả 0 nếu không thấy tướng/thanh máu, hoặc 1/2/3 tương ứng cấp sao."""
        if cv2 is None or bgr is None:
            return 0
        # Huy hiệu sao nằm phía trên tâm ô lục giác khoảng 0.45..0.95 chiều cao ô
        roi = _crop_bgr(bgr, cx - unit_w * 0.45, cy - unit_h * 0.95, cx + unit_w * 0.45, cy - unit_h * 0.30)
        if roi is None or roi.size == 0:
            return 0
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        total = float(roi.shape[0] * roi.shape[1])

        # 1. Phát hiện thanh máu xanh lá (tướng phe ta trên bàn/hàng chờ)
        hp_mask = cv2.inRange(hsv, np.array([38, 90, 90]), np.array([88, 255, 255]))
        hp_ratio = float(np.count_nonzero(hp_mask)) / total

        # 2. Mặt nạ màu huy hiệu sao đặc trưng của TFT:
        # 3★ Vàng sáng (Gold): H=18..34, S>=130, V>=170
        gold_mask = cv2.inRange(hsv, np.array([18, 130, 170]), np.array([34, 255, 255]))
        # 2★ Bạc ánh xanh (Silver/Platinum): H=85..125 hoặc S<=45, V>=185
        silver_mask = cv2.inRange(hsv, np.array([0, 0, 190]), np.array([180, 48, 255]))
        # 1★ Đồng cam nâu (Bronze): H=6..18, S=90..230, V=100..210
        bronze_mask = cv2.inRange(hsv, np.array([6, 90, 100]), np.array([18, 230, 210]))

        g_r = float(np.count_nonzero(gold_mask)) / total
        s_r = float(np.count_nonzero(silver_mask)) / total
        b_r = float(np.count_nonzero(bronze_mask)) / total

        if g_r >= 0.015 and (hp_ratio >= 0.008 or g_r >= 0.035):
            return 3
        if s_r >= 0.025 and hp_ratio >= 0.008:
            return 2
        if b_r >= 0.012 and hp_ratio >= 0.008:
            return 1
        if hp_ratio >= 0.012:
            return 1
        return 0

    # -------------------------------------------------------------- 1. Quét kho trang bị (10 ô)
    def scan_items_bench(self, bgr: "np.ndarray") -> List[str]:
        if not self.bank.items:
            return []
        h, w = bgr.shape[:2]
        # Kích thước chuẩn 1 ô đồ ~ 2.4%..3.4% chiều cao màn hình
        box_r = max(14, int(h * 0.024))
        sizes = tuple(sorted({max(12, int(h * s)) for s in (0.024, 0.030, 0.036)}))
        thresh = float(self.cfg.get("vision_item_threshold", 0.66))

        found: List[str] = []
        for idx in range(10):
            ix, iy = self.coords.item_px(idx)
            roi = _crop_bgr(bgr, ix - box_r, iy - box_r, ix + box_r, iy + box_r)
            m = self.match_roi(roi, self.bank.items, target_sizes=sizes, threshold=thresh, hist_weight=0.25)
            if m:
                found.append(self.meta.normalize_name(m[0]))
        return found

    # -------------------------------------------------------------- 2. Quét đồ đang gắn trên 1 tướng (tối đa 3 món)
    def scan_unit_items(self, bgr: "np.ndarray", cx: int, cy: int) -> List[str]:
        if not self.bank.items:
            return []
        h, w = bgr.shape[:2]
        strip_w = max(24, int(w * 0.038))
        strip_h = max(16, int(h * 0.028))
        # Dải 3 ô đồ nhỏ nằm ngay phía trên thanh máu
        y_center = cy - int(h * 0.072)
        sizes = tuple(sorted({max(10, int(h * s)) for s in (0.015, 0.019, 0.023)}))
        thresh = float(self.cfg.get("vision_equipped_item_threshold", 0.68))

        equipped: List[str] = []
        step = max(10, (strip_w * 2) // 3)
        for slot_i in range(3):
            sx1 = (cx - strip_w) + slot_i * step
            roi = _crop_bgr(bgr, sx1, y_center - strip_h // 2, sx1 + step + 4, y_center + strip_h // 2)
            m = self.match_roi(roi, self.bank.items, target_sizes=sizes, threshold=thresh, hist_weight=0.25)
            if m:
                equipped.append(self.meta.normalize_name(m[0]))
        return equipped

    # -------------------------------------------------------------- 3. Quét chân dung 5 ô Shop (hỗ trợ OCR)
    def scan_shop_portraits(self, bgr: "np.ndarray") -> List[ShopSlot]:
        if not self.bank.champions:
            return []
        h, w = bgr.shape[:2]
        # Vùng ảnh chân dung thẻ shop nằm phía trên dòng tên chữ
        half_w = max(26, int(w * 0.048))
        top_off = max(24, int(h * 0.062))
        bot_off = max(8, int(h * 0.018))
        sizes = tuple(sorted({max(16, int(h * s)) for s in (0.050, 0.064, 0.078)}))
        thresh = float(self.cfg.get("vision_shop_threshold", 0.62))

        slots: List[ShopSlot] = []
        for idx in range(5):
            sx, sy = self.coords.shop_px(idx)
            roi = _crop_bgr(bgr, sx - half_w, sy - top_off, sx + half_w, sy + bot_off)
            m = self.match_roi(roi, self.bank.champions, target_sizes=sizes, threshold=thresh, hist_weight=0.22)
            if m:
                nm = self.meta.normalize_name(m[0])
                slots.append(ShopSlot(slot=idx, name=nm, cost=self.meta.unit_cost(nm)))
        return slots

    # -------------------------------------------------------------- 4. Quét 9 ô Hàng chờ (Bench)
    def scan_bench(self, bgr: "np.ndarray") -> List[UnitState]:
        if not self.bank.champions:
            return []
        h, w = bgr.shape[:2]
        half_w = max(24, int(w * 0.032))
        half_h = max(24, int(h * 0.052))
        sizes = tuple(sorted({max(16, int(h * s)) for s in (0.040, 0.052, 0.066)}))
        thresh = float(self.cfg.get("vision_champ_threshold", 0.58))

        units: List[UnitState] = []
        for slot_i in range(9):
            bx, by = self.coords.bench_px(slot_i)
            roi = _crop_bgr(bgr, bx - half_w, by - half_h, bx + half_w, by + half_h)
            m = self.match_roi(roi, self.bank.champions, target_sizes=sizes, threshold=thresh, hist_weight=0.25)
            if m:
                nm = self.meta.normalize_name(m[0])
                stars = self.detect_star_level(bgr, bx, by, half_w * 2, half_h * 2) or 1
                items = self.scan_unit_items(bgr, bx, by)
                units.append(UnitState(
                    name=nm,
                    stars=stars,
                    cost=self.meta.unit_cost(nm),
                    items=items,
                    slot=slot_i,
                ))
        return units

    # -------------------------------------------------------------- 5. Quét bàn đấu 4x7 (Board)
    def scan_board(self, bgr: "np.ndarray", max_units: int = 10) -> List[UnitState]:
        if not self.bank.champions:
            return []
        h, w = bgr.shape[:2]
        half_w = max(26, int(w * 0.035))
        half_h = max(26, int(h * 0.058))
        sizes = tuple(sorted({max(16, int(h * s)) for s in (0.042, 0.056, 0.070)}))
        thresh = float(self.cfg.get("vision_champ_threshold", 0.58))

        detections: List[Tuple[float, UnitState]] = []
        hp_prefilter = bool(self.cfg.get("vision_board_hp_prefilter", True))
        for r in range(4):
            for c in range(7):
                hx, hy = self.coords.board_px(r, c)
                stars = self.detect_star_level(bgr, hx, hy, half_w * 2, half_h * 2)
                # Lọc nhanh bằng thanh máu/huy hiệu sao: bỏ qua ngay các ô trống để giảm 75% tải CPU!
                if hp_prefilter and stars == 0:
                    continue
                roi = _crop_bgr(bgr, hx - half_w, hy - half_h, hx + half_w, hy + half_h)
                m = self.match_roi(roi, self.bank.champions, target_sizes=sizes, threshold=thresh, hist_weight=0.25)
                if m:
                    nm, conf = m
                    nm = self.meta.normalize_name(nm)
                    stars = stars or 1
                    items = self.scan_unit_items(bgr, hx, hy)
                    detections.append((
                        conf,
                        UnitState(
                            name=nm,
                            stars=stars,
                            cost=self.meta.unit_cost(nm),
                            items=items,
                            slot=r * 7 + c,
                        ),
                    ))

        # Sắp theo độ tin cậy giảm dần, không vượt quá giới hạn ra sân (+1 phòng Tactician's Crown)
        detections.sort(key=lambda x: x[0], reverse=True)
        return [u for _, u in detections[: max(1, max_units + 1)]]

    # -------------------------------------------------------------- 6. Hàm tổng hợp làm giàu GameState từ ảnh chụp
    def enrich_shop_and_items(self, pil_img, state: GameState, bgr: Optional["np.ndarray"] = None) -> GameState:
        """Nhận diện nhanh kho đồ và chân dung 5 ô Shop bằng OpenCV (chạy trước LifecycleDetector để tránh kẹt pha combat)."""
        if not self.is_ready() or pil_img is None:
            return state
        if bgr is None:
            bgr = _pil_to_bgr(pil_img)
        if bgr is None:
            return state
        h, w = bgr.shape[:2]
        self.coords.update_resolution(w, h)

        items_found = self.scan_items_bench(bgr)
        if items_found:
            state.items_bench = items_found

        if state.phase != "augment":
            ocr_slots = {s.slot: s for s in state.shop}
            vis_shop = self.scan_shop_portraits(bgr)
            for vs in vis_shop:
                if vs.slot not in ocr_slots:
                    ocr_slots[vs.slot] = vs
            state.shop = [ocr_slots[k] for k in sorted(ocr_slots.keys())]
        return state

    def enrich_state(
        self,
        pil_img,
        state: GameState,
        prev_state: Optional[GameState] = None,
        include_shop_items: bool = True,
        bgr: Optional["np.ndarray"] = None,
    ) -> GameState:
        """Kết hợp kết quả OpenCV Template Matching vào GameState đã đọc qua OCR."""
        if not self.is_ready() or pil_img is None:
            return state
        if bgr is None:
            bgr = _pil_to_bgr(pil_img)
        if bgr is None:
            return state
        h, w = bgr.shape[:2]
        self.coords.update_resolution(w, h)

        if include_shop_items:
            state = self.enrich_shop_and_items(pil_img, state, bgr=bgr)

        if state.shop and state.phase == "combat":
            state.phase = "planning"

        # 3. Hàng chờ & Bàn đấu (giữ tướng trên sàn nếu combat che khuất, nhưng luôn cập nhật hàng chờ & bàn trống)
        if state.phase in ("planning", "combat"):
            bench_found = self.scan_bench(bgr)
            if bench_found:
                state.bench = bench_found
            board_found = self.scan_board(bgr, max_units=state.max_units)
            if board_found and (state.phase == "planning" or not state.board):
                state.board = board_found

        return state
