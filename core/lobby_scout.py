"""Soi xu hướng lối chơi sảnh chờ QUA RIOT OFFICIAL API (tùy chọn — 100% hợp lệ, không đọc bộ nhớ game).

Người chơi cung cấp Riot API Key cá nhân (https://developer.riotgames.com/) nếu muốn xem thói quen đánh bài
(hay Reroll vs Fast 8/9, hạng trung bình) của danh sách Riot ID (Name#TAG).
"""

from typing import Any, Dict, List
from urllib.parse import quote

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None


def summarize_match_tendencies(matches_json: List[Dict[str, Any]], puuid: str) -> Dict[str, Any]:
    """Tóm tắt xu hướng lối chơi từ danh sách payload trận TFT chính thức của Riot."""
    placements: List[int] = []
    levels: List[int] = []
    three_star_games = 0
    for m in matches_json:
        info = (m or {}).get("info") or {}
        parts = info.get("participants") or []
        me = next((p for p in parts if p.get("puuid") == puuid), None)
        if not me:
            continue
        placements.append(int(me.get("placement", 4)))
        levels.append(int(me.get("level", 8)))
        if any(int(u.get("tier", 1)) >= 3 for u in (me.get("units") or [])):
            three_star_games += 1
    if not placements:
        return {"games": 0, "avg_place": None, "tag": "Chưa đủ dữ liệu"}
    n = len(placements)
    avg_p = round(sum(placements) / float(n), 2)
    avg_lvl = round(sum(levels) / float(n), 1)
    rr_ratio = three_star_games / float(n)
    if rr_ratio >= 0.6 and avg_lvl <= 7.8:
        tag = "Hay ép bài Reroll"
    elif avg_lvl >= 8.6:
        tag = "Thích Fast 8/9"
    else:
        tag = "Đánh linh hoạt (Flex)"
    if avg_p <= 3.8:
        tag += " · Nguy hiểm"
    return {"games": n, "avg_place": avg_p, "avg_level": avg_lvl, "reroll_rate_pct": round(rr_ratio * 100), "tag": tag}


def scout_riot_id(riot_id: str, api_key: str, region: str = "sea", routing: str = "asia", count: int = 5) -> Dict[str, Any]:
    """Truy vấn 1 người chơi (vd 'PlayerName#VN2') bằng Riot Official API."""
    if not api_key or not api_key.strip():
        return {"ok": False, "riot_id": riot_id, "error": "Chưa cấu hình riot_api_key chính thức."}
    if "#" not in (riot_id or ""):
        return {"ok": False, "riot_id": riot_id, "error": "Riot ID phải có dạng TenNguoiChoi#TAG."}
    if requests is None:
        return {"ok": False, "riot_id": riot_id, "error": "Thiếu thư viện requests."}

    game_name, tag_line = [x.strip() for x in riot_id.split("#", 1)]
    headers = {"X-Riot-Token": api_key.strip()}
    try:
        r_acc = requests.get(
            f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{quote(game_name)}/{quote(tag_line)}",
            headers=headers, timeout=8,
        )
        if r_acc.status_code != 200:
            return {"ok": False, "riot_id": riot_id, "error": f"Riot API HTTP {r_acc.status_code}"}
        puuid = r_acc.json().get("puuid", "")
        r_ids = requests.get(
            f"https://{region}.api.riotgames.com/tft/match/v1/matches/by-puuid/{puuid}/ids?count={max(1, min(10, count))}",
            headers=headers, timeout=8,
        )
        mids = r_ids.json() if r_ids.status_code == 200 else []
        matches = []
        for mid in mids[:count]:
            rm = requests.get(f"https://{region}.api.riotgames.com/tft/match/v1/matches/{mid}", headers=headers, timeout=8)
            if rm.status_code == 200:
                matches.append(rm.json())
        summary = summarize_match_tendencies(matches, puuid)
        return {"ok": True, "riot_id": riot_id, **summary}
    except Exception as ex:
        return {"ok": False, "riot_id": riot_id, "error": str(ex)[:120]}
