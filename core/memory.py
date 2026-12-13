"""Bộ nhớ chiến thuật xuyên suốt ván đấu — khắc phục hoàn toàn điểm yếu 'quên bài / đổi carry lung tung' của LLM nhỏ."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from .models import GameState, RoundPlan


@dataclass
class MatchMemory:
    locked_comp: str = ""
    locked_carry: str = ""
    locked_tank: str = ""
    lock_confidence: float = 0.0
    lock_stage: str = ""
    protected_units: List[str] = field(default_factory=list)
    bought_recent: Dict[str, str] = field(default_factory=dict)  # {unit_name: stage}
    hp_history: List[int] = field(default_factory=list)
    gold_history: List[int] = field(default_factory=list)
    round_logs: List[Dict] = field(default_factory=list)
    last_stage: str = ""

    def reset_for_new_game(self) -> None:
        self.locked_comp = ""
        self.locked_carry = ""
        self.locked_tank = ""
        self.lock_confidence = 0.0
        self.lock_stage = ""
        self.protected_units.clear()
        self.bought_recent.clear()
        self.hp_history.clear()
        self.gold_history.clear()
        self.round_logs.clear()
        self.last_stage = ""

    def detect_new_game(self, state: GameState) -> bool:
        """Tự động phát hiện ván mới (stage quay về 1-x/2-1 hoặc máu tăng vọt về 100)."""
        if not self.last_stage:
            return False
        if state.stage_num <= 2 and self.hp_history and state.hp >= 95 and self.hp_history[-1] < 80:
            self.reset_for_new_game()
            return True
        if state.stage.startswith("1-") and not self.last_stage.startswith("1-"):
            self.reset_for_new_game()
            return True
        return False

    def hp_loss_last_2(self) -> int:
        if len(self.hp_history) < 2:
            return 0
        return max(0, self.hp_history[-2] - self.hp_history[-1])

    def should_keep_lock(self, state: GameState, contested_count: int, pivot_threshold: int = 2) -> bool:
        """Giữ khóa đội hình sau vòng 3-2 trừ khi bị tranh quá nặng (>= pivot_threshold) và carry chưa lên 2★."""
        if not self.locked_comp:
            return False
        carry_2star = any(
            u.name.lower() == self.locked_carry.lower() and u.stars >= 2
            for u in state.all_units()
        )
        if carry_2star:
            return True
        if contested_count >= pivot_threshold and state.stage_num <= 4 and state.round_num <= 2:
            return False  # cho phép xoay bài ở đầu stage 4 nếu bị tranh nặng
        return state.stage_num >= 3 and self.lock_confidence >= 0.45

    def update(self, state: GameState, plan: RoundPlan, top_score: float = 0.0) -> None:
        self.detect_new_game(state)
        self.last_stage = state.stage
        self.hp_history.append(state.hp)
        self.gold_history.append(state.gold)

        if plan.target_comp:
            if not self.locked_comp and (state.stage_num >= 3 or top_score >= 55.0):
                self.locked_comp = plan.target_comp
                self.locked_carry = plan.carry
                self.lock_confidence = min(1.0, max(0.5, top_score / 100.0))
                self.lock_stage = state.stage
            elif self.locked_comp == plan.target_comp:
                self.lock_confidence = min(1.0, self.lock_confidence + 0.1)
                if plan.carry:
                    self.locked_carry = plan.carry
            elif not self.should_keep_lock(state, state.contested_units.get(self.locked_carry, 0)):
                # Xoay bài chủ động
                self.locked_comp = plan.target_comp
                self.locked_carry = plan.carry
                self.lock_confidence = 0.55
                self.lock_stage = state.stage

        for u in plan.buy:
            self.bought_recent[u] = state.stage

        # Bảo vệ carry + tướng cầm đồ hoàn chỉnh + tướng 2★/3★ thuộc khung bài
        prot = set()
        if self.locked_carry:
            prot.add(self.locked_carry)
        if self.locked_tank:
            prot.add(self.locked_tank)
        for u in state.all_units():
            if u.stars >= 2 or len(u.items) >= 1:
                prot.add(u.name)
        self.protected_units = sorted(prot)

        self.round_logs.append({
            "stage": state.stage,
            "hp": state.hp,
            "gold": state.gold,
            "level": state.level,
            "comp": plan.target_comp,
            "action": plan.action,
            "carry": plan.carry,
        })
        if len(self.round_logs) > 40:
            self.round_logs = self.round_logs[-40:]

    def summary_for_prompt(self) -> str:
        if not self.locked_comp:
            return "Bộ nhớ ván: Chưa khóa đội hình (còn mở xoay bài linh hoạt)."
        loss = self.hp_loss_last_2()
        return (
            f"Bộ nhớ ván: Đang khóa bài '{self.locked_comp}' (từ vòng {self.lock_stage}, độ tin cậy {int(self.lock_confidence*100)}%), "
            f"Carry khóa: {self.locked_carry or 'chưa rõ'}, Tướng cần giữ: {', '.join(self.protected_units[:6])}. "
            + (f"Vòng trước mất {loss} máu." if loss > 0 else "")
        )
