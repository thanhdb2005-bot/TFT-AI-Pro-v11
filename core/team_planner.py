"""Sinh & giải mã Riot TFT Team Planner Code (1-click copy + Mã Kép Dual-Line + Nhập bài tủ).

Định dạng Team Planner v2 chuẩn Riot:
  '02' + 10 ô mã hex 3 ký tự (ô trống = '000') + hậu tố mùa (vd 'TFTSet19')
Tự động ưu tiên ánh xạ chính thức từ data/teamplanner_ids.json (kéo từ CommunityDragon tftchampions-teamplanner.json).
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

from .config import CUSTOM_META_FILE, DATA_DIR

TEAMPLANNER_CACHE = DATA_DIR / "teamplanner_ids.json"
CDRAGON_PLANNER_URL = "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/default/v1/tftchampions-teamplanner.json"

# Bảng mã hex dự phòng ổn định khi chạy offline (sẽ được thay bằng mã chính thức khi sync CommunityDragon)
def _fallback_hex_id(unit_name: str) -> str:
    h = hashlib.md5(unit_name.strip().lower().encode("utf-8")).hexdigest()[:3]
    return h if h != "000" else "001"


class TeamPlannerCodec:
    def __init__(self, cache_path: Optional[Path] = None, set_number: int = 19):
        self.cache_path = Path(cache_path) if cache_path else TEAMPLANNER_CACHE
        self.set_number = int(set_number)
        self.name_to_hex: Dict[str, str] = {}
        self.hex_to_name: Dict[str, str] = {}
        self.official_loaded: bool = False
        self.load()

    def load(self) -> None:
        self.name_to_hex.clear()
        self.hex_to_name.clear()
        self.official_loaded = False
        if self.cache_path.exists():
            try:
                data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                mapping = data.get("name_to_hex") if isinstance(data, dict) else None
                if isinstance(mapping, dict) and mapping:
                    for nm, hx in mapping.items():
                        hx_clean = str(hx).strip().lower().zfill(3)[-3:]
                        self.name_to_hex[nm] = hx_clean
                        self.hex_to_name[hx_clean] = nm
                    self.official_loaded = bool(data.get("official", True))
            except Exception:
                pass

    def register_units(self, unit_names: List[str]) -> None:
        """Đảm bảo mọi tướng trong MetaHub đều có mã hex ổn định khi chưa tải cache trực tuyến."""
        for nm in unit_names:
            clean = (nm or "").strip()
            if not clean or clean in self.name_to_hex:
                continue
            hx = _fallback_hex_id(clean)
            while hx in self.hex_to_name and self.hex_to_name[hx].lower() != clean.lower():
                hx = f"{(int(hx, 16) + 1) & 0xFFF:03x}"
                if hx == "000":
                    hx = "001"
            self.name_to_hex[clean] = hx
            self.hex_to_name[hx] = clean

    def sync_from_cdragon(self, api_to_name: Optional[Dict[str, str]] = None, timeout: float = 12.0) -> int:
        if requests is None:
            return 0
        try:
            r = requests.get(CDRAGON_PLANNER_URL, timeout=timeout, headers={"User-Agent": "TFT-AI-Pro/11.0"})
            if r.status_code != 200:
                return 0
            raw = r.json()
        except Exception:
            return 0

        key_pref = f"TFTSet{self.set_number}"
        entries = []
        if isinstance(raw, dict):
            entries = raw.get(key_pref) or raw.get(key_pref.lower()) or []
            if not entries:
                # Lấy set mới nhất nếu chưa có đúng key
                set_keys = sorted([k for k in raw.keys() if re.match(r"TFTSet\d+", str(k), re.I)])
                if set_keys:
                    entries = raw.get(set_keys[-1]) or []
        elif isinstance(raw, list):
            entries = raw

        mapping: Dict[str, str] = {}
        a2n = api_to_name or {}
        for item in entries:
            if not isinstance(item, dict):
                continue
            cid = item.get("character_id") or item.get("apiName") or ""
            tid = item.get("team_planner_code")
            if cid and tid is not None:
                hx = f"{int(tid):03x}" if isinstance(tid, int) else str(tid).strip().lower().zfill(3)[-3:]
                nm = a2n.get(cid) or re.sub(r"^TFT\d*_", "", str(cid)).replace("_", " ").strip()
                if nm and hx != "000":
                    mapping[nm] = hx

        if mapping:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(
                json.dumps({"set": self.set_number, "official": True, "name_to_hex": mapping}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.load()
        return len(mapping)

    def _lookup_hex(self, unit_name: str) -> str:
        clean = (unit_name or "").strip()
        if clean in self.name_to_hex:
            return self.name_to_hex[clean]
        for k, v in self.name_to_hex.items():
            if k.lower() == clean.lower():
                return v
        self.register_units([clean])
        return self.name_to_hex[clean]

    def encode(self, units: List[str], max_slots: int = 10) -> str:
        """Tạo Team Planner Code từ danh sách tên tướng."""
        seen = set()
        slots: List[str] = []
        for u in units:
            nm = (u or "").strip()
            if not nm or nm.lower() in seen:
                continue
            seen.add(nm.lower())
            slots.append(self._lookup_hex(nm))
            if len(slots) >= max_slots:
                break
        while len(slots) < max_slots:
            slots.append("000")
        return "02" + "".join(slots) + f"TFTSet{self.set_number}"

    def encode_dual_line(self, primary_units: List[str], secondary_units: List[str], max_slots: int = 10) -> str:
        """Tạo Mã Kép (Dual-Line Code) gộp tướng cốt lõi của cả bài #1 và bài #2 để xoay bài mượt ngay trong Shop."""
        interleaved: List[str] = []
        for i in range(max(len(primary_units), len(secondary_units))):
            if i < len(primary_units):
                interleaved.append(primary_units[i])
            if i < len(secondary_units):
                interleaved.append(secondary_units[i])
        return self.encode(interleaved, max_slots=max_slots)

    def decode(self, code: str) -> List[str]:
        """Giải mã Team Planner Code (hỗ trợ cả prefix 02/3-hex và 01/2-hex) -> danh sách tên tướng."""
        s = (code or "").strip()
        m = re.match(r"^(0[12])([0-9a-fA-F]+)(?:TFTSet\d+)?$", s, re.I)
        if not m:
            return []
        prefix, body = m.group(1), m.group(2).lower()
        step = 3 if prefix == "02" else 2
        units: List[str] = []
        empty_tok = "0" * step
        for i in range(0, len(body) - step + 1, step):
            tok = body[i:i + step]
            if tok == empty_tok:
                continue
            tok3 = tok.zfill(3)
            nm = self.hex_to_name.get(tok3) or self.hex_to_name.get(tok) or f"Unit_{tok}"
            if nm not in units:
                units.append(nm)
        return units


def save_custom_comp_entry(
    name: str,
    units: List[str],
    carry: str = "",
    playstyle: str = "Fast 8",
    tier: str = "S",
    custom_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Lưu bài tủ người chơi vào data/custom_meta.json."""
    path = Path(custom_path) if custom_path else CUSTOM_META_FILE
    data = {"_huong_dan": "Đội hình bài tủ cá nhân (ưu tiên cao nhất trong MetaHub).", "comps": [], "augments": {}}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
        except Exception:
            pass
    clean_units = [u.strip() for u in units if u and u.strip()]
    entry = {
        "name": name.strip() or f"Bài tủ {clean_units[0]}",
        "tier": tier if tier in ("S", "A", "B", "C") else "S",
        "avg_place": 3.90 if tier == "S" else 4.15,
        "top4_rate": 60.0,
        "win_rate": 16.0,
        "playstyle": playstyle or "Fast 8",
        "core_units": clean_units[:8],
        "flex_units": clean_units[8:],
        "carry": carry.strip() or (clean_units[0] if clean_units else ""),
        "secondary_carry": clean_units[1] if len(clean_units) > 1 else "",
        "main_tank": clean_units[2] if len(clean_units) > 2 else (clean_units[0] if clean_units else ""),
        "frontline": clean_units[:4],
        "backline": clean_units[4:],
        "bis_items": {},
        "best_augments": [],
        "early_units": clean_units[:4],
        "source": "Custom-TeamBuilder",
    }
    comps = [c for c in (data.get("comps") or []) if c.get("name", "").lower() != entry["name"].lower()]
    comps.insert(0, entry)
    data["comps"] = comps
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return entry
