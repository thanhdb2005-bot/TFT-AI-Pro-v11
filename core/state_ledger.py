"""Sổ Hợp nhất Trạng thái Lai (Hybrid State Ledger):
Kết hợp lớp đọc 2D siêu nhanh (Shop, Kho đồ, Vàng, Cấp, Tộc/Hệ) + hiệu chỉnh bàn đấu 3D từ Vision-LLM (observed_board)
+ tự phát hiện lên sao (3 bản 1★ -> 2★) và giữ nhất quán dữ liệu giữa các vòng.
"""

from collections import Counter
import re
from typing import Any, Dict, List

from .meta_fetcher import MetaHub
from .models import GameState, ShopSlot, UnitState


class StateLedger:
    def __init__(self, meta: MetaHub):
        self.meta = meta
        self.last_reconciled_stage: str = ""
        self.vision_board_updates: int = 0

    def reset(self) -> None:
        self.last_reconciled_stage = ""
        self.vision_board_updates = 0

    def reconcile_vision_patch(self, state: GameState, v_patch: Dict[str, Any]) -> List[str]:
        """Hợp nhất quan sát trực tiếp từ Vision-LLM (`stage`, `gold`, `level`, `hp`, `observed_shop`, `observed_board`, `observed_bench`, `observed_items`) vào GameState."""
        notes: List[str] = []
        if not isinstance(v_patch, dict):
            return notes

        # 0. Hiệu chỉnh thông số HUD cơ bản nếu OCR đọc trượt
        raw_stage = str(v_patch.get("stage") or "").strip()
        if raw_stage and re.match(r"^[1-7]-[1-7]$", raw_stage) and raw_stage != state.stage:
            state.stage = raw_stage
            notes.append(f"StateLedger: Vision cập nhật vòng {raw_stage}.")

        for field_nm, lo, hi in (("level", 1, 11), ("gold", 0, 250), ("hp", 1, 130)):
            if field_nm in v_patch and v_patch[field_nm] is not None:
                try:
                    val = int(v_patch[field_nm])
                    if lo <= val <= hi and val != getattr(state, field_nm):
                        setattr(state, field_nm, val)
                        if field_nm == "level":
                            state.max_units = val
                        notes.append(f"StateLedger: Vision cập nhật {field_nm}={val}.")
                except Exception:
                    pass

        # 0b. Hợp nhất observed_shop nếu OCR/OpenCV chưa đọc được Shop
        obs_shop = v_patch.get("observed_shop")
        if isinstance(obs_shop, list) and obs_shop and not state.shop:
            parsed_shop: List[ShopSlot] = []
            for idx_s, raw_s in enumerate(obs_shop[:5]):
                nm = self.meta.normalize_name(str(raw_s).strip())
                if nm:
                    parsed_shop.append(ShopSlot(slot=idx_s, name=nm, cost=self.meta.unit_cost(nm)))
            if parsed_shop:
                state.shop = parsed_shop
                notes.append(f"StateLedger: Đã bổ sung {len(parsed_shop)} thẻ Shop từ Vision-LLM.")

        # 0c. Hợp nhất observed_bench nếu OCR/OpenCV chưa đọc được Hàng chờ
        obs_bench = v_patch.get("observed_bench")
        if isinstance(obs_bench, list) and obs_bench and not state.bench:
            parsed_bench: List[UnitState] = []
            for idx_b, entry in enumerate(obs_bench[:9]):
                raw_name = ""
                stars = 1
                items: List[str] = []
                if isinstance(entry, str):
                    raw_name = entry.strip()
                elif isinstance(entry, dict):
                    raw_name = str(entry.get("name") or entry.get("unit") or "").strip()
                    try:
                        stars = max(1, min(3, int(entry.get("stars", 1))))
                    except Exception:
                        stars = 1
                    if isinstance(entry.get("items"), list):
                        items = [self.meta.normalize_name(str(x)) for x in entry["items"] if str(x).strip()]
                nm = self.meta.normalize_name(raw_name)
                if nm:
                    parsed_bench.append(UnitState(
                        name=nm,
                        stars=stars,
                        cost=self.meta.unit_cost(nm),
                        items=items,
                        slot=idx_b,
                    ))
            if parsed_bench:
                state.bench = parsed_bench
                notes.append(f"StateLedger: Đã bổ sung {len(parsed_bench)} tướng hàng chờ từ Vision-LLM.")

        # 1. Hợp nhất observed_board (Fix #5: trước đây bị vứt bỏ!)
        obs_board = v_patch.get("observed_board")
        if isinstance(obs_board, list) and obs_board:
            existing_by_name = {self.meta.normalize_name(u.name).lower(): u for u in state.board}
            reconciled: List[UnitState] = []
            seen_added = Counter()

            for entry in obs_board[: max(1, state.max_units + 2)]:
                raw_name = ""
                stars = 1
                items: List[str] = []
                if isinstance(entry, str):
                    raw_name = entry.strip()
                elif isinstance(entry, dict):
                    raw_name = str(entry.get("name") or entry.get("unit") or "").strip()
                    try:
                        stars = max(1, min(3, int(entry.get("stars", 1))))
                    except Exception:
                        stars = 1
                    if isinstance(entry.get("items"), list):
                        items = [self.meta.normalize_name(str(x)) for x in entry["items"] if str(x).strip()]

                if not raw_name:
                    continue
                nm = self.meta.normalize_name(raw_name)
                if not nm:
                    continue
                low = nm.lower()
                # Giữ lại thông tin sao/đồ/slot đã có nếu OpenCV trước đó đã đọc được tướng này
                if low in existing_by_name and seen_added[low] == 0:
                    prev_u = existing_by_name[low]
                    reconciled.append(UnitState(
                        name=nm,
                        stars=max(prev_u.stars, stars),
                        cost=self.meta.unit_cost(nm),
                        items=items or list(prev_u.items),
                        slot=prev_u.slot,
                    ))
                else:
                    reconciled.append(UnitState(
                        name=nm,
                        stars=stars,
                        cost=self.meta.unit_cost(nm),
                        items=items,
                    ))
                seen_added[low] += 1

            if reconciled:
                # Chỉ ghi đè nếu bàn đấu đang rỗng hoặc Vision nhìn thấy nhiều/chi tiết hơn
                if len(state.board) == 0 or len(reconciled) >= len(state.board):
                    state.board = reconciled
                    self.vision_board_updates += 1
                    self.last_reconciled_stage = state.stage
                    notes.append(f"StateLedger: Đã cập nhật {len(reconciled)} tướng trên sàn từ Vision-LLM.")

        # 2. Hợp nhất observed_items khi OpenCV đọc thiếu kho đồ
        obs_items = v_patch.get("observed_items")
        if isinstance(obs_items, list) and obs_items and not state.items_bench:
            cleaned = [self.meta.normalize_name(str(x)) for x in obs_items if str(x).strip()]
            if cleaned:
                state.items_bench = cleaned
                notes.append(f"StateLedger: Đã bổ sung {len(cleaned)} trang bị chờ từ Vision-LLM.")

        return notes

    def consolidate_star_ups(self, state: GameState) -> List[str]:
        """Nếu sổ theo dõi có >= 3 bản 1★ trùng tên (trên sàn + hàng chờ) -> gộp gọn trong bộ nhớ thành 2★."""
        notes: List[str] = []
        counts_1star = Counter(
            self.meta.normalize_name(u.name) for u in state.all_units() if u.stars == 1
        )
        for nm, cnt in counts_1star.items():
            if cnt >= 3:
                upgraded = False
                removed = 0
                new_board: List[UnitState] = []
                for u in state.board:
                    if self.meta.normalize_name(u.name) == nm and u.stars == 1 and not upgraded:
                        u.stars = 2
                        upgraded = True
                        new_board.append(u)
                    elif self.meta.normalize_name(u.name) == nm and u.stars == 1 and removed < 2:
                        removed += 1
                    else:
                        new_board.append(u)
                new_bench: List[UnitState] = []
                for u in state.bench:
                    if self.meta.normalize_name(u.name) == nm and u.stars == 1 and not upgraded:
                        u.stars = 2
                        upgraded = True
                        new_bench.append(u)
                    elif self.meta.normalize_name(u.name) == nm and u.stars == 1 and removed < 2:
                        removed += 1
                    else:
                        new_bench.append(u)
                if upgraded:
                    state.board = new_board
                    state.bench = new_bench
                    notes.append(f"StateLedger: Đã hợp nhất {nm} lên 2★.")
        return notes
