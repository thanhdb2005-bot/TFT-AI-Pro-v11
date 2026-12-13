"""Bám cửa sổ game TFT trên Windows (Windowed / Borderless / Multi-Monitor) & phát hiện Alt-Tab.

Dùng trực tiếp Win32 API qua ctypes (không cần pywin32). Tự động trả về kết quả an toàn trên Android/Linux.
"""

from dataclasses import dataclass
import os
import platform
from typing import List, Optional, Tuple


@dataclass
class WindowRect:
    left: int
    top: int
    width: int
    height: int
    hwnd: int = 0
    title: str = ""

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def as_mss_monitor(self) -> dict:
        return {"left": self.left, "top": self.top, "width": self.width, "height": self.height}


DEFAULT_GAME_TITLES = (
    "league of legends (tm) client",
    "teamfight tactics",
    "đấu trường chân lý",
)

BROWSER_CLASSES = (
    "chrome_widgetwin_1",
    "mozillawindowclass",
    "applicationframewindow",
)


class WindowTracker:
    """Theo dõi vị trí, kích thước và trạng thái focus (Alt-Tab) của cửa sổ game TFT trên Windows."""

    def __init__(self, target_titles: Optional[List[str]] = None):
        self.target_titles = tuple(
            (t or "").strip().lower() for t in (target_titles or DEFAULT_GAME_TITLES) if (t or "").strip()
        )
        self.last_rect: Optional[WindowRect] = None
        self._is_win = platform.system() == "Windows"

    def find_game_window(self) -> Optional[WindowRect]:
        if not self._is_win:
            return None
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            self_pid = os.getpid()
            riot_matches: List[WindowRect] = []
            title_matches: List[WindowRect] = []

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def _enum_cb(hwnd, _lparam):
                if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                    return True
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value == self_pid:
                    return True
                cls_buf = ctypes.create_unicode_buffer(128)
                user32.GetClassNameW(hwnd, cls_buf, 128)
                cls_low = cls_buf.value.strip().lower()

                length = user32.GetWindowTextLengthW(hwnd)
                title = ""
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    title = buf.value.strip()
                low = title.lower()

                is_riot = (cls_low == "riotwindowclass")
                is_title_match = (cls_low not in BROWSER_CLASSES) and any(t in low for t in self.target_titles)
                if is_riot or is_title_match:
                    crect = wintypes.RECT()
                    if user32.GetClientRect(hwnd, ctypes.byref(crect)):
                        w = crect.right - crect.left
                        h = crect.bottom - crect.top
                        if w >= 640 and h >= 360:
                            pt = wintypes.POINT(0, 0)
                            user32.ClientToScreen(hwnd, ctypes.byref(pt))
                            wrect = WindowRect(left=pt.x, top=pt.y, width=w, height=h, hwnd=int(hwnd), title=title)
                            if is_riot:
                                riot_matches.append(wrect)
                                return False
                            title_matches.append(wrect)
                return True

            user32.EnumWindows(_enum_cb, 0)
            chosen = riot_matches[0] if riot_matches else (title_matches[0] if title_matches else None)
            if chosen is not None:
                self.last_rect = chosen
                return chosen
        except Exception:
            pass
        return None

    def is_game_focused(self) -> bool:
        """Trả True nếu cửa sổ game đang ở trên cùng (người chơi KHÔNG Alt-Tab sang app khác)."""
        if not self._is_win:
            return True
        rect = self.last_rect or self.find_game_window()
        if rect is None or not rect.hwnd:
            return False
        try:
            import ctypes
            fg = int(ctypes.windll.user32.GetForegroundWindow())
            return fg == rect.hwnd
        except Exception:
            return True

    def is_game_or_overlay_focused(self) -> bool:
        """Trả True nếu người chơi đang mở game TFT hoặc đang bấm nút trên chính cửa sổ HUD của TFT-AI-Pro."""
        if not self._is_win:
            return True
        try:
            import ctypes
            from ctypes import wintypes
            fg = int(ctypes.windll.user32.GetForegroundWindow())
            if fg:
                pid = wintypes.DWORD()
                ctypes.windll.user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                if pid.value == os.getpid():
                    return True
        except Exception:
            pass
        return self.is_game_focused()

    def get_cursor_pos(self) -> Optional[Tuple[int, int]]:
        if not self._is_win:
            return None
        try:
            import ctypes
            from ctypes import wintypes
            pt = wintypes.POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return int(pt.x), int(pt.y)
        except Exception:
            pass
        return None
