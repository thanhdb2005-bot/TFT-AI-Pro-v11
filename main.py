"""Điểm khởi chạy trung tâm cho TFT-AI-Pro v11 (Vanguard-Safe Ultimate) (Windows + Android, Cố vấn + Tự chơi độc lập)."""

import argparse
import platform
import time
import webbrowser

from controller.agent_loop import TFTAgent
from core.brain import TFTBrain
from core.config import load_config, save_config
from core.meta_fetcher import MetaHub
from core.vanguard_guard import vanguard_safety_audit
from vision.dpi import enable_windows_dpi_awareness


def main():
    enable_windows_dpi_awareness()
    ap = argparse.ArgumentParser(description="TFT-AI-Pro v11 (Vanguard-Safe Ultimate) — Trợ lý Cố vấn & Bot Tự chơi TFT đa nền tảng")
    ap.add_argument("--mode", choices=["advisor", "autoplay"], default=None, help="advisor (chỉ cố vấn) | autoplay (tự chơi)")
    ap.add_argument("--platform", choices=["windows", "android_adb", "android_local", "android_apk"], default=None)
    ap.add_argument("--adb-serial", default=None, help="Serial thiết bị Android (USB hoặc IP:5555)")
    ap.add_argument("--update-meta", action="store_true", help="Cập nhật dữ liệu sống từ MetaTFT/TFTactics/Data Dragon rồi thoát")
    ap.add_argument("--sync-assets", action="store_true", help="Tải toàn bộ icon Tướng & Trang bị từ Riot Data Dragon rồi thoát")
    ap.add_argument("--no-overlay", action="store_true", help="Tắt cửa sổ HUD nổi trên Windows (chỉ dùng Web Dashboard)")
    ap.add_argument("--dry-run", action="store_true", help="Chạy thử không gửi thao tác chuột/cảm ứng thật")
    ap.add_argument("--port", type=int, default=None, help="Cổng Web Dashboard (mặc định 8787)")
    ap.add_argument("--preset", choices=["apex_gemini", "ultra_gemini_pro", "openrouter_apex", "offline_16gb_pro", "tactical_only"], default=None, help="Chọn bộ não AI")
    ap.add_argument("--profile", choices=["vanguard_safe_pro", "pc_advisor_lite", "low_ram_minimal", "quota_saver"], default=None, help="Áp dụng nhanh hồ sơ cấu hình 1-click (100%% Vanguard-Safe)")
    ap.add_argument("--api-key", default=None, help="Nhập nhanh API key cho Google AI Studio / OpenRouter")
    ap.add_argument("--paste-key", action="store_true", help="Dán nhanh API key từ Clipboard rồi thoát")
    ap.add_argument("--calibrate", action="store_true", help="Mở trình căn chỉnh tọa độ trực quan 10 điểm rồi thoát")
    ap.add_argument("--image", default="", help="Dùng ảnh chụp màn hình TFT có sẵn (đi kèm --calibrate)")
    args = ap.parse_args()

    if args.paste_key:
        from tools.paste_api_key import main as paste_main
        paste_args = [args.api_key] if args.api_key else []
        raise SystemExit(paste_main(paste_args))
    if args.calibrate:
        from tools.calibrate_wizard import main as cal_main
        cal_args = []
        if args.platform:
            cal_args.extend(["--platform", args.platform])
        if args.image:
            cal_args.extend(["--image", args.image])
        raise SystemExit(cal_main(cal_args))
    cfg = load_config()
    if args.mode:
        cfg["mode"] = args.mode
    if args.platform:
        cfg["platform"] = args.platform
    if args.adb_serial is not None:
        cfg["adb_serial"] = args.adb_serial
    if args.port:
        cfg["web_port"] = args.port
    if args.profile:
        from core.profiles import apply_gameplay_profile
        apply_gameplay_profile(cfg, args.profile)
    if args.preset:
        from core.presets import apply_brain_preset
        apply_brain_preset(cfg, args.preset, api_key=args.api_key)
    elif args.api_key is not None:
        cfg["llm_api_key"] = args.api_key.strip()
    save_config(cfg)

    meta = MetaHub(ttl_hours=float(cfg.get("meta_cache_ttl_hours", 6)))
    if args.sync_assets:
        from vision.asset_downloader import DataDragonAssetManager
        DataDragonAssetManager().sync(target_set=cfg.get("tft_set"))
        return
    if args.update_meta:
        meta.refresh()
        if cfg.get("auto_sync_assets", True):
            from vision.asset_downloader import DataDragonAssetManager
            DataDragonAssetManager().sync(target_set=cfg.get("tft_set"))
        return
    # Patch Watcher: tự kiểm tra bản vá mới từ Riot Data Dragon khi khởi động
    try:
        pw = meta.check_new_patch()
        if pw.get("has_update") or meta.is_stale():
            if pw.get("has_update"):
                print(f"[Patch Watcher] Phát hiện bản vá mới ({meta.patch} -> {pw['latest_patch']})! Đang tự đồng bộ Meta...")
            meta.refresh()
    except Exception:
        pass

    brain = TFTBrain(cfg, meta=meta)
    agent = TFTAgent(cfg, brain=brain, dry_run=args.dry_run)

    # Khởi chạy Web Dashboard (dùng được trên cả Windows lẫn điện thoại Android)
    from ui.web_dashboard import start_web_dashboard
    host = cfg.get("web_host", "127.0.0.1")
    port = int(cfg.get("web_port", 8787))
    start_web_dashboard(agent, host=host, port=port)
    url = f"http://{host}:{port}"
    print(f"============================================================")
    print(f"  TFT-AI-Pro v11 (Vanguard-Safe Ultimate) ĐÃ SẴN SÀNG")
    vg = vanguard_safety_audit(cfg)
    print(f"  Bảo mật  : {vg['badge']}")
    print(f"  Nền tảng : {cfg['platform']} | Chế độ: {cfg['mode']}")
    print(f"  Meta     : Patch {meta.patch} ({len(meta.comps)} đội hình, {len(meta.unit_costs)} tướng)")
    cv_ok = bool(agent.reader.matcher and agent.reader.matcher.is_ready())
    c_cnt = len(agent.reader.matcher.bank.champions) if agent.reader.matcher else 0
    i_cnt = len(agent.reader.matcher.bank.items) if agent.reader.matcher else 0
    print(f"  OpenCV   : {'Sẵn sàng' if cv_ok else 'Chưa tải icon'} ({c_cnt} tướng, {i_cnt} trang bị)")
    print(f"  Bộ não   : {cfg.get('brain_preset', 'apex_gemini')} | Fast={cfg.get('llm_fast_model', '-')} | Smart Vision={cfg.get('llm_smart_model', '-')}")
    print(f"  Web HUD  : {url}")
    print(f"============================================================")

    agent.start_background()

    # Kích hoạt phím tắt toàn cục trên Windows (F6 Vision | F7 Đổi chế độ | F8 Dừng | F9 Tạm dừng)
    hk_mgr = None
    if platform.system() == "Windows":
        from controller.hotkeys import WindowsHotkeyManager
        hk_mgr = WindowsHotkeyManager({
            cfg.get("hotkey_loot_table", "f4"): agent.toggle_loot_table,
            cfg.get("hotkey_scout", "f5"): agent.scout_opponents,
            cfg.get("hotkey_deep_vision", "f6"): agent.deep_analyze,
            cfg.get("hotkey_toggle_mode", "f7"): lambda: agent.set_mode("autoplay" if agent.mode == "advisor" else "advisor"),
            cfg.get("hotkey_stop", "f8"): agent.stop,
            cfg.get("hotkey_pause", "f9"): agent.toggle_pause,
            cfg.get("hotkey_voice", "f10"): agent.voice.toggle,
        }, log=agent._emit_log)
        hk_mgr.start()

    if platform.system() == "Windows" and not args.no_overlay and cfg.get("enable_windows_overlay", True):
        try:
            webbrowser.open(url)
        except Exception:
            pass
        from ui.windows_overlay import WindowsOverlay
        WindowsOverlay(agent, opacity=float(cfg.get("overlay_opacity", 0.90))).run()
        if hk_mgr:
            hk_mgr.stop()
        agent.stop()
    else:
        try:
            if platform.system() == "Windows":
                webbrowser.open(url)
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            if hk_mgr:
                hk_mgr.stop()
            agent.stop()


if __name__ == "__main__":
    main()
