"""Chụp màn hình siêu nhanh cho Windows (mss + WindowTracker), Android APK (MediaProjection push), và Android ADB/Termux."""

import io
import subprocess
import threading
import time
from typing import Any, Optional, Tuple

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

try:
    import mss
except ImportError:  # pragma: no cover
    mss = None


class ScreenCapture:
    def __init__(
        self,
        platform: str = "windows",
        adb_path: str = "adb",
        adb_serial: str = "",
        monitor_index: int = 1,
        window_tracker=None,
    ):
        self.platform = platform
        self.adb_path = adb_path or "adb"
        self.adb_serial = (adb_serial or "").strip()
        self.monitor_index = monitor_index
        self.window_tracker = window_tracker
        self.last_offset: Tuple[int, int] = (0, 0)
        self.last_size: Tuple[int, int] = (1920, 1080)
        self.last_black_frame: bool = False
        self._frame_lock = threading.Lock()
        self._pushed_frame: Optional[bytes] = None
        self._pushed_ts: float = 0.0

    def _check_black_frame(self, img) -> None:
        if img is None or not hasattr(img, "resize"):
            self.last_black_frame = False
            return
        try:
            small = img.resize((32, 18)).convert("L")
            extrema = small.getextrema()
            self.last_black_frame = bool(extrema and extrema[1] < 12)
        except Exception:
            self.last_black_frame = False

    def push_jpeg(self, raw_jpeg: bytes, width: int = 0, height: int = 0) -> bool:
        """Nhận ảnh JPEG nén sẵn từ Android MediaProjection API (hoặc POST /api/screen_frame)."""
        if not raw_jpeg:
            return False
        with self._frame_lock:
            self._pushed_frame = bytes(raw_jpeg)
            self._pushed_ts = time.monotonic()
            if width > 0 and height > 0:
                self.last_size = (int(width), int(height))
        return True

    def latest_pushed_age(self) -> float:
        with self._frame_lock:
            if not self._pushed_frame:
                return float("inf")
            return max(0.0, time.monotonic() - self._pushed_ts)

    def _adb_cmd(self, *args: str) -> list:
        cmd = [self.adb_path]
        if self.adb_serial:
            cmd += ["-s", self.adb_serial]
        cmd.extend(args)
        return cmd

    def grab(self) -> Optional[Any]:
        if self.platform == "android_apk":
            with self._frame_lock:
                raw = self._pushed_frame
            if not raw:
                return None
            if Image is not None:
                try:
                    img = Image.open(io.BytesIO(raw)).convert("RGB")
                    self.last_size = img.size
                    return img
                except Exception:
                    return raw
            # Zero-Pillow mode trên Android APK: trả thẳng JPEG bytes cho Vision-LLM!
            return raw

        if Image is None:
            return None

        if self.platform == "windows":
            if mss is None:
                return None
            with mss.mss() as sct:
                region = None
                if self.window_tracker is not None:
                    wrect = self.window_tracker.find_game_window()
                    if wrect is not None:
                        region = wrect.as_mss_monitor()
                        self.last_offset = (wrect.left, wrect.top)
                        self.last_size = (wrect.width, wrect.height)
                if region is None:
                    idx = min(self.monitor_index, len(sct.monitors) - 1)
                    region = sct.monitors[idx]
                    self.last_offset = (int(region.get("left", 0)), int(region.get("top", 0)))
                    self.last_size = (int(region.get("width", 1920)), int(region.get("height", 1080)))
                raw = sct.grab(region)
                out_img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
                self._check_black_frame(out_img)
                return out_img

        if self.platform == "android_adb":
            try:
                proc = subprocess.run(
                    self._adb_cmd("exec-out", "screencap", "-p"),
                    capture_output=True,
                    timeout=8,
                )
                if proc.returncode == 0 and proc.stdout:
                    img = Image.open(io.BytesIO(proc.stdout)).convert("RGB")
                    self.last_offset = (0, 0)
                    self.last_size = img.size
                    return img
            except Exception:
                return None

        if self.platform == "android_local":
            try:
                proc = subprocess.run(["screencap", "-p"], capture_output=True, timeout=6)
                if proc.returncode == 0 and proc.stdout:
                    img = Image.open(io.BytesIO(proc.stdout)).convert("RGB")
                    self.last_offset = (0, 0)
                    self.last_size = img.size
                    return img
            except Exception:
                return None

        return None

    def resolution(self) -> Tuple[int, int]:
        img = self.grab()
        if img is not None and hasattr(img, "size"):
            return img.size
        if self.platform == "android_apk":
            return self.last_size if self.last_size != (1920, 1080) else (1280, 576)
        return (2400, 1080) if "android" in self.platform else (1920, 1080)
