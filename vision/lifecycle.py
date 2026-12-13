"""Nhận diện trọn vòng đời trận đấu TFT: lobby | accept | loading | carousel | planning | augment | combat | ended."""

import re
from typing import Optional

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None


ACCEPT_KEYWORDS = ("accept", "chấp nhận", "chap nhan", "match found", "đã tìm thấy trận")
ENDED_KEYWORDS = ("play again", "chơi lại", "choi lai", "victory", "chiến thắng", "defeat", "thất bại", "hạng ", "place")
LOBBY_KEYWORDS = ("find match", "tìm trận", "tim tran", "ready", "sẵn sàng")
CAROUSEL_KEYWORDS = ("carousel", "đi chợ", "di cho", "shared draft")
LOADING_KEYWORDS = ("loading", "đang tải", "dang tai")


class LifecycleDetector:
    """Phân loại chính xác giai đoạn trận đấu từ OCR + tín hiệu ảnh để bot không click thừa khi Combat/Loading."""

    def detect(
        self,
        screenshot,
        ocr_center_text: str = "",
        stage: str = "",
        shop_count: int = 0,
        augment_count: int = 0,
        prev_phase: str = "planning",
    ) -> str:
        low = (ocr_center_text or "").strip().lower()

        if augment_count >= 2:
            return "augment"
        if any(k in low for k in ACCEPT_KEYWORDS):
            return "accept"
        if any(k in low for k in ENDED_KEYWORDS):
            return "ended"
        if any(k in low for k in LOBBY_KEYWORDS):
            return "lobby"
        if any(k in low for k in LOADING_KEYWORDS):
            return "loading"
        if any(k in low for k in CAROUSEL_KEYWORDS):
            return "carousel"

        # Kiểm tra màn hình tải tối / đồng màu (độ lệch chuẩn thấp)
        if screenshot is not None and np is not None and not stage and shop_count == 0:
            try:
                small = screenshot.resize((160, 90))
                arr = np.array(small)
                if float(np.std(arr)) < 16.0:
                    return "loading"
            except Exception:
                pass

        # Vòng X-4 (1-1, 2-4, 3-4, 4-4, 5-4, 6-4) trong TFT là vòng Đi chợ (Carousel)
        m = re.match(r"^([1-7])-([1-7])$", (stage or "").strip())
        if m:
            s_num, r_num = int(m.group(1)), int(m.group(2))
            if (s_num == 1 and r_num == 1) or (s_num >= 2 and r_num == 4):
                if shop_count == 0:
                    return "carousel"

        # Nếu có Shop hiển thị rõ -> đang ở giai đoạn Chuẩn bị (Planning)
        if shop_count >= 1:
            return "planning"

        # Nếu có Stage hợp lệ nhưng không thấy Shop (hoặc shop bị ẩn khi giao tranh)
        if m and prev_phase in ("planning", "combat"):
            return "combat"

        return prev_phase or "planning"
