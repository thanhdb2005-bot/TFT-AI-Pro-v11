"""Bộ lọc State-Diff Cache & Chống quá tải Quota API (HTTP 429 Exponential Backoff).

- Giúp bot vẫn quét màn hình mỗi 1.5–2s để phản ứng tức thì, nhưng KHÔNG gọi lại Gemini nếu trạng thái bàn đấu không đổi.
- Khi gặp HTTP 429 (chạm giới hạn tốc độ Free Tier), tự động giãn nhịp 15s -> 30s -> 60s và chạy dự phòng Tactical Engine.
"""

import hashlib
import json
import time
from typing import Any, Dict

from .models import GameState


def compute_state_fingerprint(state: GameState) -> str:
    """Tạo dấu vân tay chuẩn hóa cho trạng thái thực sự ảnh hưởng quyết định chiến thuật."""
    payload = {
        "stage": state.stage,
        "phase": state.phase,
        "level": state.level,
        "gold": state.gold,
        "hp": state.hp,
        "max_units": state.max_units,
        "board": sorted((u.name, u.stars, tuple(sorted(u.items)), u.slot) for u in state.board),
        "bench": sorted((u.name, u.stars, tuple(sorted(u.items))) for u in state.bench),
        "items_bench": sorted(state.items_bench),
        "shop": [(s.slot, s.name, s.purchased) for s in state.shop],
        "traits": sorted(state.traits.items()),
        "augs_chosen": sorted(state.augments_chosen),
        "aug_choices": [(a.index, a.name) for a in state.augment_choices],
        "aug_rerolled": sorted(state.augment_rerolled_slots),
        "contested": sorted(state.contested_units.items()),
        "enemy_side": state.enemy_carry_side,
        "encounter": (state.encounter_text or "").strip().lower()[:60],
        "pinned": (state.pinned_comp or "").strip().lower(),
        "special_hexes": [list(x) for x in (state.special_hexes or [])],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def compute_screenshot_hud_hash(screenshot) -> str:
    """Tạo chữ ký thị giác thô cho vùng Stage trên đỉnh & thanh Shop/Vàng ở đáy màn hình để tránh kẹt State-Diff Cache."""
    if screenshot is None or not hasattr(screenshot, "crop") or not hasattr(screenshot, "size"):
        return ""
    try:
        w, h = screenshot.size
        if w < 64 or h < 64:
            return ""
        top_box = (int(w * 0.40), 0, int(w * 0.56), max(1, int(h * 0.06)))
        bot_box = (int(w * 0.14), int(h * 0.81), int(w * 0.78), max(int(h * 0.81) + 1, int(h * 0.99)))
        top_s = screenshot.crop(top_box).convert("L").resize((12, 3))
        bot_s = screenshot.crop(bot_box).convert("L").resize((24, 5))
        q_top = bytes(b // 32 for b in top_s.tobytes())
        q_bot = bytes(b // 32 for b in bot_s.tobytes())
        return hashlib.sha1(q_top + q_bot).hexdigest()[:12]
    except Exception:
        return ""


class QuotaGuard:
    """Quản lý đếm request, cache tiết kiệm quota và giãn nhịp khi gặp HTTP 429."""

    def __init__(self, base_backoff_sec: float = 15.0, max_backoff_sec: float = 90.0):
        self.base_backoff_sec = float(base_backoff_sec)
        self.max_backoff_sec = float(max_backoff_sec)
        self._cur_backoff: float = self.base_backoff_sec
        self._cooldown_until: float = 0.0

        self.api_calls: int = 0
        self.cache_hits: int = 0
        self.rate_limit_hits: int = 0

    def is_cooling_down(self) -> bool:
        return time.monotonic() < self._cooldown_until

    def cooldown_remaining(self) -> float:
        return max(0.0, self._cooldown_until - time.monotonic())

    def record_api_call(self) -> None:
        self.api_calls += 1

    def record_success(self) -> None:
        self._cur_backoff = self.base_backoff_sec
        self._cooldown_until = 0.0

    def record_rate_limit(self) -> float:
        """Kích hoạt giãn nhịp khi gặp HTTP 429 và trả về số giây tạm nghỉ."""
        self.rate_limit_hits += 1
        wait = self._cur_backoff
        self._cooldown_until = time.monotonic() + wait
        self._cur_backoff = min(self.max_backoff_sec, self._cur_backoff * 2.0)
        return wait

    def record_cache_hit(self) -> None:
        self.cache_hits += 1

    def stats(self) -> Dict[str, Any]:
        return {
            "api_calls": self.api_calls,
            "cache_hits": self.cache_hits,
            "rate_limit_hits": self.rate_limit_hits,
            "cooldown_sec": round(self.cooldown_remaining(), 1),
        }
