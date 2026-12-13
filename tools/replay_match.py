"""Chạy lại một ván đấu đã ghi (data/replays/*.jsonl) offline để kiểm chứng chiến thuật & so sánh bộ não."""

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.brain import TFTBrain
from core.config import load_config
from core.replay_sandbox import REPLAY_DIR, replay_match_file


def main() -> int:
    ap = argparse.ArgumentParser(description="Offline Match Replay Sandbox cho TFT-AI-Pro v10")
    ap.add_argument("file", nargs="?", default="", help="Tên tệp replay trong data/replays/ (bỏ trống = chạy ván mới nhất)")
    ap.add_argument("--tactical-only", action="store_true", help="Chỉ chạy Tactical Engine (<5ms) không gọi API")
    args = ap.parse_args()

    target = Path(args.file) if args.file else None
    if target is None or not target.exists():
        if args.file and (REPLAY_DIR / args.file).exists():
            target = REPLAY_DIR / args.file
        else:
            files = sorted(REPLAY_DIR.glob("match_*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
            if not files:
                print(f"Chưa có tệp replay nào trong {REPLAY_DIR}.")
                return 1
            target = files[0]

    cfg = load_config()
    if args.tactical_only:
        cfg["use_llm_when_available"] = False
        cfg["llm_backend"] = "disabled"

    brain = TFTBrain(cfg)
    res = replay_match_file(target, brain)
    if not res.get("ok"):
        print(res.get("error"))
        return 1
    print(f"=== REPLAY {res['file']} ({res['total_steps']} bước | {res['diffs']} thay đổi quyết định) ===")
    for s in res["steps"]:
        mark = "*" if s["changed"] else " "
        print(f" {mark} #{s['step']:02d} [{s['stage']}] Cũ: {s['old_comp']} ({s['old_action']}) -> Mới: {s['new_comp']} ({s['new_action']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
