"""Cửa sổ HUD nổi gọn nhẹ + Lớp phủ trong suốt xuyên chuột (ClickThroughOverlay) trên Windows."""

import platform
import threading
from typing import Optional

try:
    import tkinter as tk
except ImportError:  # pragma: no cover
    tk = None

from .clickthrough_overlay import ClickThroughOverlay


class WindowsOverlay:
    def __init__(self, agent, opacity: float = 0.90):
        self.agent = agent
        self.opacity = opacity
        self.root: Optional["tk.Tk"] = None
        self.ct_overlay: Optional[ClickThroughOverlay] = None

    def run(self) -> None:
        if tk is None or platform.system() != "Windows":
            return
        root = tk.Tk()
        self.root = root
        root.title("TFT-AI-Pro v11 (Vanguard-Safe) HUD")
        root.attributes("-topmost", True)
        root.attributes("-alpha", self.opacity)
        root.configure(bg="#0f172a")
        root.geometry("390x315+14+50")

        # Khởi tạo lớp phủ trong suốt xuyên chuột khoanh trực tiếp Shop / Lõi / Bàn 4x7
        self.ct_overlay = ClickThroughOverlay(root, self.agent)
        self.ct_overlay.create()

        hdr = tk.Label(root, text="TFT-AI-Pro v11 (Vanguard-Safe)", fg="#38bdf8", bg="#0f172a", font=("Segoe UI", 10, "bold"), anchor="w")
        hdr.pack(fill="x", padx=10, pady=(8, 2))

        sub = tk.Label(root, text="", fg="#94a3b8", bg="#0f172a", font=("Segoe UI", 8), anchor="w")
        sub.pack(fill="x", padx=10)

        body = tk.Label(
            root,
            text="Đang chờ đọc bàn đấu...",
            fg="#e2e8f0",
            bg="#0f172a",
            font=("Segoe UI", 9),
            justify="left",
            anchor="nw",
            wraplength=365,
        )
        body.pack(fill="both", expand=True, padx=10, pady=4)

        bar = tk.Frame(root, bg="#0f172a")
        bar.pack(fill="x", padx=8, pady=6)

        def switch_mode():
            nxt = "autoplay" if self.agent.mode == "advisor" else "advisor"
            self.agent.set_mode(nxt)

        def toggle_ct():
            if self.ct_overlay:
                self.ct_overlay.toggle()

        tk.Button(bar, text="Giọng nói (F10)", command=self.agent.voice.toggle, bg="#1e293b", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar, text="Vision (F6)", command=lambda: threading.Thread(target=self.agent.deep_analyze, daemon=True).start(), bg="#6d28d9", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar, text="Scout (F5)", command=lambda: threading.Thread(target=self.agent.scout_opponents, daemon=True).start(), bg="#0369a1", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar, text="Khoanh HUD", command=toggle_ct, bg="#0f766e", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar, text="Nổ hũ (F4)", command=self.agent.toggle_loot_table, bg="#854d0e", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar, text="Dry-Run", command=lambda: self.agent.set_dry_run(not self.agent.driver.dry_run), bg="#475569", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar, text="Dừng", command=self.agent.toggle_pause, bg="#b45309", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="right", padx=2)

        def on_close():
            if self.ct_overlay:
                self.ct_overlay.destroy()
            root.destroy()

        root.protocol("WM_DELETE_WINDOW", on_close)

        def tick():
            st = self.agent.last_state
            pl = self.agent.last_plan
            m_txt = "TỰ CHƠI" if self.agent.mode == "autoplay" else "CỐ VẤN"
            p_txt = " [TẠM DỪNG]" if self.agent.paused else ""
            tier_tag = (pl.brain_tier or "tactical").upper()
            hdr.config(text=f"TFT-AI v11 | {m_txt}{p_txt} | {st.stage} ({st.phase}) | {tier_tag}")

            ov_rem = self.agent.driver.human_override_remaining()
            focused = self.agent.window_tracker.is_game_focused()
            sub_txt = f"Cửa sổ game: {'Đang mở' if focused else 'Alt-Tab (đã khóa chuột)'}"
            if ov_rem > 0:
                sub_txt += f" · Nhường chuột {ov_rem:.1f}s"
            sub.config(text=sub_txt)

            craft = ", ".join(f"{c['item']}->{c['holder']}" for c in pl.items_to_craft) or "Chưa"
            nxt_str = ", ".join(o.get("name", "") for o in (pl.next_opponents or [])[:3]) or "-"
            int_tip_str = f"Chốt lãi: {(pl.interest_plan or {}).get('tip')}\n" if (pl.interest_plan or {}).get("tip") else ""
            win_val = (pl.board_strength or {}).get("win_prob_pct", "-")
            txt = (
                f"Bài: {pl.target_comp or '-'} (Carry: {pl.carry or '-'}) | Win: {win_val}%\n"
                f"Gặp tới: {nxt_str}\n"
                f"{int_tip_str}"
                f"Kinh tế: {pl.action.upper()} | Vàng: {st.gold} | Máu: {st.hp} | Cấp: {st.level}\n"
                f"Mua: {', '.join(pl.buy) or 'Không'}\n"
                f"Bán: {', '.join(pl.sell) or 'Không'}\n"
                f"Vào sân: {', '.join(pl.units_in) or 'Giữ nguyên'}\n"
                f"Ghép đồ: {craft}\n"
                f"Xác suất Roll: {(pl.roll_odds or {}).get('summary', '-')[:95]}\n"f"Gợi ý: {pl.reasoning[:160]}"
            )
            body.config(text=txt)

            if self.ct_overlay:
                self.ct_overlay.refresh()
            root.after(700, tick)

        tick()
        root.mainloop()
