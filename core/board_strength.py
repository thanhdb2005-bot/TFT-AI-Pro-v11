"""Ước lượng sức mạnh bàn đấu, tỷ lệ thắng vòng (%) và khoảng cách trần sức mạnh (Cap Gap)."""

import math
from typing import Any, Dict, Optional

from .meta_fetcher import MetaHub, RADIANT_AND_ARTIFACT_PRIORITY
from .models import CompMeta, GameState

# Mốc sức mạnh tham chiếu trung bình của lobby theo Stage
STAGE_STRENGTH_BENCH: Dict[int, float] = {
    1: 12.0,
    2: 26.0,
    3: 54.0,
    4: 92.0,
    5: 132.0,
    6: 168.0,
    7: 195.0,
}

STAR_MULT = {1: 1.0, 2: 2.85, 3: 7.4}


def compute_board_strength(
    state: GameState,
    meta: MetaHub,
    target_comp: Optional[CompMeta] = None,
    opponent_strength: Optional[float] = None,
) -> Dict[str, Any]:
    unit_score = 0.0
    item_score = 0.0
    base_comp_low = {
        "b.f. sword", "recurve bow", "needlessly large rod", "tear of the goddess",
        "chain vest", "negatron cloak", "giant's belt", "sparring gloves", "spatula", "frying pan",
    }

    for u in state.board:
        cost = u.cost or meta.unit_cost(u.name)
        mult = STAR_MULT.get(max(1, min(3, int(u.stars))), 1.0)
        unit_score += (cost * 2.6 + 1.8) * mult
        for it in (u.items or []):
            nm = meta.normalize_name(it)
            low = nm.lower()
            if nm in RADIANT_AND_ARTIFACT_PRIORITY or low.startswith("radiant ") or "ánh sáng" in low:
                item_score += 12.5
            elif low in base_comp_low:
                item_score += 3.0
            else:
                item_score += 7.5

    trait_score = 0.0
    for tr_nm, cnt in (state.traits or {}).items():
        bps = meta.trait_breakpoints.get(tr_nm) or [2, 4, 6]
        active_tier = sum(1 for b in bps if cnt >= b)
        trait_score += active_tier * 5.5

    combat_aug_score = 0.0
    for aug in (state.augments_chosen or []):
        tags = (meta.augments.get(aug) or {}).get("tags") or []
        if "combat" in tags:
            combat_aug_score += 9.0
        elif "items" in tags:
            combat_aug_score += 6.0
        else:
            combat_aug_score += 2.5

    total = round(unit_score + item_score + trait_score + combat_aug_score, 1)
    bench = float(opponent_strength) if opponent_strength is not None else STAGE_STRENGTH_BENCH.get(state.stage_num, 92.0) + (state.round_num - 1) * 4.2
    diff = total - bench
    win_prob = 1.0 / (1.0 + math.exp(-diff / max(14.0, bench * 0.22)))
    win_pct = round(max(5.0, min(95.0, win_prob * 100.0)), 1)

    # Đánh giá Cap Gap (trần cuối trận để tranh Top 1-2)
    cap_advice = ""
    if target_comp is not None:
        style = (target_comp.playstyle or "").lower()
        carry_3 = any(meta.normalize_name(u.name) == target_comp.carry and u.stars >= 3 for u in state.board)
        five_cost_cnt = sum(1 for u in state.board if (u.cost or meta.unit_cost(u.name)) >= 5)
        if "slow roll" in style and carry_3 and state.stage_num >= 4 and state.round_num >= 3 and state.level < 9:
            cap_advice = f"Bài {target_comp.name} đã đạt đỉnh 3★ cho {target_comp.carry}: ngừng roll phụ, đẩy cấp {state.level + 1} kẹp thêm tướng 5 vàng để tranh Top 1."
        elif state.stage_num >= 5 and five_cost_cnt == 0 and state.level >= 8:
            cap_advice = "Cap Gap: Sân chưa có tướng 5 vàng kích trần cuối trận — ưu tiên lên cấp 9 hoặc thay tướng 1–2 vàng yếu bằng tướng 5 vàng đa dụng."
        elif win_pct >= 68.0 and state.streak >= 2:
            cap_advice = "Sân đang vượt ngưỡng lobby — ưu tiên giữ chuỗi thắng và đẩy lợi tức lên cấp."
        elif win_pct <= 36.0 and state.stage_num >= 3:
            cap_advice = "Sân đang yếu hơn mặt bằng lobby — cân nhắc ghép đồ ngay hoặc roll nhẹ ổn định khung."

    return {
        "score": total,
        "benchmark": round(bench, 1),
        "delta": round(diff, 1),
        "win_prob_pct": win_pct,
        "breakdown": {
            "units": round(unit_score, 1),
            "items": round(item_score, 1),
            "traits": round(trait_score, 1),
            "augments": round(combat_aug_score, 1),
        },
        "cap_gap_advice": cap_advice,
    }
