"""Bộ giải Đe Trang Bị (Anvil), Ấn Tộc/Hệ (Emblem), Xẻng (Spatula) & Chảo Vàng (Frying Pan)."""

import copy
from typing import Any, Dict, List

from .items_intel import analyze_team_utility, infer_carry_role, score_item_delta
from .memory import MatchMemory
from .meta_fetcher import MetaHub, RADIANT_AND_ARTIFACT_PRIORITY
from .models import GameState


def solve_anvil_options(
    options: List[str],
    state: GameState,
    meta: MetaHub,
    tactical,
    memory: MatchMemory,
) -> Dict[str, Any]:
    """Mô phỏng lần lượt từng lựa chọn trong Đe / Hòm Ấn và xếp hạng theo mức tăng sức mạnh thực tế."""
    clean_opts = [meta.normalize_name(str(x)) for x in (options or []) if str(x).strip()]
    if not clean_opts:
        return {"ok": False, "error": "Hãy nhập 2–4 lựa chọn trong Đe / Hòm Ấn."}

    base_ranked = tactical.score_comps(state, memory)
    base_top = base_ranked[0]
    base_score = float(base_top["score"])
    base_by_name = {c["name"]: float(c["score"]) for c in base_ranked}

    owned_items = [meta.normalize_name(it) for u in state.all_units() for it in u.items]
    carry_bis = base_top["comp"].bis_items.get(base_top["carry"], [])
    carry_role = infer_carry_role(carry_bis)
    util = analyze_team_utility(owned_items, carry_role)
    covered = set(util["covered"])

    results: List[Dict[str, Any]] = []
    for raw_opt in clean_opts[:4]:
        low = raw_opt.lower()
        sim = copy.deepcopy(state)
        reasons: List[str] = []
        bonus = 0.0

        # Nhánh 1: Ấn tộc/hệ (Emblem)
        if "emblem" in low or "ấn " in low:
            trait_guess = raw_opt.replace("Emblem", "").replace("emblem", "").replace("Ấn ", "").replace("ấn ", "").strip()
            if trait_guess:
                cur_cnt = sim.traits.get(trait_guess, 0)
                new_cnt = cur_cnt + 1
                sim.traits[trait_guess] = new_cnt
                bps = meta.trait_breakpoints.get(trait_guess) or [2, 4, 6]
                if new_cnt in bps:
                    bonus += 16.0
                    reasons.append(f"Kích thẳng mốc {trait_guess} ({new_cnt})")
                elif any(b == new_cnt + 1 for b in bps):
                    bonus += 7.0
                    reasons.append(f"Tiến sát mốc {trait_guess} ({new_cnt}/{new_cnt+1})")
                else:
                    bonus += 5.0
                    reasons.append(f"+1 tộc/hệ {trait_guess}")
        # Nhánh 2: Xẻng Vàng / Chảo Vàng (Spatula / Frying Pan)
        elif low in ("spatula", "frying pan"):
            sim.items_bench.append(raw_opt)
            bonus += 13.0
            reasons.append("Mở hướng ghép Ấn tộc/hệ hoặc Vương Miện/Áo Choàng/Khiên Chiến Thuật (+1 slot sân)")
        # Nhánh 3: Đồ hoàn chỉnh / Ánh Sáng / Tạo tác hoặc Mảnh đồ
        else:
            sim.items_bench.append(raw_opt)
            if raw_opt in RADIANT_AND_ARTIFACT_PRIORITY or low.startswith("radiant ") or "ánh sáng" in low:
                bonus += 14.0
                reasons.append("Đồ Ánh Sáng / Tạo Tác sức mạnh đột biến")
            info_d = score_item_delta(raw_opt, carry_role, carry_bis, covered, set())
            if info_d["is_bis"]:
                bonus += 12.0
                reasons.append(f"Chuẩn BIS cho {base_top['carry']}")
            elif info_d["delta"] <= -0.10:
                bonus += 7.0
                reasons.append(f"Hợp vai trò {carry_role.upper()} (delta {info_d['delta']:+.2f})")
            if info_d["redundant"]:
                bonus -= 8.0
                reasons.append(info_d["note"])

            # Kiểm tra mảnh đồ mới có ghép thẳng ra món BIS từ kho mảnh đang có không
            for c_existing in state.items_bench:
                crafted = meta.craft_result(raw_opt, c_existing)
                if crafted and any(crafted.lower() == b.lower() for b in carry_bis):
                    bonus += 11.0
                    reasons.append(f"Ghép ngay {crafted} (+{c_existing}) cho {base_top['carry']}")
                    break

        sim_ranked = tactical.score_comps(sim, memory)
        best_sim = sim_ranked[0]
        comp_gain = round(float(best_sim["score"]) - base_by_name.get(best_sim["name"], base_score), 1)
        total_gain = round(comp_gain + bonus, 1)
        pivot_note = f" (gợi ý xoay sang {best_sim['name']})" if best_sim["name"] != base_top["name"] else f" (tối ưu cho {best_sim['name']})"
        results.append({
            "option": raw_opt,
            "score_gain": total_gain,
            "best_comp": best_sim["name"],
            "tier": best_sim["tier"],
            "reason": ("; ".join(reasons) if reasons else "Tăng giá trị đội hình") + pivot_note,
        })

    results.sort(key=lambda x: x["score_gain"], reverse=True)
    return {
        "ok": True,
        "recommended": results[0]["option"],
        "ranked": results,
    }
