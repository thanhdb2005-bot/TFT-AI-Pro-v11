"""Bộ cấu hình (Preset) bộ não AI đỉnh cao 2 tốc độ + Vision cho TFT-AI-Pro v4."""

from typing import Any, Dict

BRAIN_PRESETS: Dict[str, Dict[str, Any]] = {
    "apex_gemini": {
        "label": "Apex Gemini (Đỉnh cao Tốc độ + Vision — Khuyên dùng)",
        "description": "Tầng nhanh: Gemini 3.5 Flash-Lite (~0.8s) | Tầng quyết định + Nhìn màn hình: Gemini 3 Flash (Agentic Reasoning vượt trội, khớp nhịp 25s/vòng).",
        "llm_backend": "gemini_openai",
        "llm_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "llm_fast_model": "gemini-3.5-flash-lite",
        "llm_smart_model": "gemini-3-flash-preview",
        "llm_fast_reasoning": "low",
        "llm_smart_reasoning": "medium",
        "enable_vision_llm": True,
        "vision_on_fast": False,
        "dual_speed_routing": True,
        "llm_fast_timeout_sec": 18.0,
        "llm_smart_timeout_sec": 25.0,
        "use_llm_when_available": True,
    },
    "ultra_gemini_pro": {
        "label": "Ultra Gemini 3.1 Pro (Trí tuệ Suy luận Sâu nhất — Hợp Cố vấn)",
        "description": "Tầng nhanh: Gemini 3.5 Flash-Lite | Tầng bước ngoặt + Vision: Gemini 3.1 Pro (suy luận sâu nhất, hợp chế độ Cố vấn & chọn Lõi công nghệ).",
        "llm_backend": "gemini_openai",
        "llm_base_url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "llm_fast_model": "gemini-3.5-flash-lite",
        "llm_smart_model": "gemini-3.1-pro-preview",
        "llm_fast_reasoning": "low",
        "llm_smart_reasoning": "medium",
        "enable_vision_llm": True,
        "vision_on_fast": False,
        "dual_speed_routing": True,
        "llm_fast_timeout_sec": 18.0,
        "llm_smart_timeout_sec": 30.0,
        "use_llm_when_available": True,
    },
    "openrouter_apex": {
        "label": "OpenRouter Apex (1 Key dùng mọi siêu model Cloud)",
        "description": "Tầng nhanh: google/gemini-3.5-flash-lite | Tầng bước ngoặt + Vision: google/gemini-3.8-flash (dễ đổi sang Claude / GPT trên OpenRouter).",
        "llm_backend": "openrouter",
        "llm_base_url": "https://openrouter.ai/api/v1/chat/completions",
        "llm_fast_model": "google/gemini-3.5-flash-lite",
        "llm_smart_model": "google/gemini-3.8-flash",
        "llm_fast_reasoning": "low",
        "llm_smart_reasoning": "medium",
        "enable_vision_llm": True,
        "vision_on_fast": False,
        "dual_speed_routing": True,
        "llm_fast_timeout_sec": 18.0,
        "llm_smart_timeout_sec": 25.0,
        "use_llm_when_available": True,
    },
    "offline_16gb_pro": {
        "label": "Offline PC 16GB RAM (Ollama Qwen3-4B + Qwen2.5-VL 7B)",
        "description": "Chạy 100% offline miễn phí trên máy 16GB RAM: Tầng nhanh qwen3:4b | Tầng bước ngoặt + Nhìn màn hình: qwen2.5vl:7b.",
        "llm_backend": "local_openai",
        "llm_base_url": "http://127.0.0.1:11434/v1/chat/completions",
        "llm_fast_model": "qwen3:4b",
        "llm_smart_model": "qwen2.5vl:7b",
        "llm_fast_reasoning": "",
        "llm_smart_reasoning": "",
        "enable_vision_llm": True,
        "vision_on_fast": False,
        "dual_speed_routing": True,
        "llm_fast_timeout_sec": 10.0,
        "llm_smart_timeout_sec": 18.0,
        "use_llm_when_available": True,
    },
    "tactical_only": {
        "label": "Tactical Engine Thuần (<5ms — Không cần API Key / GPU)",
        "description": "Chạy hoàn toàn bằng toán kinh tế, dữ liệu sống MetaTFT/TFTactics, bộ nhớ khóa Carry và xếp lưới 4x7.",
        "llm_backend": "disabled",
        "enable_vision_llm": False,
        "dual_speed_routing": False,
        "use_llm_when_available": False,
    },
}


def apply_brain_preset(cfg: Dict[str, Any], preset_id: str, api_key: str = None) -> Dict[str, Any]:
    """Áp dụng preset bộ não vào dict cấu hình (giữ nguyên API key cũ nếu không truyền key mới)."""
    preset = BRAIN_PRESETS.get(preset_id)
    if not preset:
        raise ValueError(f"Preset không tồn tại: {preset_id}")
    cfg["brain_preset"] = preset_id
    for k, v in preset.items():
        if k in ("label", "description"):
            continue
        cfg[k] = v
    # Đồng bộ trường llm_model cũ cho tương thích ngược
    if "llm_smart_model" in preset:
        cfg["llm_model"] = preset["llm_smart_model"]
    if api_key is not None:
        cfg["llm_api_key"] = api_key.strip()
    return cfg
