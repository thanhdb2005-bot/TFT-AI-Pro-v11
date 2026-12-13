"""Tự động lưu ảnh chụp lỗi nhận diện (Debug Snapshot) vào data/debug/ với giới hạn dung lượng (tối đa N ảnh)."""

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional

from core.config import DATA_DIR

DEBUG_DIR = DATA_DIR / "debug"


class DebugSnapshotManager:
    def __init__(self, debug_dir: Optional[Path] = None, max_files: int = 20, min_interval_sec: float = 15.0):
        self.debug_dir = Path(debug_dir) if debug_dir else DEBUG_DIR
        self.max_files = max(2, int(max_files))
        self.min_interval_sec = float(min_interval_sec)
        self._last_saved_ts: float = 0.0
        self._last_reason_key: str = ""

    def should_save(self, stage: str, phase: str, shop_count: int, board_count: int) -> Optional[str]:
        if phase != "planning":
            return None
        try:
            s_num = int((stage or "2-1").split("-")[0])
        except Exception:
            s_num = 2
        if s_num >= 2 and shop_count == 0:
            return "empty_shop"
        if s_num >= 2 and board_count == 0:
            return "empty_board"
        return None

    def save(self, pil_img, reason: str, meta: Optional[Dict[str, Any]] = None) -> Optional[Path]:
        if pil_img is None:
            return None
        now = time.time()
        key = f"{reason}:{(meta or {}).get('stage', '')}"
        if key == self._last_reason_key and (now - self._last_saved_ts) < self.min_interval_sec:
            return None

        self.debug_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        base = f"{stamp}_{reason}"
        img_path = self.debug_dir / f"{base}.jpg"
        try:
            if isinstance(pil_img, (bytes, bytearray, memoryview)):
                img_path.write_bytes(bytes(pil_img))
            else:
                img = pil_img.convert("RGB")
                w, h = img.size
                if w > 1280:
                    img = img.resize((1280, max(1, int(round(h * 1280.0 / w)))))
                img.save(img_path, format="JPEG", quality=75, optimize=True)
            if meta:
                (self.debug_dir / f"{base}.json").write_text(
                    json.dumps({"reason": reason, "time": stamp, **meta}, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            self._last_saved_ts = now
            self._last_reason_key = key
            self._prune()
            return img_path
        except Exception:
            return None

    def _prune(self) -> None:
        jpgs = sorted(self.debug_dir.glob("*.jpg"), key=lambda p: p.stat().st_mtime)
        while len(jpgs) > self.max_files:
            old = jpgs.pop(0)
            old.unlink(missing_ok=True)
            old.with_suffix(".json").unlink(missing_ok=True)

    def count(self) -> int:
        if not self.debug_dir.exists():
            return 0
        return len(list(self.debug_dir.glob("*.jpg")))
