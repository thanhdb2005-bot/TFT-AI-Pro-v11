"""Theo dõi vòng xoay đối thủ (Matchmaking Tracker) chuẩn luật TFT + Ghi chú Scout từng nhà.

Luật loại trừ đối thủ vừa gặp:
- Còn 8 người (7 địch): loại 4 nhà gặp gần nhất -> khoanh gọn đúng 3 đối thủ có khả năng chạm trán vòng tới.
- Còn 7 người (6 địch): loại 3 nhà gặp gần nhất -> còn 3 đối thủ.
- Còn 6 người (5 địch): loại 2 nhà gặp gần nhất -> còn 3 đối thủ.
- Còn 5 người (4 địch): loại 1 nhà gặp gần nhất -> còn 3 đối thủ.
- Còn ≤ 4 người (≤ 3 địch): tự mở lại toàn bộ đối thủ còn sống.
- Tự động reset danh sách loại trừ mỗi khi có 1 người chơi bị loại (đúng cơ chế TFT).
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


VALID_SCOUT_TAGS = ("backline_jumper", "aoe_cc", "corner_beam", "frontline_heavy", "strongest")


@dataclass
class OpponentInfo:
    name: str
    alive: bool = True
    last_fought_round: int = -1
    carry_side: str = "unknown"        # left | right | unknown
    tags: List[str] = field(default_factory=list)
    key_units: List[str] = field(default_factory=list)
    est_strength: Optional[float] = None
    notes: str = ""

    def to_dict(self, current_round: int, is_possible: bool) -> Dict[str, Any]:
        gap = (current_round - self.last_fought_round) if self.last_fought_round >= 0 else None
        return {
            "name": self.name,
            "alive": self.alive,
            "possible_next": is_possible,
            "rounds_since": gap,
            "carry_side": self.carry_side,
            "tags": list(self.tags),
            "key_units": list(self.key_units),
            "est_strength": self.est_strength,
            "notes": self.notes,
        }


class MatchmakingTracker:
    def __init__(self, opponent_names: Optional[List[str]] = None):
        self.opponents: Dict[str, OpponentInfo] = {}
        self.recent_queue: List[str] = []
        self.round_counter: int = 0
        self.reset(opponent_names)

    def reset(self, opponent_names: Optional[List[str]] = None) -> None:
        names = [n.strip() for n in (opponent_names or [f"Nhà {i}" for i in range(1, 8)]) if n and n.strip()]
        self.opponents = {nm: OpponentInfo(name=nm) for nm in names[:7]}
        self.recent_queue = []
        self.round_counter = 0

    def rename_opponent(self, old_name: str, new_name: str) -> bool:
        nn = (new_name or "").strip()
        if old_name not in self.opponents or not nn or nn in self.opponents:
            return False
        info = self.opponents.pop(old_name)
        info.name = nn
        self.opponents[nn] = info
        self.recent_queue = [nn if x == old_name else x for x in self.recent_queue]
        return True

    def alive_opponents(self) -> List[OpponentInfo]:
        return [o for o in self.opponents.values() if o.alive]

    def exclusion_window(self) -> int:
        total_players = len(self.alive_opponents()) + 1  # +1 là bản thân người chơi
        return max(0, min(4, total_players - 4))

    def record_fight(self, name: str) -> bool:
        nm = (name or "").strip()
        if not nm:
            return False
        if nm not in self.opponents:
            if len(self.opponents) >= 7:
                # Tự thay một slot mặc định "Nhà X" chưa đánh
                placeholder = next((k for k, v in self.opponents.items() if k.startswith("Nhà ") and v.last_fought_round < 0), None)
                if placeholder:
                    self.rename_opponent(placeholder, nm)
                else:
                    return False
            else:
                self.opponents[nm] = OpponentInfo(name=nm)
        if not self.opponents[nm].alive:
            return False
        self.round_counter += 1
        self.opponents[nm].last_fought_round = self.round_counter
        self.recent_queue = [x for x in self.recent_queue if x != nm]
        self.recent_queue.append(nm)
        win = self.exclusion_window()
        if win == 0:
            self.recent_queue.clear()
        else:
            self.recent_queue = self.recent_queue[-win:]
        return True

    def eliminate(self, name: str) -> bool:
        if name not in self.opponents:
            return False
        self.opponents[name].alive = False
        # Luật TFT: mỗi khi có người bị loại, vòng xoay đối thủ được reset hoàn toàn
        self.recent_queue.clear()
        return True

    def update_scout(
        self,
        name: str,
        carry_side: Optional[str] = None,
        tags: Optional[List[str]] = None,
        key_units: Optional[List[str]] = None,
        est_strength: Optional[float] = None,
        notes: Optional[str] = None,
    ) -> bool:
        if name not in self.opponents:
            return False
        op = self.opponents[name]
        if carry_side in ("left", "right", "unknown"):
            op.carry_side = carry_side
        if tags is not None:
            op.tags = [t for t in tags if t in VALID_SCOUT_TAGS]
        if key_units is not None:
            op.key_units = [str(u).strip() for u in key_units if str(u).strip()][:8]
        if est_strength is not None:
            op.est_strength = float(est_strength)
        if notes is not None:
            op.notes = str(notes).strip()[:120]
        return True

    def possible_next(self) -> List[OpponentInfo]:
        alive = self.alive_opponents()
        win = self.exclusion_window()
        excluded = set(self.recent_queue[-win:]) if win > 0 else set()
        candidates = [o for o in alive if o.name not in excluded]
        if not candidates:
            candidates = list(alive)
        candidates.sort(key=lambda o: o.last_fought_round)
        return candidates

    def aggregate_counter_hints(self) -> Dict[str, Any]:
        """Tổng hợp hướng Carry địch & mối đe dọa từ đúng nhóm đối thủ có khả năng gặp vòng tới."""
        nxt = self.possible_next()
        left_cnt = sum(1 for o in nxt if o.carry_side == "left")
        right_cnt = sum(1 for o in nxt if o.carry_side == "right")
        dominant_side = "left" if left_cnt > right_cnt else ("right" if right_cnt > left_cnt else "unknown")

        tag_counts: Dict[str, int] = {}
        for o in nxt:
            for t in o.tags:
                tag_counts[t] = tag_counts.get(t, 0) + 1

        tips: List[str] = []
        if tag_counts.get("backline_jumper"):
            tips.append("Đối thủ sắp gặp có tướng nhảy tuyến sau: đặt 1 tướng phụ kẹp sát góc bảo vệ Carry.")
        if tag_counts.get("aoe_cc"):
            tips.append("Đối thủ sắp gặp có khống chế diện rộng (AoE CC): tách hàng trước/hàng sau cách nhau 1–2 ô.")
        if tag_counts.get("corner_beam"):
            tips.append("Đối thủ sắp gặp có tia xuyên góc: đặt tướng mồi rẻ tiền ngoài cùng góc, dịch Carry vào 1 ô.")
        if dominant_side in ("left", "right"):
            opp = "trái" if dominant_side == "right" else "phải"
            same = "phải" if dominant_side == "right" else "trái"
            tips.append(f"Carry nhóm nhà sắp gặp chủ yếu bên {same}: kéo Tank chính thẳng mặt bên {same}, cân nhắc đảo Carry sang góc {opp}.")

        contested_est: Dict[str, int] = {}
        for o in self.alive_opponents():
            for u in set(o.key_units):
                contested_est[u] = contested_est.get(u, 0) + 1

        return {
            "possible_names": [o.name for o in nxt],
            "dominant_carry_side": dominant_side,
            "tags": tag_counts,
            "tips": tips,
            "contested_from_tracker": contested_est,
        }

    def snapshot(self) -> Dict[str, Any]:
        poss_set = {o.name for o in self.possible_next()}
        all_rows = [o.to_dict(self.round_counter, o.name in poss_set) for o in self.opponents.values()]
        hints = self.aggregate_counter_hints()
        return {
            "alive_total": len(self.alive_opponents()) + 1,
            "round_counter": self.round_counter,
            "excluded_recent": list(self.recent_queue),
            "possible_next": [r for r in all_rows if r["possible_next"]],
            "opponents": all_rows,
            "counter_tips": hints["tips"],
            "dominant_carry_side": hints["dominant_carry_side"],
        }
