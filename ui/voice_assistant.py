"""Trợ lý Giọng nói & Cảnh báo Âm thanh (100% Vanguard-Safe — không gửi input vào game).

- Phát tiếng ting nhẹ (winsound.Beep trên Windows) khi Shop vừa ra tướng mục tiêu hoặc ghép được đồ BIS.
- Đọc nhanh lệnh chiến thuật ngắn gọn 2–3 giây qua Windows SAPI5 có sẵn (không tốn RAM hay thư viện ngoài).
- Chống đọc lặp bằng bộ nhớ thông điệp gần nhất + thời gian hồi (cooldown).
"""

import platform
import subprocess
import threading
import time
from typing import Callable, Optional

from core.models import GameState, RoundPlan


class VoiceAssistant:
    def __init__(self, enabled: bool = True, audio_chime: bool = True, cooldown_sec: float = 8.0, log: Callable[[str], None] = print):
        self.enabled = bool(enabled)
        self.audio_chime = bool(audio_chime)
        self.cooldown_sec = float(cooldown_sec)
        self.log = log
        self._is_win = platform.system() == "Windows"
        self._last_msg: str = ""
        self._last_ts: float = 0.0
        self._speaking_lock = threading.Lock()

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        self.log("Đã BẬT Trợ lý Giọng nói cố vấn (F10)." if self.enabled else "Đã TẮT Trợ lý Giọng nói cố vấn (F10).")
        return self.enabled

    def play_chime(self, kind: str = "shop_hit") -> None:
        if not self.audio_chime or not self._is_win:
            return
        def _beep():
            try:
                import winsound
                if kind == "bis_item":
                    winsound.Beep(1046, 90)
                    winsound.Beep(1318, 120)
                elif kind == "alert":
                    winsound.Beep(660, 140)
                else:
                    winsound.Beep(880, 100)
            except Exception:
                pass
        threading.Thread(target=_beep, daemon=True).start()

    def build_callout_text(self, state: GameState, plan: RoundPlan) -> str:
        """Tạo câu đọc cực ngắn (2-3 giây) tập trung vào thao tác người chơi cần bấm ngay."""
        if state.phase == "carousel" and plan.carousel_advice:
            return f"Đi chợ: {plan.carousel_advice[:80]}"
        if state.phase == "augment":
            if plan.augment_rerolls:
                rr = ", ".join(str(x) for x in plan.augment_rerolls)
                return f"Nên roll lại lõi ô {rr}"
            if plan.augment_pick:
                return f"Chọn lõi ô số {plan.augment_pick}"
        parts = []
        if plan.buy:
            parts.append("Mua " + ", ".join(plan.buy[:3]))
        if plan.items_to_craft:
            c0 = plan.items_to_craft[0]
            parts.append(f"Ghép {c0['item']} cho {c0['holder']}")
        if plan.action == "level":
            parts.append("Lên cấp")
        elif plan.action == "roll":
            parts.append(f"Roll {plan.roll_budget} vàng")
        if plan.use_consumables:
            parts.append(f"Dùng {plan.use_consumables[0]['item']} lên {plan.use_consumables[0]['target']}")
        return ". ".join(parts[:3])

    def announce(self, state: GameState, plan: RoundPlan, force: bool = False) -> Optional[str]:
        """Phát âm thanh & đọc câu lệnh nếu có gợi ý mới (trả về chuỗi đã phát để kiểm thử)."""
        if not self.enabled:
            return None
        text = self.build_callout_text(state, plan)
        if not text:
            return None
        now = time.monotonic()
        if not force and text == self._last_msg and (now - self._last_ts) < self.cooldown_sec:
            return None

        self._last_msg = text
        self._last_ts = now

        if plan.items_to_craft:
            self.play_chime("bis_item")
        elif plan.buy or plan.augment_pick:
            self.play_chime("shop_hit")

        if self._is_win:
            self._speak_windows_async(text)
        return text

    def _speak_windows_async(self, text: str) -> None:
        safe_txt = text.replace("'", " ").replace('"', " ").replace("`", " ")[:180]
        def _run():
            if not self._speaking_lock.acquire(blocking=False):
                return
            try:
                ps_cmd = (
                    "Add-Type -AssemblyName System.Speech; "
                    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                    "$s.Rate = 2; "
                    f"$s.Speak('{safe_txt}');"
                )
                subprocess.run(
                    ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                    capture_output=True,
                    timeout=8,
                )
            except Exception:
                pass
            finally:
                self._speaking_lock.release()
        threading.Thread(target=_run, daemon=True).start()
