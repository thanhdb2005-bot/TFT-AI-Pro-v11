"""Tầng 4: Hậu kiểm & Hợp nhất (Validator) — chặn triệt để các pha xử lý 'ngáo' của LLM nhỏ."""

from typing import Any, Dict, List, Optional

from .memory import MatchMemory
from .meta_fetcher import MetaHub
from .models import GameState, RoundPlan, ShopSlot
from .state_ledger import StateLedger
from .tactical_engine import TacticalEngine


def merge_and_validate(
    state: GameState,
    tactical: RoundPlan,
    llm_json: Optional[Dict[str, Any]],
    llm_think: str,
    memory: MatchMemory,
    meta: MetaHub,
    config: Dict[str, Any],
) -> RoundPlan:
    """Hợp nhất quyết định của LLM vào kế hoạch Tactical và kiểm duyệt toàn bộ ràng buộc thực tế."""
    plan = RoundPlan(
        action=tactical.action,
        roll_budget=tactical.roll_budget,
        buy=list(tactical.buy),
        sell=list(tactical.sell),
        units_in=list(tactical.units_in),
        units_out=list(tactical.units_out),
        carry=tactical.carry,
        target_comp=tactical.target_comp,
        pivot_options=list(tactical.pivot_options),
        items_to_craft=list(tactical.items_to_craft),
        items_map=dict(tactical.items_map),
        front=list(tactical.front),
        positions=dict(tactical.positions),
        augment_pick=tactical.augment_pick,
        augment_rerolls=list(tactical.augment_rerolls),
        use_consumables=list(tactical.use_consumables),
        carousel_advice=tactical.carousel_advice,
        roll_odds=dict(tactical.roll_odds),
        shop_highlights=dict(tactical.shop_highlights),
        interest_plan=dict(tactical.interest_plan),
        xp_plan=dict(tactical.xp_plan),
        board_strength=dict(tactical.board_strength),
        roadmap=dict(tactical.roadmap),
        team_codes=dict(tactical.team_codes),
        item_utility=dict(tactical.item_utility),
        next_opponents=list(tactical.next_opponents),
        counter_tips=list(tactical.counter_tips),
        pivot_diff=list(tactical.pivot_diff),
        set19_status=dict(tactical.set19_status),
        fast_rolldown=bool(tactical.fast_rolldown),
        reasoning=tactical.reasoning,
        warnings=list(tactical.warnings),
        source="tactical_only",
    )

    if not isinstance(llm_json, dict) or not llm_json:
        return plan

    plan.source = "hybrid"
    ai_note = llm_think or str(llm_json.get("reason") or "").strip()
    if ai_note:
        plan.reasoning = f"[AI] {ai_note} | [Tactical] {tactical.reasoning}"

    # 0. Xử lý quan sát trực tiếp từ Vision-LLM (sửa sót OCR/OpenCV & hướng xếp bài địch)
    v_notes = str(llm_json.get("vision_notes") or "").strip()
    if v_notes:
        plan.vision_notes = v_notes[:240]
    v_patch = llm_json.get("vision_patch")
    rebuilt: Optional[RoundPlan] = None
    if isinstance(v_patch, dict):
        ledger = StateLedger(meta)
        l_notes = ledger.reconcile_vision_patch(state, v_patch)
        s_notes = ledger.consolidate_star_ups(state)
        for note in l_notes + s_notes:
            plan.warnings.append(note)

        if l_notes or s_notes:
            rebuilt = TacticalEngine(meta, config).build_plan(state, memory)
            board_changed = (
                rebuilt.target_comp != tactical.target_comp
                or not plan.positions
                or any("tướng trên sàn" in n for n in l_notes)
                or bool(s_notes)
            )
            plan.target_comp = rebuilt.target_comp
            plan.pivot_options = list(rebuilt.pivot_options)
            plan.items_to_craft = list(rebuilt.items_to_craft)
            plan.items_map = dict(rebuilt.items_map)
            if board_changed:
                plan.front = list(rebuilt.front)
                plan.positions = dict(rebuilt.positions)
            else:
                for k, v in rebuilt.positions.items():
                    plan.positions.setdefault(k, v)
            plan.shop_highlights = dict(rebuilt.shop_highlights)
            plan.roll_odds = dict(rebuilt.roll_odds)
            plan.interest_plan = dict(rebuilt.interest_plan)
            plan.xp_plan = dict(rebuilt.xp_plan)
            plan.board_strength = dict(rebuilt.board_strength)
            plan.roadmap = dict(rebuilt.roadmap)
            plan.item_utility = dict(rebuilt.item_utility)
            plan.use_consumables = list(rebuilt.use_consumables)
            plan.action = rebuilt.action
            plan.roll_budget = rebuilt.roll_budget
            if not memory.locked_carry:
                plan.carry = rebuilt.carry
            if not tactical.buy and rebuilt.buy:
                plan.buy = list(rebuilt.buy)

        eside = str(v_patch.get("enemy_carry_side") or "").strip().lower()
        if eside in ("left", "right"):
            state.enemy_carry_side = eside
            # Nếu Vision thấy carry địch đứng cùng bên với carry ta -> tự động đảo góc an toàn
            if plan.carry and plan.carry in plan.positions:
                r, c = plan.positions[plan.carry]
                if (eside == "right" and c >= 4) or (eside == "left" and c <= 2):
                    plan.positions[plan.carry] = [r, 6 - c]
                    plan.warnings.append(f"Vision: Đã đổi góc {plan.carry} sang cột {6 - c} để né carry địch bên {eside}.")

    # 1. Kiểm duyệt chọn Lõi công nghệ & quyết định Roll Lõi (Augment Vision + Reroll)
    if state.phase == "augment" or "pick" in llm_json or "reroll" in llm_json:
        obs_augs = llm_json.get("observed_augments")
        if isinstance(obs_augs, list):
            for idx_a, raw_anm in enumerate(obs_augs[:3]):
                clean_anm = str(raw_anm or "").strip()
                if clean_anm and idx_a < len(state.augment_choices):
                    state.augment_choices[idx_a].name = clean_anm
        if isinstance(llm_json.get("reroll"), list):
            already = set(state.augment_rerolled_slots or [])
            valid_rr: List[int] = []
            for r_idx in llm_json["reroll"]:
                try:
                    ri = int(r_idx)
                    if 1 <= ri <= 3 and ri not in already and ri not in valid_rr:
                        valid_rr.append(ri)
                except Exception:
                    pass
            plan.augment_rerolls = valid_rr
        if "pick" in llm_json and state.augment_choices:
            try:
                p = int(llm_json["pick"])
                if 1 <= p <= len(state.augment_choices):
                    plan.augment_pick = p
            except Exception:
                pass
        return plan

    # 2. Kiểm duyệt hành động kinh tế (save | level | roll)
    eff_tactical_action = rebuilt.action if rebuilt is not None else tactical.action
    llm_act = str(llm_json.get("action") or "").strip().lower()
    if llm_act in ("save", "level", "roll"):
        # Không cho LLM giữ tiền 'save' khi máu đã rơi vào vùng nguy hiểm chết ngay
        panic_hp = int(config.get("panic_hp_threshold", 32))
        if state.hp <= panic_hp and llm_act == "save" and eff_tactical_action == "roll":
            plan.warnings.append("Validator: Chặn LLM chọn 'save' vì máu nguy hiểm, ép 'roll' cứu top.")
        else:
            plan.action = llm_act
            if llm_act == "roll" and plan.roll_budget <= 0:
                plan.roll_budget = max(4, state.gold - 30 if state.hp > 45 else state.gold)

    # 3. Kiểm duyệt danh sách MUA: chỉ cho phép mua tướng thực sự có trong Shop và đủ vàng (hỗ trợ shop từ Vision-LLM khi OCR trống)
    shop_avail = {meta.normalize_name(s.name): (s.cost or meta.unit_cost(s.name)) for s in state.available_shop()}
    tactical_buy = rebuilt.buy if rebuilt is not None else tactical.buy
    if isinstance(llm_json.get("buy"), list):
        valid_buy: List[str] = []
        gold_left = state.gold
        allow_vision_shop = (not shop_avail) and isinstance(v_patch, dict)
        for raw_u in llm_json["buy"]:
            u = meta.normalize_name(str(raw_u))
            if u in shop_avail and gold_left >= shop_avail[u]:
                valid_buy.append(u)
                gold_left -= shop_avail[u]
            elif allow_vision_shop and u in meta.unit_costs:
                ucost = meta.unit_cost(u)
                if gold_left >= ucost:
                    valid_buy.append(u)
                    gold_left -= ucost
                    if len(state.shop) < 5:
                        state.shop.append(ShopSlot(slot=len(state.shop), name=u, cost=ucost))
        # Luôn giữ thêm tướng core đang có trong shop mà LLM bỏ sót
        for u in tactical_buy:
            if u not in valid_buy and u in shop_avail and gold_left >= shop_avail[u]:
                valid_buy.append(u)
                gold_left -= shop_avail[u]
        plan.buy = valid_buy

    # 4. Kiểm duyệt danh sách BÁN: tuyệt đối cấm bán carry khóa, tướng 2★/3★ hoặc tướng đang cầm đồ
    bench_map = {meta.normalize_name(u.name): u for u in state.bench}
    protected = set(memory.protected_units)
    if memory.locked_carry:
        protected.add(meta.normalize_name(memory.locked_carry))
    if plan.carry:
        protected.add(meta.normalize_name(plan.carry))

    if isinstance(llm_json.get("sell"), list):
        safe_sell: List[str] = []
        for raw_u in llm_json["sell"]:
            u = meta.normalize_name(str(raw_u))
            bu = bench_map.get(u)
            if not bu:
                continue
            if u in protected or bu.stars >= 2 or len(bu.items) > 0:
                plan.warnings.append(f"Validator: Chặn LLM bán nhầm tướng quan trọng '{u}'.")
                continue
            if u not in safe_sell:
                safe_sell.append(u)
        plan.sell = safe_sell

    # 5. Khóa Carry nhất quán xuyên suốt các vòng
    llm_carry = meta.normalize_name(str(llm_json.get("carry") or ""))
    if memory.locked_carry and memory.should_keep_lock(
        state, state.contested_units.get(memory.locked_carry, 0), int(config.get("contested_pivot_threshold", 2))
    ):
        if llm_carry and llm_carry != memory.locked_carry:
            plan.warnings.append(f"Validator: Giữ nguyên Carry khóa '{memory.locked_carry}' (chặn LLM đổi sang '{llm_carry}').")
        plan.carry = memory.locked_carry
    elif llm_carry:
        all_known = {meta.normalize_name(u.name) for u in state.all_units()} | set(shop_avail.keys())
        if llm_carry in all_known or llm_carry == tactical.carry:
            plan.carry = llm_carry

    # 6. Kiểm duyệt in / out không vượt quá giới hạn quân ra sân (max_units)
    if isinstance(llm_json.get("in"), list) and isinstance(llm_json.get("out"), list):
        bench_names = {meta.normalize_name(u.name) for u in state.bench}
        board_names = {meta.normalize_name(u.name) for u in state.board}
        v_in = [meta.normalize_name(str(x)) for x in llm_json["in"] if meta.normalize_name(str(x)) in bench_names]
        v_out = [meta.normalize_name(str(x)) for x in llm_json["out"] if meta.normalize_name(str(x)) in board_names]
        projected_size = len(state.board) + len(v_in) - len(v_out)
        if 0 < projected_size <= state.max_units:
            plan.units_in = v_in
            plan.units_out = v_out

    return plan


