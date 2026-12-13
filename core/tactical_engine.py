"""Tầng 2: Bộ não chiến thuật & toán học TFT v11:
- Chấm điểm đội hình + Ghim bài (Pin Comp) + So sánh xoay bài (Pivot Diff) + Buff/Nerf badge.
- Chốt lãi (Sell-to-Interest) + Toán chuỗi thắng/thua & Open Fort (+1/+2/+3v).
- Bảng XP & mốc lên cấp chuẩn tempo (2-1 / 2-5 / 3-2 / 4-1 / 4-2 / 5-1).
- Chống trùng hiệu ứng trang bị (Anti-heal / Sunder / Shred), món thứ 3 linh hoạt theo Item Delta & Early Slam Stage 2–3.
- Chấm điểm Lõi công nghệ theo từng vòng (2-1 / 3-2 / 4-2) & cân bằng loại Lõi (phạt lõi kinh tế thứ 2–3 ở cuối trận).
- Phân cấp 4 màu thẻ Shop (Lên sao / Core / +Mốc Tộc-Hệ ẩn từ cấp 9 / Xoay bài + Nhạc cụ Baron) kèm số bản sao bể tướng 5 ô.
- Lộ trình 3 giai đoạn (Stage 2 -> Stage 3 -> Cap Board), Sức mạnh bàn đấu / Win% / Cap Gap.
- Xếp quân ưu tiên ô Spotlight Hex (Beach Pop / Manager) & khắc chế nhóm 3 đối thủ sắp gặp (Matchmaking counter hints).
"""

from collections import Counter
import math
from typing import Any, Dict, List, Optional, Tuple

from .board_strength import compute_board_strength
from .items_intel import (
    analyze_team_utility,
    infer_carry_role,
    item_utility_tags,
    score_item_delta,
    suggest_early_slam,
)
from .memory import MatchMemory
from .meta_fetcher import (
    EARLY_GAME_OPENERS,
    MetaHub,
    RADIANT_AND_ARTIFACT_PRIORITY,
    SPECIAL_CONSUMABLES,
)
from .models import CompMeta, GameState, RoundPlan, UnitState
from .odds_calc import LEVEL_SHOP_ODDS, analyze_carry_roll_odds, shop_pool_badges
from .set19_mechanics import SPECIAL_SHOP_TOKENS, Set19Tracker

TOP4_BENCHMARKS: Dict[str, Tuple[float, int]] = {
    "2-1": (4.0, 96), "2-5": (5.0, 86), "3-1": (5.5, 76), "3-2": (6.0, 72),
    "3-5": (6.4, 66), "4-1": (7.0, 58), "4-2": (7.6, 56), "4-3": (7.8, 54),
    "4-5": (8.0, 48), "4-6": (8.1, 46), "5-1": (8.3, 40), "5-2": (8.5, 36),
    "5-5": (8.7, 30), "6-1": (9.0, 24),
}

LEVEL_TEMPO_TARGETS: List[Tuple[str, int, str]] = [
    ("2-1", 4, "Lên 4 giữ máu / chuỗi thắng"),
    ("2-5", 5, "Lên 5 nếu đang chuỗi thắng ≥2"),
    ("3-2", 6, "Mốc chuẩn cấp 6 ổn định khung"),
    ("4-1", 7, "Đẩy cấp 7 chuẩn bị roll-down"),
    ("4-2", 8, "Mốc Fast 8 chốt Carry 4 vàng"),
    ("5-1", 9, "Đẩy cấp 9 kẹp 5 vàng tranh Top 1"),
    ("6-1", 10, "Cấp 10 hoàn thiện đỉnh bàn đấu"),
]

SHOP_ODDS = LEVEL_SHOP_ODDS


def streak_bonus_gold(streak: int) -> int:
    s = abs(int(streak or 0))
    if s >= 5:
        return 3
    if s == 4:
        return 2
    if s >= 2:
        return 1
    return 0


class TacticalEngine:
    def __init__(self, meta: MetaHub, config: Dict[str, Any], set19: Optional[Set19Tracker] = None):
        self.meta = meta
        self.cfg = config
        self.set19 = set19 or Set19Tracker()

    # -------------------------------------------------------------- 1. Chấm điểm đội hình & Pin Comp
    def score_comps(self, state: GameState, memory: MatchMemory, pinned_comp: str = "") -> List[Dict[str, Any]]:
        pin = (pinned_comp or state.pinned_comp or "").strip().lower()
        owned_units = state.all_units()
        owned_names = {self.meta.normalize_name(u.name): u for u in owned_units}
        owned_items = [self.meta.normalize_name(it) for u in owned_units for it in u.items]
        craftable = self._all_craftable_items(state.items_bench)
        craftable_names = {c["item"] for c in craftable}
        chosen_augs = {a.lower() for a in state.augments_chosen}

        scored = []
        for comp in self.meta.comps:
            score = 0.0
            reasons = []

            meta_bonus = max(0.0, (4.8 - comp.avg_place) * 18.0) + {"S": 10.0, "A": 5.0, "B": 1.0}.get(comp.tier, 0.0)
            score += meta_bonus

            core_set = set(comp.core_units)
            matched_units = []
            for uname, u in owned_names.items():
                if uname in core_set:
                    w = 7.0 * (1.8 if u.stars == 2 else (3.0 if u.stars >= 3 else 1.0))
                    if uname == comp.carry:
                        w *= 1.8
                    elif uname == comp.main_tank:
                        w *= 1.3
                    score += w
                    matched_units.append(f"{uname} {u.stars}★")
                elif uname in comp.flex_units or (state.stage_num <= 2 and uname in comp.early_units):
                    score += 3.5

            carry_bis = set(comp.bis_items.get(comp.carry, []))
            all_bis = {it for its in comp.bis_items.values() for it in its}
            bis_owned = sum(1 for it in owned_items if it in carry_bis)
            bis_craft = sum(1 for it in craftable_names if it in carry_bis)
            any_bis = sum(1 for it in (set(owned_items) | craftable_names) if it in all_bis)
            score += bis_owned * 12.0 + min(2, bis_craft) * 7.5 + min(4, any_bis) * 3.0
            if bis_owned or bis_craft:
                reasons.append(f"khớp {bis_owned} đồ sẵn + {bis_craft} đồ ghép được cho {comp.carry}")

            aug_hits = sum(1 for a in comp.best_augments if a.lower() in chosen_augs)
            score += aug_hits * 11.0
            if state.traits:
                comp_low = comp.name.lower()
                for tr_name, tr_cnt in state.traits.items():
                    if tr_name.lower() in comp_low and tr_cnt >= 2:
                        score += min(18.0, tr_cnt * 3.5)
                        reasons.append(f"đang kích {tr_name} {tr_cnt}")

            contested = state.contested_units.get(comp.carry, 0)
            if contested > 0:
                score -= contested * 14.0
                reasons.append(f"bị {contested} nhà tranh {comp.carry}")

            if memory.locked_comp == comp.name:
                if memory.should_keep_lock(state, contested, int(self.cfg.get("contested_pivot_threshold", 2))):
                    score += 22.0
                    reasons.append("đang khóa khung bài")

            is_pinned = bool(pin and comp.name.lower() == pin)
            if is_pinned:
                reasons.insert(0, "📌 ĐÃ GHIM")

            scored.append({
                "comp": comp,
                "name": comp.name,
                "tier": comp.tier,
                "avg_place": comp.avg_place,
                "patch_badge": getattr(comp, "patch_badge", ""),
                "avg_place_delta": getattr(comp, "avg_place_delta", 0.0),
                "playstyle": comp.playstyle,
                "carry": comp.carry,
                "contested": contested,
                "pinned": is_pinned,
                "score": round(score, 1),
                "matched_units": matched_units,
                "reason": "; ".join(reasons) if reasons else f"Meta {comp.tier} (Avg {comp.avg_place})",
            })

        scored.sort(key=lambda x: (1 if x["pinned"] else 0, x["score"]), reverse=True)
        return scored

    def build_pivot_diff(self, state: GameState, ranked_comps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """So sánh nhanh mức chênh lệch tướng & đồ nếu xoay từ bài #1/đã ghim sang #2 hoặc #3."""
        if len(ranked_comps) < 2:
            return []
        primary: CompMeta = ranked_comps[0]["comp"]
        prim_set = set(primary.core_units)
        owned_set = {self.meta.normalize_name(u.name) for u in state.all_units()}
        owned_items_low = {self.meta.normalize_name(it).lower() for u in state.all_units() for it in u.items}
        diffs = []
        for entry in ranked_comps[1:3]:
            alt: CompMeta = entry["comp"]
            alt_set = set(alt.core_units)
            shared = sorted(prim_set & alt_set)
            need_buy = [u for u in alt.core_units if u not in owned_set]
            alt_bis = alt.bis_items.get(alt.carry, [])
            matching_items = [it for it in alt_bis if it.lower() in owned_items_low]
            diffs.append({
                "name": alt.name,
                "tier": alt.tier,
                "score_gap": round(ranked_comps[0]["score"] - entry["score"], 1),
                "contested": entry["contested"],
                "shared_units": shared,
                "need_units": need_buy[:5],
                "matching_carry_items": matching_items,
            })
        return diffs

    # -------------------------------------------------------------- 2. Chốt lãi (Sell-to-Interest), Chuỗi & XP Table
    def compute_interest_and_streak(self, state: GameState, target_comp: CompMeta, memory: MatchMemory) -> Dict[str, Any]:
        gold = max(0, int(state.gold))
        cur_interest = min(5, gold // 10)
        next_threshold = min(50, (cur_interest + 1) * 10) if cur_interest < 5 else 50
        gold_needed = max(0, next_threshold - gold)

        core_set = set(target_comp.core_units) | {target_comp.carry, target_comp.main_tank}
        protected = set(memory.protected_units) | core_set
        copies = Counter(self.meta.normalize_name(u.name) for u in state.all_units())

        safe_candidates = []
        for u in state.bench:
            nm = self.meta.normalize_name(u.name)
            if u.stars >= 2 or u.items or nm in protected:
                continue
            if copies[nm] >= 2 and state.stage_num <= 3:
                continue
            val = max(1, u.cost or self.meta.unit_cost(nm))
            safe_candidates.append((val, nm))
        safe_candidates.sort(key=lambda x: x[0])

        sell_to_hit: List[str] = []
        gained = 0
        if 0 < gold_needed <= 5:
            for val, nm in safe_candidates:
                sell_to_hit.append(nm)
                gained += val
                if gained >= gold_needed:
                    break
        can_make_interest = (0 < gold_needed <= gained)

        s_val = int(state.streak or 0)
        s_bonus = streak_bonus_gold(s_val)
        streak_label = f"Thắng {s_val} (+{s_bonus}v)" if s_val > 0 else (f"Thua {abs(s_val)} (+{s_bonus}v)" if s_val < 0 else "Không chuỗi (+0v)")
        streak_advice = ""
        if s_val >= 3:
            streak_advice = f"Đang chuỗi thắng {s_val} (+{s_bonus}v/vòng): ưu tiên ghép đồ sớm hoặc đẩy cấp bảo vệ chuỗi."
        elif s_val <= -3:
            streak_advice = f"Đang chuỗi thua {abs(s_val)} (+{s_bonus}v/vòng): KHÔNG roll nhẹ hay lên cấp làm đứt chuỗi (giữ nhịp Open Fort nếu máu > 55)."

        tip = ""
        if can_make_interest:
            tip = f"Chốt lãi {next_threshold}v (+1v): bán {', '.join(sell_to_hit)} (+{gained}v) trước khi hết giao tranh."

        return {
            "gold": gold,
            "current_interest": cur_interest,
            "next_threshold": next_threshold,
            "gold_needed": gold_needed,
            "can_make_interest": can_make_interest,
            "sell_to_make_interest": sell_to_hit if can_make_interest else [],
            "tip": tip,
            "streak": s_val,
            "streak_bonus": s_bonus,
            "streak_label": streak_label,
            "streak_advice": streak_advice,
        }

    def compute_xp_plan(self, state: GameState) -> Dict[str, Any]:
        lvl = max(1, min(11, int(state.level)))
        xp_cur = max(0, int(state.xp_cur))
        xp_max = max(0, int(state.xp_max))
        xp_left = max(0, xp_max - xp_cur) if xp_max > 0 else 0
        clicks_needed = int(math.ceil(xp_left / 4.0)) if xp_left > 0 else 0
        gold_needed = clicks_needed * 4
        gold_after = state.gold - gold_needed

        next_cp = next(
            ({"stage": st, "target_level": tl, "note": nt} for st, tl, nt in LEVEL_TEMPO_TARGETS if tl > lvl),
            {"stage": "Late", "target_level": lvl, "note": "Đã đạt trần cấp độ"},
        )
        bench_lvl, _ = self._stage_benchmark(state)
        status = "Đúng nhịp" if lvl >= int(bench_lvl) else f"Chậm hơn mốc {state.stage} (cần cấp {int(math.ceil(bench_lvl))})"
        summary = (
            f"Cấp {lvl} ({xp_cur}/{xp_max} XP) · Cần {gold_needed}v ({clicks_needed}×F) lên cấp {lvl + 1}"
            if xp_max > 0 and lvl < 11
            else f"Cấp {lvl} · Mốc kế: {next_cp['stage']} (Cấp {next_cp['target_level']})"
        )
        return {
            "level": lvl,
            "xp_cur": xp_cur,
            "xp_max": xp_max,
            "xp_left": xp_left,
            "clicks_needed": clicks_needed,
            "gold_to_level": gold_needed,
            "gold_after_level": gold_after,
            "can_level_keep_50": gold_after >= 50 and gold_needed > 0,
            "next_checkpoint": next_cp,
            "status": status,
            "summary": summary,
        }

    # -------------------------------------------------------------- 3. Kinh tế & ngưỡng Roll-down
    def decide_economy(self, state: GameState, target_comp: CompMeta) -> Tuple[str, int, str]:
        bench_lvl, bench_hp = self._stage_benchmark(state)
        s19_delta = self.set19.panic_hp_adjustment() if getattr(self, "set19", None) else 0
        panic_hp = max(18, int(self.cfg.get("panic_hp_threshold", 32)) + s19_delta)
        reserve = int(self.cfg.get("min_interest_reserve", 50))
        style = (target_comp.playstyle or "Fast 8").lower()
        s_bonus = streak_bonus_gold(state.streak)

        if state.hp <= panic_hp and state.stage_num >= 3:
            if state.level < 7 and state.stage_num >= 4 and state.gold >= 16:
                return "level", 0, f"Máu nguy hiểm ({state.hp} <= {panic_hp}), cần lên cấp {state.level + 1} trước khi roll."
            budget = max(0, state.gold - (10 if state.hp > 20 else 0))
            return "roll", budget, f"Máu nguy hiểm ({state.hp} so với mốc {bench_hp}), xả {budget}v roll ổn định khung."

        # Bảo vệ chuỗi thua ở Stage 2 (không tự ý đẩy cấp làm đứt chuỗi +2/+3v khi máu còn khỏe)
        if state.stage_num == 2 and state.streak <= -3 and state.hp >= 62:
            return "save", 0, f"Giữ chuỗi thua {abs(state.streak)} (+{s_bonus}v/vòng) tích lợi tức ở {state.stage}."

        if state.stage == "2-1" and state.level == 3 and state.gold >= 4 and state.streak >= 0:
            return "level", 0, "Vòng 2-1 lên cấp 4 giữ máu / chuỗi thắng."
        if state.stage == "2-5" and state.level == 4 and state.gold >= 12 and state.streak >= 2:
            return "level", 0, f"Đang chuỗi thắng {state.streak} (+{s_bonus}v) ở 2-5, lên cấp 5 giữ chuỗi."
        if state.stage == "3-1" and state.level == 5 and state.streak >= 4 and state.gold >= 30:
            return "level", 0, f"Chuỗi thắng {state.streak} (+{s_bonus}v/vòng): đẩy sớm cấp 6 ở 3-1 bảo vệ chuỗi."

        if "slow roll" in style:
            target_lvl = 6 if "6" in style else (7 if "7" in style else 5)
            if state.level < target_lvl:
                if state.gold >= reserve + 4 or (state.stage_num >= 3 and state.level + 0.5 < bench_lvl and state.gold >= 24):
                    return "level", 0, f"Bài {target_comp.name} ({target_comp.playstyle}) cần lên cấp {target_lvl}."
                return "save", 0, f"Tích lợi tức ({state.gold}v/{reserve}v) để lên cấp {target_lvl}."
            if state.gold > reserve:
                budget = state.gold - reserve
                return "roll", budget, f"Đúng cấp slow roll {target_lvl}, dùng {budget}v thừa trên mốc {reserve}v để tìm 3★."
            return "save", 0, f"Giữ mốc lợi tức {reserve}v tại cấp {target_lvl}."

        target_lvl = 9 if "9" in style else 8
        if state.stage in ("3-2", "3-5") and state.level < 6 and state.gold >= 24:
            return "level", 0, f"Đúng nhịp {state.stage}, lên cấp 6."
        if state.stage in ("4-1", "4-2") and state.level < 8 and state.gold >= 32:
            return "level", 0, f"Nhịp Fast {target_lvl} vòng {state.stage}, đẩy cấp lên {min(8, state.level + 1)}."

        if state.level >= 7 and (state.hp < bench_hp - 8 or (state.stage_num >= 4 and state.round_num >= 2)):
            carry_2 = any(u.name == target_comp.carry and u.stars >= 2 for u in state.all_units())
            if not carry_2 and state.gold >= 20:
                budget = max(4, state.gold - (30 if state.hp > 45 else 10))
                return "roll", budget, f"Chưa có {target_comp.carry} 2★ ở {state.stage}, roll khoảng {budget}v nâng đội."

        if state.gold >= reserve + 4 and state.level < target_lvl:
            return "level", 0, f"Vàng trên mốc lãi ({state.gold}v), đẩy XP hướng tới cấp {target_lvl}."

        return "save", 0, f"Máu ổn ({state.hp} vs mốc {bench_hp}), giữ {state.gold}v ăn lãi."

    def _stage_benchmark(self, state: GameState) -> Tuple[float, int]:
        if state.top4_bench_level is not None and state.top4_bench_hp is not None:
            return state.top4_bench_level, state.top4_bench_hp
        if state.stage in TOP4_BENCHMARKS:
            return TOP4_BENCHMARKS[state.stage]
        lvl = min(9.0, 3.0 + state.stage_num * 1.15)
        hp = max(20, 110 - state.stage_num * 14)
        return round(lvl, 1), int(hp)

    # -------------------------------------------------------------- 4. Ghép trang bị: Anti-Overlap + Item Delta + Early Slam + Radiant
    def _all_craftable_items(self, components: List[str]) -> List[Dict[str, str]]:
        norm = [self.meta.normalize_name(c) for c in components if c]
        counts = Counter(norm)
        unique = list(counts.keys())
        out = []
        seen = set()
        for i in range(len(unique)):
            for j in range(i, len(unique)):
                c1, c2 = unique[i], unique[j]
                if c1 == c2 and counts[c1] < 2:
                    continue
                res = self.meta.craft_result(c1, c2)
                if res and res not in seen:
                    seen.add(res)
                    out.append({"item": res, "comp1": c1, "comp2": c2})
        return out

    def plan_items(self, state: GameState, target_comp: CompMeta) -> Tuple[List[Dict[str, str]], Dict[str, List[str]], Dict[str, Any]]:
        available = [self.meta.normalize_name(c) for c in state.items_bench if c]
        to_craft: List[Dict[str, str]] = []
        board_and_bench = state.all_units()
        owned_items = [self.meta.normalize_name(it) for u in board_and_bench for it in u.items]
        carry_bis = target_comp.bis_items.get(target_comp.carry, [])
        carry_role = infer_carry_role(carry_bis)
        util_info = analyze_team_utility(owned_items, carry_role)
        covered_util = set(util_info["covered"])
        planned_util: set = set()

        def find_holder(target_unit: str, role: str) -> Optional[str]:
            for u in sorted(board_and_bench, key=lambda x: (-x.stars, -len(x.items))):
                if self.meta.normalize_name(u.name) == target_unit and len(u.items) < 3:
                    return u.name
            if state.stage_num <= 3:
                pool = target_comp.frontline if role == "tank" else target_comp.backline
                for u in sorted(state.board, key=lambda x: (-x.stars, -x.cost)):
                    if len(u.items) < 3 and (u.name in pool or not pool):
                        return u.name
            return None

        priority_targets = [
            (target_comp.carry, carry_role),
            (target_comp.main_tank, "tank"),
            (target_comp.secondary_carry, carry_role),
        ]

        flexible_swaps: List[Dict[str, Any]] = []
        while len(available) >= 2:
            best_pick = None
            craftable = self._all_craftable_items(available)
            if not craftable:
                break
            for u_prio, (unit_name, role) in enumerate(priority_targets):
                if not unit_name:
                    continue
                bis_list = target_comp.bis_items.get(unit_name, [])
                holder = find_holder(unit_name, role)
                if not holder:
                    continue
                scored_cands = []
                for c in craftable:
                    sd = score_item_delta(c["item"], role, bis_list, covered_util, planned_util)
                    # Chọn nếu thuộc BIS (không trùng hiệu ứng) HOẶC nếu đang cần ghép linh hoạt món delta rất tốt (<= -0.18)
                    if sd["is_bis"] and not sd["redundant"]:
                        scored_cands.append((sd["delta"], c, sd))
                    elif sd["delta"] <= -0.10 and not sd["redundant"] and u_prio == 0:
                        flexible_swaps.append({"item": c["item"], "comp1": c["comp1"], "comp2": c["comp2"], "delta": sd["delta"], "note": sd["note"]})
                if scored_cands:
                    scored_cands.sort(key=lambda x: x[0])
                    _, match, sd = scored_cands[0]
                    best_pick = {
                        "item": match["item"],
                        "comp1": match["comp1"],
                        "comp2": match["comp2"],
                        "holder": holder,
                        "delta": sd["delta"],
                        "note": sd["note"],
                    }
                    break
            if not best_pick:
                break
            to_craft.append({
                "item": best_pick["item"],
                "comp1": best_pick["comp1"],
                "comp2": best_pick["comp2"],
                "holder": best_pick["holder"],
            })
            planned_util.update(item_utility_tags(best_pick["item"]))
            available.remove(best_pick["comp1"])
            available.remove(best_pick["comp2"])

        # Gợi ý Early Slam ở Stage 2–3 nếu vẫn còn >= 4 mảnh đồ chưa ghép
        early_slams = suggest_early_slam(
            self._all_craftable_items(available),
            covered_util | planned_util,
            state.stage_num,
            len(available),
        )

        # Ưu tiên lắp đồ Ánh Sáng (Radiant) & Tạo tác (Artifact) có sẵn trong kho đồ chờ
        for raw_it in list(state.items_bench):
            nm = self.meta.normalize_name(raw_it)
            spec_info = RADIANT_AND_ARTIFACT_PRIORITY.get(nm)
            if not spec_info and (nm.lower().startswith("radiant ") or "ánh sáng" in nm.lower()):
                spec_info = {"role": "carry", "score": 30}
            if spec_info:
                target_u = target_comp.carry if spec_info["role"] == "carry" else target_comp.main_tank
                holder = (
                    find_holder(target_u, spec_info["role"])
                    or find_holder(target_comp.carry, "carry")
                    or find_holder(target_comp.secondary_carry, "carry")
                    or find_holder(target_comp.main_tank, "tank")
                )
                if holder:
                    to_craft.insert(0, {
                        "item": nm,
                        "comp1": nm,
                        "comp2": "(Đồ Ánh Sáng/Tạo tác)",
                        "holder": holder,
                    })

        # Khử trùng lặp flexible_swaps
        seen_fl = set()
        uniq_fl = []
        for f in sorted(flexible_swaps, key=lambda x: x["delta"]):
            if f["item"] not in seen_fl and all(tc["item"] != f["item"] for tc in to_craft):
                seen_fl.add(f["item"])
                uniq_fl.append(f)

        util_info["flexible_swaps"] = uniq_fl[:3]
        util_info["early_slams"] = early_slams
        items_map = {k: v[:3] for k, v in target_comp.bis_items.items() if v}
        return to_craft, items_map, util_info

    def plan_consumables(self, state: GameState, target_comp: CompMeta) -> List[Dict[str, str]]:
        actions: List[Dict[str, str]] = []
        inv_norm = [self.meta.normalize_name(x) for x in state.items_bench if x]
        inv_low = [x.lower() for x in inv_norm]

        has_dup = any("duplicator" in x or "sao chép" in x for x in inv_low)
        if has_dup and target_comp.carry:
            carry_units = [u for u in state.all_units() if self.meta.normalize_name(u.name) == target_comp.carry]
            equiv_copies = sum(1 if u.stars == 1 else (3 if u.stars == 2 else 9) for u in carry_units)
            cost = self.meta.unit_cost(target_comp.carry)
            if (equiv_copies == 2 and cost >= 4) or equiv_copies == 8:
                target_star = "3★" if equiv_copies == 8 else "2★"
                actions.append({
                    "item": "Champion Duplicator",
                    "target": target_comp.carry,
                    "reason": f"Dùng Máy sao chép lên thẳng {target_comp.carry} {target_star} ngay!",
                })

        has_rem = any("remover" in x or "nam châm" in x or "tháo đồ" in x for x in inv_low)
        if has_rem and target_comp.carry:
            carry_u = next((u for u in state.all_units() if self.meta.normalize_name(u.name) == target_comp.carry), None)
            has_radiant_waiting = any(
                it in RADIANT_AND_ARTIFACT_PRIORITY or it.lower().startswith("radiant ") or "ánh sáng" in it.lower()
                for it in inv_norm
            )
            if carry_u and len(carry_u.items) >= 3 and has_radiant_waiting:
                actions.append({
                    "item": "Magnetic Remover",
                    "target": target_comp.carry,
                    "reason": f"Tháo đồ cũ trên {target_comp.carry} để lắp đồ Ánh Sáng/Tạo tác đang chờ.",
                })
        return actions

    # -------------------------------------------------------------- 5. Chọn Lõi công nghệ theo vòng (2-1 / 3-2 / 4-2) & Roll Lõi
    def pick_augment(self, state: GameState, target_comp: CompMeta) -> Optional[Tuple[int, List[int], str]]:
        if not state.augment_choices:
            return None
        tier_score = {"S": 30.0, "A": 22.0, "B": 13.0, "C": 5.0}
        best_augs_low = {a.lower() for a in target_comp.best_augments}
        style = target_comp.playstyle.lower()
        already_rerolled = set(state.augment_rerolled_slots or [])

        # Đếm số lõi kinh tế đã chọn trước đó để tránh tham 2–3 lõi econ ở 4-2
        chosen_econ_cnt = sum(
            1 for a in (state.augments_chosen or [])
            if "econ" in ((self.meta.augments.get(a) or {}).get("tags") or [])
        )

        ranked = []
        reroll_candidates: List[int] = []
        for opt in state.augment_choices:
            s = 0.0
            meta_a = self.meta.augments.get(opt.name, {})
            t_comp = (opt.tier_comp or "").upper()[:1]
            t_all = (opt.tier_overall or meta_a.get("tier") or "B").upper()[:1]
            s += tier_score.get(t_comp, 0.0) * 1.4 if t_comp else tier_score.get(t_all, 12.0)
            avg = opt.avg_place if opt.avg_place is not None else meta_a.get("avg_place")
            if isinstance(avg, (int, float)):
                s += max(0.0, (5.0 - avg) * 15.0)
            if opt.name.lower() in best_augs_low:
                s += 18.0
            tags = set(meta_a.get("tags") or [])
            if "emblem" in opt.name.lower() or "crest" in opt.name.lower() or "crown" in opt.name.lower() or "ấn" in opt.name.lower():
                tags.add("emblem")

            if "reroll" in style and "reroll" in tags:
                s += 12.0
            if ("fast 8" in style or "fast 9" in style) and (tags & {"fast8", "fast9", "econ"}):
                s += 10.0
            if state.hp < 50 and "hp" in tags:
                s += 8.0

            # Trọng số theo giai đoạn (2-1 / 3-2 / 4-2)
            stage_note = ""
            if state.stage_num <= 2:
                if tags & {"econ", "emblem"}:
                    s += 9.0
                    stage_note = "mạnh đầu trận 2-1"
            elif state.stage_num == 3:
                if tags & {"items", "combat"}:
                    s += 5.0
            else:  # Stage 4-2+: ép mạnh lõi giao tranh, phạt nặng lõi kinh tế thứ 2-3
                if "combat" in tags:
                    s += 14.0
                    stage_note = "lõi giao tranh chốt cuối trận"
                if "econ" in tags and "combat" not in tags:
                    penalty = 14.0 if chosen_econ_cnt >= 1 else 6.0
                    s -= penalty
                    if chosen_econ_cnt >= 1:
                        stage_note = "tránh lõi kinh tế thứ 2 ở 4-2"

            is_mismatched = ("fast 8" in style or "fast 9" in style) and ("reroll" in tags) and (opt.name.lower() not in best_augs_low)
            if is_mismatched:
                s -= 10.0

            ranked.append((s, opt.index, opt.name, t_comp or t_all, stage_note))
            if opt.index not in already_rerolled and (s < 26.0 or is_mismatched):
                reroll_candidates.append(opt.index)

        ranked.sort(reverse=True)
        top = ranked[0]
        if top[0] >= 36.0 and top[1] not in reroll_candidates:
            reroll_candidates = []

        extra = f", {top[4]}" if top[4] else ""
        if reroll_candidates:
            rr_str = ", ".join(f"#{i}" for i in reroll_candidates)
            msg = (
                f"Nên ROLL lại lõi {rr_str} (các lõi hiện tại yếu/lệch bài {target_comp.name}); "
                f"nếu hết lượt roll thì chốt #{top[1]} '{top[2]}' (Hạng {top[3]}{extra})"
            )
        else:
            msg = f"Chọn lõi #{top[1]} '{top[2]}' (Hạng {top[3]}, hợp bài {target_comp.name}{extra})"
        return top[1], reroll_candidates, msg

    # -------------------------------------------------------------- 6. Phân cấp 4 màu thẻ Shop + Bể tướng 5 ô
    def classify_shop_cards(
        self,
        state: GameState,
        target_comp: CompMeta,
        secondary_comp: Optional[CompMeta],
    ) -> Dict[int, Dict[str, Any]]:
        pool_map = shop_pool_badges(state, self.meta)
        core_low = {c.lower() for c in target_comp.core_units}
        sec_low = {c.lower() for c in (secondary_comp.core_units if secondary_comp else [])}
        hide_trait_lvl = int(self.cfg.get("auto_hide_trait_tag_lvl", 9))

        copies_map = Counter()
        board_names_low = set()
        for u in state.all_units():
            nm_low = self.meta.normalize_name(u.name).lower()
            copies_map[nm_low] += 1 if u.stars == 1 else (3 if u.stars == 2 else 9)
        for u in state.board:
            board_names_low.add(self.meta.normalize_name(u.name).lower())

        out: Dict[int, Dict[str, Any]] = {}
        for slot in state.available_shop():
            nm = self.meta.normalize_name(slot.name)
            low = nm.lower()
            cost = slot.cost or self.meta.unit_cost(nm)
            pinfo = pool_map.get(slot.slot, {"text": "", "color": "#94a3b8", "remaining": 0, "total": 0})
            cur_copies = copies_map.get(low, 0)

            tier_key = "none"
            color = "#334155"
            bg = "#0f172a"
            label = ""
            trait_hit = ""

            # 0. Nhạc cụ đặc biệt cho Baron Nashor (khi đang có Malzahar)
            if self.set19.highlight_mystical_instruments and any(tok in low for tok in SPECIAL_SHOP_TOKENS):
                tier_key, color, bg, label = "special", "#f59e0b", "#451a03", "★ NHẠC CỤ"
            # 1. Vàng: Nâng sao ngay (2/3 hoặc 8/9 bản)
            elif (cur_copies == 2 or cur_copies == 8) and (low in core_low or low in board_names_low or state.stage_num <= 3):
                star_lbl = "LÊN 3★" if cur_copies == 8 else "LÊN 2★"
                tier_key, color, bg, label = "star_up", "#facc15", "#713f12", star_lbl
            # 2. Xanh lá: Khung chính (Core)
            elif low in core_low:
                tier_key, color, bg, label = "core", "#22c55e", "#14532d", "CORE"
            else:
                # 3. Xanh ngọc: Kích hoạt hoặc nâng mốc Tộc/Hệ trên sân (ẩn từ cấp 9)
                if state.level < hide_trait_lvl and low not in board_names_low:
                    u_traits = self.meta.unit_traits.get(nm) or []
                    for tr in u_traits:
                        cur_t = int(state.traits.get(tr, 0))
                        bps = self.meta.trait_breakpoints.get(tr) or []
                        if cur_t > 0 and (cur_t + 1) in bps:
                            trait_hit = f"{tr} {cur_t + 1}"
                            break
                if trait_hit:
                    tier_key, color, bg, label = "trait", "#06b6d4", "#164e63", f"+{trait_hit}"
                # 4. Tím: Linh hoạt / Xoay bài (tướng core bài #2 hoặc 4–5 vàng nổ sớm)
                elif low in sec_low or (cost >= 4 and state.level <= 7):
                    tier_key, color, bg, label = "pivot", "#a855f7", "#3b0764", "XOAY"

            out[slot.slot] = {
                "slot": slot.slot,
                "name": nm,
                "cost": cost,
                "tier": tier_key,
                "color": color,
                "bg": bg,
                "label": label,
                "trait_triggered": trait_hit,
                "pool_text": pinfo["text"],
                "pool_color": pinfo["color"],
                "remaining": pinfo.get("remaining", 0),
                "total": pinfo.get("total", 0),
            }
        return out

    # -------------------------------------------------------------- 7. Lộ trình 3 giai đoạn (Stage 2 -> Stage 3 -> Cap Board)
    def build_roadmap(self, target_comp: CompMeta) -> Dict[str, Any]:
        role = infer_carry_role(target_comp.bis_items.get(target_comp.carry, []))
        opener = EARLY_GAME_OPENERS.get(role, EARLY_GAME_OPENERS["ad_as"])
        stage2 = list(target_comp.early_units[:4]) if target_comp.early_units else list(opener["stage2"])
        stage3 = list(target_comp.core_units[:6])
        cap_add = list(target_comp.flex_units[:3])
        return {
            "archetype": role,
            "early": {
                "title": f"Stage 2 (Cấp 4–5) · {opener['title']}",
                "units": stage2,
                "item_holder": opener["item_holder"],
                "tank_holder": opener["tank_holder"],
                "tip": opener["tip"],
            },
            "mid": {
                "title": "Stage 3 (Cấp 6–7) · Cầu nối giữ máu",
                "units": stage3,
                "tip": f"Ổn định 2★ cho hàng trước ({target_comp.main_tank}) và bắt đầu ghép đồ cho {target_comp.carry}.",
            },
            "late": {
                "title": "Stage 5+ (Cấp 9–10) · Đỉnh bàn đấu (Cap Board)",
                "units": list(target_comp.core_units) + cap_add,
                "add_units": cap_add,
                "tip": f"Khi lên cấp 9–10, ưu tiên kẹp thêm {', '.join(cap_add) or 'tướng 5 vàng đa dụng 2★'} để tranh Top 1.",
            },
        }

    # -------------------------------------------------------------- 8. Mua/Bán, Lên sân & Xếp vị trí 4x7 (có Spotlight Hex + Counter Matchmaking)
    def plan_board_and_shop(
        self,
        state: GameState,
        target_comp: CompMeta,
        memory: MatchMemory,
        counter_hints: Optional[Dict[str, Any]] = None,
    ) -> Tuple[List[str], List[str], List[str], List[str], List[str], Dict[str, List[int]]]:
        core_set = set(target_comp.core_units)
        flex_set = set(target_comp.flex_units) | (set(target_comp.early_units) if state.stage_num <= 3 else set())
        wanted = core_set | flex_set

        copies = Counter(self.meta.normalize_name(u.name) for u in state.all_units())
        gold_left = state.gold
        buy: List[str] = []
        for slot in state.available_shop():
            nm = self.meta.normalize_name(slot.name)
            cost = slot.cost or self.meta.unit_cost(nm)
            is_pair = copies[nm] >= 2 and state.stage_num <= 3
            if (nm in wanted or is_pair) and gold_left >= cost:
                buy.append(nm)
                gold_left -= cost
                copies[nm] += 1

        protected = set(memory.protected_units) | core_set
        sell: List[str] = []
        for u in state.bench:
            nm = self.meta.normalize_name(u.name)
            if nm in protected or u.items or u.stars >= 2:
                continue
            if nm not in wanted:
                sell.append(nm)

        all_u = list(state.board) + list(state.bench)
        sell_counter = Counter(sell)
        candidates: List[Tuple[float, UnitState]] = []
        for u in all_u:
            nm = self.meta.normalize_name(u.name)
            if sell_counter[nm] > 0 and u in state.bench:
                sell_counter[nm] -= 1
                continue
            val = u.stars * 25.0 + u.cost * 5.0 + len(u.items) * 14.0
            if nm == target_comp.carry:
                val += 40.0
            elif nm == target_comp.main_tank:
                val += 30.0
            elif nm in core_set:
                val += 22.0
            elif nm in flex_set:
                val += 10.0
            candidates.append((val, u))

        candidates.sort(key=lambda x: x[0], reverse=True)
        chosen_board: List[UnitState] = []
        seen_board_names = set()
        for _, u in candidates:
            if len(chosen_board) >= state.max_units:
                break
            nm = self.meta.normalize_name(u.name)
            if nm not in seen_board_names:
                chosen_board.append(u)
                seen_board_names.add(nm)
        for _, u in candidates:
            if len(chosen_board) >= state.max_units:
                break
            if u not in chosen_board:
                chosen_board.append(u)

        cur_board_set = {id(u) for u in state.board}
        new_board_set = {id(u) for u in chosen_board}
        units_in = [u.name for u in chosen_board if id(u) not in cur_board_set]
        units_out = [u.name for u in state.board if id(u) not in new_board_set]

        front_ref = set(target_comp.frontline)
        back_ref = set(target_comp.backline)
        front_units: List[UnitState] = []
        back_units: List[UnitState] = []
        for u in chosen_board:
            nm = self.meta.normalize_name(u.name)
            if nm in front_ref or (nm not in back_ref and nm == target_comp.main_tank):
                front_units.append(u)
            else:
                back_units.append(u)

        ch = counter_hints or {}
        tags = ch.get("tags") or {}
        enemy_side = state.enemy_carry_side
        if enemy_side == "unknown" and ch.get("dominant_carry_side") in ("left", "right"):
            enemy_side = ch["dominant_carry_side"]

        positions: Dict[str, List[int]] = {}
        occupied = set()

        # Ưu tiên đặt Carry vào ô đặc biệt Spotlight Hex (Beach Pop / Manager) nếu người chơi đã đánh dấu!
        spotlights = list(state.special_hexes or self.set19.spotlight_hexes or [])
        carry_obj = next((u for u in chosen_board if u.name == target_comp.carry), None)
        if spotlights and carry_obj is not None:
            sr, sc = int(spotlights[0][0]), int(spotlights[0][1])
            positions[carry_obj.name] = [sr, sc]
            occupied.add((sr, sc))

        # Hàng trước: kéo Tank chính thẳng mặt phía Carry địch nếu có thông tin scout; giãn ô nếu gặp AoE CC
        if enemy_side == "left":
            front_cols = [1, 2, 0, 3, 4, 5, 6]
        elif enemy_side == "right":
            front_cols = [5, 4, 6, 3, 2, 1, 0]
        elif tags.get("aoe_cc"):
            front_cols = [0, 3, 6, 2, 4, 1, 5]
        else:
            front_cols = [3, 2, 4, 1, 5, 0, 6]

        front_units.sort(key=lambda u: (0 if u.name == target_comp.main_tank else 1, -u.stars, -len(u.items)))
        for u in front_units:
            if u.name in positions:
                continue
            for r in (0, 1):
                placed = False
                for c in front_cols:
                    if (r, c) not in occupied:
                        positions[u.name] = [r, c]
                        occupied.add((r, c))
                        placed = True
                        break
                if placed:
                    break

        # Hàng sau: né phía Carry địch; dịch vào 1 ô nếu gặp corner_beam (nhường góc cho tướng mồi)
        carry_side = "left" if enemy_side == "right" else "right"
        if tags.get("corner_beam"):
            back_cols = [5, 6, 1, 0, 4, 2, 3] if carry_side == "right" else [1, 0, 5, 6, 2, 4, 3]
        elif tags.get("backline_jumper"):
            back_cols = [6, 5, 4, 0, 1, 2, 3] if carry_side == "right" else [0, 1, 2, 6, 5, 4, 3]
        else:
            back_cols = [6, 5, 0, 1, 4, 2, 3] if carry_side == "right" else [0, 1, 6, 5, 2, 4, 3]

        back_units.sort(key=lambda u: (0 if u.name == target_comp.carry else 1, -u.stars, -len(u.items)))
        for u in back_units:
            if u.name in positions:
                continue
            for r in (3, 2):
                placed = False
                for c in back_cols:
                    if (r, c) not in occupied:
                        positions[u.name] = [r, c]
                        occupied.add((r, c))
                        placed = True
                        break
                if placed:
                    break

        return buy, sell, units_in, units_out, [u.name for u in front_units], positions

    # -------------------------------------------------------------- 9. Tổng hợp kế hoạch hoàn chỉnh
    def build_plan(
        self,
        state: GameState,
        memory: MatchMemory,
        pinned_comp: str = "",
        counter_hints: Optional[Dict[str, Any]] = None,
    ) -> RoundPlan:
        ranked_comps = self.score_comps(state, memory, pinned_comp=pinned_comp)
        top_entry = ranked_comps[0]
        target_comp: CompMeta = top_entry["comp"]
        sec_comp: Optional[CompMeta] = ranked_comps[1]["comp"] if len(ranked_comps) > 1 else None

        action, roll_budget, eco_reason = self.decide_economy(state, target_comp)
        interest_plan = self.compute_interest_and_streak(state, target_comp, memory)
        xp_plan = self.compute_xp_plan(state)
        buy, sell, u_in, u_out, front, positions = self.plan_board_and_shop(state, target_comp, memory, counter_hints=counter_hints)
        to_craft, items_map, item_utility = self.plan_items(state, target_comp)
        consumables = self.plan_consumables(state, target_comp)
        aug_res = self.pick_augment(state, target_comp)
        roadmap = self.build_roadmap(target_comp)
        pivot_diff = self.build_pivot_diff(state, ranked_comps)
        strength = compute_board_strength(state, self.meta, target_comp=target_comp)

        pivot_options = [
            {
                "name": e["name"],
                "tier": e["tier"],
                "avg_place": e["avg_place"],
                "patch_badge": e.get("patch_badge", ""),
                "avg_place_delta": e.get("avg_place_delta", 0.0),
                "score": e["score"],
                "carry": e["carry"],
                "contested": e["contested"],
                "pinned": e.get("pinned", False),
                "reason": e["reason"],
            }
            for e in ranked_comps[:3]
        ]

        warnings: List[str] = []
        if not top_entry.get("pinned") and top_entry["contested"] >= int(self.cfg.get("contested_pivot_threshold", 2)):
            alt = ranked_comps[1]["name"] if len(ranked_comps) > 1 else "bài linh hoạt"
            warnings.append(f"Cảnh báo: {target_comp.carry} bị {top_entry['contested']} nhà tranh — cân nhắc xoay sang {alt}!")

        eff_panic = max(18, int(self.cfg.get("panic_hp_threshold", 32)) + (self.set19.panic_hp_adjustment() if self.set19 else 0))
        if state.hp <= eff_panic:
            warnings.append(f"Báo động máu thấp ({state.hp} HP): ưu tiên nâng cấp sức mạnh ngay để giữ Top 4.")

        if interest_plan.get("tip"):
            warnings.append(interest_plan["tip"])

        has_remover = any(self.meta.normalize_name(x).lower() in SPECIAL_CONSUMABLES for x in state.items_bench)
        carry_u = next((u for u in state.all_units() if u.name == target_comp.carry), None)
        if has_remover and carry_u and len(carry_u.items) >= 3:
            warnings.append(f"Có Nam châm tháo đồ (Magnetic Remover): có thể tháo đồ tạm trên {target_comp.carry} để lắp đồ Ánh Sáng / BIS chuẩn.")

        if self.set19:
            warnings.extend(
                self.set19.evaluate_unlockables(
                    state,
                    target_comp.core_units,
                    target_comp_name=target_comp.name,
                    unit_traits=self.meta.unit_traits,
                )
            )

        shop_highlights = self.classify_shop_cards(state, target_comp, sec_comp)

        roll_odds: Dict[str, Any] = {}
        if target_comp.carry:
            owned_carry_copies = sum(
                (1 if u.stars == 1 else (3 if u.stars == 2 else 9))
                for u in state.all_units()
                if self.meta.normalize_name(u.name) == target_comp.carry
            )
            xp_left = max(0, state.xp_max - state.xp_cur) if state.xp_max > 0 else 0
            roll_odds = analyze_carry_roll_odds(
                unit_name=target_comp.carry,
                unit_cost=self.meta.unit_cost(target_comp.carry),
                level=state.level,
                gold=roll_budget if roll_budget >= 2 else state.gold,
                owned_copies=owned_carry_copies,
                contested_players=state.contested_units.get(target_comp.carry, 0),
                xp_to_next=xp_left,
            )
            if roll_odds.get("pool_warning"):
                warnings.append(roll_odds["pool_warning"])

        reasoning_parts = [
            f"Bài tối ưu: {target_comp.name} ({target_comp.tier}, Avg {target_comp.avg_place}, {target_comp.playstyle}).",
            eco_reason,
        ]
        if interest_plan.get("streak_advice"):
            reasoning_parts.append(interest_plan["streak_advice"])
        if to_craft:
            craft_str = ", ".join(f"{x['item']} -> {x['holder']}" for x in to_craft)
            reasoning_parts.append(f"Ghép đồ ngay: {craft_str}.")
        elif item_utility.get("early_slams"):
            sl = item_utility["early_slams"][0]
            reasoning_parts.append(f"Early Slam gợi ý: {sl['item']} ({sl['comp1']}+{sl['comp2']}).")
        if consumables:
            reasoning_parts.append(" ".join(c["reason"] for c in consumables))
        if aug_res:
            reasoning_parts.append(aug_res[2] + ".")
        if strength.get("cap_gap_advice"):
            reasoning_parts.append(strength["cap_gap_advice"])

        return RoundPlan(
            action=action,
            roll_budget=roll_budget,
            buy=buy,
            sell=sell,
            units_in=u_in,
            units_out=u_out,
            carry=target_comp.carry,
            target_comp=target_comp.name,
            pivot_options=pivot_options,
            items_to_craft=to_craft,
            items_map=items_map,
            front=front,
            positions=positions,
            augment_pick=aug_res[0] if aug_res else None,
            augment_rerolls=list(aug_res[1]) if aug_res else [],
            reasoning=" ".join(reasoning_parts),
            warnings=warnings,
            source="tactical_only",
            use_consumables=consumables,
            roll_odds=roll_odds,
            shop_highlights=shop_highlights,
            interest_plan=interest_plan,
            xp_plan=xp_plan,
            board_strength=strength,
            roadmap=roadmap,
            item_utility=item_utility,
            counter_tips=list((counter_hints or {}).get("tips") or []),
            pivot_diff=pivot_diff,
            set19_status=self.set19.status_dict() if self.set19 else {},
        )
