"""Cầu nối Python <-> Kotlin (Chaquopy 17.2.0) cho ứng dụng Android APK độc lập.

- Không cần Termux, không cần Root, không cần ADB không dây.
- Chỉ dùng `requests` (thuần Python) -> tương thích Python 3.13 + trang nhớ 16 KB trên Android 15/16.
- Nhận ảnh JPEG từ Android MediaProjection API trực tiếp trong bộ nhớ RAM và trả gợi ý JSON ngay lập tức.
"""

import json
import os
import threading
from typing import Any, Dict, Optional

_LOCK = threading.Lock()
_SERVER = None
_AGENT = None
_URL = ""
_PREV_ENV: Optional[Dict[str, Optional[str]]] = None


def start_server(data_dir: str, bundled_data_dir: str = "", port: int = 8787) -> str:
    """Khởi động máy chủ Web HUD cục bộ `http://127.0.0.1:<port>` và tải trước MetaHub ở luồng nền."""
    global _SERVER, _AGENT, _URL, _PREV_ENV
    with _LOCK:
        if _SERVER is not None and _AGENT is not None:
            return _URL

        _PREV_ENV = {
            "TFT_AI_DATA_DIR": os.environ.get("TFT_AI_DATA_DIR"),
            "TFT_AI_BUNDLE_DATA_DIR": os.environ.get("TFT_AI_BUNDLE_DATA_DIR"),
        }
        os.environ["TFT_AI_DATA_DIR"] = str(data_dir)
        if bundled_data_dir:
            os.environ["TFT_AI_BUNDLE_DATA_DIR"] = str(bundled_data_dir)

        from core.config import load_config, save_config, seed_data_dir
        from core.meta_fetcher import MetaHub
        from core.brain import TFTBrain
        from controller.agent_loop import TFTAgent
        from ui.web_dashboard import start_web_dashboard
        from pathlib import Path

        if bundled_data_dir:
            seed_data_dir(Path(bundled_data_dir), Path(data_dir))
        else:
            seed_data_dir()

        cfg = load_config()
        cfg["vanguard_safe_mode"] = True
        cfg["platform"] = "android_apk"
        cfg["mode"] = "advisor"
        cfg["enable_template_matching"] = False
        cfg["enable_windows_overlay"] = False
        cfg["enable_clickthrough_overlay"] = False
        cfg["web_host"] = "127.0.0.1"
        cfg["web_port"] = int(port)
        save_config(cfg)

        meta = MetaHub(ttl_hours=float(cfg.get("meta_cache_ttl_hours", 6)))
        brain = TFTBrain(cfg, meta=meta)
        agent = TFTAgent(cfg, brain=brain, log=lambda m: None)
        srv = start_web_dashboard(agent, host="127.0.0.1", port=int(port))
        agent.start_background()

        # Tự làm mới dữ liệu MetaTFT ở luồng nền nếu cache cũ (không chặn khởi động UI APK)
        def _bg_refresh():
            try:
                if meta.is_stale():
                    meta.refresh(log=agent._emit_log)
                    brain.planner.load()
                    brain.planner.register_units(list(meta.unit_costs.keys()))
            except Exception:
                pass

        threading.Thread(target=_bg_refresh, daemon=True).start()

        _AGENT = agent
        _SERVER = srv
        _URL = f"http://127.0.0.1:{int(port)}"
        return _URL


def submit_frame_jpeg(jpeg_bytes: Any, force_smart: bool = True) -> str:
    """Nhận byte[] JPEG từ Kotlin FloatingHudService, chạy Vision-LLM và trả JSON tóm tắt cho thanh nổi."""
    with _LOCK:
        agent = _AGENT
    if agent is None:
        return json.dumps({"ok": False, "error": "Backend chưa khởi động"}, ensure_ascii=False)

    raw = bytes(jpeg_bytes) if jpeg_bytes is not None else b""
    res = agent.push_screen_frame(raw, analyze=True, force_smart=bool(force_smart))
    if not res.get("ok"):
        return json.dumps(res, ensure_ascii=False)

    pl = res.get("plan") or {}
    compact = {
        "ok": True,
        "comp": pl.get("target_comp") or "-",
        "carry": pl.get("carry") or "-",
        "action": str(pl.get("action") or "save").upper(),
        "buy": pl.get("buy") or [],
        "tier": str(pl.get("brain_tier") or "tactical").upper(),
        "vision_used": bool(pl.get("vision_used")),
        "latency_ms": int(pl.get("latency_ms") or 0),
        "reason": str(pl.get("reasoning") or "")[:180],
        "error": str(pl.get("llm_error") or ""),
    }
    return json.dumps(compact, ensure_ascii=False)


def is_running() -> bool:
    with _LOCK:
        return _SERVER is not None and _AGENT is not None


def stop_server() -> None:
    global _SERVER, _AGENT, _URL, _PREV_ENV
    with _LOCK:
        if _AGENT is not None:
            try:
                _AGENT.stop()
            except Exception:
                pass
        if _SERVER is not None:
            try:
                _SERVER.shutdown()
                _SERVER.server_close()
            except Exception:
                pass
        if _PREV_ENV is not None:
            for key, prev_val in _PREV_ENV.items():
                if prev_val is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = prev_val
            _PREV_ENV = None
        _AGENT = None
        _SERVER = None
        _URL = ""
