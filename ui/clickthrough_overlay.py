"""Overlay trong suốt xuyên chuột tối giản (Win32 WS_EX_LAYERED | WS_EX_TRANSPARENT — 100% Vanguard-Safe).

- Phân cấp 4 màu thẻ Shop: Vàng (LÊN 2★/3★) · Xanh lá (CORE) · Xanh ngọc (+Mốc Tộc/Hệ, ẩn từ cấp 9) · Tím (XOAY) · Cam vàng (NHẠC CỤ Baron).
- Hiển thị số bản sao bể tướng còn lại (vd `7/10`, `4/10`) trên góc phải cả 5 thẻ Shop.
- Dải thông tin siêu gọn trên đỉnh: Trạng thái | XP lên cấp | Win% bàn đấu | 3 đối thủ sắp gặp | Mẹo Chốt lãi.
- Vẽ vòng phát sáng cho ô Beach Pop / Manager Spotlight Hex đã đánh dấu trên lưới 4×7.
- Bấm phím F4 để bật/tắt bảng tra cứu nhanh mốc nổ hũ & phần thưởng mùa ngay trên màn hình game.
"""

import platform
from typing import Optional

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None

CHROMA_KEY = "#010203"
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000


class ClickThroughOverlay:
    def __init__(self, parent_root, agent):
        self.parent = parent_root
        self.agent = agent
        self.win: Optional["tk.Toplevel"] = None
        self.canvas: Optional["tk.Canvas"] = None
        self.enabled: bool = bool(agent.cfg.get("enable_clickthrough_overlay", True))
        self._clickthrough_applied = False

    def create(self) -> bool:
        if tk is None or platform.system() != "Windows" or self.parent is None:
            return False
        win = tk.Toplevel(self.parent)
        self.win = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.wm_attributes("-transparentcolor", CHROMA_KEY)
        except Exception:
            pass
        win.configure(bg=CHROMA_KEY)
        canvas = tk.Canvas(win, bg=CHROMA_KEY, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        self.canvas = canvas
        win.update_idletasks()
        self._apply_win32_clickthrough()
        return True

    def _apply_win32_clickthrough(self) -> None:
        if self._clickthrough_applied or self.win is None or platform.system() != "Windows":
            return
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id()) or self.win.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            ctypes.windll.user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE
            )
            self._clickthrough_applied = True
        except Exception:
            pass

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        self.agent.cfg["enable_clickthrough_overlay"] = self.enabled
        if not self.enabled and self.win is not None:
            self.win.withdraw()
        return self.enabled

    def _draw_loot_table_popup(self, c, w: int, h: int) -> None:
        data = self.agent.get_loot_tables()
        tables = (data.get("tables") or [])[:5]
        px1, py1 = int(w * 0.18), int(h * 0.16)
        px2, py2 = int(w * 0.82), int(h * 0.78)
        c.create_rectangle(px1, py1, px2, py2, fill="#0f172a", outline="#f59e0b", width=3)
        c.create_text((px1 + px2) // 2, py1 + 20, text="📦 BẢNG NỔ HŨ & PHẦN THƯỞNG NHANH (Bấm F4 để đóng)", fill="#fde047", font=("Segoe UI", 11, "bold"))
        y = py1 + 46
        for tbl in tables:
            c.create_text(px1 + 18, y, text=f"▸ {tbl.get('title', '')}", fill="#38bdf8", font=("Segoe UI", 9, "bold"), anchor="w")
            y += 18
            for row in (tbl.get("rows") or [])[:3]:
                line = f"   • {row.get('milestone', '')}: {row.get('rewards', '')}"
                c.create_text(px1 + 18, y, text=line[:108], fill="#e2e8f0", font=("Segoe UI", 8), anchor="w")
                y += 15
            y += 8
            if y > py2 - 20:
                break

    def refresh(self) -> None:
        if self.win is None or self.canvas is None:
            return
        if not self.enabled:
            self.win.withdraw()
            return

        tracker = getattr(self.agent, "window_tracker", None)
        rect = tracker.find_game_window() if tracker else None
        if rect is None:
            self.win.withdraw()
            return
        if self.agent.cfg.get("pause_on_alt_tab", True) and tracker and not tracker.is_game_or_overlay_focused():
            self.win.withdraw()
            return

        self.win.deiconify()
        self.win.geometry(f"{rect.width}x{rect.height}+{rect.left}+{rect.top}")
        self._apply_win32_clickthrough()

        c = self.canvas
        c.delete("all")

        with self.agent._lock:
            st = self.agent.last_state
            pl = self.agent.last_plan
            preview = list(self.agent.preview_actions[:8])

        coords = self.agent.coords
        coords.update_resolution(rect.width, rect.height)
        cx_top = rect.width // 2

        # 1. Dải trạng thái chính siêu gọn
        bs = pl.board_strength or {}
        win_txt = f" | Win ~{int(round(bs['win_prob_pct']))}%" if bs.get("win_prob_pct") is not None else ""
        pin_txt = "📌 " if getattr(self.agent.brain, "pinned_comp", "") else ""
        rd_txt = " | ⚡FAST ROLL" if getattr(pl, "fast_rolldown", False) else ""
        status = f"TFT-AI v11 | {pin_txt}{pl.target_comp or '-'} | {pl.action.upper()}{win_txt}{rd_txt}"
        c.create_rectangle(cx_top - 300, 4, cx_top + 300, 27, fill="#0f172a", outline="#38bdf8", width=2)
        c.create_text(cx_top, 15, text=status, fill="#f8fafc", font=("Segoe UI", 9, "bold"))

        # 1a. Dải phụ: XP lên cấp + 3 đối thủ sắp gặp (hoặc mẹo Chốt lãi)
        nxt_ops = [o.get("name", "") for o in (pl.next_opponents or [])[:3]]
        xp_sum = (pl.xp_plan or {}).get("summary", "")
        int_tip = (pl.interest_plan or {}).get("tip", "")
        odds_sum = (pl.roll_odds or {}).get("summary", "")
        sub_line = f"⚔️ Gặp tới: {', '.join(nxt_ops)}" if nxt_ops else ""
        if xp_sum:
            sub_line = f"{xp_sum}   |   {sub_line}" if sub_line else xp_sum
        if sub_line and st.phase in ("planning", "combat"):
            c.create_rectangle(cx_top - 340, 30, cx_top + 340, 50, fill="#0f172a", outline="#1e3a5f", width=1)
            c.create_text(cx_top, 40, text=sub_line[:100], fill="#bae6fd", font=("Segoe UI", 8, "bold"))
        if (int_tip or odds_sum) and st.phase in ("planning", "combat"):
            txt3 = f"💰 {int_tip}" if int_tip else f"🎲 {odds_sum}"
            c.create_rectangle(cx_top - 320, 52, cx_top + 320, 71, fill="#0f172a", outline="#0284c7", width=1)
            c.create_text(cx_top, 61, text=txt3[:96], fill="#fde68a" if int_tip else "#7dd3fc", font=("Segoe UI", 8))

        # 1b. Bảng Nổ hũ nhanh (F4)
        if getattr(self.agent, "show_loot_table", False):
            self._draw_loot_table_popup(c, rect.width, rect.height)
            return

        # 1c. Gợi ý Đi chợ (Carousel Vision Banner)
        if st.phase == "carousel" and getattr(pl, "carousel_advice", ""):
            c.create_rectangle(cx_top - 300, 36, cx_top + 300, 70, fill="#3b0764", outline="#c084fc", width=3)
            c.create_text(cx_top, 53, text=f"🎠 ĐI CHỢ VISION: {pl.carousel_advice[:68]}", fill="#f3e8ff", font=("Segoe UI", 10, "bold"))
            return

        # 2. Mũi tên xem trước thao tác (Dry-Run Visual Advisor)
        if getattr(self.agent.driver, "dry_run", False) and preview:
            for act in preview:
                x1, y1, x2, y2 = int(act["x1"]), int(act["y1"]), int(act["x2"]), int(act["y2"])
                if act["kind"] == "drag":
                    c.create_line(x1, y1, x2, y2, fill="#22d3ee", width=3, dash=(6, 4), arrow="last")
                c.create_oval(x1 - 11, y1 - 11, x1 + 11, y1 + 11, fill="#0891b2", outline="#cffafe", width=2)
                c.create_text(x1, y1, text=str(act["step"]), fill="#ffffff", font=("Segoe UI", 8, "bold"))

        # 3. Vòng chọn Lõi công nghệ (Augment)
        if st.phase == "augment":
            for rr_slot in (pl.augment_rerolls or []):
                r_idx = max(0, min(2, int(rr_slot) - 1))
                rx1, ry1, rx2, ry2 = coords.box_px(f"augment_{r_idx}")
                c.create_rectangle(rx1, ry1, rx2, ry2, outline="#38bdf8", width=4, dash=(6, 4))
                c.create_rectangle(rx1, ry2 + 4, rx2, ry2 + 28, fill="#0c4a6e", outline="#38bdf8", width=2)
                c.create_text((rx1 + rx2) // 2, ry2 + 16, text=f"↻ ROLL LẠI LÕI #{rr_slot}", fill="#bae6fd", font=("Segoe UI", 9, "bold"))
            if pl.augment_pick:
                idx = max(0, min(2, int(pl.augment_pick) - 1))
                x1, y1, x2, y2 = coords.box_px(f"augment_{idx}")
                c.create_rectangle(x1, y1, x2, y2, outline="#facc15", width=5)
                c.create_rectangle(x1, max(0, y1 - 28), x1 + 210, y1, fill="#854d0e", outline="#facc15", width=2)
                lbl = f"★ CHỌN LÕI #{pl.augment_pick}" if not pl.augment_rerolls else f"★ DỰ PHÒNG LÕI #{pl.augment_pick}"
                c.create_text(x1 + 105, max(12, y1 - 14), text=lbl, fill="#fef08a", font=("Segoe UI", 10, "bold"))
            return

        # 4. Phân cấp 4 màu thẻ Shop + nhãn bể tướng còn lại (`7/10`) trên CẢ 5 ô Shop!
        if st.phase in ("planning", "combat"):
            box_w = int(rect.width * 0.050)
            box_h_top = int(rect.height * 0.068)
            box_h_bot = int(rect.height * 0.048)
            highlights = pl.shop_highlights or {}
            for slot in st.available_shop():
                hi = highlights.get(slot.slot) or highlights.get(str(slot.slot))
                if not hi:
                    continue
                sx, sy = coords.shop_px(slot.slot)
                x1, y1, x2, y2 = sx - box_w, sy - box_h_top, sx + box_w, sy + box_h_bot
                if hi.get("tier") != "none" and hi.get("label"):
                    col = hi.get("color", "#22c55e")
                    bg = hi.get("bg", "#14532d")
                    c.create_rectangle(x1, y1, x2, y2, outline=col, width=4)
                    c.create_rectangle(x1, y1 - 21, x1 + 86, y1, fill=bg, outline=col, width=2)
                    c.create_text(x1 + 43, y1 - 11, text=str(hi["label"])[:12], fill="#ffffff", font=("Segoe UI", 8, "bold"))
                # Luôn hiển thị đếm bản sao bể tướng còn lại ở góc trên phải thẻ Shop
                ptxt = hi.get("pool_text", "")
                if ptxt:
                    pcol = hi.get("pool_color", "#94a3b8")
                    c.create_rectangle(x2 - 42, y1 - 20, x2, y1, fill="#0f172a", outline=pcol, width=1)
                    c.create_text(x2 - 21, y1 - 10, text=ptxt, fill=pcol, font=("Segoe UI", 8, "bold"))

        # 5. Ô đặc biệt Beach Pop / Manager Spotlight Hex & Lưới 4x7 gợi ý xếp quân
        if st.phase in ("planning", "combat"):
            spotlights = list(st.special_hexes or self.agent.brain.tactical.set19.spotlight_hexes or [])
            rad = max(14, int(rect.height * 0.019))
            for sr, sc in spotlights:
                hx, hy = coords.board_px(int(sr), int(sc))
                c.create_oval(hx - rad - 6, hy - rad - 6, hx + rad + 6, hy + rad + 6, outline="#f472b6", width=3, dash=(4, 3))
            if pl.positions:
                for uname, rc in pl.positions.items():
                    if not isinstance(rc, (list, tuple)) or len(rc) != 2:
                        continue
                    r, col = int(rc[0]), int(rc[1])
                    hx, hy = coords.board_px(r, col)
                    is_carry = (uname.lower() == (pl.carry or "").lower())
                    color = "#f59e0b" if is_carry else ("#38bdf8" if r <= 1 else "#c084fc")
                    c.create_oval(hx - rad, hy - rad, hx + rad, hy + rad, outline=color, width=3)
                    c.create_text(hx, hy + rad + 10, text=uname[:10], fill=color, font=("Segoe UI", 8, "bold"))

    def destroy(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
