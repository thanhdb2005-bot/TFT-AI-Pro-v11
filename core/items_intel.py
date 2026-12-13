"""Bộ máy trang bị thông minh:
1) Chống trùng hiệu ứng toàn đội (Giảm hồi máu, Xuyên giáp, Xuyên kháng phép, Hồi năng lượng, Chống chịu).
2) Chấm món thứ 3 linh hoạt theo Item Delta (tránh ôm mảnh chờ đủ 3 món BIS cứng đến lúc tụt máu sâu).
3) Đề xuất ghép đồ giữ máu sớm (Early Slam) ở Stage 2–3 khi đang ôm >= 4 mảnh trang bị.
"""

from typing import Any, Dict, List, Set

UTILITY_GROUPS: Dict[str, Set[str]] = {
    "anti_heal": {
        "sunfire cape", "morellonomicon", "red buff",
        "radiant sunfire cape", "radiant morellonomicon", "radiant red buff",
    },
    "sunder": {
        "evenshroud", "last whisper",
        "radiant evenshroud", "radiant last whisper",
    },
    "shred": {
        "ionic spark", "statikk shiv", "void staff",
        "radiant ionic spark", "radiant statikk shiv",
    },
    "mana": {
        "blue buff", "spear of shojin", "adaptive helm", "nashor's tooth",
        "radiant blue buff", "radiant spear of shojin",
    },
    "tank": {
        "warmog's armor", "gargoyle stoneplate", "spirit visage", "steadfast heart",
        "dragon's claw", "bramble vest", "protector's vow", "crownguard", "redemption",
        "radiant warmog's armor", "radiant gargoyle stoneplate", "radiant redemption",
    },
}

UTILITY_LABELS_VI: Dict[str, str] = {
    "anti_heal": "Giảm hồi máu",
    "sunder": "Xuyên giáp",
    "shred": "Xuyên kháng phép",
    "mana": "Hồi năng lượng",
    "tank": "Chống chịu",
}

# Delta hạng ước lượng (càng âm = càng mạnh/càng đáng ghép sớm; thay thế cho danh sách BIS cứng)
ROLE_ITEM_DELTAS: Dict[str, Dict[str, float]] = {
    "ap": {
        "Spear of Shojin": -0.26, "Blue Buff": -0.25, "Jeweled Gauntlet": -0.22,
        "Rabadon's Deathcap": -0.20, "Nashor's Tooth": -0.18, "Void Staff": -0.16,
        "Striker's Flail": -0.14, "Guardbreaker": -0.13, "Adaptive Helm": -0.13,
        "Archangel's Staff": -0.12, "Morellonomicon": -0.12, "Giant Slayer": -0.10,
        "Hextech Gunblade": -0.11, "Hand of Justice": -0.09,
    },
    "ad_as": {
        "Guinsoo's Rageblade": -0.28, "Kraken's Fury": -0.22, "Infinity Edge": -0.21,
        "Last Whisper": -0.20, "Red Buff": -0.19, "Giant Slayer": -0.15,
        "Striker's Flail": -0.14, "Guardbreaker": -0.12, "Deathblade": -0.12,
        "Runaan's Hurricane": -0.11, "Quicksilver": -0.10, "Edge of Night": -0.10,
    },
    "fighter": {
        "Bloodthirster": -0.25, "Hand of Justice": -0.23, "Edge of Night": -0.22,
        "Titan's Resolve": -0.21, "Sterak's Gage": -0.18, "Infinity Edge": -0.16,
        "Striker's Flail": -0.14, "Crownguard": -0.10, "Quicksilver": -0.11,
    },
    "tank": {
        "Warmog's Armor": -0.24, "Gargoyle Stoneplate": -0.23, "Evenshroud": -0.22,
        "Sunfire Cape": -0.21, "Spirit Visage": -0.19, "Steadfast Heart": -0.18,
        "Ionic Spark": -0.18, "Redemption": -0.17, "Dragon's Claw": -0.16,
        "Bramble Vest": -0.15, "Protector's Vow": -0.15, "Crownguard": -0.13,
    },
}

EARLY_SLAM_PRIORITY = [
    "Sunfire Cape", "Warmog's Armor", "Gargoyle Stoneplate", "Evenshroud", "Ionic Spark",
    "Spear of Shojin", "Blue Buff", "Guinsoo's Rageblade", "Red Buff", "Hand of Justice",
    "Bloodthirster", "Infinity Edge", "Jeweled Gauntlet", "Guardbreaker", "Striker's Flail",
    "Steadfast Heart", "Spirit Visage", "Redemption", "Morellonomicon", "Adaptive Helm",
]


def item_utility_tags(item_name: str) -> List[str]:
    low = (item_name or "").strip().lower()
    return [grp for grp, members in UTILITY_GROUPS.items() if low in members]


def infer_carry_role(carry_bis: List[str]) -> str:
    low_set = {x.lower() for x in (carry_bis or [])}
    if low_set & {"blue buff", "spear of shojin", "jeweled gauntlet", "rabadon's deathcap", "archangel's staff", "void staff"}:
        return "ap"
    if low_set & {"bloodthirster", "titan's resolve", "sterak's gage", "hand of justice", "edge of night"}:
        return "fighter"
    return "ad_as"


def analyze_team_utility(owned_items: List[str], carry_role: str) -> Dict[str, Any]:
    covered: List[str] = []
    for grp, members in UTILITY_GROUPS.items():
        if any((it or "").strip().lower() in members for it in owned_items):
            covered.append(grp)
    wanted = ["anti_heal", "tank", "shred" if carry_role == "ap" else "sunder"]
    if carry_role == "ap":
        wanted.append("mana")
    missing = [g for g in wanted if g not in covered]
    return {
        "carry_role": carry_role,
        "covered": covered,
        "covered_vi": [UTILITY_LABELS_VI[g] for g in covered],
        "missing": missing,
        "missing_vi": [UTILITY_LABELS_VI[g] for g in missing],
    }


def score_item_delta(
    item_name: str,
    role: str,
    bis_list: List[str],
    covered_utilities: Set[str],
    already_planned_utilities: Set[str],
) -> Dict[str, Any]:
    """Chấm điểm 1 trang bị theo Item Delta + thưởng lấp thiếu hiệu ứng + phạt trùng hiệu ứng."""
    base_delta = ROLE_ITEM_DELTAS.get(role, ROLE_ITEM_DELTAS["ad_as"]).get(item_name, 0.08)
    is_bis = any(item_name.lower() == b.lower() for b in (bis_list or []))
    if is_bis:
        base_delta -= 0.14

    tags = item_utility_tags(item_name)
    redundant_tags: List[str] = []
    added_tags: List[str] = []
    for t in tags:
        if t in ("anti_heal", "sunder", "shred"):
            if t in covered_utilities or t in already_planned_utilities:
                base_delta += 0.24  # Phạt mạnh trùng Giảm hồi máu / Xuyên giáp / Xuyên kháng phép
                redundant_tags.append(UTILITY_LABELS_VI[t])
            else:
                base_delta -= 0.08
                added_tags.append(UTILITY_LABELS_VI[t])

    note_parts = []
    if is_bis:
        note_parts.append("BIS")
    elif base_delta <= -0.10:
        note_parts.append("Thay thế tốt (delta thấp)")
    if added_tags:
        note_parts.append("+" + "/".join(added_tags))
    if redundant_tags:
        note_parts.append("TRÙNG " + "/".join(redundant_tags))
    return {
        "item": item_name,
        "delta": round(base_delta, 2),
        "is_bis": is_bis,
        "redundant": bool(redundant_tags),
        "note": ", ".join(note_parts) or "Linh hoạt",
    }


def suggest_early_slam(
    craftable: List[Dict[str, str]],
    covered_utilities: Set[str],
    stage_num: int,
    num_components: int,
) -> List[Dict[str, Any]]:
    """Đề xuất ghép đồ giữ máu sớm ở Stage 2–3 khi đang ôm >= 4 mảnh trang bị."""
    if stage_num > 3 or num_components < 4 or not craftable:
        return []
    ranked = []
    for c in craftable:
        nm = c["item"]
        if nm in EARLY_SLAM_PRIORITY:
            tags = set(item_utility_tags(nm))
            overlap = bool(tags & {"anti_heal", "sunder", "shred"} & covered_utilities)
            prio = EARLY_SLAM_PRIORITY.index(nm) + (15 if overlap else 0)
            ranked.append((prio, {**c, "reason": "Ghép giữ máu sớm (tránh ôm ≥4 mảnh)" + (" — lưu ý trùng hiệu ứng" if overlap else "")}))
    ranked.sort(key=lambda x: x[0])
    return [x[1] for x in ranked[:2]]
