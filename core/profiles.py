"""Hồ sơ cấu hình 1-click tối ưu & tuân thủ 100% Riot Vanguard trên Windows PC."""

from typing import Any, Dict

GAMEPLAY_PROFILES: Dict[str, Dict[str, Any]] = {
    "vanguard_safe_pro": {
        "label": "Vanguard-Safe Pro (Cố vấn + Overlay Mũi tên + Giọng nói — 0% Rủi ro Ban)",
        "vanguard_safe_mode": True,
        "mode": "advisor",
        "dry_run_preview": True,
        "pause_on_alt_tab": True,
        "enable_clickthrough_overlay": True,
        "enable_voice_callout": True,
        "enable_audio_chime": True,
        "enable_auto_scout": False,
        "enable_carousel_vision": True,
        "enable_state_diff_cache": True,
        "dual_speed_routing": True,
        "vision_on_fast": False,
        "vision_board_hp_prefilter": True,
        "loop_interval_sec": 1.6,
    },
    "pc_advisor_lite": {
        "label": "PC Cố vấn Nhẹ máy (Tối ưu RAM 16GB đa nhiệm — 0% Rủi ro Ban)",
        "vanguard_safe_mode": True,
        "mode": "advisor",
        "dry_run_preview": False,
        "pause_on_alt_tab": True,
        "enable_clickthrough_overlay": True,
        "enable_voice_callout": False,
        "enable_audio_chime": True,
        "enable_auto_scout": False,
        "enable_carousel_vision": True,
        "enable_state_diff_cache": True,
        "dual_speed_routing": True,
        "vision_on_fast": False,
        "vision_board_hp_prefilter": True,
        "loop_interval_sec": 2.4,
    },
    "low_ram_minimal": {
        "label": "Siêu nhẹ RAM / Tắt Log (Chạy song song 10+ app trên PC 16GB)",
        "vanguard_safe_mode": True,
        "mode": "advisor",
        "dry_run_preview": False,
        "enable_clickthrough_overlay": True,
        "enable_voice_callout": False,
        "enable_audio_chime": True,
        "enable_auto_scout": False,
        "enable_carousel_vision": False,
        "enable_replay_recording": False,
        "enable_debug_snapshots": False,
        "enable_state_diff_cache": True,
        "enable_fast_rolldown": True,
        "dual_speed_routing": True,
        "vision_on_fast": False,
        "vision_board_hp_prefilter": True,
        "loop_interval_sec": 2.6,
    },
    "quota_saver": {
        "label": "Tiết kiệm Quota tối đa (Key miễn phí chơi nhiều trận)",
        "vanguard_safe_mode": True,
        "mode": "advisor",
        "enable_state_diff_cache": True,
        "dual_speed_routing": True,
        "vision_on_fast": False,
        "enable_auto_scout": False,
        "enable_carousel_vision": False,
        "smart_stages": ["2-1", "3-2", "4-2"],
        "smart_hp_threshold": 30,
        "loop_interval_sec": 2.5,
    },
}


def apply_gameplay_profile(cfg: Dict[str, Any], profile_id: str) -> Dict[str, Any]:
    # Tương thích ngược nếu gọi tên cũ pc_autoplay -> chuyển sang vanguard_safe_pro an toàn!
    if profile_id == "pc_autoplay":
        profile_id = "vanguard_safe_pro"
    prof = GAMEPLAY_PROFILES.get(profile_id)
    if not prof:
        raise ValueError(f"Hồ sơ cấu hình không tồn tại: {profile_id}")
    cfg["gameplay_profile"] = profile_id
    for k, v in prof.items():
        if k == "label":
            continue
        cfg[k] = v
    return cfg
