"""Vòng lặp điều hành chính (TFTAgent) v9:
- Chuyển nóng: Cố vấn (advisor) <-> Tự chơi (autoplay) <-> Xem trước trực quan (dry_run_preview).
- Sửa trọn bộ thao tác Tự chơi: bán bằng hover+E, hoán đổi units_out/units_in khi sân đầy, kéo đổi vị trí trên sân,
  lắp đồ Ánh Sáng/Tạo tác 1 mảnh, tự xả hàng chờ khi roll-down đầy 8-9 ô, dùng Máy sao chép / Nam châm tháo đồ.
- State-Diff Cache chống spam API + bảo toàn MatchMemory đến khi về Lobby để lưu Post-Match Autopsy chuẩn xác.
"""

import gc
import json
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.brain import TFTBrain
from core.match_history import MatchHistoryStore
from core.replay_sandbox import MatchReplayRecorder
from core.vanguard_guard import is_vanguard_safe_enforced, vanguard_safety_audit
from ui.voice_assistant import VoiceAssistant
from core.models import GameState, RoundPlan, UnitState
from vision.capture import ScreenCapture
from vision.coords import CoordMapper
from vision.debug_snapshot import DebugSnapshotManager
from vision.ocr_reader import ScreenReader
from vision.window_tracker import WindowTracker
from .input_driver import InputDriver
from .scouter import OpponentScouter


class TFTAgent:
    def __init__(
        self,
        config: Dict[str, Any],
        brain: Optional[TFTBrain] = None,
        on_update: Optional[Callable[[GameState, RoundPlan], None]] = None,
        log: Callable[[str], None] = print,
        dry_run: bool = False,
    ):
        self.cfg = config
        self.brain = brain or TFTBrain(config)
        self.history = MatchHistoryStore()
        self.replays = MatchReplayRecorder()
        self.voice = VoiceAssistant(
            enabled=bool(config.get('enable_voice_callout', True)),
            audio_chime=bool(config.get('enable_audio_chime', True)),
            log=self._emit_log,
        )
        self.on_update = on_update
        self.log = log

        plat = config.get("platform", "windows")
        coord_profile = "android_wide" if "android" in plat else "windows_16_9"
        self.coords = CoordMapper(coord_profile)
        self.window_tracker = WindowTracker()
        self.capture = ScreenCapture(
            platform=plat,
            adb_path=config.get("adb_path", "adb"),
            adb_serial=config.get("adb_serial", ""),
            window_tracker=self.window_tracker,
        )
        self.reader = ScreenReader(self.brain.meta, self.coords, config=config)
        d_lo, d_hi = config.get("human_delay_ms", [90, 240])
        eff_dry = bool(dry_run or config.get("dry_run_preview", False))
        self.driver = InputDriver(
            platform=plat,
            adb_path=config.get("adb_path", "adb"),
            adb_serial=config.get("adb_serial", ""),
            delay_ms=(int(d_lo), int(d_hi)),
            dry_run=eff_dry,
            log=log,
            human_override_sec=float(config.get("human_override_sec", 5.0)),
            human_override_px=int(config.get("human_override_px", 28)),
            cursor_pos_fn=self.window_tracker.get_cursor_pos,
            is_focused_fn=self.window_tracker.is_game_focused,
            pause_on_alt_tab=bool(config.get("pause_on_alt_tab", True)),
            vanguard_safe_mode=is_vanguard_safe_enforced(config),
        )
        self.scouter = OpponentScouter(self.capture, self.driver, self.brain.llm, config, log=self._emit_log)
        self.debug_snaps = DebugSnapshotManager(max_files=int(config.get("debug_max_files", 20)))
        self._tick_count: int = 0
        self.last_scout_summary: Dict[str, Any] = {}

        self.mode: str = config.get("mode", "advisor")
        self.paused: bool = False
        self._stop_ev = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.last_state: GameState = GameState()
        self.last_plan: RoundPlan = RoundPlan()
        self.last_screenshot = None
        self.preview_actions: List[Dict[str, Any]] = []
        self.show_loot_table: bool = False
        self._loot_tables_cache: Optional[Dict[str, Any]] = None
        self.action_logs: List[str] = []
        self._last_acted_stage: str = ""
        self.syncing_status: str = ""
        self._lock = threading.Lock()

    def _emit_log(self, msg: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        line = f"[{stamp}] {msg}"
        with self._lock:
            self.action_logs.append(line)
            if len(self.action_logs) > 200:
                self.action_logs = self.action_logs[-200:]
        self.log(line)

    def sync_assets(self, force: bool = False) -> Dict[str, Any]:
        from vision.asset_downloader import DataDragonAssetManager
        mgr = DataDragonAssetManager()
        res = mgr.sync(target_set=self.cfg.get("tft_set"), force=force, log=self._emit_log)
        if self.reader and self.reader.matcher:
            c_cnt, i_cnt = self.reader.matcher.bank.reload()
            res["loaded_champions"] = c_cnt
            res["loaded_items"] = i_cnt
        return res

    def set_mode(self, mode: str) -> bool:
        if mode not in ("advisor", "autoplay"):
            return False
        if (
            mode == "autoplay"
            and self.cfg.get("platform") == "windows"
            and is_vanguard_safe_enforced(self.cfg)
            and not self.driver.dry_run
        ):
            self.mode = "advisor"
            self.cfg["mode"] = "advisor"
            self._emit_log("[Vanguard-Safe] Đã chặn bật Tự chơi trên Windows để tránh 100% nguy cơ Vanguard ban! Hãy dùng Cố vấn + Overlay Mũi tên (Dry-Run) + Giọng nói.")
            return False
        self.mode = mode
        self.cfg["mode"] = mode
        self._emit_log(f"Đã chuyển chế độ sang: {'TỰ CHƠI ĐỘC LẬP' if mode == 'autoplay' else 'CỐ VẤN AN TOÀN (VANGUARD-SAFE)'}")
        return True

    def set_dry_run(self, enabled: bool) -> bool:
        self.driver.dry_run = bool(enabled)
        self.cfg["dry_run_preview"] = bool(enabled)
        self._emit_log("Đã BẬT chế độ Xem trước thao tác (Dry-Run — không click thật)." if enabled else "Đã TẮT Dry-Run (sẵn sàng thao tác thật).")
        return self.driver.dry_run

    def apply_profile(self, profile_id: str) -> Dict[str, Any]:
        from core.config import save_config
        from core.profiles import apply_gameplay_profile
        apply_gameplay_profile(self.cfg, profile_id)
        if "mode" in self.cfg:
            self.mode = self.cfg["mode"]
        self.driver.dry_run = bool(self.cfg.get("dry_run_preview", False))
        self.driver.pause_on_alt_tab = bool(self.cfg.get("pause_on_alt_tab", True))
        self.driver.human_override_sec = float(self.cfg.get("human_override_sec", 5.0))
        save_config(self.cfg)
        self.brain.clear_cache()
        eff_prof = self.cfg.get("gameplay_profile", profile_id)
        self._emit_log(f"Đã áp dụng hồ sơ cấu hình: {eff_prof} (Chế độ: {self.mode})")
        return {"ok": True, "profile": eff_prof, "mode": self.mode, "dry_run": self.driver.dry_run}

    def toggle_pause(self) -> bool:
        self.paused = not self.paused
        self._emit_log("Đã TẠM DỪNG vòng lặp." if self.paused else "Đã TIẾP TỤC vòng lặp.")
        return self.paused

    def stop(self) -> None:
        self._stop_ev.set()
        self._emit_log("Đã kích hoạt DỪNG KHẨN CẤP.")

    def start_startup_sync_async(self) -> None:
        """Đồng bộ Meta + tải bộ icon Data Dragon ở luồng nền khi khởi động (không chặn mở cửa sổ HUD)."""
        def _worker():
            try:
                pw = {}
                try:
                    pw = self.brain.meta.check_new_patch()
                except Exception:
                    pw = {}
                if pw.get("has_update") or self.brain.meta.is_stale():
                    self.syncing_status = "Đang đồng bộ dữ liệu Meta mùa mới..."
                    if pw.get("has_update"):
                        self._emit_log(
                            f"[Patch Watcher] Phát hiện bản vá mới ({self.brain.meta.patch} -> {pw.get('latest_patch')})! Đang tự đồng bộ Meta..."
                        )
                    self.brain.meta.refresh(log=self._emit_log)
                    self.brain.planner.load()
                    self.brain.planner.register_units(list(self.brain.meta.unit_costs.keys()))

                if (
                    self.cfg.get("auto_sync_assets", True)
                    and self.reader
                    and self.reader.matcher is not None
                    and not self.reader.matcher.is_ready()
                ):
                    self.syncing_status = "Đang tải bộ Icon Tướng & Trang bị Riot..."
                    self.sync_assets(force=False)
                    self.brain.clear_cache()
            except Exception as exc:
                self._emit_log(f"[Startup Sync] Lỗi đồng bộ nền: {exc}")
            finally:
                self.syncing_status = ""

        threading.Thread(target=_worker, daemon=True).start()

    def start_background(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_ev.clear()
        self._thread = threading.Thread(target=self.run_forever, daemon=True)
        self._thread.start()

    # -------------------------------------------------------------- Helper định vị tướng trên sân & ô trống hàng chờ
    def _find_unit_board_px(self, unit_name: str, state: GameState, plan: RoundPlan) -> Optional[Tuple[int, int]]:
        nm = self.brain.meta.normalize_name(unit_name)
        for u in state.board:
            if self.brain.meta.normalize_name(u.name) == nm and u.slot is not None and 0 <= u.slot < 28:
                return self.coords.board_px(u.slot // 7, u.slot % 7)
        if nm in plan.positions:
            r, c = plan.positions[nm]
            return self.coords.board_px(int(r), int(c))
        return None

    def _free_bench_slot(self, state: GameState) -> Optional[int]:
        occupied = {u.slot if u.slot is not None else i for i, u in enumerate(state.bench)}
        for idx in range(9):
            if idx not in occupied:
                return idx
        return None

    def _sell_bench_unit(self, unit: UnitState, fallback_idx: int) -> bool:
        nm = self.brain.meta.normalize_name(unit.name)
        bx, by = self.coords.bench_px(unit.slot if unit.slot is not None else fallback_idx)
        sell_x, sell_y = self.coords.point_px("sell_zone")
        if self.driver.platform == "windows":
            # Fix #5: Hover rồi bấm E (không click trước để tránh nhấc nhầm tướng), kiểm tra kết quả trả về!
            if not self.driver.hover(bx, by, label=f"Di chuột tới {nm}"):
                return False
            return self.driver.press_key("e", fallback_point=(sell_x, sell_y), label=f"Bán {nm}")
        return self.driver.drag(bx, by, sell_x, sell_y, label=f"Kéo bán {nm}")

    # -------------------------------------------------------------- Feature 2: Xây dựng danh sách Xem trước thao tác trực quan
    def build_action_preview(self, state: GameState, plan: RoundPlan) -> List[Dict[str, Any]]:
        """Tạo danh sách thao tác trực quan đánh số (1, 2, 3...) để vẽ mũi tên lên ClickThroughOverlay & Web HUD."""
        steps: List[Dict[str, Any]] = []
        n = 0

        def add_click(x: int, y: int, label: str):
            nonlocal n
            n += 1
            steps.append({"step": n, "kind": "click", "x1": x, "y1": y, "x2": x, "y2": y, "label": label})

        def add_drag(x1: int, y1: int, x2: int, y2: int, label: str):
            nonlocal n
            n += 1
            steps.append({"step": n, "kind": "drag", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "label": label})

        if state.phase == "augment":
            for rr in (plan.augment_rerolls or []):
                rx, ry = self.coords.augment_reroll_px(rr)
                add_click(rx, ry, f"Roll lại Lõi #{rr}")
            if plan.augment_pick:
                ax, ay = self.coords.augment_px(plan.augment_pick)
                add_click(ax, ay, f"Chọn Lõi #{plan.augment_pick}")
            return steps

        # Mua Shop
        want_buy = list(plan.buy)
        for slot in state.available_shop():
            nm = self.brain.meta.normalize_name(slot.name)
            if nm in want_buy:
                sx, sy = self.coords.shop_px(slot.slot)
                add_click(sx, sy, f"Mua {nm} (ô {slot.slot + 1})")
                want_buy.remove(nm)

        # Kinh tế
        if plan.action == "level":
            lx, ly = self.coords.point_px("buy_xp")
            add_click(lx, ly, "Mua XP (F)")
        elif plan.action == "roll" and plan.roll_budget >= 2:
            rx, ry = self.coords.point_px("reroll")
            add_click(rx, ry, f"Roll thông minh (ngân sách {plan.roll_budget}v)")

        # Xếp quân / Hoán đổi
        bench_map = {self.brain.meta.normalize_name(u.name): (u.slot if u.slot is not None else i) for i, u in enumerate(state.bench)}
        out_slots = [u for u in state.board if self.brain.meta.normalize_name(u.name) in set(plan.units_out)]
        for idx_in, uname in enumerate(plan.units_in):
            nm = self.brain.meta.normalize_name(uname)
            if nm in bench_map:
                bx, by = self.coords.bench_px(bench_map[nm])
                if idx_in < len(out_slots) and out_slots[idx_in].slot is not None:
                    oslot = out_slots[idx_in].slot
                    tx, ty = self.coords.board_px(oslot // 7, oslot % 7)
                    add_drag(bx, by, tx, ty, f"Đổi {nm} ↔ {out_slots[idx_in].name}")
                elif nm in plan.positions:
                    r, c = plan.positions[nm]
                    tx, ty = self.coords.board_px(r, c)
                    add_drag(bx, by, tx, ty, f"Đưa {nm} -> ({r},{c})")

        # Đổi vị trí các tướng đang đứng sẵn trên sàn (không lặp mũi tên nếu 2 tướng đổi chỗ nhau)
        v_slots = {id(u): (u.slot // 7, u.slot % 7) for u in state.board if u.slot is not None and 0 <= u.slot < 28}
        c_own = {(u.slot // 7, u.slot % 7): u for u in state.board if u.slot is not None and 0 <= u.slot < 28}
        for u in state.board:
            if id(u) not in v_slots:
                continue
            nm = self.brain.meta.normalize_name(u.name)
            if nm in plan.positions:
                cur_rc = v_slots[id(u)]
                tgt_rc = (int(plan.positions[nm][0]), int(plan.positions[nm][1]))
                if cur_rc != tgt_rc:
                    sx, sy = self.coords.board_px(*cur_rc)
                    tx, ty = self.coords.board_px(*tgt_rc)
                    add_drag(sx, sy, tx, ty, f"Đổi {nm} -> ({tgt_rc[0]},{tgt_rc[1]})")
                    occ = c_own.get(tgt_rc)
                    c_own.pop(cur_rc, None)
                    c_own[tgt_rc] = u
                    v_slots[id(u)] = tgt_rc
                    if occ is not None and id(occ) != id(u):
                        v_slots[id(occ)] = cur_rc
                        c_own[cur_rc] = occ

        # Ghép / Lắp đồ (gồm cả đồ Ánh Sáng đơn mảnh)
        inv = [self.brain.meta.normalize_name(x) for x in state.items_bench]
        for craft in plan.items_to_craft:
            c1, c2, holder = craft["comp1"], craft["comp2"], craft["holder"]
            h_pt = self._find_unit_board_px(holder, state, plan)
            if not h_pt or c1 not in inv:
                continue
            idx1 = inv.index(c1)
            ix1, iy1 = self.coords.item_px(idx1)
            is_single = (not c2) or c2.startswith("(")
            if is_single:
                inv[idx1] = ""
                add_drag(ix1, iy1, h_pt[0], h_pt[1], f"Lắp {craft['item']} -> {holder}")
            elif c2 in inv:
                inv[idx1] = ""
                if c2 in inv:
                    idx2 = inv.index(c2)
                    inv[idx2] = ""
                    ix2, iy2 = self.coords.item_px(idx2)
                    add_drag(ix1, iy1, h_pt[0], h_pt[1], f"Ghép {craft['item']} ({c1}+{c2}) -> {holder}")

        return steps

    # -------------------------------------------------------------- Thực thi 1 kế hoạch trong chế độ Auto-Play
    def execute_plan(self, state: GameState, plan: RoundPlan) -> List[str]:
        """Thực thi chuỗi hành động tối ưu trên bàn đấu (Windows hoặc Android)."""
        executed: List[str] = []

        # 0. Tự động Chấp nhận trận / Chơi lại khi đang ở sảnh
        if self.cfg.get("auto_accept_queue", False):
            if state.phase == "accept":
                ax, ay = self.coords.point_px("accept_match")
                if self.driver.click(ax, ay, label="Chấp nhận trận"):
                    return ["Chấp nhận trận"]
            if state.phase == "ended":
                px, py = self.coords.point_px("play_again")
                if self.driver.click(px, py, label="Chơi lại"):
                    return ["Bấm Chơi lại"]
            if state.phase == "lobby":
                fx, fy = self.coords.point_px("find_match")
                if self.driver.click(fx, fy, label="Tìm trận"):
                    return ["Bấm Tìm trận"]

        # 1. Chọn Lõi công nghệ (Augment) — hỗ trợ tự Roll lại lõi yếu rồi soi Vision đánh giá tiếp!
        if state.phase == "augment":
            if self.cfg.get("auto_reroll_augments", True) and plan.augment_rerolls:
                rerolled_now: List[int] = []
                for r_slot in plan.augment_rerolls:
                    if r_slot in state.augment_rerolled_slots:
                        continue
                    rx, ry = self.coords.augment_reroll_px(r_slot)
                    if self.driver.click(rx, ry, label=f"Roll lại lõi #{r_slot}"):
                        state.augment_rerolled_slots.append(r_slot)
                        rerolled_now.append(r_slot)
                if rerolled_now:
                    executed.append(f"Roll lại lõi {', '.join(f'#{x}' for x in rerolled_now)}")
                    time.sleep(0.45)
                    fresh_img = self.capture.grab()
                    if fresh_img is not None:
                        self.last_screenshot = fresh_img
                        fresh_st = self.reader.read_state(fresh_img, prev_state=state)
                        fresh_st.augment_rerolled_slots = list(state.augment_rerolled_slots)
                        fresh_plan = self.brain.decide(fresh_st, screenshot=fresh_img, force_smart=True)
                        with self._lock:
                            self.last_state = fresh_st
                            self.last_plan = fresh_plan
                        if fresh_plan.augment_pick:
                            ax, ay = self.coords.augment_px(fresh_plan.augment_pick)
                            if self.driver.click(ax, ay, label=f"Chọn lõi sau khi roll #{fresh_plan.augment_pick}"):
                                executed.append(f"Chọn lõi #{fresh_plan.augment_pick}")
                    return executed

            if plan.augment_pick:
                ax, ay = self.coords.augment_px(plan.augment_pick)
                if self.driver.click(ax, ay, label=f"Chọn lõi #{plan.augment_pick}"):
                    executed.append(f"Chọn lõi #{plan.augment_pick}")
                return executed

        # 2. Mua tướng mục tiêu đang có trong Shop (chỉ đánh dấu đã mua nếu click thành công!)
        want_buy = list(plan.buy)
        for slot in state.available_shop():
            nm = self.brain.meta.normalize_name(slot.name)
            if nm in want_buy:
                sx, sy = self.coords.shop_px(slot.slot)
                if self.driver.click(sx, sy, label=f"Mua {nm} (ô {slot.slot+1})"):
                    executed.append(f"Mua {nm}")
                    want_buy.remove(nm)
                    slot.purchased = True

        # 3. Bán tướng dư trên hàng chờ (Fix #5: hover + E an toàn trên Windows)
        if plan.sell:
            sell_set = list(plan.sell)
            for idx, u in enumerate(state.bench):
                nm = self.brain.meta.normalize_name(u.name)
                if nm in sell_set:
                    if self._sell_bench_unit(u, idx):
                        executed.append(f"Bán {nm}")
                        sell_set.remove(nm)

        # 4. Kinh tế: Lên cấp hoặc Roll thông minh từng nhịp (kèm tự xả 1 tướng rác nếu hàng chờ đầy >= 8 ô)
        if plan.action == "level":
            xp_pt = self.coords.point_px("buy_xp")
            if self.driver.press_key("f", fallback_point=xp_pt, label="Mua XP (Lên cấp)"):
                executed.append("Mua XP")
        elif plan.action == "roll" and plan.roll_budget >= 2:
            roll_pt = self.coords.point_px("reroll")
            max_steps = min(4, max(1, plan.roll_budget // 2))
            wanted_set = set(self.brain.meta.normalize_name(x) for x in (plan.buy or []))
            top_comp_obj = next((c for c in self.brain.meta.comps if c.name == plan.target_comp), None)
            if top_comp_obj:
                wanted_set.update(top_comp_obj.core_units)

            rolls_done = 0
            gold_rem = max(0, state.gold - sum(self.brain.meta.unit_cost(u) for u in plan.buy))
            bench_units = list(state.bench)

            for r_i in range(max_steps):
                # Feature 3b: Giải phóng 1 ô hàng chờ nếu đầy >= 8 ô trước khi roll tiếp
                if self.cfg.get("auto_relief_bench_on_roll", True) and len(bench_units) >= 8:
                    protected = set(self.brain.memory.protected_units) | wanted_set | {plan.carry}
                    disposable = [
                        (u.cost, idx_b, u) for idx_b, u in enumerate(bench_units)
                        if u.stars == 1 and not u.items and self.brain.meta.normalize_name(u.name) not in protected
                    ]
                    if disposable:
                        disposable.sort(key=lambda x: x[0])
                        _, d_idx, d_unit = disposable[0]
                        if self._sell_bench_unit(d_unit, d_idx):
                            executed.append(f"Xả hàng chờ bán {d_unit.name}")
                            gold_rem += max(1, d_unit.cost)
                            bench_units.pop(d_idx)

                if gold_rem < 2 or len(bench_units) >= 9:
                    break
                if not self.driver.press_key("d", fallback_point=roll_pt, label=f"Roll nhịp #{r_i+1}"):
                    break
                rolls_done += 1
                gold_rem -= 2

                fresh_img = self.capture.grab()
                if fresh_img is not None:
                    fresh_st = self.reader.read_state(fresh_img, prev_state=state)
                    for fslot in fresh_st.available_shop():
                        fnm = self.brain.meta.normalize_name(fslot.name)
                        fcost = fslot.cost or self.brain.meta.unit_cost(fnm)
                        if fnm in wanted_set and gold_rem >= fcost and len(bench_units) < 9:
                            fsx, fsy = self.coords.shop_px(fslot.slot)
                            if self.driver.click(fsx, fsy, label=f"Roll trúng -> Mua {fnm}"):
                                executed.append(f"Roll trúng mua {fnm}")
                                gold_rem -= fcost
                                bench_units.append(UnitState(name=fnm, stars=1, cost=fcost))
            if rolls_done > 0:
                executed.append(f"Roll thông minh {rolls_done} nhịp")

        # 5. Đưa tướng lên sân / Hoán đổi trực tiếp với units_out (Fix #4) + Đổi vị trí trên sân (Feature 3a)
        if self.cfg.get("auto_position", True):
            bench_idx_map = {
                self.brain.meta.normalize_name(u.name): (u.slot if u.slot is not None else i)
                for i, u in enumerate(state.bench)
            }
            out_units = [u for u in state.board if self.brain.meta.normalize_name(u.name) in set(plan.units_out)]
            swapped_out_ids = set()

            for idx_in, uname in enumerate(plan.units_in):
                nm = self.brain.meta.normalize_name(uname)
                if nm not in bench_idx_map:
                    continue
                bx, by = self.coords.bench_px(bench_idx_map[nm])
                # Nếu sân đã có tướng cần rút (units_out) -> kéo đè trực tiếp vào ô tướng đó để hoán đổi 1 thao tác!
                if idx_in < len(out_units) and out_units[idx_in].slot is not None and 0 <= out_units[idx_in].slot < 28:
                    ou = out_units[idx_in]
                    tx, ty = self.coords.board_px(ou.slot // 7, ou.slot % 7)
                    if self.driver.drag(bx, by, tx, ty, label=f"Hoán đổi {nm} ↔ {ou.name}"):
                        executed.append(f"Hoán đổi {nm} ↔ {ou.name}")
                        swapped_out_ids.add(id(ou))
                elif nm in plan.positions:
                    r, c = plan.positions[nm]
                    tx, ty = self.coords.board_px(int(r), int(c))
                    if self.driver.drag(bx, by, tx, ty, label=f"Đưa {nm} vào ô ({r},{c})"):
                        executed.append(f"Xếp {nm} -> ({r},{c})")

            # Nếu còn tướng units_out chưa hoán đổi -> kéo xuống ô hàng chờ trống
            for ou in out_units:
                if id(ou) in swapped_out_ids or ou.slot is None or not (0 <= ou.slot < 28):
                    continue
                free_b = self._free_bench_slot(state)
                if free_b is not None:
                    ox, oy = self.coords.board_px(ou.slot // 7, ou.slot % 7)
                    bx, by = self.coords.bench_px(free_b)
                    if self.driver.drag(ox, oy, bx, by, label=f"Rút {ou.name} về hàng chờ"):
                        executed.append(f"Rút {ou.name}")

            # Fix #6: Theo dõi bản đồ vị trí động (virtual_slots) -> hoán đổi A <-> B chỉ kéo 1 lần, không bao giờ đảo ngược lại!
            if self.cfg.get("auto_reposition_board", True) and plan.positions:
                virtual_slots: Dict[int, Tuple[int, int]] = {}
                cell_owner: Dict[Tuple[int, int], UnitState] = {}
                for bu in state.board:
                    if id(bu) in swapped_out_ids or bu.slot is None or not (0 <= bu.slot < 28):
                        continue
                    rc_now = (bu.slot // 7, bu.slot % 7)
                    virtual_slots[id(bu)] = rc_now
                    cell_owner[rc_now] = bu

                for u in state.board:
                    uid = id(u)
                    if uid not in virtual_slots:
                        continue
                    nm = self.brain.meta.normalize_name(u.name)
                    if nm not in plan.positions:
                        continue
                    cur_rc = virtual_slots[uid]
                    tgt_rc = (int(plan.positions[nm][0]), int(plan.positions[nm][1]))
                    if cur_rc == tgt_rc:
                        continue
                    sx, sy = self.coords.board_px(cur_rc[0], cur_rc[1])
                    tx, ty = self.coords.board_px(tgt_rc[0], tgt_rc[1])
                    if self.driver.drag(sx, sy, tx, ty, label=f"Đổi vị trí {nm} {cur_rc}->{tgt_rc}"):
                        executed.append(f"Đảo {nm} -> ({tgt_rc[0]},{tgt_rc[1]})")
                        # Cập nhật ngay vị trí mới của cả 2 tướng nếu ô đích đang có tướng khác (swap)
                        occupant = cell_owner.get(tgt_rc)
                        cell_owner.pop(cur_rc, None)
                        cell_owner[tgt_rc] = u
                        virtual_slots[uid] = tgt_rc
                        if occupant is not None and id(occupant) != uid:
                            virtual_slots[id(occupant)] = cur_rc
                            cell_owner[cur_rc] = occupant

        # 6. Tự ghép & lắp đồ chuẩn BIS + Fix #2: Lắp đồ Ánh Sáng / Tạo tác 1 mảnh!
        if self.cfg.get("auto_equip_items", True) and plan.items_to_craft:
            inv = [self.brain.meta.normalize_name(x) for x in state.items_bench]
            for craft in plan.items_to_craft:
                c1, c2, holder = craft["comp1"], craft["comp2"], craft["holder"]
                h_pt = self._find_unit_board_px(holder, state, plan)
                if not h_pt or c1 not in inv:
                    continue
                is_single = (not c2) or c2.startswith("(")
                if is_single:
                    idx1 = inv.index(c1)
                    inv[idx1] = ""
                    ix1, iy1 = self.coords.item_px(idx1)
                    if self.driver.drag(ix1, iy1, h_pt[0], h_pt[1], label=f"Lắp {craft['item']} -> {holder}"):
                        executed.append(f"Lắp {craft['item']} cho {holder}")
                elif c2 in inv:
                    idx1 = inv.index(c1)
                    inv[idx1] = ""
                    if c2 not in inv:
                        inv[idx1] = c1
                        continue
                    idx2 = inv.index(c2)
                    inv[idx2] = ""
                    ix1, iy1 = self.coords.item_px(idx1)
                    ix2, iy2 = self.coords.item_px(idx2)
                    ok1 = self.driver.drag(ix1, iy1, h_pt[0], h_pt[1], label=f"Lắp {c1} -> {holder}")
                    ok2 = ok1 and self.driver.drag(ix2, iy2, h_pt[0], h_pt[1], label=f"Ghép {craft['item']} ({c2}) -> {holder}")
                    if ok2:
                        executed.append(f"Ghép {craft['item']} cho {holder}")

        # 6b. Feature 5b: Tự dùng vật phẩm tiêu hao đặc biệt (Champion Duplicator / Magnetic Remover)
        if self.cfg.get("auto_use_consumables", True) and plan.use_consumables:
            inv = [self.brain.meta.normalize_name(x) for x in state.items_bench]
            for cons in plan.use_consumables:
                it_nm = cons.get("item", "")
                tgt = cons.get("target", "")
                h_pt = self._find_unit_board_px(tgt, state, plan)
                match_idx = next((i for i, x in enumerate(inv) if x.lower() == it_nm.lower()), None)
                if h_pt and match_idx is not None:
                    ix, iy = self.coords.item_px(match_idx)
                    if self.driver.drag(ix, iy, h_pt[0], h_pt[1], label=f"Dùng {it_nm} lên {tgt}"):
                        inv[match_idx] = ""
                        executed.append(f"Dùng {it_nm} -> {tgt}")

        # 7. Nhặt cầu thưởng ở các vòng quái (x-1, x-7)
        if self.cfg.get("auto_collect_orbs", True) and state.round_num in (1, 7):
            ok_any = False
            for nx, ny in self.coords.data["points"].get("orb_sweep", []):
                ox, oy = self.coords.to_px(nx, ny)
                btn = "right" if self.driver.platform == "windows" else "left"
                if self.driver.click(ox, oy, button=btn, label="Nhặt cầu thưởng"):
                    ok_any = True
            if ok_any:
                executed.append("Quét nhặt cầu thưởng")

        return executed

    # -------------------------------------------------------------- 1 bước xử lý (dùng cho cả loop thật & test)
    def apply_preset(self, preset_id: str, api_key: Optional[str] = None) -> Dict[str, Any]:
        from core.config import save_config
        from core.presets import apply_brain_preset
        apply_brain_preset(self.cfg, preset_id, api_key=api_key)
        save_config(self.cfg)
        self.brain.clear_cache()
        self._emit_log(f"Đã chuyển bộ não AI sang preset: {preset_id} (Fast={self.cfg.get('llm_fast_model','-')}, Smart={self.cfg.get('llm_smart_model','-')})")
        return {
            "ok": True,
            "brain_preset": preset_id,
            "fast_model": self.cfg.get("llm_fast_model", ""),
            "smart_model": self.cfg.get("llm_smart_model", ""),
            "has_key": bool((self.cfg.get("llm_api_key") or "").strip()),
        }

    def update_quick_inputs(self, contested: Optional[Dict[str, int]] = None, items_bench: Optional[List[str]] = None) -> RoundPlan:
        with self._lock:
            st = self.last_state
            if contested is not None:
                st.contested_units = {self.brain.meta.normalize_name(k): int(v) for k, v in contested.items() if k}
            if items_bench is not None:
                st.items_bench = [self.brain.meta.normalize_name(x) for x in items_bench if str(x).strip()]
        self.brain.clear_cache()
        return self.step_with_state(st)

    def scout_opponents(self, num_boards: int = 2) -> Dict[str, Any]:
        res = self.scouter.scout_now(self.last_state, num_boards=num_boards)
        self.last_scout_summary = res
        if res.get("ok") and (res.get("contested_units") or res.get("enemy_carry_side") != "unknown"):
            self.brain.clear_cache()
            self.step_with_state(self.last_state)
        return res

    def deep_analyze(self) -> RoundPlan:
        img = None
        try:
            img = self.capture.grab()
        except Exception:
            img = None
        if img is not None:
            self.last_screenshot = img
            st = self.reader.read_state(img, prev_state=self.last_state)
        else:
            st = self.last_state
        return self.step_with_state(st, screenshot=self.last_screenshot, force_smart=True)

    def step_with_state(self, state: GameState, screenshot=None, force_smart: bool = False) -> RoundPlan:
        plan = self.brain.decide(state, screenshot=screenshot, force_smart=force_smart)
        preview = self.build_action_preview(state, plan)
        with self._lock:
            self.last_state = state
            self.last_plan = plan
            self.preview_actions = preview
        if self.on_update:
            try:
                self.on_update(state, plan)
            except Exception:
                pass

        if self.mode == "autoplay" and not self.paused:
            stage_key = f"{state.stage}:{state.phase}"
            if state.phase in ("planning", "augment", "accept", "ended", "lobby") and (
                stage_key != self._last_acted_stage or plan.action == "roll" or plan.buy
            ):
                done = self.execute_plan(state, plan)
                self._last_acted_stage = stage_key
                if done:
                    prefix = "[DRY-RUN Preview]" if self.driver.dry_run else "Tự thực thi"
                    self._emit_log(f"[{state.stage}] {prefix}: " + " | ".join(done))
        elif not plan.cached_hit:
            if state.phase == "carousel" and plan.carousel_advice:
                self._emit_log(f"[{state.stage}] Đi chợ Vision -> {plan.carousel_advice}")
            else:
                self._emit_log(
                    f"[{state.stage}] Cố vấn -> {plan.target_comp} | {plan.action.upper()} | "
                    f"Mua: {', '.join(plan.buy) or 'Không'} | Carry: {plan.carry}"
                )
            self.voice.announce(state, plan)

        if self.cfg.get("enable_replay_recording", True) and not plan.cached_hit and state.phase in ("planning", "augment", "carousel"):
            self.replays.record_step(state, plan)
        return plan

    def run_forever(self) -> None:
        self._emit_log(f"Khởi động TFT-AI-Pro v11 (Vanguard-Safe Ultimate) ({self.cfg.get('platform')} | Chế độ: {self.mode}).")
        if self.cfg.get("platform") == "android_apk":
            # Chế độ APK tiết kiệm pin: nhận ảnh trực tiếp khi bấm nút nổi Soi (MediaProjection)
            self._stop_ev.wait()
            return
        while not self._stop_ev.is_set():
            interval = float(self.cfg.get("loop_interval_sec", 1.8))
            if self.paused:
                time.sleep(0.5)
                continue
            try:
                img = self.capture.grab()
                if img is not None:
                    self.driver.set_window_offset(*self.capture.last_offset)
                    self.last_screenshot = img
                    st = self.reader.read_state(img, prev_state=self.last_state)

                    # Fix #7b: CHỈ reset bộ nhớ khi quay về sảnh (lobby) — giữ nguyên ở màn hình 'ended' để lưu Autopsy!
                    if st.phase == "lobby":
                        self.brain.memory.reset_for_new_game()
                        self.brain.tactical.set19.reset()
                        self.brain.matchmaking.reset()
                        self.brain.router.reset_rolldown()
                        self.brain.pinned_comp = ''
                        self.brain.clear_cache()
                        self.scouter.reset()
                        self.replays.start_new_match()

                    if self.cfg.get("enable_debug_snapshots", True):
                        d_reason = self.debug_snaps.should_save(st.stage, st.phase, len(st.shop), len(st.board))
                        if d_reason:
                            self.debug_snaps.save(img, d_reason, {"stage": st.stage, "phase": st.phase, "gold": st.gold})

                    if self.scouter.should_auto_scout(st) and self.driver.can_act():
                        self.last_scout_summary = self.scouter.scout_now(st)

                    # Hỗ trợ pha 'carousel' và giữ cố vấn cập nhật ngay cả trong pha 'combat' (tránh đứng HUD khi OCR sót thẻ Shop)
                    if st.phase in ("planning", "augment", "carousel", "accept", "ended", "lobby") or (
                        self.mode == "advisor" and st.phase == "combat"
                    ):
                        self.step_with_state(st, screenshot=img)
                    else:
                        with self._lock:
                            self.last_state = st

                    self._tick_count += 1
                    if self._tick_count % 30 == 0:
                        gc.collect()
            except Exception as exc:
                self._emit_log(f"Lỗi chu kỳ quét: {exc}")
            self._stop_ev.wait(interval)

    # -------------------------------------------------------------- v11 Pro Overlay & Strategy Helpers
    def toggle_loot_table(self) -> bool:
        self.show_loot_table = not self.show_loot_table
        self._emit_log("Đã MỞ bảng tra cứu nổ hũ / phần thưởng (F4)." if self.show_loot_table else "Đã ĐÓNG bảng nổ hũ (F4).")
        return self.show_loot_table

    def get_loot_tables(self) -> Dict[str, Any]:
        if self._loot_tables_cache is None:
            from core.config import DATA_DIR
            fp = DATA_DIR / "loot_tables.json"
            try:
                self._loot_tables_cache = json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else {"tables": []}
            except Exception:
                self._loot_tables_cache = {"tables": []}
        return self._loot_tables_cache

    def pin_comp(self, comp_name: str) -> Dict[str, Any]:
        nm = (comp_name or "").strip()
        with self._lock:
            if nm and nm.lower() == self.brain.pinned_comp.lower():
                self.brain.pinned_comp = ""
            else:
                self.brain.pinned_comp = nm
            self.last_state.pinned_comp = self.brain.pinned_comp
            st = self.last_state
            pinned_now = self.brain.pinned_comp
        self.brain.clear_cache()
        self.step_with_state(st)
        self._emit_log(f"Đã GHIM đội hình: {pinned_now}" if pinned_now else "Đã BỎ GHIM đội hình (tự động chọn bài tối ưu).")
        return {"ok": True, "pinned_comp": pinned_now}

    def toggle_spotlight_hex(self, row: int, col: int) -> Dict[str, Any]:
        with self._lock:
            hexes = self.brain.tactical.set19.toggle_spotlight_hex(row, col)
            self.last_state.special_hexes = [list(x) for x in hexes]
            st = self.last_state
        self.brain.clear_cache()
        self.step_with_state(st)
        return {"ok": True, "spotlight_hexes": hexes}

    def update_set19_counters(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            cnts = self.brain.tactical.set19.update_counters(updates)
            st = self.last_state
        self.brain.clear_cache()
        self.step_with_state(st)
        return {"ok": True, "counters": cnts}

    def mm_action(self, body: Dict[str, Any]) -> Dict[str, Any]:
        act = str(body.get("action") or "").strip().lower()
        nm = str(body.get("name") or "").strip()
        mm = self.brain.matchmaking
        ok = False
        if act == "fight":
            ok = mm.record_fight(nm)
        elif act == "eliminate":
            ok = mm.eliminate(nm)
        elif act == "rename":
            ok = mm.rename_opponent(nm, str(body.get("new_name") or ""))
        elif act == "scout":
            ok = mm.update_scout(
                nm,
                carry_side=body.get("carry_side"),
                tags=body.get("tags"),
                key_units=body.get("key_units"),
                notes=body.get("notes"),
            )
        elif act == "reset":
            names = body.get("names")
            mm.reset(names if isinstance(names, list) else None)
            ok = True
        if ok:
            with self._lock:
                st = self.last_state
            self.brain.clear_cache()
            self.step_with_state(st)
        return {"ok": ok, "matchmaking": mm.snapshot()}

    def solve_anvil(self, options: List[str]) -> Dict[str, Any]:
        with self._lock:
            st = self.last_state
        return self.brain.solve_anvil(options, st)

    def import_custom_comp(self, name: str, code_or_units: str, carry: str = "", playstyle: str = "Fast 8", tier: str = "S") -> Dict[str, Any]:
        res = self.brain.import_custom_comp(name, code_or_units, carry=carry, playstyle=playstyle, tier=tier)
        if res.get("ok"):
            self._emit_log(f"Đã lưu bài tủ: {res['comp']['name']} ({len(res['comp']['core_units'])} tướng).")
        return res

    def detect_leaks(self) -> Dict[str, Any]:
        from core.leak_detector import detect_gameplay_leaks
        return detect_gameplay_leaks()

    def scout_lobby(self, riot_ids: List[str], region: str = "sea", routing: str = "asia") -> Dict[str, Any]:
        from core.lobby_scout import scout_riot_id
        key = str(self.cfg.get("riot_api_key") or "").strip()
        if not key:
            return {"ok": False, "error": "Chưa dán riot_api_key chính thức (developer.riotgames.com) trong data/config.json."}
        rows = [scout_riot_id(rid, key, region=region, routing=routing) for rid in (riot_ids or [])[:7] if str(rid).strip()]
        return {"ok": True, "players": rows}

    def push_screen_frame(self, raw_jpeg: bytes, analyze: bool = True, force_smart: bool = True, width: int = 0, height: int = 0) -> Dict[str, Any]:
        """Nhận ảnh JPEG trực tiếp từ Android APK (MediaProjection) hoặc HTTP /api/screen_frame."""
        if not raw_jpeg:
            return {"ok": False, "error": "Ảnh JPEG trống."}
        self.capture.push_jpeg(raw_jpeg, width=width, height=height)
        frame = self.capture.grab() or raw_jpeg
        with self._lock:
            self.last_screenshot = frame
            prev_st = self.last_state
        if not analyze:
            return {"ok": True, "bytes": len(raw_jpeg), "analyzed": False}
        st = self.reader.read_state(frame, prev_state=prev_st)
        plan = self.step_with_state(st, screenshot=frame, force_smart=force_smart)
        return {"ok": True, "bytes": len(raw_jpeg), "analyzed": True, "plan": plan.to_compatible_json()}

    def set_api_key(self, raw_key: str) -> Dict[str, Any]:
        """Lưu API Key mới, xóa cache State-Diff và áp dụng ngay cho Vision-LLM."""
        from core.config import save_config
        key = (raw_key or "").strip()
        if not key or len(key) < 20 or " " in key or "\n" in key or "\r" in key:
            return {"ok": False, "error": "API Key không hợp lệ (quá ngắn hoặc chứa khoảng trắng)."}
        self.cfg["llm_api_key"] = key
        save_config(self.cfg)
        self.brain.clear_cache()
        masked = f"{key[:4]}...{key[-4:]}"
        self._emit_log(f"Đã lưu API Key mới ({masked}) — sẵn sàng Vision-LLM.")
        return {"ok": True, "masked": masked}

    def paste_key_from_clipboard(self) -> Dict[str, Any]:
        """Dán nhanh API Key từ Clipboard trên Windows ngay trong bản .exe độc lập (không cần chạy file .bat rời)."""
        from tools.paste_api_key import read_clipboard
        key = read_clipboard()
        if not key:
            return {"ok": False, "error": "Clipboard đang trống hoặc chưa có API Key hợp lệ."}
        return self.set_api_key(key)
