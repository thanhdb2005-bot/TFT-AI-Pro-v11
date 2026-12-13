"""Nhận diện chữ (OCR) đa công cụ (RapidOCR / Tesseract) + chuẩn hóa tên song ngữ Anh-Việt để đọc bàn đấu TFT."""

import difflib
import re
from typing import Dict, List, Optional

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

try:
    from rapidocr_onnxruntime import RapidOCR
except ImportError:  # pragma: no cover
    RapidOCR = None

try:
    import pytesseract
except ImportError:  # pragma: no cover
    pytesseract = None

from core.meta_fetcher import MetaHub
from core.models import AugmentOption, GameState, ShopSlot
from .coords import CoordMapper
from .lifecycle import LifecycleDetector


class OCREngine:
    def __init__(self):
        self._rapid = None
        if RapidOCR is not None:
            try:
                self._rapid = RapidOCR(
                    det_limit_type="max",
                    det_limit_side_len=384,
                    use_cls=False,
                    intra_op_num_threads=2,
                )
            except TypeError:
                try:
                    self._rapid = RapidOCR()
                except Exception:
                    self._rapid = None
            except Exception:
                self._rapid = None

    def read_text(self, pil_img) -> str:
        if pil_img is None:
            return ""
        if self._rapid is not None and np is not None:
            try:
                img_in = pil_img
                if hasattr(img_in, "size") and hasattr(img_in, "resize"):
                    if img_in.height < 46 and img_in.width < 400:
                        img_in = img_in.resize((max(1, img_in.width * 2), max(1, img_in.height * 2)))
                arr = np.array(img_in)
                res, _ = self._rapid(arr)
                if res:
                    return " ".join(str(line[1]) for line in res if len(line) >= 2).strip()
            except Exception:
                pass
        if pytesseract is not None:
            try:
                return pytesseract.image_to_string(pil_img, config="--psm 6").strip()
            except Exception:
                pass
        return ""


class ScreenReader:
    """Chuyển ảnh chụp màn hình TFT thành GameState có cấu trúc rõ ràng."""

    def __init__(self, meta: MetaHub, coords: CoordMapper, config: Optional[Dict] = None, template_matcher=None):
        self.meta = meta
        self.coords = coords
        self.cfg = config or {}
        self.ocr = OCREngine()
        self.lifecycle = LifecycleDetector()
        self.matcher = template_matcher
        if self.matcher is None and self.cfg.get("enable_template_matching", True):
            try:
                from .template_matcher import VisualTemplateMatcher
                self.matcher = VisualTemplateMatcher(meta, coords, config=self.cfg)
            except Exception:
                self.matcher = None
        self._unit_vocab = list(meta.unit_costs.keys())
        self._aug_vocab = list(meta.augments.keys())

    def fuzzy_match(self, raw: str, vocab: List[str], cutoff: float = 0.62) -> str:
        raw_str = raw or ""
        lines = raw_str.splitlines()
        first_line = lines[0] if lines else raw_str
        candidates = [first_line] if first_line == raw_str else [first_line, raw_str]

        low_map = {v.lower(): v for v in vocab}
        compact_map = {re.sub(r"['.\-\s]+", "", v.lower()): v for v in vocab}
        for vi_k, en_v in getattr(self.meta, "vi_to_en", {}).items():
            if en_v in vocab and len(vi_k) >= 3:
                low_map.setdefault(vi_k.lower(), en_v)
                compact_map.setdefault(re.sub(r"['.\-\s]+", "", vi_k.lower()), en_v)

        for cand in candidates:
            text = re.sub(r"[^A-Za-z0-9'\-\sÀ-ỹ]", " ", cand).strip()
            if not text:
                continue
            norm = self.meta.normalize_name(text)
            if norm in vocab:
                return norm
            t_low = text.lower()
            t_compact = re.sub(r"['.\-\s]+", "", t_low)
            if t_compact in compact_map:
                return compact_map[t_compact]
            # Khớp trực tiếp chuỗi con
            for k, v in low_map.items():
                if len(k) >= 3 and k in t_low:
                    return v
            # Khớp mờ sửa lỗi OCR (vd "Ekk0" -> "Ekko", "Qiyanna" -> "Qiyana")
            matches = difflib.get_close_matches(t_low, list(low_map.keys()), n=1, cutoff=cutoff)
            if matches:
                return low_map[matches[0]]
            c_matches = difflib.get_close_matches(t_compact, list(compact_map.keys()), n=1, cutoff=cutoff)
            if c_matches:
                return compact_map[c_matches[0]]
        return ""

    def _parse_int(self, text: str, default: int, lo: int = 0, hi: int = 999) -> int:
        nums = re.findall(r"\d+", text or "")
        for n in nums:
            v = int(n)
            if lo <= v <= hi:
                return v
        return default

    def _parse_stage(self, text: str, default: str = "2-1") -> str:
        m = re.search(r"([1-7])\s*[-–—:\.]\s*([1-7])", text or "")
        if m:
            return f"{m.group(1)}-{m.group(2)}"
        return default

    def parse_traits_text(self, text: str) -> Dict[str, int]:
        """Phân tích văn bản OCR bảng Tộc/Hệ bên trái (vd '5 K/DA', 'True Damage 3', '2/4 Bruiser') -> {trait: count}."""
        traits: Dict[str, int] = {}
        if not text:
            return traits
        for raw_chunk in re.split(r"[\r\n|,;]+", text):
            line = re.sub(r"\s+", " ", raw_chunk).strip()
            if not line:
                continue
            m1 = re.match(r"^(\d{1,2})(?:/\d{1,2})?\s+([A-Za-zÀ-ỹ][A-Za-z0-9À-ỹ'/\- ]{1,22})$", line)
            if m1:
                cnt = int(m1.group(1))
                nm = m1.group(2).strip(" -:/")
                if 1 <= cnt <= 12 and len(nm) >= 2:
                    traits[nm] = cnt
                continue
            m2 = re.match(r"^([A-Za-zÀ-ỹ][A-Za-z0-9À-ỹ'/\- ]{1,22})\s+(\d{1,2})(?:/\d{1,2})?$", line)
            if m2:
                nm = m2.group(1).strip(" -:/")
                cnt = int(m2.group(2))
                if 1 <= cnt <= 12 and len(nm) >= 2:
                    traits[nm] = cnt
        return traits

    def _detect_augment_reroll_buttons(self, screenshot) -> bool:
        """Nhận diện 3 nút Roll lõi màu vàng đặc trưng bên dưới 3 thẻ Augment (không cần OCR vẫn nhận ra màn hình chọn Lõi)."""
        if screenshot is None or np is None:
            return False
        try:
            yellow_hits = 0
            for idx in range(1, 4):
                rx, ry = self.coords.augment_reroll_px(idx)
                patch = screenshot.crop((max(0, rx - 35), max(0, ry - 12), min(screenshot.width, rx + 35), min(screenshot.height, ry + 12)))
                arr = np.array(patch, dtype=np.float32)
                if arr.size == 0:
                    continue
                # Nút reroll lõi có màu vàng cam đặc trưng (R cao, G trung bình-cao, B thấp)
                mask = (arr[:, :, 0] > 165) & (arr[:, :, 1] > 125) & (arr[:, :, 2] < 95)
                if float(np.mean(mask)) >= 0.22:
                    yellow_hits += 1
            return yellow_hits >= 2
        except Exception:
            return False

    def read_state(self, screenshot, prev_state: Optional[GameState] = None) -> GameState:
        """Đọc các vùng thông tin chính từ ảnh chụp màn hình game."""
        self._unit_vocab = list(self.meta.unit_costs.keys())
        self._aug_vocab = list(self.meta.augments.keys())

        state = GameState(
            stage=prev_state.stage if prev_state else "2-1",
            level=prev_state.level if prev_state else 4,
            gold=prev_state.gold if prev_state else 10,
            hp=prev_state.hp if prev_state else 100,
            max_units=prev_state.max_units if prev_state else 4,
            board=list(prev_state.board) if prev_state else [],
            bench=list(prev_state.bench) if prev_state else [],
            items_bench=list(prev_state.items_bench) if prev_state else [],
            augments_chosen=list(prev_state.augments_chosen) if prev_state else [],
            augment_rerolled_slots=list(prev_state.augment_rerolled_slots) if (prev_state and prev_state.phase == "augment") else [],
            contested_units=dict(prev_state.contested_units) if prev_state else {},
            traits=dict(prev_state.traits) if prev_state else {},
            encounter_text=prev_state.encounter_text if prev_state else "",
        )
        if screenshot is None or not hasattr(screenshot, "size") or not hasattr(screenshot, "crop"):
            return state

        w, h = screenshot.size
        self.coords.update_resolution(w, h)

        def crop_text(key: str) -> str:
            box = self.coords.box_px(key)
            return self.ocr.read_text(screenshot.crop(box))

        stage_txt = crop_text("stage")
        new_stage = self._parse_stage(stage_txt, state.stage)
        if prev_state and new_stage != prev_state.stage:
            state.augment_rerolled_slots = []
        state.stage = new_stage
        state.gold = self._parse_int(crop_text("gold"), state.gold, 0, 250)
        lvl_txt = crop_text("level")
        state.level = self._parse_int(lvl_txt, state.level, 1, 11)
        state.max_units = state.level
        state.hp = self._parse_int(crop_text("hp"), state.hp, 0, 130)

        # Đọc 5 ô Shop bằng OCR trước, rồi bổ sung ngay bằng OpenCV trước khi phân loại vòng đời
        shop_slots: List[ShopSlot] = []
        for i in range(5):
            stxt = crop_text(f"shop_{i}")
            uname = self.fuzzy_match(stxt, self._unit_vocab, cutoff=0.60)
            if uname:
                shop_slots.append(ShopSlot(slot=i, name=uname, cost=self.meta.unit_cost(uname)))
        state.shop = shop_slots

        matcher_bgr = None
        did_pre_shop = False
        if self.matcher is not None and self.matcher.is_ready() and hasattr(self.matcher, "enrich_shop_and_items"):
            try:
                from .template_matcher import _pil_to_bgr
                matcher_bgr = _pil_to_bgr(screenshot)
                state = self.matcher.enrich_shop_and_items(screenshot, state, bgr=matcher_bgr)
                shop_slots = list(state.shop)
                did_pre_shop = True
            except Exception:
                pass

        # Chỉ OCR 3 thẻ Lõi công nghệ khi phát hiện nút roll lõi vàng HOẶC ở vòng chọn lõi khi shop trống
        aug_opts: List[AugmentOption] = []
        has_aug_ui = self._detect_augment_reroll_buttons(screenshot)
        if has_aug_ui or (not shop_slots and new_stage in ("2-1", "3-2", "4-2")):
            raw_aug_texts: List[str] = []
            for idx in range(3):
                t = crop_text(f"augment_{idx}")
                raw_aug_texts.append(t)
                matched_aug = self.fuzzy_match(t, self._aug_vocab, cutoff=0.58)
                if matched_aug:
                    ainfo = self.meta.augments.get(matched_aug, {})
                    aug_opts.append(AugmentOption(
                        index=idx + 1,
                        name=matched_aug,
                        description=t[:140],
                        tier_overall=str(ainfo.get("tier") or ""),
                        avg_place=ainfo.get("avg_place"),
                    ))

            if len(aug_opts) >= 2 or has_aug_ui:
                if len(aug_opts) < 3:
                    existing_idx = {a.index for a in aug_opts}
                    for idx in range(3):
                        if (idx + 1) not in existing_idx:
                            raw_clean = re.sub(r"\s+", " ", raw_aug_texts[idx]).strip()
                            guess_name = raw_clean.split("  ")[0][:36] if raw_clean else f"Lõi #{idx + 1} (Đọc bằng Vision)"
                            aug_opts.append(AugmentOption(
                                index=idx + 1,
                                name=guess_name,
                                description=raw_clean[:140],
                            ))
                    aug_opts.sort(key=lambda x: x.index)
                state.phase = "augment"
                state.augment_choices = aug_opts
                return state

        # Đọc nhanh vùng trung tâm nếu không thấy shop để nhận diện Accept / Victory / Play Again / Carousel
        center_txt = ""
        if not shop_slots:
            center_txt = self.ocr.read_text(screenshot.crop((int(w * 0.30), int(h * 0.65), int(w * 0.70), int(h * 0.90))))
        state.phase = self.lifecycle.detect(
            screenshot,
            ocr_center_text=center_txt,
            stage=state.stage if stage_txt else "",
            shop_count=len(shop_slots),
            augment_count=len(aug_opts),
            prev_phase=prev_state.phase if prev_state else "planning",
        )

        # Đọc bảng Tộc/Hệ bên trái khi đang ở pha chuẩn bị (Feature 4)
        if state.phase == "planning" and "traits_panel" in self.coords.data.get("ocr_regions", {}):
            tr_txt = crop_text("traits_panel")
            parsed_tr = self.parse_traits_text(tr_txt)
            if parsed_tr:
                state.traits = parsed_tr

        # Đọc banner Opening Encounter ở đầu trận (vòng 1-x / 2-1, 2-2) nếu chưa phát hiện
        if (
            not state.encounter_text
            and state.stage_num <= 2
            and state.round_num <= 2
            and "encounter_banner" in self.coords.data.get("ocr_regions", {})
        ):
            enc_txt = crop_text("encounter_banner")
            if enc_txt:
                state.encounter_text = enc_txt[:160]

        # Kết hợp nhận diện ảnh OpenCV (bàn đấu 4x7, hàng chờ 9 ô, kho trang bị 10 ô, chân dung Shop)
        if self.matcher is not None and self.matcher.is_ready():
            try:
                if did_pre_shop:
                    state = self.matcher.enrich_state(
                        screenshot,
                        state,
                        prev_state=prev_state,
                        include_shop_items=False,
                        bgr=matcher_bgr,
                    )
                else:
                    state = self.matcher.enrich_state(screenshot, state, prev_state=prev_state)
            except Exception:
                pass
        return state
