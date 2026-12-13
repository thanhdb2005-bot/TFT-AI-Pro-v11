"""Tầng 1: Thu thập & đồng bộ dữ liệu Meta sống từ MetaTFT, TFTactics, Riot Data Dragon và CommunityDragon.

- Luôn có bộ dữ liệu chuẩn tích hợp sẵn cho TFT Set 19 (Patch 19.1+) để chạy mượt ngay cả khi không gọi được API bên ngoài.
- Tự động chuẩn hóa tên tướng/đồ song ngữ Anh <-> Việt (từ Riot Data Dragon en_US & vi_VN) phục vụ OCR cho cả client tiếng Việt.
- Hỗ trợ ghi đè/bổ sung đội hình riêng tại data/custom_meta.json.
"""

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

from .config import META_CACHE_FILE, CUSTOM_META_FILE, DATA_DIR
from .models import CompMeta

UA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
}


# Trang bị Ánh Sáng (Radiant Items), Tạo tác (Artifacts) & Vật phẩm tiêu hao đặc biệt
RADIANT_AND_ARTIFACT_PRIORITY: Dict[str, Dict[str, Any]] = {
    "Radiant Edge of Night": {"role": "carry", "score": 32},
    "Radiant Hand of Justice": {"role": "carry", "score": 31},
    "Radiant Guinsoo's Rageblade": {"role": "carry", "score": 32},
    "Radiant Spear of Shojin": {"role": "carry", "score": 31},
    "Radiant Blue Buff": {"role": "carry", "score": 32},
    "Radiant Infinity Edge": {"role": "carry", "score": 31},
    "Radiant Jeweled Gauntlet": {"role": "carry", "score": 31},
    "Radiant Rabadon's Deathcap": {"role": "carry", "score": 31},
    "Radiant Giant Slayer": {"role": "carry", "score": 30},
    "Radiant Bloodthirster": {"role": "carry", "score": 30},
    "Radiant Warmog's Armor": {"role": "tank", "score": 32},
    "Radiant Gargoyle Stoneplate": {"role": "tank", "score": 32},
    "Radiant Dragon's Claw": {"role": "tank", "score": 30},
    "Radiant Bramble Vest": {"role": "tank", "score": 30},
    "Radiant Sunfire Cape": {"role": "tank", "score": 29},
    "Radiant Redemption": {"role": "tank", "score": 30},
    "Zhonya's Paradox": {"role": "carry", "score": 26},
    "Deathfire Grasp": {"role": "carry", "score": 26},
    "Infinity Force": {"role": "carry", "score": 26},
    "Hullcrusher": {"role": "tank", "score": 25},
    "Anima Visage": {"role": "tank", "score": 25},
    "Eternal Winter": {"role": "tank", "score": 25},
}

SPECIAL_CONSUMABLES = {
    "magnetic remover": "Magnetic Remover",
    "nam châm ma thuật": "Magnetic Remover",
    "tháo đồ": "Magnetic Remover",
    "reforger": "Reforger",
    "búa rèn": "Reforger",
    "champion duplicator": "Champion Duplicator",
    "máy sao chép tướng": "Champion Duplicator",
}

# Công thức ghép 36 trang bị cơ bản chuẩn TFT (ổn định qua nhiều mùa)
BASE_COMPONENTS = [
    "B.F. Sword",
    "Recurve Bow",
    "Needlessly Large Rod",
    "Tear of the Goddess",
    "Chain Vest",
    "Negatron Cloak",
    "Giant's Belt",
    "Sparring Gloves",
]

# Map (comp1, comp2) chuẩn hóa chữ thường -> tên trang bị hoàn chỉnh
DEFAULT_RECIPES: Dict[Tuple[str, str], str] = {
    ("b.f. sword", "b.f. sword"): "Deathblade",
    ("b.f. sword", "recurve bow"): "Giant Slayer",
    ("b.f. sword", "needlessly large rod"): "Hextech Gunblade",
    ("b.f. sword", "tear of the goddess"): "Spear of Shojin",
    ("b.f. sword", "chain vest"): "Edge of Night",
    ("b.f. sword", "negatron cloak"): "Bloodthirster",
    ("b.f. sword", "giant's belt"): "Sterak's Gage",
    ("b.f. sword", "sparring gloves"): "Infinity Edge",
    ("recurve bow", "recurve bow"): "Red Buff",
    ("recurve bow", "needlessly large rod"): "Guinsoo's Rageblade",
    ("recurve bow", "tear of the goddess"): "Statikk Shiv",
    ("recurve bow", "chain vest"): "Titan's Resolve",
    ("recurve bow", "negatron cloak"): "Runaan's Hurricane",
    ("recurve bow", "giant's belt"): "Nashor's Tooth",
    ("recurve bow", "sparring gloves"): "Last Whisper",
    ("needlessly large rod", "needlessly large rod"): "Rabadon's Deathcap",
    ("needlessly large rod", "tear of the goddess"): "Archangel's Staff",
    ("needlessly large rod", "chain vest"): "Crownguard",
    ("needlessly large rod", "negatron cloak"): "Ionic Spark",
    ("needlessly large rod", "giant's belt"): "Morellonomicon",
    ("needlessly large rod", "sparring gloves"): "Jeweled Gauntlet",
    ("tear of the goddess", "tear of the goddess"): "Blue Buff",
    ("tear of the goddess", "chain vest"): "Protector's Vow",
    ("tear of the goddess", "negatron cloak"): "Adaptive Helm",
    ("tear of the goddess", "giant's belt"): "Redemption",
    ("tear of the goddess", "sparring gloves"): "Hand of Justice",
    ("chain vest", "chain vest"): "Bramble Vest",
    ("chain vest", "negatron cloak"): "Gargoyle Stoneplate",
    ("chain vest", "giant's belt"): "Sunfire Cape",
    ("chain vest", "sparring gloves"): "Steadfast Heart",
    ("negatron cloak", "negatron cloak"): "Dragon's Claw",
    ("negatron cloak", "giant's belt"): "Evenshroud",
    ("negatron cloak", "sparring gloves"): "Quicksilver",
    ("giant's belt", "giant's belt"): "Warmog's Armor",
    ("giant's belt", "sparring gloves"): "Guardbreaker",
    ("sparring gloves", "sparring gloves"): "Thief's Gloves",
}

# Tên tiếng Việt phổ biến cho mảnh đồ & trang bị (hỗ trợ OCR client Tiếng Việt)
DEFAULT_VI_TO_EN: Dict[str, str] = {
    "kiếm b.f.": "B.F. Sword",
    "kiem b.f.": "B.F. Sword",
    "cung gỗ": "Recurve Bow",
    "gậy quá khổ": "Needlessly Large Rod",
    "nước mắt nữ thần": "Tear of the Goddess",
    "giáp lưới": "Chain Vest",
    "áo choàng bạc": "Negatron Cloak",
    "đai khổng lồ": "Giant's Belt",
    "găng đấu tập": "Sparring Gloves",
    "vô cực kiếm": "Infinity Edge",
    "kiếm tử thần": "Deathblade",
    "diệt khổng lồ": "Giant Slayer",
    "kiếm súng hextech": "Hextech Gunblade",
    "ngọn giáo shojin": "Spear of Shojin",
    "áo choàng bóng tối": "Edge of Night",
    "huyết kiếm": "Bloodthirster",
    "móng vuốt sterak": "Sterak's Gage",
    "bùa đỏ": "Red Buff",
    "cuồng đao guinsoo": "Guinsoo's Rageblade",
    "dao điện statikk": "Statikk Shiv",
    "quyền năng khổng lồ": "Titan's Resolve",
    "cuồng cung runaan": "Runaan's Hurricane",
    "nanh nashor": "Nashor's Tooth",
    "cung xanh": "Last Whisper",
    "mũ phù thủy rabadon": "Rabadon's Deathcap",
    "quyền trượng thiên thần": "Archangel's Staff",
    "vương miện hoàng gia": "Crownguard",
    "nỏ sét": "Ionic Spark",
    "quỷ thư morello": "Morellonomicon",
    "găng bảo thạch": "Jeweled Gauntlet",
    "bùa xanh": "Blue Buff",
    "lời thề hộ vệ": "Protector's Vow",
    "mũ thích nghi": "Adaptive Helm",
    "dây chuyền chuộc tội": "Redemption",
    "bàn tay công lý": "Hand of Justice",
    "áo choàng gai": "Bramble Vest",
    "thú tượng thạch giáp": "Gargoyle Stoneplate",
    "áo choàng lửa": "Sunfire Cape",
    "trái tim kiên định": "Steadfast Heart",
    "vuốt rồng": "Dragon's Claw",
    "giáp vai nguyệt thần": "Evenshroud",
    "khăn giải thuật": "Quicksilver",
    "giáp máu warmog": "Warmog's Armor",
    "chùy xuyên phá": "Guardbreaker",
    "găng đạo tặc": "Thief's Gloves",
}

# Bộ đội hình Set 19 chuẩn tích hợp sẵn (dùng khi chưa có mạng hoặc kết hợp bổ sung cùng MetaTFT/TFTactics)
BUILTIN_SET19_COMPS: List[Dict[str, Any]] = [
    {
        "name": "Renegade Qiyana",
        "tier": "S",
        "avg_place": 3.85,
        "top4_rate": 61.5,
        "win_rate": 16.2,
        "playstyle": "Slow Roll 7",
        "core_units": ["Qiyana", "Ekko", "Evelynn", "Gragas", "K'Sante", "Kennen", "Graves"],
        "flex_units": ["Neeko", "Viego", "Ezreal", "Akali"],
        "carry": "Qiyana",
        "secondary_carry": "Evelynn",
        "main_tank": "Ekko",
        "frontline": ["Ekko", "K'Sante", "Gragas", "Qiyana", "Evelynn", "Kennen"],
        "backline": ["Graves", "Ezreal"],
        "bis_items": {
            "Qiyana": ["Edge of Night", "Hand of Justice", "Infinity Edge", "Bloodthirster"],
            "Evelynn": ["Nashor's Tooth", "Rabadon's Deathcap", "Hand of Justice", "Jeweled Gauntlet"],
            "Ekko": ["Evenshroud", "Spirit Visage", "Gargoyle Stoneplate", "Warmog's Armor", "Sunfire Cape"],
        },
        "best_augments": ["Rolling For Days", "Idealism", "Harmacist", "Pandora's Items", "Healing Orbs"],
        "early_units": ["Kennen", "Gragas", "Evelynn", "K'Sante", "Graves"],
        "source": "Builtin-Set19",
    },
    {
        "name": "Pentakill Kayle Olaf",
        "tier": "S",
        "avg_place": 3.92,
        "top4_rate": 60.1,
        "win_rate": 15.0,
        "playstyle": "Slow Roll 6",
        "core_units": ["Kayle", "Olaf", "Mordekaiser", "Karthus", "Gnar", "Viego", "Yorick"],
        "flex_units": ["Akali", "Neeko", "Sett"],
        "carry": "Kayle",
        "secondary_carry": "Karthus",
        "main_tank": "Mordekaiser",
        "frontline": ["Mordekaiser", "Olaf", "Gnar", "Yorick", "Viego"],
        "backline": ["Kayle", "Karthus"],
        "bis_items": {
            "Kayle": ["Guinsoo's Rageblade", "Giant Slayer", "Hextech Gunblade", "Red Buff"],
            "Karthus": ["Spear of Shojin", "Jeweled Gauntlet", "Archangel's Staff", "Rabadon's Deathcap"],
            "Olaf": ["Titan's Resolve", "Bloodthirster", "Sterak's Gage"],
            "Mordekaiser": ["Warmog's Armor", "Gargoyle Stoneplate", "Dragon's Claw", "Sunfire Cape"],
        },
        "best_augments": ["Rolling For Days", "Metalheads", "Pump It Up", "Unified Resistance", "Jeweled Lotus"],
        "early_units": ["Olaf", "Kayle", "Gnar", "Mordekaiser"],
        "source": "Builtin-Set19",
    },
    {
        "name": "K/DA Ahri Akali",
        "tier": "S",
        "avg_place": 3.98,
        "top4_rate": 58.8,
        "win_rate": 14.5,
        "playstyle": "Fast 8",
        "core_units": ["Ahri", "Akali", "Neeko", "Seraphine", "Kai'Sa", "Evelynn", "Lillia", "Ekko"],
        "flex_units": ["Sona", "Lulu", "K'Sante"],
        "carry": "Ahri",
        "secondary_carry": "Akali",
        "main_tank": "Neeko",
        "frontline": ["Neeko", "Lillia", "Ekko", "Akali", "Evelynn"],
        "backline": ["Ahri", "Seraphine", "Kai'Sa", "Sona"],
        "bis_items": {
            "Ahri": ["Blue Buff", "Nashor's Tooth", "Hextech Gunblade", "Jeweled Gauntlet", "Rabadon's Deathcap"],
            "Akali": ["Hand of Justice", "Infinity Edge", "Edge of Night", "Bloodthirster"],
            "Neeko": ["Warmog's Armor", "Gargoyle Stoneplate", "Ionic Spark", "Redemption", "Dragon's Claw"],
        },
        "best_augments": ["Jeweled Lotus", "Stationary Support", "Clear Mind", "Hedge Fund", "Pumping Up"],
        "early_units": ["Lillia", "Evelynn", "Seraphine", "Neeko", "Kai'Sa"],
        "source": "Builtin-Set19",
    },
    {
        "name": "True Damage Senna Ezreal",
        "tier": "A",
        "avg_place": 4.08,
        "top4_rate": 56.4,
        "win_rate": 13.4,
        "playstyle": "Fast 8",
        "core_units": ["Ezreal", "Senna", "Ekko", "Qiyana", "Yasuo", "Kennen", "Akali", "Lucian"],
        "flex_units": ["Thresh", "Yorick", "Sett"],
        "carry": "Ezreal",
        "secondary_carry": "Senna",
        "main_tank": "Ekko",
        "frontline": ["Ekko", "Kennen", "Yasuo", "Qiyana", "Akali"],
        "backline": ["Ezreal", "Senna", "Lucian"],
        "bis_items": {
            "Ezreal": ["Blue Buff", "Infinity Edge", "Red Buff", "Last Whisper", "Giant Slayer"],
            "Senna": ["Spear of Shojin", "Last Whisper", "Infinity Edge", "Guinsoo's Rageblade"],
            "Ekko": ["Evenshroud", "Warmog's Armor", "Gargoyle Stoneplate", "Steadfast Heart"],
        },
        "best_augments": ["Blinged Out", "Big Grab Bag", "Cybernetic Bulk", "Patient Study"],
        "early_units": ["Kennen", "Yasuo", "Senna", "Ekko"],
        "source": "Builtin-Set19",
    },
    {
        "name": "Classical Jhin Flex",
        "tier": "A",
        "avg_place": 4.12,
        "top4_rate": 55.2,
        "win_rate": 14.1,
        "playstyle": "Fast 9",
        "core_units": ["Jhin", "Sona", "Bard", "Syndra", "Leona", "Galio", "Taric", "Jax"],
        "flex_units": ["Ziggs", "Yuumi", "Draven", "Lucian"],
        "carry": "Jhin",
        "secondary_carry": "Syndra",
        "main_tank": "Galio",
        "frontline": ["Galio", "Leona", "Taric", "Jax"],
        "backline": ["Jhin", "Sona", "Bard", "Syndra"],
        "bis_items": {
            "Jhin": ["Infinity Edge", "Last Whisper", "Blue Buff", "Giant Slayer", "Deathblade"],
            "Syndra": ["Spear of Shojin", "Adaptive Helm", "Jeweled Gauntlet", "Archangel's Staff"],
            "Galio": ["Warmog's Armor", "Gargoyle Stoneplate", "Bramble Vest", "Dragon's Claw"],
            "Jax": ["Titan's Resolve", "Bloodthirster", "Hand of Justice"],
        },
        "best_augments": ["Level Up!", "Hedge Fund", "Rich Get Richer", "Patient Study", "Birthday Present"],
        "early_units": ["Taric", "Jax", "Leona", "Bard"],
        "source": "Builtin-Set19",
    },
    {
        "name": "Heartsteel Ezreal Cashout",
        "tier": "A",
        "avg_place": 4.18,
        "top4_rate": 54.0,
        "win_rate": 17.8,
        "playstyle": "Fast 8",
        "core_units": ["Ezreal", "Sett", "K'Sante", "Yone", "Aphelios", "Kayn", "Zed", "Thresh"],
        "flex_units": ["Jhin", "Sona", "Illaoi", "Lucian"],
        "carry": "Ezreal",
        "secondary_carry": "Zed",
        "main_tank": "Sett",
        "frontline": ["Sett", "K'Sante", "Yone", "Thresh", "Zed", "Kayn"],
        "backline": ["Ezreal", "Aphelios"],
        "bis_items": {
            "Ezreal": ["Blue Buff", "Infinity Edge", "Red Buff", "Guardbreaker"],
            "Zed": ["Edge of Night", "Infinity Edge", "Bloodthirster", "Hand of Justice"],
            "Sett": ["Warmog's Armor", "Sunfire Cape", "Evenshroud", "Steadfast Heart"],
        },
        "best_augments": ["Metabolic Accelerator", "Tiny Titans", "Tiniest Titan", "Hedge Fund", "Last Stand"],
        "early_units": ["K'Sante", "Aphelios", "Sett", "Yone"],
        "source": "Builtin-Set19",
    },
]

# Bảng chỉ số tham chiếu Lõi công nghệ phổ biến (sẽ được bổ sung thêm khi fetch từ MetaTFT)
BUILTIN_AUGMENTS: Dict[str, Dict[str, Any]] = {
    "Rolling For Days": {"tier": "S", "avg_place": 4.02, "tags": ["reroll", "econ"]},
    "Level Up!": {"tier": "S", "avg_place": 3.95, "tags": ["fast8", "fast9", "econ"]},
    "Hedge Fund": {"tier": "S", "avg_place": 4.05, "tags": ["econ", "fast9"]},
    "Jeweled Lotus": {"tier": "S", "avg_place": 4.08, "tags": ["combat", "ap", "ad"]},
    "Pandora's Items": {"tier": "A", "avg_place": 4.22, "tags": ["items"]},
    "Idealism": {"tier": "S", "avg_place": 4.04, "tags": ["combat", "melee"]},
    "Healing Orbs": {"tier": "A", "avg_place": 4.18, "tags": ["combat"]},
    "Cybernetic Bulk": {"tier": "A", "avg_place": 4.15, "tags": ["combat"]},
    "Patient Study": {"tier": "S", "avg_place": 4.06, "tags": ["fast8", "econ"]},
    "Rich Get Richer": {"tier": "A", "avg_place": 4.20, "tags": ["econ"]},
    "Recombobulator": {"tier": "B", "avg_place": 4.55, "tags": ["rng"]},
    "Cognitive Tax": {"tier": "B", "avg_place": 4.48, "tags": ["econ"]},
    "Tiny Titans": {"tier": "A", "avg_place": 4.25, "tags": ["hp", "econ"]},
    "Big Grab Bag": {"tier": "A", "avg_place": 4.19, "tags": ["items"]},
    "Birthday Present": {"tier": "S", "avg_place": 3.91, "tags": ["fast8", "fast9"]},
    "Clear Mind": {"tier": "A", "avg_place": 4.16, "tags": ["fast8", "econ"]},
    "Last Stand": {"tier": "S", "avg_place": 4.01, "tags": ["combat", "hp"]},
}

# Chi phí chuẩn mặc định của một số tướng Set 19 (sẽ tự cập nhật từ Riot Data Dragon)
BUILTIN_UNIT_COSTS: Dict[str, int] = {
    "Kennen": 1, "K'Sante": 1, "Evelynn": 1, "Lillia": 1, "Olaf": 1, "Yasuo": 1, "Taric": 1, "Graves": 1,
    "Gnar": 2, "Kayle": 2, "Senna": 2, "Seraphine": 2, "Gragas": 2, "Jax": 2, "Aphelios": 2, "Renekton": 2, "Swain": 2,
    "Ekko": 3, "Neeko": 3, "Mordekaiser": 3, "Sett": 3, "Yone": 3, "Bard": 3, "Braum": 3, "Galio": 3, "Lulu": 3, "Viego": 3,
    "Ahri": 4, "Akali": 4, "Ezreal": 4, "Karthus": 4, "Kai'Sa": 4, "Qiyana": 4, "Thresh": 4, "Zed": 4, "Syndra": 4, "Leona": 4, "Draven": 4,
    "Jhin": 5, "Sona": 5, "Lucian": 5, "Yorick": 5, "Kayn": 5, "Illaoi": 5, "Ziggs": 5, "Yuumi": 5,
}


def _safe_get_json(url: str, timeout: float = 12.0) -> Optional[Any]:
    if requests is None:
        return None
    try:
        r = requests.get(url, headers=UA_HEADERS, timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def _safe_get_text(url: str, timeout: float = 12.0) -> Optional[str]:
    if requests is None:
        return None
    try:
        r = requests.get(url, headers=UA_HEADERS, timeout=timeout)
        if r.status_code == 200:
            return r.text
    except Exception:
        pass
    return None


_TRAIT_ALIASES = {
    "kda": "K/DA",
    "truedamage": "True Damage",
    "heartsteel": "Heartsteel",
    "pentakill": "Pentakill",
    "8bit": "8-bit",
    "bigshot": "Big Shot",
    "edgelord": "Edgelord",
}


def _clean_api_name(raw: Any) -> str:
    """Biến dict MetaTFT {'name': 'DA_KDA19', ...} hoặc 'TFT19_Qiyana', 'TFT_Item_InfinityEdge' -> tên sạch dễ đọc."""
    if isinstance(raw, dict):
        raw = raw.get("name") or raw.get("id") or ""
    if not raw:
        return ""
    s = str(raw).strip()
    # Loại tiền tố hệ thống: DA_, TFT19_, TFT_Item_, TFT19_Augment_, Set19_
    s = re.sub(r"^(?:DA_|Set\d+_|TFT\d*_)(?:Item_|Augment_|Trait_)?", "", s)
    # Loại số mùa dính ở cuối (vd KDA19 -> KDA, Lillia19 -> Lillia)
    s = re.sub(r"(?<=[A-Za-z])(?:1[0-9]|2[0-9])$", "", s)
    low_compact = re.sub(r"[^a-z0-9]+", "", s.lower())
    if low_compact in _TRAIT_ALIASES:
        return _TRAIT_ALIASES[low_compact]
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    return s.replace("_", " ").strip()


def fetch_riot_ddragon() -> Dict[str, Any]:
    """Lấy danh sách tướng, trang bị, tộc/hệ song ngữ Anh-Việt chính thức từ Riot Data Dragon."""
    out = {"patch": "", "unit_costs": {}, "vi_to_en": {}, "api_to_name": {}}
    versions = _safe_get_json("https://ddragon.leagueoflegends.com/api/versions.json")
    if not isinstance(versions, list) or not versions:
        return out
    ver = versions[0]
    out["patch"] = ver

    en_champs = _safe_get_json(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/en_US/tft-champion.json")
    vi_champs = _safe_get_json(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/vi_VN/tft-champion.json")
    en_items = _safe_get_json(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/en_US/tft-item.json")
    vi_items = _safe_get_json(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/vi_VN/tft-item.json")

    en_map: Dict[str, str] = {}
    if isinstance(en_champs, dict):
        for cid, info in (en_champs.get("data") or {}).items():
            if not isinstance(info, dict):
                continue
            name = (info.get("name") or "").strip()
            cost = info.get("tier") or info.get("cost")
            if name:
                en_map[cid] = name
                out["api_to_name"][cid] = name
                if isinstance(cost, int) and 1 <= cost <= 7:
                    out["unit_costs"][name] = cost

    if isinstance(vi_champs, dict):
        for cid, info in (vi_champs.get("data") or {}).items():
            if not isinstance(info, dict):
                continue
            vi_name = (info.get("name") or "").strip().lower()
            if vi_name and cid in en_map:
                out["vi_to_en"][vi_name] = en_map[cid]

    item_en_map: Dict[str, str] = {}
    if isinstance(en_items, dict):
        for iid, info in (en_items.get("data") or {}).items():
            if isinstance(info, dict) and info.get("name"):
                nm = info["name"].strip()
                item_en_map[iid] = nm
                out["api_to_name"][iid] = nm
    if isinstance(vi_items, dict):
        for iid, info in (vi_items.get("data") or {}).items():
            if isinstance(info, dict) and info.get("name") and iid in item_en_map:
                out["vi_to_en"][info["name"].strip().lower()] = item_en_map[iid]

    return out


def fetch_metatft_comps(api_to_name: Dict[str, str]) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    """Kéo bảng đội hình & chỉ số lõi từ API công khai của MetaTFT (có fallback an toàn nếu cấu trúc đổi)."""
    comps: List[Dict[str, Any]] = []
    augments: Dict[str, Dict[str, Any]] = {}

    data = _safe_get_json("https://api-hc.metatft.com/tft-comps-api/comps_data", timeout=14.0)
    stats_raw = _safe_get_json("https://api-hc.metatft.com/tft-comps-api/comps_stats", timeout=14.0)

    # Lập bản đồ chỉ số (avg_place, top4_rate, win_rate) theo Cluster ID nếu comps_stats khả dụng
    stats_by_cid: Dict[str, Dict[str, float]] = {}
    if isinstance(stats_raw, dict):
        s_list = stats_raw.get("results") or stats_raw.get("data") or []
        if isinstance(s_list, list):
            for entry in s_list:
                if not isinstance(entry, dict):
                    continue
                cid = str(entry.get("cluster") or entry.get("cluster_id") or "")
                places = entry.get("places")
                if cid and isinstance(places, list) and len(places) >= 8:
                    total = sum(places[:8])
                    if total > 0:
                        avg_val = sum((i + 1) * places[i] for i in range(8)) / float(total)
                        top4_val = (sum(places[:4]) / float(total)) * 100.0
                        win_val = (places[0] / float(total)) * 100.0
                        stats_by_cid[cid] = {"avg_place": avg_val, "top4_rate": top4_val, "win_rate": win_val}

    if isinstance(data, dict):
        raw_clusters = data.get("results", {}).get("data", {}).get("cluster_details") or data.get("cluster_details") or {}
        if isinstance(raw_clusters, dict):
            for cid_key, cinfo in list(raw_clusters.items())[:25]:
                if not isinstance(cinfo, dict):
                    continue
                units_raw = cinfo.get("units_string") or cinfo.get("units") or []
                if isinstance(units_raw, str):
                    units_raw = [u.strip() for u in units_raw.split(",") if u.strip()]
                units = [api_to_name.get(str(u), _clean_api_name(u)) for u in units_raw if u]
                units = [u for u in units if u]
                if len(units) < 4:
                    continue

                # Đọc tên đội hình an toàn (hỗ trợ cả list dict [{'name':'DA_KDA19',...}], list str hoặc str)
                name_list = cinfo.get("name")
                if isinstance(name_list, list):
                    parts = []
                    for x in name_list[:2]:
                        raw_token = x.get("name", "") if isinstance(x, dict) else str(x)
                        clean_tok = api_to_name.get(raw_token, _clean_api_name(raw_token))
                        if clean_tok and clean_tok not in parts:
                            parts.append(clean_tok)
                    cname = " ".join(parts).strip() or f"{units[0]} {units[1]}"
                else:
                    cname = _clean_api_name(name_list) or f"{units[0]} {units[1]}"

                builds = cinfo.get("builds") or []
                bis: Dict[str, List[str]] = {}
                carry = ""
                for b in builds[:3]:
                    if isinstance(b, dict):
                        raw_u = b.get("unit", "")
                        u_nm = api_to_name.get(str(raw_u), _clean_api_name(raw_u))
                        b_items = b.get("buildName") or b.get("items") or []
                        if isinstance(b_items, str):
                            b_items = [b_items]
                        its = [api_to_name.get(str(x), _clean_api_name(x)) for x in b_items if x]
                        if u_nm and its:
                            bis[u_nm] = its
                            if not carry:
                                carry = u_nm
                if not carry:
                    carry = units[0]

                st_info = stats_by_cid.get(str(cid_key), {})
                avg_p = float(cinfo.get("avg_place") or st_info.get("avg_place") or 4.20)
                top4_r = float(cinfo.get("top4_rate") or st_info.get("top4_rate") or 55.0)
                win_r = float(cinfo.get("win_rate") or st_info.get("win_rate") or 12.0)
                tier = "S" if avg_p <= 4.05 else ("A" if avg_p <= 4.30 else "B")
                comps.append({
                    "name": cname,
                    "tier": tier,
                    "avg_place": round(avg_p, 2),
                    "top4_rate": round(top4_r, 1),
                    "win_rate": round(win_r, 1),
                    "playstyle": str(cinfo.get("levelling") or "Fast 8"),
                    "core_units": units[:8],
                    "flex_units": units[8:],
                    "carry": carry,
                    "secondary_carry": next((u for u in units if u != carry), ""),
                    "main_tank": units[2] if len(units) > 2 else units[0],
                    "frontline": units[:4],
                    "backline": units[4:],
                    "bis_items": bis,
                    "best_augments": [],
                    "early_units": units[:4],
                    "source": "MetaTFT-Live",
                })

    # Kéo thêm thống kê Augment nếu endpoint khả dụng
    aug_data = _safe_get_json("https://api-hc.metatft.com/tft-stat-api/augments", timeout=10.0)
    if isinstance(aug_data, dict):
        items = aug_data.get("results") or aug_data.get("data") or []
        if isinstance(items, list):
            for it in items:
                if not isinstance(it, dict):
                    continue
                nm = api_to_name.get(it.get("augment", ""), _clean_api_name(it.get("augment", "")))
                avg = it.get("avg_place") or it.get("place")
                if nm and isinstance(avg, (int, float)):
                    tier = "S" if avg <= 4.15 else ("A" if avg <= 4.38 else ("B" if avg <= 4.60 else "C"))
                    augments[nm] = {"tier": tier, "avg_place": round(float(avg), 2), "tags": []}

    return comps, augments


def fetch_tftactics_comps() -> List[Dict[str, Any]]:
    """Thử đọc dữ liệu đội hình từ trang TFTactics Team Comps (Next.js __NEXT_DATA__ hoặc HTML)."""
    html = _safe_get_text("https://tftactics.gg/tierlist/team-comps", timeout=12.0)
    if not html:
        return []
    comps: List[Dict[str, Any]] = []
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if m:
        try:
            nd = json.loads(m.group(1))
            page_props = nd.get("props", {}).get("pageProps", {})
            raw_list = page_props.get("comps") or page_props.get("teamComps") or []
            for c in raw_list[:20]:
                if not isinstance(c, dict):
                    continue
                cname = (c.get("name") or "").strip()
                units = [u.get("name") if isinstance(u, dict) else str(u) for u in (c.get("units") or c.get("champions") or [])]
                units = [u for u in units if u]
                if cname and len(units) >= 4:
                    comps.append({
                        "name": cname,
                        "tier": str(c.get("tier") or "A").upper()[:1],
                        "avg_place": 4.10 if str(c.get("tier", "")).upper() == "S" else 4.30,
                        "top4_rate": 56.0,
                        "win_rate": 13.0,
                        "playstyle": str(c.get("style") or "Standard"),
                        "core_units": units[:8],
                        "flex_units": units[8:],
                        "carry": units[0],
                        "secondary_carry": units[1] if len(units) > 1 else "",
                        "main_tank": units[2] if len(units) > 2 else units[0],
                        "frontline": units[:4],
                        "backline": units[4:],
                        "bis_items": {},
                        "best_augments": [],
                        "early_units": units[:4],
                        "source": "TFTactics-Live",
                    })
        except Exception:
            pass
    return comps



# Khung giữ máu Stage 2–3 theo từng nhánh Carry (Early Game Comps)
EARLY_GAME_OPENERS: Dict[str, Dict[str, Any]] = {
    "ap": {
        "title": "Khung giữ máu AP (Phép)",
        "stage2": ["Lillia", "Kennen", "Seraphine", "Evelynn"],
        "item_holder": "Seraphine / Annie / Evelynn",
        "tank_holder": "Lillia / Kennen / Gragas",
        "tip": "Ghép sớm Shojin / Blue Buff / Nanh Nashor / Nỏ Sét để dọn hàng trước giữ chuỗi.",
    },
    "ad_as": {
        "title": "Khung giữ máu AD Tốc đánh",
        "stage2": ["K'Sante", "Taric", "Graves", "Aphelios"],
        "item_holder": "Aphelios / Senna / Graves",
        "tank_holder": "K'Sante / Taric / Sett",
        "tip": "Ưu tiên ghép Cuồng Đao / Bùa Đỏ / Cung Xanh / Giáp Máu cho tướng 2★ bắn xa cầm hộ.",
    },
    "fighter": {
        "title": "Khung giữ máu Đấu sĩ / Sát lực",
        "stage2": ["Yasuo", "Olaf", "K'Sante", "Gnar"],
        "item_holder": "Olaf / Yasuo / Yone",
        "tank_holder": "K'Sante / Gragas / Mordekaiser",
        "tip": "Dồn sớm Bàn Tay Công Lý / Huyết Kiếm / Áo Choàng Bóng Tối / Quyền Năng để đè lobby đầu trận.",
    },
}


def compute_patch_deltas(prev_comps: List[Dict[str, Any]], new_comps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Đối chiếu cache MetaTFT cũ và mới để gắn nhãn BUFF / NERF / NEW / STABLE theo avg_place."""
    prev_map = {
        re.sub(r"[^a-z0-9]+", "", str(c.get("name", "")).lower()): c
        for c in (prev_comps or [])
        if isinstance(c, dict) and c.get("name")
    }
    tier_rank = {"S": 0, "A": 1, "B": 2, "C": 3}
    out = []
    for c in new_comps:
        item = dict(c)
        key = re.sub(r"[^a-z0-9]+", "", str(item.get("name", "")).lower())
        old = prev_map.get(key)
        if not old:
            item["patch_badge"] = "NEW" if prev_map else ""
            item["avg_place_delta"] = 0.0
        else:
            old_avg = float(old.get("avg_place") or 4.2)
            new_avg = float(item.get("avg_place") or 4.2)
            delta = round(new_avg - old_avg, 2)
            old_t = tier_rank.get(str(old.get("tier", "B")), 2)
            new_t = tier_rank.get(str(item.get("tier", "B")), 2)
            item["avg_place_delta"] = delta
            if delta <= -0.10 or new_t < old_t:
                item["patch_badge"] = "BUFF"
            elif delta >= 0.10 or new_t > old_t:
                item["patch_badge"] = "NERF"
            else:
                item["patch_badge"] = "STABLE"
        out.append(item)
    return out


class MetaHub:
    """Kho dữ liệu Meta hợp nhất (MetaTFT + TFTactics + Riot Data Dragon + Builtin + Custom)."""

    def __init__(self, cache_path: Optional[Path] = None, ttl_hours: float = 6.0):
        self.cache_path = cache_path or META_CACHE_FILE
        self.ttl_hours = ttl_hours
        self.patch: str = "19.1c"
        self.updated_at: str = ""
        self.comps: List[CompMeta] = []
        self.augments: Dict[str, Dict[str, Any]] = {}
        self.unit_costs: Dict[str, int] = {}
        self.unit_traits: Dict[str, List[str]] = {}
        self.trait_breakpoints: Dict[str, List[int]] = {}
        self.vi_to_en: Dict[str, str] = {}
        self.recipes: Dict[Tuple[str, str], str] = dict(DEFAULT_RECIPES)
        self.load()

    def _merge_comps(self, sources: List[List[Dict[str, Any]]]) -> List[CompMeta]:
        by_key: Dict[str, Dict[str, Any]] = {}
        for lst in sources:
            for item in lst:
                key = re.sub(r"[^a-z0-9]+", "", item.get("name", "").lower())
                if not key:
                    continue
                if key not in by_key:
                    by_key[key] = dict(item)
                else:
                    # Bổ sung thông tin còn thiếu từ nguồn khác
                    cur = by_key[key]
                    if not cur.get("bis_items") and item.get("bis_items"):
                        cur["bis_items"] = item["bis_items"]
                    if not cur.get("best_augments") and item.get("best_augments"):
                        cur["best_augments"] = item["best_augments"]
        valid_fields = set(CompMeta.__dataclass_fields__.keys())
        result = [CompMeta(**{k: v for k, v in c.items() if k in valid_fields}) for c in by_key.values()]
        result.sort(key=lambda c: ({"S": 0, "A": 1, "B": 2, "C": 3}.get(c.tier, 9), c.avg_place))
        return result

    def load(self) -> None:
        raw: Dict[str, Any] = {}
        if self.cache_path.exists():
            try:
                raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
            except Exception:
                raw = {}

        custom: Dict[str, Any] = {}
        if CUSTOM_META_FILE.exists():
            try:
                custom = json.loads(CUSTOM_META_FILE.read_text(encoding="utf-8"))
            except Exception:
                custom = {}

        self.patch = raw.get("patch") or "19.1c"
        self.updated_at = raw.get("updated_at") or "builtin"
        self.unit_costs = dict(BUILTIN_UNIT_COSTS)
        self.unit_costs.update(raw.get("unit_costs") or {})
        self.vi_to_en = dict(DEFAULT_VI_TO_EN)
        self.vi_to_en.update({str(k).lower(): v for k, v in (raw.get("vi_to_en") or {}).items()})
        self.unit_traits = dict(raw.get("unit_traits") or {})
        self.trait_breakpoints = dict(raw.get("trait_breakpoints") or {})
        self.augments = dict(BUILTIN_AUGMENTS)
        self.augments.update(raw.get("augments") or {})
        self.augments.update(custom.get("augments") or {})

        live_comps = raw.get("comps") or []
        custom_comps = custom.get("comps") or []
        self.comps = self._merge_comps([custom_comps, live_comps, BUILTIN_SET19_COMPS])


    def check_new_patch(self) -> Dict[str, Any]:
        """Kiểm tra nhanh xem Riot Data Dragon có bản vá mới hơn bản đang lưu trong cache hay không."""
        versions = _safe_get_json("https://ddragon.leagueoflegends.com/api/versions.json", timeout=6.0)
        if not isinstance(versions, list) or not versions:
            return {"checked": False, "current_patch": self.patch, "latest_patch": self.patch, "has_update": False}
        latest = str(versions[0]).strip()
        has_upd = bool(latest and latest != self.patch)
        return {"checked": True, "current_patch": self.patch, "latest_patch": latest, "has_update": has_upd}

    def is_stale(self) -> bool:
        if not self.cache_path.exists():
            return True
        age_sec = time.time() - self.cache_path.stat().st_mtime
        return age_sec > self.ttl_hours * 3600

    def refresh(self, log=print) -> Dict[str, Any]:
        """Tải dữ liệu mới nhất từ Data Dragon + MetaTFT + TFTactics và lưu vào data/meta_cache.json."""
        log("[MetaHub] Đang đồng bộ dữ liệu động từ CommunityDragon, Riot Data Dragon, MetaTFT và TFTactics...")
        from .cdragon_sync import fetch_cdragon_live
        cd = fetch_cdragon_live()
        dd = fetch_riot_ddragon()
        merged_api_to_name = dict(cd.get("api_to_name") or {})
        merged_api_to_name.update(dd.get("api_to_name") or {})
        mt_comps, mt_augs = fetch_metatft_comps(merged_api_to_name)
        tt_comps = fetch_tftactics_comps()
        # Hợp nhất unit_costs, vi_to_en, augments & trait_breakpoints động từ CommunityDragon
        merged_costs = dict(cd.get("unit_costs") or {})
        merged_costs.update(dd.get("unit_costs") or {})
        merged_vi = dict(cd.get("vi_to_en") or {})
        merged_vi.update(dd.get("vi_to_en") or {})
        merged_augs = dict(cd.get("augments") or {})
        merged_augs.update(mt_augs)

        prev_live_comps = []
        if self.cache_path.exists():
            try:
                prev_live_comps = json.loads(self.cache_path.read_text(encoding="utf-8")).get("comps") or []
            except Exception:
                prev_live_comps = []
        merged_live = []
        seen = set()
        for c in mt_comps + tt_comps:
            k = re.sub(r"[^a-z0-9]+", "", c["name"].lower())
            if k not in seen:
                seen.add(k)
                merged_live.append(c)

        payload = {
            "patch": dd.get("patch") or self.patch,
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "sources_ok": {
                "cdragon": bool(cd.get("ok")),
                "ddragon": bool(dd.get("unit_costs")),
                "metatft": len(mt_comps),
                "tftactics": len(tt_comps),
            },
            "unit_costs": merged_costs,
            "unit_traits": cd.get("unit_traits") or {},
            "vi_to_en": merged_vi,
            "trait_breakpoints": cd.get("trait_breakpoints") or {},
            "comps": compute_patch_deltas(prev_live_comps, merged_live),
            "augments": merged_augs,
        }
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            from .team_planner import TeamPlannerCodec
            TeamPlannerCodec().sync_from_cdragon(api_to_name=merged_api_to_name)
        except Exception:
            pass
        self.load()
        summary = {
            "patch": self.patch,
            "total_comps": len(self.comps),
            "live_metatft": len(mt_comps),
            "live_tftactics": len(tt_comps),
            "total_units": len(self.unit_costs),
            "total_augments": len(self.augments),
        }
        log(f"[MetaHub] Hoàn tất: Patch {summary['patch']} | {summary['total_comps']} đội hình | "
            f"{summary['total_units']} tướng | {summary['total_augments']} lõi.")
        return summary

    def normalize_name(self, name: str) -> str:
        s = (name or "").strip()
        if not s:
            return ""
        low = s.lower()
        if low in self.vi_to_en:
            return self.vi_to_en[low]
        for k in self.unit_costs:
            if k.lower() == low:
                return k
        for c1, c2 in self.recipes:
            if low == c1:
                return next((b for b in BASE_COMPONENTS if b.lower() == c1), s)
            if low == self.recipes[(c1, c2)].lower():
                return self.recipes[(c1, c2)]
        return s

    def craft_result(self, comp1: str, comp2: str) -> Optional[str]:
        a = self.normalize_name(comp1).lower()
        b = self.normalize_name(comp2).lower()
        return self.recipes.get((a, b)) or self.recipes.get((b, a))

    def unit_cost(self, name: str) -> int:
        n = self.normalize_name(name)
        return int(self.unit_costs.get(n, 2))
