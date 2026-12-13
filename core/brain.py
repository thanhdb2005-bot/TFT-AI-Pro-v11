"""Facade thống nhất kết hợp 6 năng lực:
MetaHub + TacticalEngine (Set 19) + MatchMemory + State-Diff & QuotaGuard + Dual-Speed Vision-LLM + Validator.
"""

import copy
import time
from typing import Any, Dict, Optional

from .brain_router import BrainRouter
from .llm_client import CAROUSEL_VISION_PROMPT, LLMClient, build_rag_prompt
from .memory import MatchMemory
from .meta_fetcher import MetaHub
from .models import GameState, RoundPlan
from .quota_guard import QuotaGuard, compute_screenshot_hud_hash, compute_state_fingerprint
from .anvil_solver import solve_anvil_options
from .matchmaking import MatchmakingTracker
from .tactical_engine import TacticalEngine
from .team_planner import TeamPlannerCodec, save_custom_comp_entry
from .validator import merge_and_validate


class TFTBrain:
    def __init__(self, config: Dict[str, Any], meta: Optional[MetaHub] = None):
        self.cfg = config
        self.meta = meta or MetaHub(ttl_hours=float(config.get("meta_cache_ttl_hours", 6)))
        self.tactical = TacticalEngine(self.meta, config)
        self.memory = MatchMemory()
        self.router = BrainRouter(config)
        self.llm = LLMClient(config)
        self.quota = QuotaGuard()
        self.matchmaking = MatchmakingTracker()
        self.planner = TeamPlannerCodec(set_number=int(config.get('tft_set', 19)))
        self.planner.register_units(list(self.meta.unit_costs.keys()))
        self.pinned_comp: str = ''

        self._last_fp: str = ""
        self._last_plan: Optional[RoundPlan] = None
        self._carousel_advised_stages: set = set()

    def clear_cache(self) -> None:
        self._last_fp = ""
        self._last_plan = None
        self._carousel_advised_stages.clear()

    def decide(
        self,
        state: GameState,
        screenshot=None,
        force_smart: bool = False,
    ) -> RoundPlan:
        t0 = time.monotonic()
        if self.memory.detect_new_game(state):
            self.tactical.set19.reset()
            self.matchmaking.reset()
            self.router.reset_rolldown()
            self.clear_cache()

        # Tự nhận diện Opening Encounter Mùa 19 nếu OCR đọc được banner ở đầu trận
        if state.encounter_text and not self.tactical.set19.encounter_id:
            self.tactical.set19.detect_encounter_from_text(state.encounter_text)

        # Bộ lọc State-Diff Cache: kết hợp dấu vân tay trạng thái + chữ ký vùng HUD Shop/Stage trên ảnh thật
        base_fp = compute_state_fingerprint(state)
        hud_sig = compute_screenshot_hud_hash(screenshot)
        fp = f"{base_fp}:{hud_sig}" if hud_sig else base_fp
        if (
            self.cfg.get("enable_state_diff_cache", True)
            and not force_smart
            and fp == self._last_fp
            and self._last_plan is not None
        ):
            self.quota.record_cache_hit()
            cached = copy.copy(self._last_plan)
            cached.cached_hit = True
            cached.latency_ms = 0
            return cached

        # Quan sát thụ động biến thiên vàng để kích hoạt Fast Roll-Down Mode (<30ms, 100% Vanguard-Safe)
        fast_rd = self.router.observe_gold(state)

        # Kết hợp dữ liệu contested từ MatchmakingTracker (không ghi đè số lớn hơn)
        mm_hints = self.matchmaking.aggregate_counter_hints()
        for u_nm, u_cnt in (mm_hints.get("contested_from_tracker") or {}).items():
            if u_cnt > state.contested_units.get(u_nm, 0):
                state.contested_units[u_nm] = u_cnt

        # Bước 1: Tính toán nền bằng toán học & dữ liệu sống MetaTFT
        tactical_plan = self.tactical.build_plan(state, self.memory, pinned_comp=self.pinned_comp, counter_hints=mm_hints)
        tactical_plan.fast_rolldown = fast_rd
        tactical_plan.next_opponents = self.matchmaking.snapshot()["possible_next"]
        # Sinh mã Riot Team Planner (đơn & kép Dual-Line cho #1 + #2)
        if tactical_plan.pivot_options:
            c1_obj = next((c for c in self.meta.comps if c.name == tactical_plan.pivot_options[0]["name"]), None)
            c2_obj = next((c for c in self.meta.comps if len(tactical_plan.pivot_options) > 1 and c.name == tactical_plan.pivot_options[1]["name"]), None)
            if c1_obj:
                tactical_plan.team_codes = {
                    "single": self.planner.encode(c1_obj.core_units + c1_obj.flex_units),
                    "dual_line": self.planner.encode_dual_line(c1_obj.core_units, c2_obj.core_units if c2_obj else []),
                    "official_ids": self.planner.official_loaded,
                }
        top_score = tactical_plan.pivot_options[0]["score"] if tactical_plan.pivot_options else 0.0
        set19_summary = self.tactical.set19.summary_for_prompt()

        # Nhánh đặc biệt: Vòng Đi chợ (Carousel Vision — chỉ gọi 1 lần mỗi vòng X-4)
        if state.phase == "carousel":
            tactical_plan.route_reason = "Vòng Đi chợ (Carousel)"
            if (
                self.cfg.get("enable_carousel_vision", True)
                and screenshot is not None
                and self.llm.is_enabled()
                and not self.quota.is_cooling_down()
                and state.stage not in self._carousel_advised_stages
            ):
                self._carousel_advised_stages.add(state.stage)
                bis_hint = ", ".join(tactical_plan.items_map.get(tactical_plan.carry, [])[:3]) or "đồ Carry"
                c_prompt = (
                    f"{CAROUSEL_VISION_PROMPT}\n"
                    f"Đội hình đang theo: {tactical_plan.target_comp} (Carry: {tactical_plan.carry}, cần ghép: {bis_hint}). "
                    f"Mảnh đồ đang có: {', '.join(state.items_bench) or 'chưa có'}."
                )
                self.quota.record_api_call()
                _, c_obj, c_info = self.llm.query(c_prompt, tier="fast", screenshot=screenshot)
                if c_info.get("rate_limited"):
                    self.quota.record_rate_limit()
                elif c_info.get("ok") and isinstance(c_obj, dict):
                    self.quota.record_success()
                    adv = str(c_obj.get("advice") or "").strip()
                    p_it = str(c_obj.get("pick_item") or "").strip()
                    clk = str(c_obj.get("clock_pos") or "").strip()
                    tactical_plan.carousel_advice = adv or f"Ưu tiên nhặt {p_it} (hướng {clk})"
                    tactical_plan.vision_used = True
                    tactical_plan.brain_tier = "fast_vision"
                    tactical_plan.model_used = c_info.get("model") or "vision"
            tactical_plan.latency_ms = int((time.monotonic() - t0) * 1000)
            tactical_plan.cached_hit = False
            self._last_fp = fp
            self._last_plan = tactical_plan
            return tactical_plan

        # Bước 2: Định tuyến 2 tốc độ (Fast vs Smart Vision) + Kiểm tra Quota Guard
        tier, use_vision, route_reason = self.router.select_route(
            state=state,
            memory=self.memory,
            tactical_plan=tactical_plan,
            has_screenshot=screenshot is not None,
            force_smart=force_smart,
        )

        llm_think, llm_json = "", None
        used_tier = "tactical_only"
        model_used = "tactical_engine"
        vision_used = False
        llm_error = ""

        if tier in ("smart", "fast") and self.quota.is_cooling_down() and not force_smart:
            rem = self.quota.cooldown_remaining()
            route_reason = f"Quota Guard: Đang giãn nhịp sau HTTP 429 (còn {rem:.0f}s) -> chạy dự phòng Tactical Engine"
            tier = "tactical"

        if tier in ("smart", "fast") and self.llm.is_enabled():
            img_to_send = screenshot if use_vision else None
            prompt = build_rag_prompt(
                state, self.memory, tactical_plan,
                has_image=(img_to_send is not None),
                set19_summary=set19_summary,
            )
            self.quota.record_api_call()
            llm_think, llm_json, info = self.llm.query(prompt, tier=tier, screenshot=img_to_send)

            if info.get("rate_limited"):
                wait_s = self.quota.record_rate_limit()
                llm_error = info.get("error", "HTTP 429")
                route_reason += f" -> HTTP 429, giãn nhịp {wait_s:.0f}s"
            elif info.get("ok"):
                self.quota.record_success()
                vision_used = bool(info.get("vision_used"))
                model_used = info.get("model") or model_used
                used_tier = f"{tier}_vision" if vision_used else tier
            elif tier == "smart":
                llm_error = info.get("error", "")
                prompt_fb = build_rag_prompt(
                    state, self.memory, tactical_plan,
                    has_image=False,
                    set19_summary=set19_summary,
                )
                self.quota.record_api_call()
                llm_think, llm_json, info_fb = self.llm.query(prompt_fb, tier="fast", screenshot=None)
                if info_fb.get("rate_limited"):
                    self.quota.record_rate_limit()
                if info_fb.get("ok"):
                    self.quota.record_success()
                    model_used = info_fb.get("model") or model_used
                    used_tier = "fast"
                    route_reason += " -> Smart lỗi/timeout, tự dự phòng sang Tầng Nhanh"
                else:
                    llm_error = info_fb.get("error") or llm_error
                    route_reason += " -> LLM không phản hồi, tự dự phòng Tactical Engine"
            else:
                llm_error = info.get("error", "")

        # Bước 3: Hợp nhất & Hậu kiểm loại bỏ lỗi ngáo + áp dụng Vision Patch
        final_plan = merge_and_validate(
            state=state,
            tactical=tactical_plan,
            llm_json=llm_json,
            llm_think=llm_think,
            memory=self.memory,
            meta=self.meta,
            config=self.cfg,
        )
        final_plan.brain_tier = used_tier
        final_plan.model_used = model_used
        final_plan.latency_ms = int((time.monotonic() - t0) * 1000)
        final_plan.route_reason = route_reason
        final_plan.vision_used = vision_used
        final_plan.llm_error = llm_error
        final_plan.cached_hit = False

        # Bước 4: Cập nhật bộ nhớ xuyên suốt ván đấu & lưu cache State-Diff
        self.memory.update(state, final_plan, top_score=top_score)
        self._last_fp = fp
        self._last_plan = final_plan
        return final_plan

    def ask_coach(self, question: str, state: GameState, screenshot=None) -> Dict[str, Any]:
        """Hỏi đáp chiến thuật trực tiếp với Huấn luyện viên AI (kèm ngữ cảnh bàn đấu & MetaTFT hiện tại)."""
        q = (question or "").strip()
        if not q:
            return {"ok": False, "answer": "Hãy nhập câu hỏi chiến thuật.", "model": "tactical"}
        tactical_plan = self.tactical.build_plan(state, self.memory)
        top_comps = ", ".join(f"{c['name']} ({c['tier']}, Avg {c['avg_place']})" for c in tactical_plan.pivot_options[:3])
        s19 = self.tactical.set19.summary_for_prompt()
        ctx_prompt = (
            f"Bối cảnh trận hiện tại: Vòng {state.stage}, Cấp {state.level}, Vàng {state.gold}, Máu {state.hp}.\n"
            f"Trên sàn: {', '.join(u.to_short_str() for u in state.board) or 'Chưa rõ'}.\n"
            f"Hàng chờ: {', '.join(u.to_short_str() for u in state.bench) or 'Trống'}.\n"
            f"Đồ chờ: {', '.join(state.items_bench) or 'Không có'}.\n"
            f"Tộc/hệ: {', '.join(f'{k} {v}' for k, v in state.traits.items()) or 'Chưa rõ'}.\n"
            f"{self.memory.summary_for_prompt()}\n"
            + (f"Mùa 19: {s19}\n" if s19 else "")
            + f"Top 3 bài MetaTFT phù hợp: {top_comps}.\n\n"
            + f"Câu hỏi của người chơi: {q}"
        )
        ans, info = self.llm.ask_text(ctx_prompt, tier="fast", screenshot=screenshot)
        if info.get("ok") and ans:
            return {"ok": True, "answer": ans, "model": info.get("model", ""), "latency_ms": info.get("latency_ms", 0)}
        fb = (
            f"[Tactical Dự phòng] Dựa trên thế trận vòng {state.stage}, bài mạnh nhất hiện tại là {tactical_plan.target_comp} "
            f"(Carry: {tactical_plan.carry}, hành động kinh tế: {tactical_plan.action.upper()}). {tactical_plan.reasoning}"
        )
        return {"ok": True, "answer": fb, "model": "tactical_engine", "latency_ms": 0, "error": info.get("error", "")}

    def evaluate_augments(self, aug_names: list, state: GameState) -> Dict[str, Any]:
        """Chấm điểm nhanh 3 Lõi công nghệ (dùng ngay trong trận chỉ bằng cách gõ tên 3 lõi)."""
        from .models import AugmentOption
        opts = []
        for idx, raw_nm in enumerate(aug_names[:3], 1):
            nm = (raw_nm or "").strip()
            if not nm:
                continue
            matched = next((k for k in self.meta.augments if k.lower() == nm.lower()), nm)
            info = self.meta.augments.get(matched, {})
            opts.append(AugmentOption(
                index=idx,
                name=matched,
                tier_overall=str(info.get("tier") or ""),
                avg_place=info.get("avg_place"),
            ))
        if not opts:
            return {"ok": False, "error": "Cần nhập ít nhất 1 tên Lõi công nghệ."}

        aug_state = GameState(
            stage=state.stage,
            phase="augment",
            level=state.level,
            gold=state.gold,
            hp=state.hp,
            max_units=state.max_units,
            board=list(state.board),
            bench=list(state.bench),
            items_bench=list(state.items_bench),
            augments_chosen=list(state.augments_chosen),
            augment_choices=opts,
            contested_units=dict(state.contested_units),
        )
        plan = self.decide(aug_state, force_smart=True)
        picked = next((o for o in opts if o.index == plan.augment_pick), opts[0])
        return {
            "ok": True,
            "pick": picked.index,
            "picked_name": picked.name,
            "rerolls": list(plan.augment_rerolls),
            "options": [
                {"index": o.index, "name": o.name, "tier": o.tier_overall or "?", "avg_place": o.avg_place}
                for o in opts
            ],
            "reasoning": plan.reasoning,
            "model_used": plan.model_used,
            "latency_ms": plan.latency_ms,
        }

    def solve_anvil(self, options: list, state: GameState) -> Dict[str, Any]:
        return solve_anvil_options(options, state, self.meta, self.tactical, self.memory)

    def import_custom_comp(self, name: str, code_or_units: str, carry: str = "", playstyle: str = "Fast 8", tier: str = "S") -> Dict[str, Any]:
        raw = (code_or_units or "").strip()
        if not raw:
            return {"ok": False, "error": "Hãy dán Team Planner Code hoặc danh sách tên tướng cách nhau bằng dấu phẩy."}
        units = self.planner.decode(raw) if raw.lower().startswith(("01", "02")) and "," not in raw else [x.strip() for x in raw.split(",") if x.strip()]
        units = [self.meta.normalize_name(u) for u in units if u]
        if len(units) < 2:
            return {"ok": False, "error": "Không giải mã được tối thiểu 2 tướng hợp lệ."}
        entry = save_custom_comp_entry(name=name, units=units, carry=carry, playstyle=playstyle, tier=tier)
        self.meta.load()
        self.planner.register_units(list(self.meta.unit_costs.keys()))
        self.clear_cache()
        return {"ok": True, "comp": entry}
