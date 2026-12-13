"""Bộ xử lý chuyên sâu cơ chế TFT Mùa 19 (Prismatic Tour):
1) Opening Encounters (Prismatic Tour, Beat Drop, Lucky Treasures, Headliner, Superstar) -> chỉnh ngưỡng máu & tempo.
2) Unlockable Sniper đọc động từ data/set19_unlockables.json (17 luật chi tiết nạp sẵn + mở rộng tùy ý lên 32 tướng).
3) Cảnh báo khóa chéo K/DA Akali vs True Damage Akali, chế độ Baron Nashor (tô vàng Mystical Instruments khi có Malzahar),
   nhắc gắn tạm Giáp Lưới mở Alistar ở cấp 7, theo dõi nhánh Xayah (Gu Feng: Wukong / Janna / Lee Sin).
4) Cố vấn True Damage A-Side / B-Side & Heartsteel Bias theo máu/chuỗi + đánh dấu ô Beach Pop / Manager Spotlight Hex.
"""

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import DATA_DIR
from .models import GameState

UNLOCKABLES_FILE = DATA_DIR / "set19_unlockables.json"

OPENING_ENCOUNTERS: Dict[str, Dict[str, Any]] = {
    "prismatic_tour": {
        "name": "Prismatic Tour (Toàn Lõi Kim Cương)",
        "keywords": ["prismatic tour", "prismatic party", "lõi kim cương", "toàn kim cương"],
        "panic_hp_delta": +4,
        "eco_hint": "Lobby toàn Lõi Kim Cương: tốc độ trận đấu rất cao, ưu tiên giữ máu và chốt khung sớm ở 3-2/4-1.",
    },
    "beat_drop": {
        "name": "Beat Drop (Hòm đồ ở mốc 40 Máu)",
        "keywords": ["beat drop", "40 máu", "40 hp", "hòm đồ 40"],
        "panic_hp_delta": -4,
        "eco_hint": "Encounter Beat Drop: nhận hòm đồ mạnh khi chạm 40 máu — có thể tham thêm 1 nhịp lợi tức trước khi roll-down.",
    },
    "lucky_treasures": {
        "name": "Lucky Treasures (Hòm Ánh Sáng 3-5)",
        "keywords": ["lucky treasures", "kho báu may mắn", "hòm ánh sáng", "3-5"],
        "panic_hp_delta": 0,
        "eco_hint": "Encounter Lucky Treasures: vòng 3-5 nhận hòm đồ Ánh Sáng, chừa sẵn 1 slot đồ trống cho Carry/Tank chính.",
    },
    "headliner": {
        "name": "Headliner (Tướng 5 vàng sớm mở khóa 4-6)",
        "keywords": ["headliner", "siêu sao", "tướng 5 vàng", "4-6"],
        "panic_hp_delta": +2,
        "eco_hint": "Encounter Headliner: tận dụng tướng 5 vàng được cấp sẵn ở 4-6 để định hướng xoay bài Fast 8/9.",
    },
    "superstar": {
        "name": "Superstar (Tăng tỷ lệ tướng nâng cấp)",
        "keywords": ["superstar", "siêu tinh tú"],
        "panic_hp_delta": 0,
        "eco_hint": "Encounter Superstar: thuận lợi cho các bài Slow Roll 2★/3★ hoặc đẩy cấp sớm giữ chuỗi.",
    },
}

DEFAULT_MILESTONES: List[Dict[str, Any]] = [
    {"id": "unlock_prismatic_quest", "title": "Nhiệm vụ Lõi Kim Cương (Prismatic Quest)", "check_type": "augments_count", "target": 2},
    {"id": "unlock_item_hoard", "title": "Mở khóa trang bị / Tướng điều kiện đồ", "check_type": "total_items", "target": 3},
    {"id": "unlock_econ_50", "title": "Mốc tích lũy 50 vàng (Mở khóa nhịp Fast 8)", "check_type": "gold", "target": 50},
]

SPECIAL_SHOP_TOKENS = ("mystical instrument", "nhạc cụ huyền bí")


@dataclass
class Set19Tracker:
    encounter_id: str = ""
    encounter_name: str = ""
    unlocked_ready: List[str] = field(default_factory=list)
    active_alerts: List[str] = field(default_factory=list)
    counters: Dict[str, int] = field(default_factory=lambda: {
        "stage2_rolls": 0,
        "kda_unique_stars": 0,
        "td_bling": 0,
        "pentakill_unique_stars": 0,
        "mystical_instruments": 0,
        "malzahar_damage": 0,
        "gufeng_team_dmg": 0,
        "gufeng_interest_gold": 0,
        "gufeng_player_dmg": 0,
        "beachpop_spotlight_tiers": 0,
    })
    spotlight_hexes: List[List[int]] = field(default_factory=list)
    highlight_mystical_instruments: bool = False
    rules: List[Dict[str, Any]] = field(default_factory=list)
    last_progress: List[Dict[str, Any]] = field(default_factory=list)
    trait_advice: List[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.load_rules()

    def load_rules(self, path: Optional[Path] = None) -> None:
        fp = Path(path) if path else UNLOCKABLES_FILE
        if fp.exists():
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                lst = data.get("unlockables") if isinstance(data, dict) else []
                if isinstance(lst, list):
                    self.rules = lst
                    return
            except Exception:
                pass
        self.rules = []

    def reset(self) -> None:
        self.encounter_id = ""
        self.encounter_name = ""
        self.unlocked_ready.clear()
        self.active_alerts.clear()
        for k in list(self.counters.keys()):
            self.counters[k] = 0
        self.spotlight_hexes.clear()
        self.highlight_mystical_instruments = False
        self.last_progress.clear()
        self.trait_advice.clear()

    def update_counters(self, updates: Dict[str, Any]) -> Dict[str, int]:
        for k, v in (updates or {}).items():
            if k in self.counters:
                try:
                    self.counters[k] = max(0, int(v))
                except Exception:
                    pass
        return dict(self.counters)

    def toggle_spotlight_hex(self, row: int, col: int) -> List[List[int]]:
        r, c = max(0, min(3, int(row))), max(0, min(6, int(col)))
        pair = [r, c]
        if pair in self.spotlight_hexes:
            self.spotlight_hexes.remove(pair)
        else:
            if len(self.spotlight_hexes) >= 2:
                self.spotlight_hexes.pop(0)
            self.spotlight_hexes.append(pair)
        return list(self.spotlight_hexes)

    def detect_encounter_from_text(self, text: str) -> Optional[str]:
        low = (text or "").strip().lower()
        if not low:
            return None
        for eid, info in OPENING_ENCOUNTERS.items():
            if any(kw in low for kw in info["keywords"]):
                self.encounter_id = eid
                self.encounter_name = info["name"]
                return eid
        return None

    def set_encounter(self, encounter_id: str) -> bool:
        eid = (encounter_id or "").strip().lower()
        if not eid:
            self.encounter_id = ""
            self.encounter_name = ""
            return True
        if eid in OPENING_ENCOUNTERS:
            self.encounter_id = eid
            self.encounter_name = OPENING_ENCOUNTERS[eid]["name"]
            return True
        return False

    def panic_hp_adjustment(self) -> int:
        info = OPENING_ENCOUNTERS.get(self.encounter_id)
        return int(info.get("panic_hp_delta", 0)) if info else 0

    def encounter_hint(self) -> str:
        info = OPENING_ENCOUNTERS.get(self.encounter_id)
        return str(info.get("eco_hint", "")) if info else ""

    def _auto_count_unique_trait_stars(self, state: GameState, trait_name: str, unit_traits: Dict[str, List[str]]) -> int:
        best_star: Dict[str, int] = {}
        t_low = trait_name.lower()
        for u in state.all_units():
            trs = [t.lower() for t in (unit_traits.get(u.name) or [])]
            if t_low in trs:
                cur = best_star.get(u.name.lower(), 0)
                if u.stars > cur:
                    best_star[u.name.lower()] = u.stars
        return sum(best_star.values())

    def evaluate_unlockables(
        self,
        state: GameState,
        target_core_units: List[str],
        target_comp_name: str = "",
        unit_traits: Optional[Dict[str, List[str]]] = None,
    ) -> List[str]:
        alerts: List[str] = []
        progress: List[Dict[str, Any]] = []
        ut = unit_traits or {}
        all_u = state.all_units()
        all_names_low = {u.name.lower() for u in all_u}
        board_names_low = {u.name.lower() for u in state.board}
        traits_low = {k.lower(): v for k, v in (state.traits or {}).items()}
        items_bench_low = {x.lower() for x in (state.items_bench or [])}

        # Giữ nguyên các mốc chung cơ bản (tương thích ngược)
        total_items = len(state.items_bench) + sum(len(u.items) for u in all_u)
        for ms in DEFAULT_MILESTONES:
            cur = len(state.augments_chosen) if ms["check_type"] == "augments_count" else (total_items if ms["check_type"] == "total_items" else state.gold)
            if cur >= int(ms["target"]) and ms["title"] not in self.unlocked_ready:
                self.unlocked_ready.append(ms["title"])

        # Đồng bộ spotlight hexes từ state nếu được truyền vào
        if state.special_hexes:
            self.spotlight_hexes = [list(x) for x in state.special_hexes[:2]]

        # Tự cộng sao duy nhất K/DA & Pentakill nếu có dữ liệu unit_traits từ CommunityDragon
        auto_kda = self._auto_count_unique_trait_stars(state, "K/DA", ut)
        auto_pk = self._auto_count_unique_trait_stars(state, "Pentakill", ut)
        if auto_kda > self.counters["kda_unique_stars"]:
            self.counters["kda_unique_stars"] = auto_kda
        if auto_pk > self.counters["pentakill_unique_stars"]:
            self.counters["pentakill_unique_stars"] = auto_pk

        # Cờ tô màu viền vàng đặc biệt cho Mystical Instruments trong Shop khi có Malzahar
        self.highlight_mystical_instruments = "malzahar" in all_names_low
        has_xayah = "xayah" in board_names_low or "xayah" in all_names_low
        comp_low = (target_comp_name or "").lower()

        for rule in self.rules:
            ctype = rule.get("check_type", "")
            unit = rule.get("unit", "")
            min_lvl = int(rule.get("min_level", 1))
            if state.level < min_lvl and ctype not in ("counter", "gold_threshold"):
                continue

            status = "tracking"
            detail = ""

            if ctype == "unit_star_with_items":
                req_u = str(rule.get("req_unit", "")).lower()
                req_s = int(rule.get("req_stars", 2))
                req_i = int(rule.get("req_items", 1))
                matched = [u for u in all_u if u.name.lower() == req_u and u.stars >= req_s]
                if matched:
                    max_it = max(len(u.items) for u in matched)
                    if max_it >= req_i:
                        status = "ready"
                        detail = f"Đủ điều kiện mở {unit}!"
                    else:
                        status = "near"
                        detail = f"Có {rule['req_unit']} {req_s}★ ({max_it}/{req_i} đồ)"
                        alerts.append(f"Unlock {unit}: {rule['tip']}")

            elif ctype == "item_on_trait":
                req_it = str(rule.get("req_item", "")).lower()
                req_trs = {t.lower() for t in (rule.get("req_traits") or [])}
                if state.level >= min_lvl and req_it in items_bench_low:
                    has_holder = any(req_trs & {t.lower() for t in (ut.get(u.name) or [])} for u in all_u) or any(t in traits_low for t in req_trs)
                    if has_holder or not ut:
                        status = "near"
                        detail = f"Cấp {state.level} + có {rule['req_item']}"
                        alerts.append(f"Unlock {unit}: {rule['tip']}")

            elif ctype == "trait_unit_items":
                req_trs = {t.lower() for t in (rule.get("req_traits") or [])}
                req_i = int(rule.get("req_items", 2))
                for u in all_u:
                    u_trs = {t.lower() for t in (ut.get(u.name) or [])}
                    if u_trs & req_trs:
                        if len(u.items) >= req_i:
                            status = "ready"
                            detail = f"{u.name} đủ {req_i} đồ -> mở {unit}!"
                        elif len(u.items) == req_i - 1:
                            status = "near"
                            detail = f"{u.name} ({len(u.items)}/{req_i} đồ)"
                            alerts.append(f"Unlock {unit}: {rule['tip']}")

            elif ctype == "gold_threshold":
                tgt = int(rule.get("target", 85))
                warn_at = int(rule.get("warn_at", 72))
                detail = f"{state.gold}/{tgt}v"
                if state.gold >= tgt:
                    status = "ready"
                    alerts.append(f"Unlock {unit} SẴN SÀNG: Đủ {state.gold}/{tgt}v — giữ qua giao tranh để mở {unit}!")
                elif state.gold >= warn_at:
                    status = "near"
                    alerts.append(f"Gần mở {unit} ({state.gold}/{tgt}v): {rule['tip']}")

            elif ctype == "solo_frontline":
                front_cnt = sum(1 for u in state.board if u.slot is not None and (u.slot // 7) <= 1)
                if state.level >= min_lvl and state.board:
                    if front_cnt == 1:
                        status = "ready"
                        detail = "Đang đặt 1 tướng 2 hàng đầu!"
                    else:
                        detail = f"Hiện có {front_cnt} tướng hàng trước (cần 1)"

            elif ctype == "baron_quest" and self.highlight_mystical_instruments:
                inst = self.counters.get("mystical_instruments", 0)
                dmg = self.counters.get("malzahar_damage", 0)
                detail = f"Nhạc cụ {inst}/5 · ST Malzahar {dmg:,}/60,000"
                if inst >= 5 and dmg >= 60000:
                    status = "ready"
                    alerts.append("Unlock Baron Nashor (7v, 2 slot) SẴN SÀNG! Nhớ chừa 2 ô trống trên sàn.")
                else:
                    status = "near"
                    alerts.append(f"Chế độ Baron Nashor ĐANG BẬT ({detail}) — đã kích hoạt tô vàng Mystical Instruments trong Shop.")

            elif ctype == "xayah_counter" and has_xayah:
                ck = rule.get("counter_key", "")
                cur = self.counters.get(ck, 0)
                tgt = int(rule.get("target", 1))
                detail = f"{cur:,}/{tgt:,}"
                status = "ready" if cur >= tgt else "near"
                if status == "ready":
                    alerts.append(f"Gu Feng (Xayah): Đủ mốc mở khóa {unit} ({detail})!")

            elif ctype == "counter":
                ck = rule.get("counter_key", "")
                cur = self.counters.get(ck, 0)
                tgt = int(rule.get("target", 1))
                warn_at = int(rule.get("warn_at", tgt))
                detail = f"{cur}/{tgt}"
                if cur >= tgt:
                    status = "ready"
                elif cur >= warn_at:
                    status = "near"

            if status in ("ready", "near") or detail:
                progress.append({"id": rule.get("id"), "unit": unit, "cost": rule.get("cost", 0), "status": status, "detail": detail, "tip": rule.get("tip", "")})

        # Cảnh báo KHÓA CHÉO giữa K/DA Akali và True Damage Akali!
        kda_s = self.counters.get("kda_unique_stars", 0)
        td_b = self.counters.get("td_bling", 0)
        if kda_s >= 9 and ("true damage" in comp_low):
            alerts.insert(0, f"KHÓA CHÉO AKALI: K/DA đã đạt {kda_s}/12 sao duy nhất — coi chừng mở nhầm K/DA Akali lệch bài True Damage!")
        elif td_b >= 75 and ("k/da" in comp_low or "kda" in comp_low):
            alerts.insert(0, f"KHÓA CHÉO AKALI: Bling True Damage đạt {td_b}/100 — coi chừng mở nhầm TD Akali lệch bài K/DA!")

        # Cố vấn True Damage (A-Side / B-Side) & Heartsteel (Bias)
        t_adv: List[str] = []
        if "true damage" in traits_low or "true damage" in comp_low:
            if state.hp >= 50:
                t_adv.append("True Damage: Máu khỏe (≥50) → ưu tiên A-Side in thêm vàng lăn cầu tuyết đẩy cấp 8–9.")
            else:
                t_adv.append("True Damage: Máu thấp (<50) → chuyển ngay sang B-Side tăng sức chiến đấu giữ Top 4.")
        if "heartsteel" in traits_low or "heartsteel" in comp_low:
            if state.hp <= 28:
                t_adv.append("Heartsteel: Máu nguy hiểm (≤28) → nổ hũ ngay, không nâng cược thêm!")
            elif state.streak <= -3:
                t_adv.append("Heartsteel: Chuỗi thua đẹp → giữ cược tích hũ và chọn Bias (3)/(5) khớp vai trò Carry.")
            else:
                t_adv.append("Heartsteel: Chọn Bias (3)/(5) theo vai trò Carry chính để tối ưu sát thương cuối trận.")
        if traits_low.get("gu feng", 0) >= 4:
            t_adv.append("Gu Feng (4): Có thể chọn cuộn mở trần Cấp 11 — bộ tính xác suất Roll đã tự hỗ trợ Cấp 11.")
        self.trait_advice = t_adv

        # Cảnh báo quên đưa tướng 4-5v / core từ hàng chờ vào sân
        core_low = {c.lower() for c in target_core_units}
        for bu in state.bench:
            if bu.name.lower() not in board_names_low and (bu.cost >= 4 or bu.name.lower() in core_low):
                alerts.append(f"Unlockable/Core: '{bu.name}' ({bu.cost}v) đang ở hàng chờ — nhớ đưa vào sân!")

        if self.encounter_name:
            hint = self.encounter_hint()
            if hint:
                alerts.append(f"Encounter [{self.encounter_name}]: {hint}")

        self.last_progress = progress[:17]
        self.active_alerts = alerts[:6]
        return self.active_alerts

    def status_dict(self) -> Dict[str, Any]:
        return {
            "encounter_id": self.encounter_id,
            "encounter_name": self.encounter_name,
            "counters": dict(self.counters),
            "spotlight_hexes": [list(x) for x in self.spotlight_hexes],
            "highlight_mystical_instruments": self.highlight_mystical_instruments,
            "trait_advice": list(self.trait_advice),
            "total_rules_loaded": len(self.rules),
            "progress": list(self.last_progress),
        }

    def summary_for_prompt(self) -> str:
        parts = []
        if self.encounter_name:
            parts.append(f"Opening Encounter: {self.encounter_name} ({self.encounter_hint()})")
        if self.trait_advice:
            parts.append(self.trait_advice[0])
        if self.spotlight_hexes:
            parts.append(f"Ô đặc biệt Spotlight: {self.spotlight_hexes}")
        if self.unlocked_ready:
            parts.append(f"Mốc đã kích hoạt: {', '.join(self.unlocked_ready[-3:])}")
        return " | ".join(parts)
