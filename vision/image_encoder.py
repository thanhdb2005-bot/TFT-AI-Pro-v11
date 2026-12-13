"""Nén & mã hóa ảnh chụp màn hình game sang Base64 JPEG nhỏ gọn (~80-140 KB) để gửi Vision-LLM siêu nhanh.

Hỗ trợ cả 3 đầu vào:
- PIL.Image (Windows mss / Android ADB / Termux)
- bytes / bytearray JPEG đã nén sẵn (Android APK MediaProjection -> không cần Pillow/NumPy!)
- chuỗi data URL `data:image/...;base64,...`
"""

import base64
import io
from typing import Optional, Tuple

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None


def encode_screenshot_data_url(
    pil_img,
    max_width: int = 1280,
    jpeg_quality: int = 78,
) -> Tuple[Optional[str], int]:
    """Chuyển ảnh chụp màn hình sang `(data_url, byte_size)` mà không bắt buộc phải cài Pillow khi nhận JPEG thô."""
    if pil_img is None:
        return None, 0

    if isinstance(pil_img, str):
        s = pil_img.strip()
        if s.startswith("data:image/"):
            b64_part = s.split(",", 1)[1] if "," in s else ""
            return s, (len(b64_part) * 3) // 4
        return None, 0

    if isinstance(pil_img, (bytes, bytearray, memoryview)):
        raw = bytes(pil_img)
        if not raw:
            return None, 0
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:image/jpeg;base64,{b64}", len(raw)

    if Image is None:
        return None, 0

    try:
        img = pil_img.convert("RGB")
        w, h = img.size
        if max_width > 0 and w > max_width:
            new_h = max(1, int(round(h * (max_width / float(w)))))
            resample = getattr(Image, "Resampling", Image).LANCZOS
            img = img.resize((max_width, new_h), resample)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=max(40, min(95, int(jpeg_quality))), optimize=True)
        raw = buf.getvalue()
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:image/jpeg;base64,{b64}", len(raw)
    except Exception:
        return None, 0
