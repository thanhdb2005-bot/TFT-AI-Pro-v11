"""Cửa sổ HUD nổi gọn nhẹ + Lớp phủ trong suốt xuyên chuột (ClickThroughOverlay) trên Windows."""

import platform
import threading
import webbrowser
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
        root.geometry("450x405+14+42")

        # Khởi tạo lớp phủ trong suốt xuyên chuột khoanh trực tiếp Shop / Lõi / Bàn 4x7
        self.ct_overlay = ClickThroughOverlay(root, self.agent)
        self.ct_overlay.create()

        hdr = tk.Label(root, text="TFT-AI-Pro v11 (Vanguard-Safe)", fg="#38bdf8", bg="#0f172a", font=("Segoe UI", 10, "bold"), anchor="w")
        hdr.pack(fill="x", padx=10, pady=(8, 2))

        sub = tk.Label(root, text="", fg="#94a3b8", bg="#0f172a", font=("Segoe UI", 8), anchor="w")
        sub.pack(fill="x", padx=10)

        diag_lbl = tk.Label(root, text="", fg="#cbd5e1", bg="#0f172a", font=("Segoe UI", 8), anchor="w")
        diag_lbl.pack(fill="x", padx=10, pady=(0, 2))

        body = tk.Label(
            root,
            text="Đang chờ đọc bàn đấu...",
            fg="#e2e8f0",
            bg="#0f172a",
            font=("Segoe UI", 9),
            justify="left",
            anchor="nw",
            wraplength=425,
        )
        body.pack(fill="both", expand=True, padx=10, pady=4)

        bar1 = tk.Frame(root, bg="#0f172a")
        bar1.pack(fill="x", padx=8, pady=(2, 2))
        bar2 = tk.Frame(root, bg="#0f172a")
        bar2.pack(fill="x", padx=8, pady=(0, 6))

        def toggle_ct():
            if self.ct_overlay:
                self.ct_overlay.toggle()

        def open_web_hud():
            host = self.agent.cfg.get("web_host", "127.0.0.1")
            port = int(self.agent.cfg.get("web_port", 8787))
            try:
                webbrowser.open(f"http://{host}:{port}")
            except Exception:
                pass

        def run_sync_bg():
            def _job():
                self.agent.syncing_status = "Đang tải Icon & Meta mới nhất..."
                try:
                    self.agent.brain.meta.refresh(log=self.agent._emit_log)
                    self.agent.sync_assets(force=False)
                    self.agent.brain.clear_cache()
                finally:
                    self.agent.syncing_status = ""
            threading.Thread(target=_job, daemon=True).start()

        def open_key_dialog(err_hint: str = ""):
            dlg = tk.Toplevel(root)
            dlg.title("Dán Gemini / OpenRouter API Key")
            dlg.attributes("-topmost", True)
            dlg.configure(bg="#0f172a")
            dlg.geometry("390x155+40+120")

            tk.Label(
                dlg,
                text=err_hint or "Dán API Key từ Google AI Studio (AIza...) hoặc OpenRouter:",
                fg="#fbbf24" if err_hint else "#38bdf8",
                bg="#0f172a",
                font=("Segoe UI", 8, "bold"),
                wraplength=365,
                justify="left",
            ).pack(fill="x", padx=12, pady=(10, 4))

            entry = tk.Entry(dlg, bg="#1e293b", fg="#f8fafc", insertbackground="#ffffff", font=("Segoe UI", 9))
            entry.pack(fill="x", padx=12, pady=4)
            entry.focus_set()

            msg_lbl = tk.Label(dlg, text="", fg="#f87171", bg="#0f172a", font=("Segoe UI", 8))
            msg_lbl.pack(fill="x", padx=12)

            def save_and_scan():
                res = self.agent.set_api_key(entry.get())
                if res.get("ok"):
                    dlg.destroy()
                    threading.Thread(target=self.agent.deep_analyze, daemon=True).start()
                else:
                    msg_lbl.config(text=res.get("error", "API Key không hợp lệ."))

            btn_row = tk.Frame(dlg, bg="#0f172a")
            btn_row.pack(fill="x", padx=12, pady=8)
            tk.Button(btn_row, text="Lưu & Soi ngay", command=save_and_scan, bg="#16a34a", fg="#fff", relief="flat", font=("Segoe UI", 9, "bold"), padx=10).pack(side="left")
            tk.Button(btn_row, text="Đóng", command=dlg.destroy, bg="#334155", fg="#fff", relief="flat", font=("Segoe UI", 9), padx=10).pack(side="right")

        def paste_or_prompt_key():
            res = self.agent.paste_key_from_clipboard()
            if res.get("ok"):
                threading.Thread(target=self.agent.deep_analyze, daemon=True).start()
            else:
                open_key_dialog("Clipboard chưa có API Key hợp lệ — hãy dán trực tiếp vào ô dưới:")

        tk.Button(bar1, text="🔑 Dán Key", command=paste_or_prompt_key, bg="#047857", fg="#fff", relief="flat", font=("Segoe UI", 8, "bold")).pack(side="left", padx=2)
        tk.Button(bar1, text="Vision (F6)", command=lambda: threading.Thread(target=self.agent.deep_analyze, daemon=True).start(), bg="#6d28d9", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar1, text="Scout (F5)", command=lambda: threading.Thread(target=self.agent.scout_opponents, daemon=True).start(), bg="#0369a1", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar1, text="Khoanh HUD", command=toggle_ct, bg="#0f766e", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar1, text="Nổ hũ (F4)", command=self.agent.toggle_loot_table, bg="#854d0e", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)

        tk.Button(bar2, text="Giọng nói (F10)", command=self.agent.voice.toggle, bg="#1e293b", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar2, text="Mũi tên", command=lambda: self.agent.set_dry_run(not self.agent.driver.dry_run), bg="#475569", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar2, text="🔄 Tải Icon", command=run_sync_bg, bg="#1d4ed8", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar2, text="🌐 Web HUD", command=open_web_hud, bg="#334155", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="left", padx=2)
        tk.Button(bar2, text="Tạm dừng", command=self.agent.toggle_pause, bg="#b45309", fg="#fff", relief="flat", font=("Segoe UI", 8)).pack(side="right", padx=2)

        def on_close():
            if self.ct_overlay:
                self.ct_overlay.destroy()
            root.destroy()

        root.protocol("WM_DELETE_WINDOW", on_close)

        def tick():
            with self.agent._lock:
                st = self.agent.last_state
                pl = self.agent.last_plan

            m_txt = "TỰ CHƠI" if self.agent.mode == "autoplay" else "CỐ VẤN"
            p_txt = " [TẠM DỪNG]" if self.agent.paused else ""
            tier_tag = (pl.brain_tier or "tactical").upper()
            hdr.config(text=f"TFT-AI v11 | {m_txt}{p_txt} | {st.stage} ({st.phase}) | {tier_tag}")

            cap_w, cap_h = getattr(self.agent.capture, "last_size", (1920, 1080))
            if getattr(self.agent.capture, "last_black_frame", False):
                sub.config(text="⚠️ Màn hình chụp ĐEN! Vào Cài đặt TFT -> Hình ảnh -> chọn KHÔNG VIỀN (Borderless)", fg="#fbbf24")
            elif self.agent.window_tracker.last_rect is not None:
                focused = self.agent.window_tracker.is_game_or_overlay_focused()
                ov_rem = self.agent.driver.human_override_remaining()
                sub_txt = f"🟢 Đã bám cửa sổ TFT ({cap_w}x{cap_h}) · {'Đang hoạt động' if focused else 'Alt-Tab'}"
                if ov_rem > 0:
                    sub_txt += f" · Nhường chuột {ov_rem:.1f}s"
                sub.config(text=sub_txt, fg="#94a3b8")
            else:
                sub.config(text=f"🟡 Chưa thấy cửa sổ trận TFT (đang quét màn hình {cap_w}x{cap_h})", fg="#cbd5e1")

            has_key = bool((self.agent.cfg.get("llm_api_key") or "").strip())
            c_cnt = len(self.agent.reader.matcher.bank.champions) if (self.agent.reader and self.agent.reader.matcher) else 0
            sync_st = getattr(self.agent, "syncing_status", "")
            if sync_st:
                diag_txt = f"⏳ {sync_st}"
                diag_col = "#38bdf8"
            else:
                ai_txt = "AI Vision: Đã bật" if has_key else "AI Vision: Chưa có Key (bấm 🔑 Dán Key)"
                diag_txt = f"Icon OpenCV: {c_cnt} tướng | {ai_txt}"
                if pl.llm_error:
                    diag_txt += f" | ⚠️ {pl.llm_error[:48]}"
                diag_col = "#fbbf24" if (not has_key or pl.llm_error) else "#86efac"
            diag_lbl.config(text=diag_txt, fg=diag_col)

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
                f"Xác suất Roll: {(pl.roll_odds or {}).get('summary', '-')[:95]}\n"
                f"Gợi ý: {pl.reasoning[:170]}"
            )
            body.config(text=txt)

            if self.ct_overlay:
                self.ct_overlay.refresh()
            root.after(700, tick)

        tick()
        root.mainloop()
