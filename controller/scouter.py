"""Trợ lý Scout đối thủ 100% Vanguard-Safe (Passive Capture):
- Khi `vanguard_safe_mode=True` (mặc định trên Windows): TUYỆT ĐỐI KHÔNG tự bấm phím 1/3/Space vào game!
  Người chơi tự bấm sang xem sân đối thủ rồi nhấn F5 (hoặc nút trên HUD) -> app chỉ chụp 1 ảnh thụ động gửi Vision-LLM đọc tranh bài & góc carry địch.
- Chỉ gửi phím 1/3/Space khi tắt vanguard_safe_mode (mô phỏng dry-run / môi trường test).
"""

import time
from typing import Any, Callable, Dict, List

from core.llm_client import LLMClient
from core.models import GameState

SCOUT_PROMPT = (
    "Đây là ảnh chụp nhanh bàn đấu của một đối thủ khi đi scout trong TFT. "
    "Hãy nhận diện nhanh: (1) Các tướng carry 3-4-5 vàng nổi bật trên bàn/hàng chờ đối thủ, "
    "(2) Carry chính của đối thủ đang đứng bên trái ('left') hay bên phải ('right') bàn đấu. "
    'Chỉ trả về 1 object JSON gọn: {"enemy_units": ["tên tướng"], "enemy_carry_side": "left|right|unknown", "notes": "1 câu ngắn"}.'
)


class OpponentScouter:
    def __init__(
        self,
        capture,
        driver,
        llm: LLMClient,
        config: Dict[str, Any],
        log: Callable[[str], None] = print,
    ):
        self.capture = capture
        self.driver = driver
        self.llm = llm
        self.cfg = config
        self.log = log
        self._scouted_stages: set = set()

    def should_auto_scout(self, state: GameState) -> bool:
        # Vanguard-Safe: KHÔNG BAO GIỜ tự động bấm phím 1/3 sang nhà địch
        if self.cfg.get("vanguard_safe_mode", True):
            return False
        if not self.cfg.get("enable_auto_scout", False):
            return False
        if self.cfg.get("platform") != "windows":
            return False
        if state.phase != "planning":
            return False
        targets = set(self.cfg.get("auto_scout_stages") or ["3-1", "4-1", "4-5"])
        return state.stage in targets and state.stage not in self._scouted_stages

    def reset(self) -> None:
        self._scouted_stages.clear()

    def scout_now(self, state: GameState, num_boards: int = 2) -> Dict[str, Any]:
        """Scout thụ động (chỉ chụp màn hình đang xem khi Vanguard-Safe) hoặc đa bàn trong chế độ dry-run."""
        contested_counts: Dict[str, int] = {}
        side_votes: Dict[str, int] = {"left": 0, "right": 0}
        notes: List[str] = []
        shots_taken = 0

        passive_mode = bool(self.cfg.get("vanguard_safe_mode", True))

        if passive_mode:
            # 100% Vanguard-Safe: KHÔNG gửi bất kỳ phím nào — chỉ chụp màn hình đối thủ mà người chơi đang tự xem!
            shot = self.capture.grab()
            if shot is not None:
                shots_taken = 1
                if self.llm.is_enabled():
                    _, obj, info = self.llm.query(SCOUT_PROMPT, tier="fast", screenshot=shot)
                    if info.get("ok") and isinstance(obj, dict):
                        for u in (obj.get("enemy_units") or []):
                            nm = str(u).strip()
                            if nm:
                                contested_counts[nm] = contested_counts.get(nm, 0) + 1
                        side = str(obj.get("enemy_carry_side") or "").strip().lower()
                        if side in side_votes:
                            side_votes[side] += 1
                        if obj.get("notes"):
                            notes.append(str(obj["notes"]).strip())
        else:
            self._scouted_stages.add(state.stage)
            keys = ["1", "3", "2"][: max(1, min(3, int(num_boards)))]
            try:
                for k in keys:
                    self.driver.press_key(k, label=f"Scout nhà đối thủ (phím {k})")
                    time.sleep(0.28)
                    shot = self.capture.grab()
                    if shot is None:
                        continue
                    shots_taken += 1
                    if self.llm.is_enabled():
                        _, obj, info = self.llm.query(SCOUT_PROMPT, tier="fast", screenshot=shot)
                        if info.get("ok") and isinstance(obj, dict):
                            for u in (obj.get("enemy_units") or []):
                                nm = str(u).strip()
                                if nm:
                                    contested_counts[nm] = contested_counts.get(nm, 0) + 1
                            side = str(obj.get("enemy_carry_side") or "").strip().lower()
                            if side in side_votes:
                                side_votes[side] += 1
                            if obj.get("notes"):
                                notes.append(str(obj["notes"]).strip())
            finally:
                self.driver.press_key("space", label="Quay về sân mình sau Scout")

        enemy_side = "unknown"
        if side_votes["left"] > side_votes["right"]:
            enemy_side = "left"
        elif side_votes["right"] > side_votes["left"]:
            enemy_side = "right"

        if contested_counts:
            for k_u, v_c in contested_counts.items():
                state.contested_units[k_u] = state.contested_units.get(k_u, 0) + v_c
        if enemy_side != "unknown":
            state.enemy_carry_side = enemy_side

        summary = {
            "ok": True,
            "passive": passive_mode,
            "stage": state.stage,
            "shots": shots_taken,
            "contested_units": contested_counts,
            "enemy_carry_side": enemy_side,
            "notes": " | ".join(notes[:3]) or (
                f"Đã chụp phân tích thụ động {shots_taken} sân đối thủ (Vanguard-Safe)."
                if passive_mode else f"Đã scout {shots_taken} nhà đối thủ."
            ),
        }
        self.log(f"[Scout {'Thụ động' if passive_mode else 'Tự động'}] Vòng {state.stage}: {summary['notes']} | Tranh bài: {contested_counts} | Carry địch: {enemy_side}")
        return summary
