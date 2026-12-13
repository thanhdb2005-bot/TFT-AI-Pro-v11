"""Mô hình dữ liệu chuẩn cho TFT-AI-Pro (trạng thái ván đấu, kế hoạch vòng, dữ liệu Meta)."""

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any


@dataclass
class UnitState:
    name: str
    stars: int = 1
    cost: int = 1
    items: List[str] = field(default_factory=list)
    slot: Optional[int] = None  # bench: 0..8, board: (row*7 + col) 0..27

    def to_short_str(self) -> str:
        s = f"{self.name} {self.stars}★"
        if self.items:
            s += f" [{', '.join(self.items)}]"
        return s


@dataclass
class ShopSlot:
    slot: int           # 0..4
    name: str
    cost: int = 1
    purchased: bool = False


@dataclass
class AugmentOption:
    index: int          # 1..3
    name: str
    description: str = ""
    tier_overall: str = ""
    tier_comp: str = ""
    avg_place: Optional[float] = None


@dataclass
class GameState:
    stage: str = "2-1"                 # vd "4-3"
    phase: str = "planning"            # lobby|accept|loading|carousel|planning|augment|combat|ended
    level: int = 4
    xp_cur: int = 0
    xp_max: int = 10
    gold: int = 10
    hp: int = 100
    max_units: int = 4
    streak: int = 0                    # >0 thắng liên tiếp, <0 thua liên tiếp
    board: List[UnitState] = field(default_factory=list)
    bench: List[UnitState] = field(default_factory=list)
    items_bench: List[str] = field(default_factory=list)
    shop: List[ShopSlot] = field(default_factory=list)
    traits: Dict[str, int] = field(default_factory=dict)
    augments_chosen: List[str] = field(default_factory=list)
    augment_choices: List[AugmentOption] = field(default_factory=list)
    augment_rerolled_slots: List[int] = field(default_factory=list)
    contested_units: Dict[str, int] = field(default_factory=dict)  # {unit_name: số nhà tranh}
    enemy_carry_side: str = "unknown"  # left | right | unknown
    encounter_text: str = ""           # văn bản Opening Encounter đọc ở vòng 1-x/2-1
    special_hexes: List[List[int]] = field(default_factory=list)  # ô Beach Pop / Spotlight Hex [r, c]
    pinned_comp: str = ""              # tên đội hình đang được người chơi ghim cứng
    top4_bench_level: Optional[float] = None
    top4_bench_hp: Optional[int] = None

    @property
    def stage_num(self) -> int:
        try:
            return int(self.stage.split("-")[0])
        except Exception:
            return 2

    @property
    def round_num(self) -> int:
        try:
            return int(self.stage.split("-")[1])
        except Exception:
            return 1

    def all_units(self) -> List[UnitState]:
        return list(self.board) + list(self.bench)

    def available_shop(self) -> List[ShopSlot]:
        return [s for s in self.shop if not s.purchased and s.name]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class CompMeta:
    name: str
    tier: str = "A"                    # S, A, B, C
    avg_place: float = 4.20
    top4_rate: float = 55.0
    win_rate: float = 12.0
    playstyle: str = "Fast 8"          # Slow Roll 5/6/7 | Fast 8 | Fast 9 | Standard
    core_units: List[str] = field(default_factory=list)
    flex_units: List[str] = field(default_factory=list)
    carry: str = ""
    secondary_carry: str = ""
    main_tank: str = ""
    frontline: List[str] = field(default_factory=list)
    backline: List[str] = field(default_factory=list)
    bis_items: Dict[str, List[str]] = field(default_factory=dict)
    best_augments: List[str] = field(default_factory=list)
    early_units: List[str] = field(default_factory=list)
    source: str = "MetaTFT"
    patch_badge: str = ""              # BUFF | NERF | NEW | STABLE
    avg_place_delta: float = 0.0


@dataclass
class RoundPlan:
    action: str = "save"               # save | level | roll
    roll_budget: int = 0               # tối đa bao nhiêu vàng được phép roll vòng này
    buy: List[str] = field(default_factory=list)
    sell: List[str] = field(default_factory=list)
    units_in: List[str] = field(default_factory=list)
    units_out: List[str] = field(default_factory=list)
    carry: str = ""
    target_comp: str = ""
    pivot_options: List[Dict[str, Any]] = field(default_factory=list)
    items_to_craft: List[Dict[str, str]] = field(default_factory=list)  # [{item, comp1, comp2, holder}]
    items_map: Dict[str, List[str]] = field(default_factory=dict)
    front: List[str] = field(default_factory=list)
    positions: Dict[str, List[int]] = field(default_factory=dict)       # {unit_name: [row, col]} row 0=front..3=back
    augment_pick: Optional[int] = None
    augment_rerolls: List[int] = field(default_factory=list)  # danh sách ô lõi 1..3 nên bấm roll lại trước khi chốt
    reasoning: str = ""
    warnings: List[str] = field(default_factory=list)
    source: str = "hybrid"             # hybrid | llm | tactical_only
    brain_tier: str = "tactical_only"  # smart_vision | smart | fast_vision | fast | tactical_only
    model_used: str = "tactical_engine"
    latency_ms: int = 0
    route_reason: str = ""
    vision_used: bool = False
    vision_notes: str = ""
    llm_error: str = ""
    use_consumables: List[Dict[str, str]] = field(default_factory=list)
    carousel_advice: str = ""
    cached_hit: bool = False
    roll_odds: Dict[str, Any] = field(default_factory=dict)
    shop_highlights: Dict[int, Dict[str, Any]] = field(default_factory=dict)
    interest_plan: Dict[str, Any] = field(default_factory=dict)
    xp_plan: Dict[str, Any] = field(default_factory=dict)
    board_strength: Dict[str, Any] = field(default_factory=dict)
    roadmap: Dict[str, Any] = field(default_factory=dict)
    team_codes: Dict[str, str] = field(default_factory=dict)
    item_utility: Dict[str, Any] = field(default_factory=dict)
    next_opponents: List[Dict[str, Any]] = field(default_factory=list)
    counter_tips: List[str] = field(default_factory=list)
    pivot_diff: List[Dict[str, Any]] = field(default_factory=list)
    set19_status: Dict[str, Any] = field(default_factory=dict)
    fast_rolldown: bool = False

    def to_compatible_json(self) -> Dict[str, Any]:
        """Xuất định dạng tương thích 100% với 34306/LLM_TFT + mở rộng trường nâng cao."""
        return {
            "action": self.action,
            "roll_budget": self.roll_budget,
            "buy": self.buy,
            "sell": self.sell,
            "in": self.units_in,
            "out": self.units_out,
            "carry": self.carry,
            "target_comp": self.target_comp,
            "items": self.items_map,
            "items_to_craft": self.items_to_craft,
            "front": self.front,
            "positions": self.positions,
            "augment_pick": self.augment_pick,
            "augment_rerolls": self.augment_rerolls,
            "pivot_options": self.pivot_options,
            "reasoning": self.reasoning,
            "warnings": self.warnings,
            "source": self.source,
            "brain_tier": self.brain_tier,
            "model_used": self.model_used,
            "latency_ms": self.latency_ms,
            "route_reason": self.route_reason,
            "vision_used": self.vision_used,
            "vision_notes": self.vision_notes,
            "llm_error": self.llm_error,
            "use_consumables": self.use_consumables,
            "carousel_advice": self.carousel_advice,
            "cached_hit": self.cached_hit,
            "roll_odds": self.roll_odds,
            "shop_highlights": {str(k): v for k, v in self.shop_highlights.items()},
            "interest_plan": self.interest_plan,
            "xp_plan": self.xp_plan,
            "board_strength": self.board_strength,
            "roadmap": self.roadmap,
            "team_codes": self.team_codes,
            "item_utility": self.item_utility,
            "next_opponents": self.next_opponents,
            "counter_tips": self.counter_tips,
            "pivot_diff": self.pivot_diff,
            "set19_status": self.set19_status,
            "fast_rolldown": self.fast_rolldown,
        }
