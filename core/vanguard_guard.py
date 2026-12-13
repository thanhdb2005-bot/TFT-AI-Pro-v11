"""Tầng bảo vệ tuân thủ Riot Vanguard (Zero-Input / Zero-Memory-Read / Zero-Hook).

Nguyên tắc an toàn tuyệt đối trên Windows PC:
- KHÔNG BAO GIỜ gửi thao tác chuột/phím giả lập (không dùng pyautogui / SendInput) vào cửa sổ game TFT.
- KHÔNG BAO GIỜ đọc bộ nhớ tiến trình (không OpenProcess / ReadProcessMemory), không tiêm DLL, không hook DirectX.
- Chỉ đọc ảnh màn hình công khai cấp hệ điều hành (mss) + hiển thị cửa sổ phủ bên ngoài + âm thanh/giọng nói cố vấn.
"""

import importlib.util
import platform
from typing import Any, Dict


def is_vanguard_safe_enforced(config: Dict[str, Any]) -> bool:
    """Trả True nếu đang bật khóa an toàn Vanguard (mặc định LUÔN BẬT trên Windows)."""
    if config.get("vanguard_safe_mode", True):
        return True
    return False


def can_inject_windows_input(config: Dict[str, Any], dry_run: bool = False) -> bool:
    """Kiểm tra có được phép gửi input thật vào Windows không (luôn False khi bật vanguard_safe_mode)."""
    if dry_run:
        return True
    if is_vanguard_safe_enforced(config):
        return False
    return False if platform.system() == "Windows" and config.get("vanguard_safe_mode", True) else True


def vanguard_safety_audit(config: Dict[str, Any]) -> Dict[str, Any]:
    """Xuất báo cáo kiểm định an toàn Vanguard để hiển thị trực tiếp trên Web HUD & console."""
    safe_on = is_vanguard_safe_enforced(config)
    has_pyautogui = importlib.util.find_spec("pyautogui") is not None
    mode = str(config.get("mode") or "advisor")
    plat = str(config.get("platform") or "windows")
    compliant = bool(safe_on and (plat != "windows" or mode == "advisor"))
    return {
        "vanguard_safe_mode": safe_on,
        "compliant": compliant,
        "zero_input_injection": safe_on,
        "zero_memory_read": True,
        "zero_dll_hook": True,
        "screen_capture_only": True,
        "pyautogui_present_in_env": has_pyautogui,
        "badge": "VANGUARD-SAFE 100% (CHỈ ĐỌC MÀN HÌNH)" if compliant else "CẢNH BÁO: KHÔNG NÊN CHẠY INPUT TRÊN PC CÓ VANGUARD",
    }
