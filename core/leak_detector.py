"""Phân tích lỗ hổng lối chơi chéo nhiều trận đấu (Multi-Match Leak Detector) từ data/replays/ và data/match_history.json."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .match_history import HISTORY_FILE
from .replay_sandbox import REPLAY_DIR


def detect_gameplay_leaks(
    replay_dir: Optional[Path] = None,
    history_file: Optional[Path] = None,
) -> Dict[str, Any]:
    rdir = Path(replay_dir) if replay_dir else REPLAY_DIR
    hfile = Path(history_file) if history_file else HISTORY_FILE

    replay_files = sorted(rdir.glob("match_*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:20] if rdir.exists() else []
    missed_interest_games = 0
    hoard_items_games = 0
    late_roll_games = 0
    stage_stats: Dict[str, Dict[str, List[float]]] = {}

    for rf in replay_files:
        try:
            rows = [json.loads(ln) for ln in rf.read_text(encoding="utf-8").splitlines() if ln.strip()]
        except Exception:
            continue
        if not rows:
            continue
        missed_int = False
        hoarded = False
        rolled_above_35 = False
        rolled_below_35 = False
        for row in rows:
            st = row.get("state") or {}
            pl = row.get("plan") or {}
            stage = str(st.get("stage") or "2-1")
            try:
                s_num = int(stage.split("-")[0])
            except Exception:
                s_num = 2
            gold = int(st.get("gold") or 0)
            hp = int(st.get("hp") or 100)
            lvl = int(st.get("level") or 4)
            bench = st.get("bench") or []
            items_b = st.get("items_bench") or []

            if stage in ("2-1", "2-5", "3-2", "4-1", "4-2", "4-5", "5-1"):
                bucket = stage_stats.setdefault(stage, {"hp": [], "gold": [], "level": []})
                bucket["hp"].append(hp)
                bucket["gold"].append(gold)
                bucket["level"].append(lvl)

            if s_num in (2, 3) and 8 <= (gold % 10) <= 9 and gold < 50:
                if any(int(u.get("stars", 1)) == 1 and not (u.get("items") or []) for u in bench):
                    missed_int = True
            if stage in ("3-2", "3-5", "4-1") and len(items_b) >= 4:
                hoarded = True
            if pl.get("action") == "roll":
                if hp > 35:
                    rolled_above_35 = True
                else:
                    rolled_below_35 = True

        if missed_int:
            missed_interest_games += 1
        if hoarded:
            hoard_items_games += 1
        if rolled_below_35 and not rolled_above_35:
            late_roll_games += 1

    hist_rows: List[Dict[str, Any]] = []
    if hfile.exists():
        try:
            loaded = json.loads(hfile.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                hist_rows = loaded[-20:]
        except Exception:
            pass

    died_rich = sum(1 for r in hist_rows if int(r.get("placement", 8)) >= 5 and "chết ôm" in str(r.get("autopsy", "")).lower())
    contested_loss = sum(1 for r in hist_rows if int(r.get("placement", 8)) >= 5 and "nhà tranh" in str(r.get("autopsy", "")).lower())

    leaks: List[Dict[str, Any]] = []
    n_rep = len(replay_files)
    n_hist = len(hist_rows)

    if n_rep > 0:
        if missed_interest_games > 0:
            leaks.append({
                "severity": "cao" if missed_interest_games >= max(2, n_rep // 2) else "trung_binh",
                "title": f"{missed_interest_games}/{n_rep} trận lỡ mốc lãi (x8/x9 vàng) ở Stage 2–3",
                "fix": "Theo dõi mục 'Chốt lãi' trên Overlay và bán 1 tướng 1★ rác hàng chờ trước khi hết giao tranh.",
            })
        if hoard_items_games > 0:
            leaks.append({
                "severity": "cao" if hoard_items_games >= max(2, n_rep // 2) else "trung_binh",
                "title": f"{hoard_items_games}/{n_rep} trận ôm ≥ 4 mảnh đồ chưa ghép ở Stage 3–4",
                "fix": "Ưu tiên ghép sớm đồ giữ máu linh hoạt (Early Slam / Item Delta thấp) thay vì đợi đủ 3 món BIS.",
            })
        if late_roll_games > 0:
            leaks.append({
                "severity": "trung_binh",
                "title": f"{late_roll_games}/{n_rep} trận roll cứu sân muộn (dưới 35 máu)",
                "fix": "Xả nhẹ 10–20 vàng ở 3-2 hoặc 4-1 khi Win% bàn đấu dưới 40% để ổn định khung sớm.",
            })

    if n_hist > 0:
        if died_rich > 0:
            leaks.append({
                "severity": "cao",
                "title": f"{died_rich}/{n_hist} trận out Top 4 khi vẫn ôm ≥ 30 vàng chưa roll",
                "fix": "Khi máu chạm ngưỡng panic_hp, bật Fast Roll-Down xả sạch tiền để giữ thứ hạng Top 4–5.",
            })
        if contested_loss > 0:
            leaks.append({
                "severity": "trung_binh",
                "title": f"{contested_loss}/{n_hist} trận thua do bị nhiều nhà tranh bài",
                "fix": "Dùng Scout thụ động (F5) ở 3-1/4-1 và dùng Mã Kép (Dual-Line Code) chuẩn bị phương án xoay bài #2.",
            })

    stage_avgs = {
        st: {
            "avg_hp": round(sum(vals["hp"]) / len(vals["hp"]), 1),
            "avg_gold": round(sum(vals["gold"]) / len(vals["gold"]), 1),
            "avg_level": round(sum(vals["level"]) / len(vals["level"]), 1),
        }
        for st, vals in sorted(stage_stats.items())
        if vals["hp"]
    }

    return {
        "ok": True,
        "replays_analyzed": n_rep,
        "history_analyzed": n_hist,
        "leaks": leaks,
        "stage_averages": stage_avgs,
    }
