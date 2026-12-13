"""Đồng bộ dữ liệu động 100% từ CommunityDragon (EN + VI) — tự động thích nghi mọi bản vá & Mùa TFT mới.

Tự lấy trực tiếp:
- Toàn bộ tướng, giá vàng và tộc/hệ của Mùa đang hoạt động
- Toàn bộ tên Tộc/Hệ + mốc kích hoạt chính xác (breakpoints: vd [2, 4, 6])
- Toàn bộ Lõi công nghệ (Augments) + mô tả + Trang bị Ánh Sáng / Tạo tác
- Từ điển ánh xạ song ngữ Việt -> Anh đầy đủ không cần hardcode tay
"""

import re
from typing import Any, Dict, List, Optional

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

CDRAGON_EN_URL = "https://raw.communitydragon.org/latest/cdragon/tft/en_us.json"
CDRAGON_VI_URL = "https://raw.communitydragon.org/latest/cdragon/tft/vi_vn.json"
UA = {"User-Agent": "Mozilla/5.0 TFT-AI-Pro/10.0"}


def _pick_active_set(sets_obj: Any, target_set: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Chọn đúng dữ liệu mùa hiện hành từ cấu trúc `sets` của CommunityDragon (hỗ trợ cả dict và list)."""
    candidates: Dict[int, Dict[str, Any]] = {}
    if isinstance(sets_obj, dict):
        for k, v in sets_obj.items():
            if isinstance(v, dict) and v.get("champions"):
                try:
                    candidates[int(k)] = v
                except Exception:
                    pass
    elif isinstance(sets_obj, list):
        for v in sets_obj:
            if isinstance(v, dict) and v.get("champions"):
                try:
                    candidates[int(v.get("number", 0))] = v
                except Exception:
                    pass

    if not candidates:
        return None
    if target_set and int(target_set) in candidates:
        return candidates[int(target_set)]
    rich = [k for k, v in candidates.items() if len(v.get("champions") or []) >= 25]
    return candidates[max(rich) if rich else max(candidates.keys())]


def parse_cdragon_payload(
    en_data: Optional[Dict[str, Any]],
    vi_data: Optional[Dict[str, Any]] = None,
    target_set: Optional[int] = None,
) -> Dict[str, Any]:
    """Phân tách payload JSON từ CommunityDragon (tách riêng để dễ test offline 100%)."""
    out: Dict[str, Any] = {
        "ok": False,
        "set_number": 0,
        "unit_costs": {},
        "unit_traits": {},
        "trait_breakpoints": {},
        "augments": {},
        "radiant_items": [],
        "vi_to_en": {},
        "api_to_name": {},
    }
    if not isinstance(en_data, dict):
        return out

    en_set = _pick_active_set(en_data.get("sets"), target_set=target_set)
    vi_set = _pick_active_set((vi_data or {}).get("sets"), target_set=target_set) if isinstance(vi_data, dict) else None

    if en_set:
        out["set_number"] = int(en_set.get("number") or target_set or 0)
        # 1. Champions (name, cost, traits)
        en_champ_by_api: Dict[str, str] = {}
        for ch in (en_set.get("champions") or []):
            if not isinstance(ch, dict):
                continue
            nm = (ch.get("name") or "").strip()
            api_nm = (ch.get("apiName") or "").strip()
            cost = ch.get("cost")
            traits = [str(t).strip() for t in (ch.get("traits") or []) if str(t).strip()]
            if nm and isinstance(cost, (int, float)) and 1 <= int(cost) <= 7 and traits:
                out["unit_costs"][nm] = int(cost)
                out["unit_traits"][nm] = traits
                if api_nm:
                    en_champ_by_api[api_nm] = nm
                    out["api_to_name"][api_nm] = nm

        # 2. Traits & exact breakpoints (vd [3, 5, 7, 10])
        en_trait_by_api: Dict[str, str] = {}
        for tr in (en_set.get("traits") or []):
            if not isinstance(tr, dict):
                continue
            nm = (tr.get("name") or "").strip()
            api_nm = (tr.get("apiName") or "").strip()
            bps = sorted({
                int(ef.get("minUnits"))
                for ef in (tr.get("effects") or [])
                if isinstance(ef, dict) and isinstance(ef.get("minUnits"), (int, float)) and int(ef.get("minUnits")) > 0
            })
            if nm:
                out["trait_breakpoints"][nm] = bps
                if api_nm:
                    en_trait_by_api[api_nm] = nm
                    out["api_to_name"][api_nm] = nm

        # Ánh xạ tên tướng & tộc/hệ Tiếng Việt -> Tiếng Anh
        if vi_set:
            for ch in (vi_set.get("champions") or []):
                api_nm = (ch.get("apiName") or "").strip()
                vi_nm = (ch.get("name") or "").strip()
                if api_nm in en_champ_by_api and vi_nm:
                    out["vi_to_en"][vi_nm.lower()] = en_champ_by_api[api_nm]
            for tr in (vi_set.get("traits") or []):
                api_nm = (tr.get("apiName") or "").strip()
                vi_nm = (tr.get("name") or "").strip()
                if api_nm in en_trait_by_api and vi_nm:
                    out["vi_to_en"][vi_nm.lower()] = en_trait_by_api[api_nm]

    # 3. Items, Radiant/Artifacts & Augments
    en_items_by_api: Dict[str, str] = {}
    for it in (en_data.get("items") or []):
        if not isinstance(it, dict):
            continue
        api_nm = (it.get("apiName") or "").strip()
        nm = (it.get("name") or "").strip()
        if not api_nm or not nm:
            continue
        en_items_by_api[api_nm] = nm
        out["api_to_name"][api_nm] = nm
        low_api = api_nm.lower()
        if "augment" in low_api:
            desc = re.sub(r"<[^>]+>", "", str(it.get("desc") or "")).strip()[:160]
            out["augments"][nm] = {"tier": "", "avg_place": None, "tags": [], "desc": desc}
        elif "radiant" in low_api or "artifact" in low_api or "ornn" in low_api:
            if nm not in out["radiant_items"]:
                out["radiant_items"].append(nm)

    if isinstance(vi_data, dict):
        for it in (vi_data.get("items") or []):
            if not isinstance(it, dict):
                continue
            api_nm = (it.get("apiName") or "").strip()
            vi_nm = (it.get("name") or "").strip()
            if api_nm in en_items_by_api and vi_nm:
                out["vi_to_en"][vi_nm.lower()] = en_items_by_api[api_nm]

    out["ok"] = bool(out["unit_costs"] or out["trait_breakpoints"] or out["augments"])
    return out


def fetch_cdragon_live(target_set: Optional[int] = None, timeout: float = 16.0) -> Dict[str, Any]:
    """Tải trực tiếp dữ liệu EN + VI từ CommunityDragon (an toàn khi offline/chậm)."""
    if requests is None:
        return parse_cdragon_payload(None)
    en_data, vi_data = None, None
    try:
        r = requests.get(CDRAGON_EN_URL, headers=UA, timeout=timeout)
        if r.status_code == 200:
            en_data = r.json()
    except Exception:
        pass
    if en_data is not None:
        try:
            r2 = requests.get(CDRAGON_VI_URL, headers=UA, timeout=timeout)
            if r2.status_code == 200:
                vi_data = r2.json()
        except Exception:
            pass
    return parse_cdragon_payload(en_data, vi_data, target_set=target_set)
