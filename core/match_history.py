"""Lưu lịch sử các trận TFT, thống kê Top 4 và tự phân tích nguyên nhân thắng/thua (Autopsy Log)."""

from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import DATA_DIR
from .memory import MatchMemory
from .models import GameState

HISTORY_FILE = DATA_DIR / "match_history.json"


def analyze_match_autopsy(
    placement: int,
    state: Optional[GameState] = None,
    memory: Optional[MatchMemory] = None,
    target_comp: str = "",
) -> str:
    """Tự chẩn đoán lý do lọt Top hoặc tụt hạng dựa trên trạng thái vòng cuối & lịch sử ván."""
    p = max(1, min(8, int(placement)))
    reasons: List[str] = []

    if state is not None:
        if p >= 5 and state.gold >= 30:
            reasons.append(f"Chết ôm {state.gold}v chưa roll hết cứu sân")
        contested_max = max(state.contested_units.values()) if state.contested_units else 0
        if p >= 5 and contested_max >= 2:
            reasons.append(f"Bị {contested_max} nhà tranh bài nhưng chưa xoay kịp")
        if p >= 5 and state.level <= 7 and state.stage_num >= 5:
            reasons.append(f"Kẹt cấp {state.level} ở vòng {state.stage}")
        if p <= 4 and state.gold >= 40 and state.stage_num >= 5:
            reasons.append("Giữ kinh tế tốt & lên cấp đúng nhịp")

    if memory is not None:
        if memory.locked_comp and p <= 4:
            reasons.append(f"Chốt khung {memory.locked_comp} ổn định từ {memory.lock_stage or 'giữa trận'}")
        elif not memory.locked_comp and p >= 5:
            reasons.append("Chưa khóa được khung bài chủ lực sớm")

    if not reasons:
        return "Lọt Top 4 ổn định" if p <= 4 else "Thiếu nâng cấp 2★ ở giai đoạn chốt bài"
    return "; ".join(reasons[:2])


class MatchHistoryStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else HISTORY_FILE
        self.records: List[Dict[str, Any]] = []
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    self.records = data
                    return
            except Exception:
                pass
        self.records = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.records[-200:], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def add(
        self,
        placement: int,
        comp: str,
        carry: str = "",
        mode: str = "advisor",
        stage_end: str = "",
        notes: str = "",
        autopsy: str = "",
    ) -> Dict[str, Any]:
        p = max(1, min(8, int(placement)))
        rec = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "placement": p,
            "comp": (comp or "Chưa rõ").strip(),
            "carry": (carry or "").strip(),
            "mode": mode,
            "stage_end": stage_end,
            "autopsy": (autopsy or "").strip()[:180],
            "notes": (notes or "").strip()[:160],
        }
        self.records.append(rec)
        self.save()
        return rec

    def summary(self) -> Dict[str, Any]:
        n = len(self.records)
        if n == 0:
            return {"games": 0, "avg_place": 0.0, "top4_rate": 0.0, "win_rate": 0.0, "recent": []}
        avg = sum(r["placement"] for r in self.records) / float(n)
        top4 = sum(1 for r in self.records if r["placement"] <= 4) / float(n) * 100.0
        wins = sum(1 for r in self.records if r["placement"] == 1) / float(n) * 100.0
        return {
            "games": n,
            "avg_place": round(avg, 2),
            "top4_rate": round(top4, 1),
            "win_rate": round(wins, 1),
            "recent": list(reversed(self.records[-12:])),
        }
