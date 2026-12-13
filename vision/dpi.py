"""Bật chế độ DPI Awareness trên Windows (Per-Monitor v2) để tọa độ Win32/Tkinter và ảnh chụp mss khớp 100% ở mọi tỷ lệ zoom (100%/125%/150%/175%)."""

import platform

_DPI_ENABLED = False


def enable_windows_dpi_awareness() -> bool:
    """Gọi một lần ngay khi khởi chạy trên Windows trước khi tạo cửa sổ Tkinter hoặc chụp ảnh mss."""
    global _DPI_ENABLED
    if _DPI_ENABLED or platform.system() != "Windows":
        return _DPI_ENABLED
    try:
        import ctypes
        user32 = ctypes.windll.user32
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        if hasattr(user32, "SetProcessDpiAwarenessContext"):
            if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
                _DPI_ENABLED = True
                return True
        # Fallback: shcore.SetProcessDpiAwareness(2)
        try:
            shcore = ctypes.windll.shcore
            if shcore.SetProcessDpiAwareness(2) == 0:
                _DPI_ENABLED = True
                return True
        except Exception:
            pass
        # Fallback cuối: SetProcessDPIAware()
        if hasattr(user32, "SetProcessDPIAware"):
            user32.SetProcessDPIAware()
            _DPI_ENABLED = True
            return True
    except Exception:
        pass
    return _DPI_ENABLED
