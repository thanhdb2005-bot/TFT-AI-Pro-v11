"""Bộ định tuyến bộ não 2 tốc độ (Fast + Smart Vision Router) + Chế độ Tăng tốc Roll-Down (<30ms).

- Fast Roll-Down Mode (100% Vanguard-Safe, không hook bàn phím): quan sát vàng giảm liên tiếp 2–12 vàng trong < 2.2s
  -> tạm dừng gọi LLM/Vision để tô màu 4 cấp Shop + bể tướng dưới 30ms; tự mở lại LLM sau khi vàng ổn định > 3.0s.
"""

import time
from typing import Any, Dict, List, Optional, Tuple

from .memory import MatchMemory
from .models import GameState, RoundPlan


class BrainRouter:
    def __init__(self, config: Dict[str, Any]):
        self.cfg = config
        self._prev_gold: Optional[int] = None
        self._prev_gold_stage: str = ""
        self._prev_gold_ts: float = 0.0
        self._rapid_drop_streak: int = 0
        self._rolldown_until: float = 0.0

    def observe_gold(self, state: GameState, now: Optional[float] = None) -> bool:
        """Phát hiện thụ động nhịp bấm D xả tiền nhanh từ biến thiên state.gold."""
        if not self.cfg.get("enable_fast_rolldown", True) or state.phase != "planning":
            return False
        ts = time.monotonic() if now is None else float(now)
        if self._prev_gold is not None and state.stage == self._prev_gold_stage:
            drop = self._prev_gold - state.gold
            dt = ts - self._prev_gold_ts
            if 2 <= drop <= 14 and 0.0 <= dt <= 2.3:
                self._rapid_drop_streak += 1
                if self._rapid_drop_streak >= 2:
                    self._rolldown_until = ts + 3.0
            elif dt > 3.0:
                self._rapid_drop_streak = 0
        else:
            self._rapid_drop_streak = 0
        if self._prev_gold != state.gold or self._prev_gold_stage != state.stage:
            self._prev_gold = state.gold
            self._prev_gold_stage = state.stage
            self._prev_gold_ts = ts
        return ts < self._rolldown_until

    def is_fast_rolldown(self, now: Optional[float] = None) -> bool:
        ts = time.monotonic() if now is None else float(now)
        return bool(self.cfg.get("enable_fast_rolldown", True) and ts < self._rolldown_until)

    def reset_rolldown(self) -> None:
        self._prev_gold = None
        self._rapid_drop_streak = 0
        self._rolldown_until = 0.0

    def select_route(
        self,
        state: GameState,
        memory: MatchMemory,
        tactical_plan: RoundPlan,
        has_screenshot: bool = False,
        force_smart: bool = False,
    ) -> Tuple[str, bool, str]:
        if not force_smart and self.is_fast_rolldown():
            return "tactical", False, "Fast Roll-Down Mode (<30ms): đang xả vàng nhanh, tạm dừng LLM"

        if not self.cfg.get("use_llm_when_available", True) or self.cfg.get("llm_backend") == "disabled":
            return "tactical", False, "Chế độ Tactical Engine thuần"

        backend = str(self.cfg.get("llm_backend") or "")
        key_shared = (self.cfg.get("llm_api_key") or "").strip()
        key_fast = (self.cfg.get("llm_fast_api_key") or key_shared).strip()
        key_smart = (self.cfg.get("llm_smart_api_key") or key_shared).strip()
        is_cloud = (
            backend in ("gemini_openai", "openrouter", "openai")
            or "googleapis.com" in str(self.cfg.get("llm_base_url", ""))
            or "openrouter.ai" in str(self.cfg.get("llm_base_url", ""))
        )
        if is_cloud and not key_fast and not key_smart:
            return "tactical", False, "Chưa nhập API Key -> chạy dự phòng Tactical Engine (<5ms)"

        vision_allowed = bool(self.cfg.get("enable_vision_llm", True) and has_screenshot)

        if not self.cfg.get("dual_speed_routing", True):
            return "smart", vision_allowed, "Chế độ Smart cố định"

        reasons: List[str] = []
        if force_smart:
            reasons.append("Yêu cầu Phân tích sâu thủ công")
        if state.phase == "augment" or bool(state.augment_choices):
            reasons.append(f"Vòng chọn Lõi công nghệ ({state.stage})")

        smart_stages = set(self.cfg.get("smart_stages") or ["2-1", "3-2", "4-1", "4-2", "4-5", "5-1"])
        if state.stage in smart_stages:
            reasons.append(f"Mốc xoay/chốt bài quan trọng ({state.stage})")

        hp_thresh = int(self.cfg.get("smart_hp_threshold", 35))
        if state.hp <= hp_thresh and state.stage_num >= 3:
            reasons.append(f"Máu nguy hiểm ({state.hp} <= {hp_thresh} HP)")

        hp_drop_trig = int(self.cfg.get("smart_hp_drop_trigger", 14))
        if memory.hp_loss_last_2() >= hp_drop_trig:
            reasons.append(f"Vừa mất nhiều máu (-{memory.hp_loss_last_2()} HP)")

        pivot_thresh = int(self.cfg.get("contested_pivot_threshold", 2))
        top_contested = tactical_plan.pivot_options[0]["contested"] if tactical_plan.pivot_options else 0
        if top_contested >= pivot_thresh:
            reasons.append(f"Carry bị tranh nặng ({top_contested} nhà) -> cần tính xoay bài")

        if vision_allowed and state.stage_num >= 2 and len(state.board) == 0:
            reasons.append("OCR/OpenCV chưa thấy tướng trên sàn -> dùng Vision soi trực tiếp")

        if reasons:
            return "smart", vision_allowed, "; ".join(reasons)

        use_vis_fast = bool(vision_allowed and self.cfg.get("vision_on_fast", False))
        return "fast", use_vis_fast, f"Vòng thường ({state.stage}) -> dùng Tầng Nhanh tối ưu tốc độ"
