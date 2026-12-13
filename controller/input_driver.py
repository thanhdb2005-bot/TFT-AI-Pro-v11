"""Trình quản lý đầu vào tuân thủ 100% Riot Vanguard:
- Khi `vanguard_safe_mode=True` (mặc định trên Windows): KHÔNG BAO GIỜ import pyautogui và KHÔNG BAO GIỜ gửi click/kéo/phím giả lập vào game!
- Vẫn giữ nguyên hỗ trợ `dry_run=True` (Xem trước trực quan / test tự động) và `android_adb` trên điện thoại Android.
"""

import math
import random
import subprocess
import time
from typing import Callable, Optional, Tuple


def _bezier_points(x1: int, y1: int, x2: int, y2: int, steps: int = 12):
    cx = (x1 + x2) / 2 + random.randint(-35, 35)
    cy = (y1 + y2) / 2 + random.randint(-28, 28)
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        inv = 1.0 - t
        px = int(inv * inv * x1 + 2 * inv * t * cx + t * t * x2)
        py = int(inv * inv * y1 + 2 * inv * t * cy + t * t * y2)
        pts.append((px, py))
    return pts


class InputDriver:
    def __init__(
        self,
        platform: str = "windows",
        adb_path: str = "adb",
        adb_serial: str = "",
        delay_ms: Tuple[int, int] = (90, 240),
        dry_run: bool = False,
        log=print,
        human_override_sec: float = 5.0,
        human_override_px: int = 28,
        cursor_pos_fn: Optional[Callable[[], Optional[Tuple[int, int]]]] = None,
        is_focused_fn: Optional[Callable[[], bool]] = None,
        pause_on_alt_tab: bool = True,
        vanguard_safe_mode: bool = True,
    ):
        self.platform = platform
        self.adb_path = adb_path or "adb"
        self.adb_serial = (adb_serial or "").strip()
        self.delay_ms = delay_ms
        self.dry_run = dry_run
        self.log = log
        self.vanguard_safe_mode = bool(vanguard_safe_mode)

        self.offset_x: int = 0
        self.offset_y: int = 0
        self.human_override_sec = float(human_override_sec)
        self.human_override_px = int(human_override_px)
        self._cursor_pos_fn = cursor_pos_fn
        self._is_focused_fn = is_focused_fn
        self.pause_on_alt_tab = bool(pause_on_alt_tab)

        self._last_bot_pos: Optional[Tuple[int, int]] = None
        self._override_until: float = 0.0
        self._vanguard_warned: bool = False
        self._pyauto = None  # Không bao giờ nạp pyautogui khi vanguard_safe_mode=True!

    def set_window_offset(self, ox: int, oy: int) -> None:
        self.offset_x = int(ox)
        self.offset_y = int(oy)

    def _get_cursor(self) -> Optional[Tuple[int, int]]:
        if self._cursor_pos_fn is not None:
            return self._cursor_pos_fn()
        return None

    def human_override_remaining(self) -> float:
        return max(0.0, self._override_until - time.monotonic())

    def check_human_override(self) -> bool:
        now = time.monotonic()
        if now < self._override_until:
            return True
        if self.platform != "windows" or self._last_bot_pos is None:
            return False
        cur = self._get_cursor()
        if cur is None:
            return False
        dist = math.hypot(cur[0] - self._last_bot_pos[0], cur[1] - self._last_bot_pos[1])
        if dist >= self.human_override_px:
            self._override_until = now + self.human_override_sec
            self._last_bot_pos = cur
            self.log(f"[Nhường chuột] Phát hiện tay người di chuột ({int(dist)}px) -> tạm nhường {self.human_override_sec:.0f}s.")
            return True
        return False

    def can_act(self) -> bool:
        if self.dry_run:
            return True
        if self.platform == "windows":
            if self.vanguard_safe_mode:
                if not self._vanguard_warned:
                    self._vanguard_warned = True
                    self.log("[Vanguard-Safe] Đã chặn gửi chuột/phím giả lập trên Windows để bảo vệ tài khoản 100%.")
                return False
            if self.pause_on_alt_tab and self._is_focused_fn is not None and not self._is_focused_fn():
                return False
            if self.check_human_override():
                return False
        return True

    def _to_screen(self, x: int, y: int) -> Tuple[int, int]:
        if self.platform == "windows":
            return int(x) + self.offset_x, int(y) + self.offset_y
        return int(x), int(y)

    def _jitter(self, x: int, y: int, px: int = 4) -> Tuple[int, int]:
        return x + random.randint(-px, px), y + random.randint(-px, px)

    def _pause(self, mult: float = 1.0) -> None:
        lo, hi = self.delay_ms
        time.sleep(random.uniform(lo, hi) * mult / 1000.0)

    def _adb(self, *args: str) -> None:
        cmd = [self.adb_path]
        if self.adb_serial:
            cmd += ["-s", self.adb_serial]
        cmd.extend(args)
        subprocess.run(cmd, capture_output=True, timeout=6)

    def hover(self, x: int, y: int, label: str = "") -> bool:
        if not self.can_act():
            return False
        sx, sy = self._to_screen(x, y)
        jx, jy = self._jitter(sx, sy, 3)
        if self.dry_run:
            self._last_bot_pos = (jx, jy)
            self.log(f"[DRY-RUN] hover({jx}, {jy}) {label}")
            return True
        return False

    def click(self, x: int, y: int, button: str = "left", label: str = "") -> bool:
        if not self.can_act():
            return False
        sx, sy = self._to_screen(x, y)
        jx, jy = self._jitter(sx, sy)
        if self.dry_run:
            self._last_bot_pos = (jx, jy)
            self.log(f"[DRY-RUN] click({jx}, {jy}) {label}")
            return True
        if self.platform == "android_adb":
            self._adb("shell", "input", "tap", str(jx), str(jy))
            self._pause()
            return True
        if self.platform == "android_local":
            subprocess.run(["input", "tap", str(jx), str(jy)], capture_output=True, timeout=5)
            self._pause()
            return True
        return False

    def drag(self, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 320, label: str = "") -> bool:
        if not self.can_act():
            return False
        ax1, ay1 = self._to_screen(x1, y1)
        ax2, ay2 = self._to_screen(x2, y2)
        sx, sy = self._jitter(ax1, ay1, 3)
        ex, ey = self._jitter(ax2, ay2, 3)
        if self.dry_run:
            self._last_bot_pos = (ex, ey)
            self.log(f"[DRY-RUN] drag({sx},{sy} -> {ex},{ey}) {label}")
            return True
        if self.platform == "android_adb":
            self._adb("shell", "input", "swipe", str(sx), str(sy), str(ex), str(ey), str(duration_ms))
            self._pause(1.2)
            return True
        if self.platform == "android_local":
            subprocess.run(["input", "swipe", str(sx), str(sy), str(ex), str(ey), str(duration_ms)], capture_output=True, timeout=6)
            self._pause(1.2)
            return True
        return False

    def press_key(self, key: str, fallback_point: Tuple[int, int] = None, label: str = "") -> bool:
        if not self.can_act():
            return False
        if self.dry_run:
            self.log(f"[DRY-RUN] key({key}) {label}")
            return True
        if fallback_point is not None and self.platform != "windows":
            return self.click(fallback_point[0], fallback_point[1], label=label)
        return False
