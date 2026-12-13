"""Cấu hình trung tâm cho TFT-AI-Pro (hỗ trợ cả Windows và Android)."""

import json
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

SEED_DATA_FILES = (
    "config.json",
    "custom_meta.json",
    "loot_tables.json",
    "set19_unlockables.json",
)


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def _resolve_dirs(
    frozen: Optional[bool] = None,
    meipass: Optional[str] = None,
    executable: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
) -> Tuple[Path, Path, Path]:
    r"""Trả về (BASE_DIR, BUNDLE_DATA_DIR, DATA_DIR) an toàn cho cả mã nguồn, PyInstaller --onefile và Android APK.

    - Nếu có biến môi trường `TFT_AI_DATA_DIR` (Android Chaquopy / người dùng chỉ định) -> dùng thư mục đó.
    - Nếu chạy từ file `.exe` đóng gói `--onefile` (`sys.frozen`) -> ưu tiên thư mục `data/` nằm cạnh file `.exe`
      (chế độ Portable, không bị xóa khi tắt app như `_MEIPASS`); nếu cài trong `Program Files` không ghi được thì
      tự động chuyển sang `%LOCALAPPDATA%\TFT-AI-Pro\data`.
    - Nếu chạy trực tiếp từ mã nguồn Python -> giữ nguyên `<repo>/data`.
    """
    env_map = os.environ if env is None else env
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    mei = getattr(sys, "_MEIPASS", "") if meipass is None else (meipass or "")
    exe = sys.executable if executable is None else executable

    src_root = Path(__file__).resolve().parent.parent
    base_dir = Path(mei).resolve() if (is_frozen and mei) else src_root

    env_bundle = (env_map.get("TFT_AI_BUNDLE_DATA_DIR") or "").strip()
    bundle_data_dir = Path(env_bundle).expanduser().resolve() if env_bundle else (base_dir / "data")

    env_data = (env_map.get("TFT_AI_DATA_DIR") or "").strip()
    if env_data:
        data_dir = Path(env_data).expanduser().resolve()
    elif is_frozen:
        portable_data = Path(exe).resolve().parent / "data"
        if _is_writable_dir(portable_data):
            data_dir = portable_data
        else:
            local_app = (env_map.get("LOCALAPPDATA") or "").strip()
            fallback_root = Path(local_app) if local_app else Path.home()
            data_dir = (fallback_root / "TFT-AI-Pro" / "data").resolve()
    else:
        data_dir = (src_root / "data").resolve()

    return base_dir, bundle_data_dir, data_dir


def seed_data_dir(bundle_data_dir: Optional[Path] = None, data_dir: Optional[Path] = None) -> int:
    """Sao chép các file JSON mặc định từ gói cài đặt sang DATA_DIR nếu chưa tồn tại (không bao giờ ghi đè API Key)."""
    src = Path(bundle_data_dir) if bundle_data_dir is not None else BUNDLE_DATA_DIR
    dst = Path(data_dir) if data_dir is not None else DATA_DIR
    try:
        dst.mkdir(parents=True, exist_ok=True)
    except Exception:
        return 0
    if src.resolve() == dst.resolve() or not src.exists():
        return 0
    copied = 0
    for fname in SEED_DATA_FILES:
        sfile = src / fname
        dfile = dst / fname
        if sfile.is_file() and not dfile.exists():
            try:
                shutil.copy2(sfile, dfile)
                copied += 1
            except Exception:
                pass
    return copied


def ensure_utf8_stdio() -> None:
    """Đảm bảo stdout/stderr luôn hỗ trợ in tiếng Việt UTF-8 trên Windows CMD/PowerShell/EXE (kể cả cp1252 và --noconsole)."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


ensure_utf8_stdio()
BASE_DIR, BUNDLE_DATA_DIR, DATA_DIR = _resolve_dirs()
seed_data_dir(BUNDLE_DATA_DIR, DATA_DIR)
CONFIG_FILE = DATA_DIR / "config.json"
META_CACHE_FILE = DATA_DIR / "meta_cache.json"
CUSTOM_META_FILE = DATA_DIR / "custom_meta.json"
COORD_FILE = DATA_DIR / "coords.json"


def get_config_file() -> Path:
    """Trả về đường dẫn config.json động theo môi trường hiện tại (hỗ trợ override TFT_AI_DATA_DIR khi test/chạy)."""
    return _resolve_dirs()[2] / "config.json"


DEFAULT_CONFIG: Dict[str, Any] = {
    # Chế độ hoạt động: "advisor" (chỉ đưa lời khuyên) | "autoplay" (tự chơi độc lập cả ván)
    "vanguard_safe_mode": True,        # MẶC ĐỊNH BẬT: Khóa tuyệt đối mọi input injection trên Windows -> 0% nguy cơ Vanguard ban!
    "mode": "advisor",
    "gameplay_profile": "pc_advisor_lite",
    "dry_run_preview": False,          # bật True để xem trước mũi tên thao tác trên Overlay mà không click thật

    # Nền tảng đích: "windows" | "android_adb" | "android_local"
    "platform": "windows",

    # Cài đặt ADB cho Android (cắm cáp USB hoặc Wi-Fi ADB: "192.168.1.10:5555", bỏ trống = tự chọn thiết bị đầu tiên)
    "adb_path": "adb",
    "adb_serial": "",

    # Ngôn ngữ client game để nhận diện OCR chính xác hơn: "en" | "vi" | "both"
    "client_lang": "both",

    # Cấu hình bộ não AI 2 tốc độ + Vision-LLM (mặc định: Apex Gemini 3.5 Flash-Lite + Gemini 3 Flash)
    # Preset sẵn có: "apex_gemini" | "ultra_gemini_pro" | "openrouter_apex" | "offline_16gb_pro" | "tactical_only"
    "brain_preset": "apex_gemini",
    "llm_backend": "gemini_openai",
    "llm_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "llm_api_key": "",                 # Dán API Key Google AI Studio (hoặc OpenRouter) vào đây / trên Web HUD; bỏ trống -> tự chạy Tactical Engine
    "llm_model": "gemini-3-flash-preview",   # tương thích ngược
    "llm_fast_model": "gemini-3.5-flash-lite",
    "llm_smart_model": "gemini-3-flash-preview",
    "llm_fast_base_url": "",           # bỏ trống = dùng chung llm_base_url
    "llm_smart_base_url": "",          # bỏ trống = dùng chung llm_base_url
    "llm_fast_api_key": "",            # bỏ trống = dùng chung llm_api_key
    "llm_smart_api_key": "",           # bỏ trống = dùng chung llm_api_key
    "llm_fast_reasoning": "low",       # low | medium | high (chỉ áp dụng cho model reasoning như Gemini 3.x)
    "llm_smart_reasoning": "medium",
    "llm_temperature": 0.15,
    "llm_max_tokens": 1500,
    "llm_timeout_sec": 12.0,
    "llm_fast_timeout_sec": 18.0,
    "llm_smart_timeout_sec": 25.0,
    "use_llm_when_available": True,

    # Nâng cấp 1: Vision-LLM (nhìn thẳng ảnh chụp màn hình game)
    "enable_vision_llm": True,         # tự đính kèm ảnh chụp bàn đấu cho bộ não Smart (và khi OCR/OpenCV đọc thiếu)
    "enable_augment_vision": True,     # tự cắt & gửi ảnh 3 thẻ Lõi công nghệ cho Vision-LLM đọc trực tiếp cả mô tả + quyết định roll lõi
    "auto_reroll_augments": True,      # cho phép bot tự bấm roll lại lõi yếu/lệch bài (tối đa 1 lần/ô) rồi soi lại màn hình chọn tiếp
    "enable_state_diff_cache": True,   # chỉ gọi lại LLM khi bàn đấu/shop/vàng thay đổi -> tiết kiệm 80%+ quota API
    "enable_carousel_vision": True,    # tự soi Vision gợi ý nhặt mảnh đồ ở vòng Đi chợ (X-4)
    "auto_use_consumables": True,      # tự dùng Máy sao chép tướng / Nam châm tháo đồ khi đạt điều kiện tối ưu
    "auto_reposition_board": True,     # tự kéo đổi vị trí tướng đang đứng sẵn trên sàn (vd né góc carry địch)
    "auto_relief_bench_on_roll": True, # tự bán 1 tướng 1★ rác rẻ nhất khi hàng chờ >= 8 ô lúc đang roll-down
    "vision_on_fast": False,           # bật True nếu muốn gửi ảnh ở cả vòng thường (tốn thêm ~0.5s & token)
    "vision_max_width": 1280,          # thu nhỏ cạnh dài ảnh về 1280px (~100 KB) để gửi cực nhanh
    "vision_jpeg_quality": 78,

    # Nâng cấp 2: Bộ não 2 tốc độ (Fast + Smart Router)
    "dual_speed_routing": True,
    "enable_fast_rolldown": True,      # tự phát hiện xả tiền bấm D nhanh -> tạm dừng LLM, tô Shop <30ms
    "auto_hide_trait_tag_lvl": 9,      # tự ẩn nhãn +Hệ trên thẻ Shop từ cấp 9 cho gọn mắt
    "riot_api_key": "",                # (Tùy chọn) Riot Official API key cá nhân để soi xu hướng sảnh chờ
    "smart_stages": ["2-1", "3-2", "4-1", "4-2", "4-5", "5-1"],
    "smart_hp_threshold": 35,          # HP <= 35 tự động bật bộ não Smart + Vision
    "smart_hp_drop_trigger": 14,       # vừa mất >= 14 HP trong 1 vòng -> bật Smart + Vision phân tích xoay bài/xếp vị trí

    # Cập nhật dữ liệu Meta sống từ MetaTFT + TFTactics + Riot Data Dragon + CommunityDragon
    "meta_sources": ["metatft", "tftactics", "ddragon", "cdragon"],
    "meta_cache_ttl_hours": 6,
    "tft_set": 19,

    # Nhận diện ảnh bằng OpenCV Template Matching (Icon Riot Data Dragon + mẫu chụp thực tế)
    "enable_template_matching": True,
    "auto_sync_assets": True,          # tự tải icon từ Riot Data Dragon nếu thư mục data/assets đang trống
    "vision_item_threshold": 0.66,     # ngưỡng khớp kho trang bị 10 ô (0.60 - 0.85)
    "vision_equipped_item_threshold": 0.68,
    "vision_shop_threshold": 0.62,     # ngưỡng khớp chân dung 5 ô shop
    "vision_champ_threshold": 0.58,    # ngưỡng khớp tướng trên bàn đấu & hàng chờ

    # Chiến thuật & quản trị rủi ro
    "lock_comp_stage": "3-2",          # từ vòng này trở đi ưu tiên khóa khung bài trừ khi bị tranh quá nặng
    "contested_pivot_threshold": 2,    # >= 2 nhà tranh carry chính sẽ kích hoạt gợi ý xoay bài
    "panic_hp_threshold": 32,          # dưới mức máu này chuyển sang roll xả tiền cứu top
    "min_interest_reserve": 50,        # mốc lợi tức mục tiêu khi máu an toàn

    # Tự động chơi (Auto-Play)
    "auto_accept_queue": False,        # tự bấm Tìm trận / Chấp nhận trận (mặc định tắt để an toàn)
    "auto_collect_orbs": True,         # tự nhặt cầu thưởng sau vòng quái
    "auto_equip_items": True,          # tự ghép và lắp đồ chuẩn BIS
    "auto_position": True,             # tự xếp đội hình hàng trước / hàng sau
    "human_delay_ms": [90, 240],       # độ trễ ngẫu nhiên giữa các thao tác (ms)
    "loop_interval_sec": 1.8,          # chu kỳ quét màn hình trong ván (giây)
    "hotkey_deep_vision": "f6",        # soi sâu Vision Pro ngay
    "hotkey_toggle_mode": "f7",        # đổi nhanh Cố vấn <-> Tự chơi
    "hotkey_pause": "f9",              # tạm dừng / chạy tiếp
    "hotkey_stop": "f8",               # dừng khẩn cấp

    # Tính năng nâng cao cho Windows PC (v6)
    "pause_on_alt_tab": True,          # tự ngừng mọi thao tác chuột khi Alt-Tab sang cửa sổ khác
    "human_override_sec": 5.0,         # tự nhường quyền điều khiển 5s khi phát hiện tay người di chuột
    "human_override_px": 28,           # ngưỡng dịch chuyển chuột (px) kích hoạt nhường chuột
    "enable_auto_scout": False,        # Vanguard-Safe: tắt tự bấm phím 1/3; dùng Passive Scout (bạn tự sang nhà địch rồi bấm F5)
    "auto_scout_stages": ["3-1", "4-1", "4-5"],
    "hotkey_loot_table": "f4",         # bấm F4 mở/đóng bảng tra cứu nổ hũ & phần thưởng mùa
    "hotkey_scout": "f5",              # bấm F5 để Scout thụ động sân đối thủ đang xem
    "enable_debug_snapshots": True,    # tự lưu ảnh lỗi vào data/debug/ khi OCR/OpenCV đọc trượt
    "debug_max_files": 20,             # giới hạn tối đa 20 ảnh debug để tiết kiệm ổ đĩa

    # Giao diện
    "web_host": "127.0.0.1",
    "web_port": 8787,
    "enable_windows_overlay": True,
    "enable_clickthrough_overlay": True,  # lớp phủ trong suốt xuyên chuột khoanh Shop / Lõi / Bàn 4x7
    "enable_voice_callout": True,         # đọc giọng nói & âm báo siêu gọn (F10 bật/tắt, 100% Vanguard-Safe)
    "enable_audio_chime": True,
    "enable_replay_recording": True,      # tự ghi lại ván đấu vào data/replays/ để test offline
    "vision_board_hp_prefilter": True,    # lọc ô có thanh máu trước khi khớp OpenCV -> giảm 75% CPU
    "overlay_opacity": 0.90,
}


def load_config() -> Dict[str, Any]:
    _, active_bundle_dir, active_data_dir = _resolve_dirs()
    seed_data_dir(active_bundle_dir, active_data_dir)
    active_data_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = active_data_dir / "config.json"
    cfg = dict(DEFAULT_CONFIG)
    if cfg_file.exists():
        try:
            user_cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
            if isinstance(user_cfg, dict):
                cfg.update(user_cfg)
        except Exception:
            pass
    else:
        save_config(cfg)
    return cfg


def save_config(cfg: Dict[str, Any]) -> None:
    _, _, active_data_dir = _resolve_dirs()
    active_data_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = active_data_dir / "config.json"
    cfg_file.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
