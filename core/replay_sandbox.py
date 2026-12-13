"""Hộp cát Ghi hình & Chạy lại Ván đấu Offline (Match Replay Sandbox).

- Tự động ghi chuỗi trạng thái vòng đấu vào data/replays/match_YYYYMMDD_HHMMSS.jsonl (tối đa 15 ván để tiết kiệm ổ đĩa).
- Cho phép phát lại toàn bộ ván đấu offline qua TFTBrain trong <1 giây để kiểm chứng chiến thuật, so sánh model/preset
  mà không cần mất 30 phút vào game thật.
"""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import DATA_DIR
from .models import AugmentOption, GameState, RoundPlan, ShopSlot, UnitState

REPLAY_DIR = DATA_DIR / "replays"


def state_from_replay_dict(d: Dict[str, Any]) -> GameState:
    return GameState(
        stage=str(d.get("stage", "2-1")),
        phase=str(d.get("phase", "planning")),
        level=int(d.get("level", 4)),
        xp_cur=int(d.get("xp_cur", 0)),
        xp_max=int(d.get("xp_max", 10)),
        gold=int(d.get("gold", 10)),
        hp=int(d.get("hp", 100)),
        max_units=int(d.get("max_units", d.get("level", 4))),
        streak=int(d.get("streak", 0)),
        board=[UnitState(**u) for u in (d.get("board") or [])],
        bench=[UnitState(**u) for u in (d.get("bench") or [])],
        items_bench=list(d.get("items_bench") or []),
        shop=[ShopSlot(**s) for s in (d.get("shop") or [])],
        traits=dict(d.get("traits") or {}),
        augments_chosen=list(d.get("augments_chosen") or []),
        augment_choices=[AugmentOption(**a) for a in (d.get("augment_choices") or [])],
        augment_rerolled_slots=list(d.get("augment_rerolled_slots") or []),
        contested_units=dict(d.get("contested_units") or {}),
        enemy_carry_side=str(d.get("enemy_carry_side", "unknown")),
        encounter_text=str(d.get("encounter_text", "")),
    )


class MatchReplayRecorder:
    def __init__(self, replay_dir: Optional[Path] = None, max_files: int = 15):
        self.replay_dir = Path(replay_dir) if replay_dir else REPLAY_DIR
        self.max_files = max(2, int(max_files))
        self.current_file: Optional[Path] = None
        self._last_key: str = ""

    def start_new_match(self) -> Path:
        self.replay_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.current_file = self.replay_dir / f"match_{stamp}.jsonl"
        self._last_key = ""
        self._prune()
        return self.current_file

    def record_step(self, state: GameState, plan: RoundPlan) -> Optional[Path]:
        if self.current_file is None:
            self.start_new_match()
        key = f"{state.stage}:{state.phase}:{state.gold}:{state.hp}:{plan.target_comp}:{plan.action}"
        if key == self._last_key:
            return None
        self._last_key = key
        rec = {
            "ts": time.strftime("%H:%M:%S"),
            "state": state.to_dict(),
            "plan": plan.to_compatible_json(),
        }
        try:
            with self.current_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return self.current_file
        except Exception:
            return None

    def _prune(self) -> None:
        files = sorted(self.replay_dir.glob("match_*.jsonl"), key=lambda p: p.stat().st_mtime)
        while len(files) > self.max_files:
            old = files.pop(0)
            old.unlink(missing_ok=True)

    def list_replays(self) -> List[Dict[str, Any]]:
        if not self.replay_dir.exists():
            return []
        out = []
        for p in sorted(self.replay_dir.glob("match_*.jsonl"), key=lambda x: x.stat().st_mtime, reverse=True)[:15]:
            try:
                lines = [ln for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
                out.append({"name": p.name, "steps": len(lines), "size_kb": round(p.stat().st_size / 1024.0, 1)})
            except Exception:
                pass
        return out


def replay_match_file(path: Path, brain) -> Dict[str, Any]:
    """Phát lại toàn bộ các bước đã lưu trong tệp .jsonl qua `brain` và so sánh kết quả cũ vs mới."""
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"Không tìm thấy tệp replay: {p.name}"}
    rows = [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    brain.memory.reset_for_new_game()
    brain.tactical.set19.reset()
    brain.clear_cache()

    results = []
    diffs = 0
    for idx, row in enumerate(rows, 1):
        st = state_from_replay_dict(row.get("state") or {})
        old_pl = row.get("plan") or {}
        new_pl = brain.decide(st)
        changed = (old_pl.get("action") != new_pl.action) or (old_pl.get("target_comp") != new_pl.target_comp)
        if changed:
            diffs += 1
        results.append({
            "step": idx,
            "stage": st.stage,
            "old_comp": old_pl.get("target_comp", "-"),
            "new_comp": new_pl.target_comp,
            "old_action": old_pl.get("action", "-"),
            "new_action": new_pl.action,
            "changed": changed,
        })
    return {"ok": True, "file": p.name, "total_steps": len(results), "diffs": diffs, "steps": results}
