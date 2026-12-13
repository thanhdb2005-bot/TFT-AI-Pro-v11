"""Phím tắt toàn cục trên Windows (hoạt động ngay cả khi đang tập trung trong cửa sổ game TFT).

Dùng trực tiếp Win32 API (ctypes.windll.user32.RegisterHotKey) — KHÔNG cần cài thêm thư viện ngoài:
- F6 : Soi sâu Vision Pro ngay lập tức
- F7 : Chuyển nóng Cố vấn <-> Tự chơi
- F8 : DỪNG KHẨN CẤP (Emergency Stop)
- F9 : Tạm dừng / Chạy tiếp
"""

import ctypes
import platform
import threading
from typing import Callable, Dict, Optional

WM_HOTKEY = 0x0312
VK_MAP: Dict[str, int] = {
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73,
    "f5": 0x74, "f6": 0x75, "f7": 0x76, "f8": 0x77,
    "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
}


class WindowsHotkeyManager:
    def __init__(self, bindings: Dict[str, Callable[[], None]], log: Callable[[str], None] = print):
        self.bindings = bindings
        self.log = log
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> bool:
        if platform.system() != "Windows":
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._stop_ev.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        self._stop_ev.set()

    def _loop(self) -> None:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        id_to_cb: Dict[int, Callable[[], None]] = {}
        registered: list = []

        for idx, (key_name, cb) in enumerate(self.bindings.items(), 1):
            vk = VK_MAP.get((key_name or "").strip().lower())
            if vk and user32.RegisterHotKey(None, idx, 0, vk):
                id_to_cb[idx] = cb
                registered.append((idx, key_name.upper()))

        if registered:
            keys_str = ", ".join(k for _, k in registered)
            self.log(f"[Hotkeys] Đã bật phím tắt toàn cục Windows: {keys_str}")

        msg = wintypes.MSG()
        try:
            while not self._stop_ev.is_set():
                # PeekMessageW non-blocking để dừng gọn khi tắt app
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == WM_HOTKEY:
                        cb = id_to_cb.get(int(msg.wParam))
                        if cb:
                            try:
                                threading.Thread(target=cb, daemon=True).start()
                            except Exception:
                                pass
                else:
                    self._stop_ev.wait(0.08)
        finally:
            for idx, _ in registered:
                try:
                    user32.UnregisterHotKey(None, idx)
                except Exception:
                    pass
