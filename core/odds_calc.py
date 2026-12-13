"""Bộ tính Xác suất Roll Toán học (Hypergeometric Distribution — <1ms, 0 request API).

Hỗ trợ:
- Đầy đủ cấp 3..11 (bao gồm trần Cấp 11 của cơ chế Gu Feng mốc 4 trong TFT Mùa 19).
- Xác suất ra ít nhất 1 bản và lên 2★/3★ của Carry + so sánh "Roll ngay" vs "Lên cấp rồi roll".
- Đếm bản sao bể tướng còn lại (vd `7/10`, `4/10`) cho cả 5 thẻ tướng đang mở trong Shop.
"""

import math
from typing import Any, Dict, List, Tuple

POOL_COPIES_PER_UNIT: Dict[int, int] = {1: 30, 2: 25, 3: 18, 4: 10, 5: 9, 6: 9, 7: 9}
DISTINCT_UNITS_PER_COST: Dict[int, int] = {1: 14, 2: 13, 3: 13, 4: 12, 5: 8, 6: 4, 7: 2}

# Tỷ lệ ra tướng theo cấp độ (%) — Cấp 11 dành cho cuộn mở trần Gu Feng (4) (có thể chỉnh theo bản vá)
LEVEL_SHOP_ODDS: Dict[int, Tuple[int, int, int, int, int]] = {
    3: (75, 25, 0, 0, 0),
    4: (55, 30, 15, 0, 0),
    5: (45, 33, 20, 2, 0),
    6: (30, 40, 25, 5, 0),
    7: (19, 30, 40, 10, 1),
    8: (18, 25, 32, 22, 3),
    9: (15, 20, 25, 30, 10),
    10: (5, 10, 20, 40, 25),
    11: (5, 10, 15, 35, 35),
}


def single_slot_hit_prob(
    level: int,
    unit_cost: int,
    copies_taken_of_unit: int = 0,
    same_cost_other_taken: int = 0,
) -> float:
    """Xác suất 1 ô shop bất kỳ ra đúng tướng mục tiêu (hỗ trợ cấp 3..11)."""
    lvl = max(3, min(11, int(level)))
    cost = max(1, min(7, int(unit_cost)))
    odds_idx = min(4, cost - 1)
    tier_prob = LEVEL_SHOP_ODDS[lvl][odds_idx] / 100.0
    if tier_prob <= 0.0:
        return 0.0

    pool_each = POOL_COPIES_PER_UNIT[cost]
    n_distinct = DISTINCT_UNITS_PER_COST[cost]
    rem_target = max(0, pool_each - max(0, int(copies_taken_of_unit)))
    if rem_target == 0:
        return 0.0
    total_rem = max(
        rem_target,
        pool_each * n_distinct - max(0, int(copies_taken_of_unit)) - max(0, int(same_cost_other_taken)),
    )
    return tier_prob * (rem_target / float(total_rem))


def prob_hit_at_least_k(
    level: int,
    unit_cost: int,
    rolls: int,
    needed_copies: int = 1,
    copies_taken_of_unit: int = 0,
    same_cost_other_taken: int = 0,
) -> float:
    """Xác suất (0.0 .. 1.0) tìm được ít nhất `needed_copies` bản sao sau `rolls` lần bấm D (5 ô/lần)."""
    k_need = max(1, int(needed_copies))
    n_slots = max(0, int(rolls)) * 5
    if n_slots < k_need:
        return 0.0

    cost = max(1, min(7, int(unit_cost)))
    pool_each = POOL_COPIES_PER_UNIT[cost]
    rem_target = max(0, pool_each - max(0, int(copies_taken_of_unit)))
    if rem_target < k_need:
        return 0.0

    dp = [0.0] * (k_need + 1)
    dp[0] = 1.0
    for _ in range(n_slots):
        nxt = [0.0] * (k_need + 1)
        nxt[k_need] = dp[k_need]
        for j in range(k_need):
            if dp[j] <= 1e-12:
                continue
            p_hit = single_slot_hit_prob(level, cost, copies_taken_of_unit + j, same_cost_other_taken)
            nxt[j] += dp[j] * (1.0 - p_hit)
            nxt[j + 1] += dp[j] * p_hit
        dp = nxt
    return max(0.0, min(1.0, dp[k_need]))


def estimate_unit_pool_remaining(unit_name: str, unit_cost: int, state, meta) -> Dict[str, Any]:
    """Ước lượng số bản sao còn lại trong bể tướng chung cho 1 tướng bất kỳ."""
    cost = max(1, min(7, int(unit_cost)))
    pool_total = POOL_COPIES_PER_UNIT[cost]
    norm_u = meta.normalize_name(unit_name)
    owned = sum(
        (1 if u.stars == 1 else (3 if u.stars == 2 else 9))
        for u in state.all_units()
        if meta.normalize_name(u.name).lower() == norm_u.lower()
    )
    contested_players = int(state.contested_units.get(norm_u, 0))
    est_enemy = max(0, contested_players) * (2 if cost >= 4 else 4)
    remaining = max(0, pool_total - owned - est_enemy)
    ratio = remaining / float(pool_total) if pool_total > 0 else 0.0
    color = "#22c55e" if ratio >= 0.60 else ("#f59e0b" if ratio >= 0.35 else "#ef4444")
    return {
        "unit": norm_u,
        "cost": cost,
        "owned": owned,
        "contested_players": contested_players,
        "remaining": remaining,
        "total": pool_total,
        "ratio": round(ratio, 2),
        "text": f"{remaining}/{pool_total}",
        "color": color,
    }


def shop_pool_badges(state, meta) -> Dict[int, Dict[str, Any]]:
    """Tính nhãn số bản sao còn lại trong bể (`7/10`, `4/10`) cho tất cả các ô Shop đang mở."""
    out: Dict[int, Dict[str, Any]] = {}
    for slot in state.available_shop():
        nm = meta.normalize_name(slot.name)
        cost = slot.cost or meta.unit_cost(nm)
        out[slot.slot] = estimate_unit_pool_remaining(nm, cost, state, meta)
    return out


def analyze_carry_roll_odds(
    unit_name: str,
    unit_cost: int,
    level: int,
    gold: int,
    owned_copies: int = 0,
    contested_players: int = 0,
    xp_to_next: int = 0,
) -> Dict[str, Any]:
    """Phân tích hoàn chỉnh xác suất roll Carry (hỗ trợ cấp 3..11): hiện tại vs lên cấp rồi roll + cảnh báo cạn bể."""
    lvl = max(3, min(11, int(level)))
    cost = max(1, min(7, int(unit_cost)))
    pool_total = POOL_COPIES_PER_UNIT[cost]
    est_enemy_copies = max(0, int(contested_players)) * (2 if cost >= 4 else 4)
    taken = max(0, int(owned_copies)) + est_enemy_copies
    remaining_in_pool = max(0, pool_total - taken)

    if owned_copies < 3:
        target_star = "2★"
        needed = max(1, 3 - owned_copies)
    else:
        target_star = "3★"
        needed = max(1, 9 - owned_copies)

    rolls_now = max(0, int(gold) // 2)
    p_hit_1 = prob_hit_at_least_k(lvl, cost, rolls_now, needed_copies=1, copies_taken_of_unit=taken)
    p_upgrade = prob_hit_at_least_k(lvl, cost, rolls_now, needed_copies=needed, copies_taken_of_unit=taken)

    level_up_gold = max(0, int(math.ceil(max(0, xp_to_next) / 4.0)) * 4) if xp_to_next > 0 else 0
    p_after_lvl = None
    rolls_after_lvl = 0
    if lvl < 11 and level_up_gold > 0 and gold > level_up_gold + 2:
        rolls_after_lvl = (gold - level_up_gold) // 2
        p_after_lvl = prob_hit_at_least_k(lvl + 1, cost, rolls_after_lvl, needed_copies=needed, copies_taken_of_unit=taken)

    pool_warning = ""
    if remaining_in_pool < needed:
        pool_warning = f"Bể tướng {unit_name} ({cost}v) chỉ còn ~{remaining_in_pool}/{pool_total} bản — KHÔNG ĐỦ lên {target_star}, nên xoay bài!"
    elif cost >= 4 and remaining_in_pool <= 4:
        pool_warning = f"Cảnh báo cạn bể: {unit_name} ({cost}v) ước tính chỉ còn ~{remaining_in_pool}/{pool_total} bản trong bể chung."

    summary_txt = f"Roll {rolls_now * 2}v ở cấp {lvl}: {round(p_hit_1 * 100)}% ra >=1 {unit_name}, {round(p_upgrade * 100)}% lên {target_star} (cần {needed} bản, còn ~{remaining_in_pool}/{pool_total} bản)"
    if p_after_lvl is not None:
        summary_txt += f" | Đẩy cấp {lvl + 1} rồi roll {rolls_after_lvl * 2}v: {round(p_after_lvl * 100)}%"

    return {
        "unit": unit_name,
        "cost": cost,
        "level": lvl,
        "target_star": target_star,
        "needed_copies": needed,
        "remaining_in_pool": remaining_in_pool,
        "pool_total": pool_total,
        "rolls_now": rolls_now,
        "prob_hit_1_pct": round(p_hit_1 * 100.0, 1),
        "prob_upgrade_pct": round(p_upgrade * 100.0, 1),
        "prob_after_level_pct": round(p_after_lvl * 100.0, 1) if p_after_lvl is not None else None,
        "pool_warning": pool_warning,
        "summary": summary_txt,
    }
