"""Tầng 3: Kết nối LLM đa phương thức (Vision-LLM nhìn thẳng màn hình game) + 2 Tốc độ (Fast / Smart).

Hỗ trợ đầy đủ:
- Google AI Studio (Gemini 3.8 Flash / Gemini 3.5 Flash-Lite / Gemini 3.1 Pro — chuẩn tương thích Gemini 3.x API 2026)
- OpenRouter (1 API key cho Gemini / Claude / GPT / DeepSeek)
- Offline trên PC 16GB RAM (Ollama Qwen3-4B + Qwen2.5-VL 7B / LM Studio / llama-server)
"""

import json
import re
import time
from typing import Any, Dict, Optional, Tuple

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

from vision.image_encoder import encode_screenshot_data_url
from .memory import MatchMemory
from .models import GameState, RoundPlan

SYSTEM_PROMPT_JSON = (
    "Bạn là huấn luyện viên TFT cấp Thách Đấu, điều khiển hệ thống cố vấn & tự chơi. "
    "Đọc trạng thái bàn đấu kèm dữ liệu MetaTFT thực tế và bộ nhớ ván đấu, "
    "nghĩ ngắn trong <think>...</think> rồi chỉ trả lời đúng một object JSON hợp lệ."
)

SYSTEM_PROMPT_VISION = (
    "Bạn là huấn luyện viên TFT cấp Thách Đấu có khả năng nhìn trực tiếp ảnh màn hình game. "
    "Hãy quan sát KỸ ảnh chụp bàn đấu: tướng 3D trên sàn & hàng chờ, cấp sao (1★/2★/3★), đồ đang lắp, "
    "mảnh đồ trong kho, bảng tộc/hệ bên trái, 5 ô shop, 3 lõi công nghệ (nếu có) và hướng xếp bài carry địch. "
    "Nếu OCR/OpenCV đọc thiếu hoặc sai so với ảnh thật, hãy ưu tiên những gì bạn NHÌN THẤY trong ảnh và ghi bổ sung vào trường 'vision_patch'. "
    "Suy luận ngắn gọn trong <think>...</think> rồi chỉ trả lời đúng một object JSON hợp lệ."
)


CAROUSEL_VISION_PROMPT = (
    "Đây là ảnh vòng Đi chợ (Carousel) trong TFT. Hãy nhìn vòng xoay tướng và mảnh đồ đang cầm, "
    "so sánh với đội hình & đồ BIS còn thiếu của người chơi rồi chọn 1 mục tiêu ưu tiên nhặt nhất. "
    'Trả lời đúng 1 JSON gọn: {"pick_item": "tên mảnh đồ", "pick_unit": "tên tướng (nếu thấy)", "clock_pos": "12h|3h|6h|9h", "advice": "1 câu tiếng Việt ngắn gọn chỉ rõ nhặt gì"}.'
)


def build_rag_prompt(
    state: GameState,
    memory: MatchMemory,
    tactical_plan: RoundPlan,
    has_image: bool = False,
    set19_summary: str = "",
) -> str:
    """Tạo prompt tiếng Việt chuẩn Meta-RAG (có mở rộng hướng dẫn quan sát ảnh khi bật Vision-LLM)."""
    board_str = ", ".join(u.to_short_str() for u in state.board) or "Chưa đọc được (hãy nhìn ảnh)" if has_image else (", ".join(u.to_short_str() for u in state.board) or "Trống")
    bench_str = ", ".join(u.to_short_str() for u in state.bench) or "Trống"
    items_str = ", ".join(state.items_bench) or "Không có"
    shop_str = ", ".join(f"{s.name} {s.cost}v" for s in state.available_shop()) or "Trống"
    traits_str = ", ".join(f"{k} {v}" for k, v in state.traits.items()) or "Chưa đọc được"
    streak_str = f"thắng {state.streak}" if state.streak > 0 else (f"thua {abs(state.streak)}" if state.streak < 0 else "0")

    top_comps_lines = []
    for idx, p in enumerate(tactical_plan.pivot_options[:3], 1):
        top_comps_lines.append(
            f"  {idx}) {p['name']} [MetaTFT {p['tier']}, Avg {p['avg_place']}, Carry: {p['carry']}, "
            f"Tranh bài: {p['contested']}, Điểm khớp: {p['score']}] ({p['reason']})"
        )

    craft_hint = ", ".join(f"{x['item']} ({x['comp1']}+{x['comp2']} -> {x['holder']})" for x in tactical_plan.items_to_craft) or "Chưa nên ghép"

    vision_instruction = ""
    if has_image:
        vision_instruction = (
            '\nĐÍNH KÈM ẢNH MÀN HÌNH THẬT: Quan sát trực tiếp ảnh để xác minh vòng (stage), cấp (level), vàng (gold), máu (hp), '
            '5 ô shop (observed_shop), tướng trên sàn (observed_board), hàng chờ (observed_bench), mảnh đồ/trang bị chờ (observed_items), '
            'bảng tộc/hệ bên trái và bên đứng carry địch. '
            'Bổ sung thêm trường trong JSON: "vision_notes": "tóm tắt 1 câu những gì thấy khác/quan trọng trên ảnh", '
            '"vision_patch": {"stage": "vd 3-2", "level": 6, "gold": 32, "hp": 78, "enemy_carry_side": "left|right|unknown", '
            '"observed_shop": ["5 tướng trong shop"], "observed_board": ["tướng trên sàn"], '
            '"observed_bench": ["tướng hàng chờ"], "observed_items": ["mảnh đồ/trang bị chờ"]}.\n'
        )

    if state.phase == "augment" and state.augment_choices:
        opts = "\n".join(
            f"{a.index}) {a.name} [MetaTFT: chung {a.tier_overall or '?'}, đội {a.tier_comp or '?'}]: {a.description}"
            for a in state.augment_choices
        )
        rerolled_str = f"Các ô đã roll rồi (không roll lại được): {state.augment_rerolled_slots}. " if state.augment_rerolled_slots else ""
        aug_vis_note = (
            "NHÌN TRỰC TIẾP 3 THẺ LÕI TRÊN ẢNH MÀN HÌNH: Đọc chính xác tên và mô tả hiệu ứng của cả 3 lõi (trái=#1, giữa=#2, phải=#3) "
            "cùng biểu tượng xúc xắc roll bên dưới từng thẻ. Nếu cả 3 lõi đều yếu/lệch bài và còn nút roll ở ô chưa roll, hãy điền danh sách ô nên roll vào 'reroll' (vd [1, 3]) "
            "để hệ thống bấm roll rồi đánh giá tiếp; nếu đã có lõi S/A rất hợp bài hoặc đã hết lượt roll thì để 'reroll': [] và chốt 'pick'.\n"
            if has_image else ""
        )
        s19_line = f"Cơ chế Mùa 19: {set19_summary}\n" if set19_summary else ""
        return (
            f"Vòng {state.stage}. Cấp {state.level}, Vàng {state.gold}, Máu {state.hp}. "
            f"Đội hình đang theo: {tactical_plan.target_comp} (Carry: {tactical_plan.carry}, lối chơi: {tactical_plan.action}).\n"
            f"{memory.summary_for_prompt()}\n"
            f"{s19_line}"
            f"{rerolled_str}Gợi ý sơ bộ từ OCR/MetaTFT:\n{opts}\n"
            f"{aug_vis_note}"
            'Nghĩ ngắn rồi trả JSON: {"pick": 1|2|3, "reroll": [], "observed_augments": ["tên lõi 1", "tên lõi 2", "tên lõi 3"], "reason": "lý do chọn hoặc roll lại bằng tiếng Việt", "vision_notes": ""}'
        )

    s19_line = f"Cơ chế Mùa 19: {set19_summary}\n" if set19_summary else ""
    odds_line = f"Xác suất Roll toán học: {tactical_plan.roll_odds.get('summary', '')}\n" if tactical_plan.roll_odds else ""
    miss_u = (tactical_plan.item_utility or {}).get("missing_vi") or []
    util_line = f"Hiệu ứng đồ còn thiếu: {', '.join(miss_u)}\n" if miss_u else ""
    return (
        "Kế hoạch vòng chuẩn bị: tiết kiệm/lên cấp/roll, mua tướng nào trong shop, bán tướng nào ở hàng chờ, "
        "tướng nào vào sân (in), tướng nào ra hàng chờ (out), ai là carry, ghép đồ gì cho ai (items), ai đứng hàng trước (front). "
        'Nghĩ ngắn rồi trả JSON {"action": "save|level|roll", "buy": [], "sell": [], "in": [], "out": [], "carry": "", "items": {}, "front": [], "reason": "giải thích 1-2 câu tiếng Việt súc tích"'
        + (', "vision_notes": "", "vision_patch": {}' if has_image else "")
        + "}.\n"
        f"Vòng {state.stage}. Level {state.level} (XP {state.xp_cur}/{state.xp_max}), vàng {state.gold}, máu {state.hp}, ra sân tối đa {state.max_units}. "
        f"Chuỗi: {streak_str}.\n"
        f"{memory.summary_for_prompt()}\n"
        f"{s19_line}"
        f"Top đội hình MetaTFT hợp thế trận nhất:\n" + "\n".join(top_comps_lines) + "\n"
        f"Trên sàn (OCR/OpenCV): {board_str}.\n"
        f"Hàng chờ: {bench_str}.\n"
        f"Đồ chờ: {items_str}. Đồ BIS ghép được ngay: {craft_hint}.\n"
        f"Shop: {shop_str}.\n"
        f"Tộc/hệ: {traits_str}.\n"
        f"Gợi ý toán kinh tế: {tactical_plan.action} ({tactical_plan.reasoning})\n"
        f"{odds_line}"
        f"{util_line}"
        f"{vision_instruction}"
    )


def extract_think_and_json(text: str) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Tách phần suy luận <think> và object JSON đầu tiên hợp lệ từ câu trả lời của LLM."""
    if not text:
        return "", None
    think = ""
    m_think = re.search(r"<think>(.*?)</think>", text, re.S)
    if m_think:
        think = m_think.group(1).strip()
    body = text.split("</think>")[-1].strip()
    body = re.sub(r"^```(?:json)?\s*|\s*```$", "", body, flags=re.S).strip()

    m_json = re.search(r"\{.*\}", body, re.S)
    if not m_json:
        return think, None
    try:
        obj = json.loads(m_json.group(0))
        return think, obj if isinstance(obj, dict) else None
    except Exception:
        return think, None


def _is_gemini3_or_newer(model_name: str) -> bool:
    low = (model_name or "").lower()
    return any(tok in low for tok in ("gemini-3", "gemini-4"))


def _extract_message_text(raw_content: Any) -> str:
    if isinstance(raw_content, list):
        return "\n".join(str(p.get("text", "")) for p in raw_content if isinstance(p, dict)).strip()
    return str(raw_content or "")


class LLMClient:
    """Client đa phương thức (Text + Vision) hỗ trợ 2 tầng Fast / Smart."""

    def __init__(self, config: Dict[str, Any]):
        self.cfg = config

    def is_enabled(self) -> bool:
        return bool(
            requests is not None
            and self.cfg.get("use_llm_when_available", True)
            and self.cfg.get("llm_backend", "gemini_openai") != "disabled"
            and (self.cfg.get("llm_base_url") or self.cfg.get("llm_fast_base_url") or self.cfg.get("llm_smart_base_url"))
        )

    def resolve_tier_settings(self, tier: str = "fast") -> Dict[str, Any]:
        is_smart = tier == "smart"
        base_url = (
            self.cfg.get("llm_smart_base_url") if is_smart else self.cfg.get("llm_fast_base_url")
        ) or self.cfg.get("llm_base_url", "")
        api_key = (
            self.cfg.get("llm_smart_api_key") if is_smart else self.cfg.get("llm_fast_api_key")
        ) or self.cfg.get("llm_api_key", "")
        model = (
            self.cfg.get("llm_smart_model") if is_smart else self.cfg.get("llm_fast_model")
        ) or self.cfg.get("llm_model", "gemini-3-flash-preview")
        timeout = float(
            self.cfg.get("llm_smart_timeout_sec", 14.0) if is_smart else self.cfg.get("llm_fast_timeout_sec", 7.0)
        )
        reasoning = str(
            self.cfg.get("llm_smart_reasoning", "medium") if is_smart else self.cfg.get("llm_fast_reasoning", "low")
        ).strip().lower()
        return {
            "base_url": str(base_url).strip(),
            "api_key": str(api_key).strip(),
            "model": str(model).strip(),
            "timeout": timeout,
            "reasoning": reasoning,
        }

    def build_payload(
        self,
        prompt: str,
        tier: str = "fast",
        image_data_url: Optional[str] = None,
        system_prompt: Optional[str] = None,
    ) -> Tuple[Dict[str, str], Dict[str, Any], Dict[str, Any]]:
        """Tạo (headers, payload, tier_info) đúng chuẩn OpenAI-compatible & Gemini 3.x."""
        info = self.resolve_tier_settings(tier)
        headers = {"Content-Type": "application/json"}
        if info["api_key"]:
            headers["Authorization"] = f"Bearer {info['api_key']}"
        if "openrouter.ai" in info["base_url"]:
            headers["HTTP-Referer"] = "https://github.com/tft-ai-pro"
            headers["X-Title"] = "TFT-AI-Pro v11"

        sys_msg = system_prompt or (SYSTEM_PROMPT_VISION if image_data_url else SYSTEM_PROMPT_JSON)
        if image_data_url:
            user_content: Any = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_data_url}},
            ]
        else:
            user_content = prompt

        payload: Dict[str, Any] = {
            "model": info["model"],
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": user_content},
            ],
            "max_tokens": int(self.cfg.get("llm_max_tokens", 520)),
        }

        # Chuẩn tương thích Gemini 3.x (Dec 2026): không gửi temperature với Gemini 3.x/4.x, dùng reasoning_effort
        if _is_gemini3_or_newer(info["model"]):
            if info["reasoning"] in ("low", "medium", "high"):
                payload["reasoning_effort"] = info["reasoning"]
        else:
            payload["temperature"] = float(self.cfg.get("llm_temperature", 0.15))

        return headers, payload, info

    def _post_chat(self, info: Dict[str, Any], headers: Dict[str, str], payload: Dict[str, Any]):
        r = requests.post(
            info["base_url"],
            headers=headers,
            json=payload,
            timeout=info["timeout"],
        )
        if r.status_code == 400 and "reasoning_effort" in r.text and "reasoning_effort" in payload:
            fb_payload = {k: v for k, v in payload.items() if k != "reasoning_effort"}
            r = requests.post(
                info["base_url"],
                headers=headers,
                json=fb_payload,
                timeout=info["timeout"],
            )
        return r

    def query(
        self,
        prompt: str,
        tier: str = "fast",
        screenshot=None,
        system_prompt: Optional[str] = None,
    ) -> Tuple[str, Optional[Dict[str, Any]], Dict[str, Any]]:
        """Gọi LLM (có thể kèm ảnh Vision). Trả về (think, parsed_json, meta_info)."""
        meta_info = {"model": "", "latency_ms": 0, "vision_used": False, "image_bytes": 0, "ok": False, "error": "", "rate_limited": False}
        if not self.is_enabled():
            return "", None, meta_info

        data_url = None
        if screenshot is not None:
            data_url, img_bytes = encode_screenshot_data_url(
                screenshot,
                max_width=int(self.cfg.get("vision_max_width", 1280)),
                jpeg_quality=int(self.cfg.get("vision_jpeg_quality", 78)),
            )
            meta_info["vision_used"] = bool(data_url)
            meta_info["image_bytes"] = img_bytes

        headers, payload, info = self.build_payload(
            prompt=prompt,
            tier=tier,
            image_data_url=data_url,
            system_prompt=system_prompt,
        )
        meta_info["model"] = info["model"]
        if not info["base_url"]:
            return "", None, meta_info

        t0 = time.monotonic()
        try:
            r = self._post_chat(info, headers, payload)
            meta_info["latency_ms"] = int((time.monotonic() - t0) * 1000)
            if r.status_code != 200:
                meta_info["rate_limited"] = (r.status_code == 429)
                meta_info["error"] = f"HTTP {r.status_code}: {r.text[:160]}"
                return "", None, meta_info
            data = r.json()
            content = _extract_message_text(data["choices"][0]["message"].get("content"))
            think, obj = extract_think_and_json(content)
            meta_info["ok"] = obj is not None
            if not meta_info["ok"]:
                meta_info["error"] = "AI không trả về JSON hợp lệ (thử tăng max_tokens)"
            return think, obj, meta_info
        except Exception as ex:
            meta_info["latency_ms"] = int((time.monotonic() - t0) * 1000)
            meta_info["error"] = f"{type(ex).__name__}: {str(ex)[:140]}"
            return "", None, meta_info

    def ask_text(self, prompt: str, tier: str = "fast", screenshot=None, system_prompt: str = "") -> Tuple[str, Dict[str, Any]]:
        """Hỏi đáp chiến thuật trực tiếp bằng tiếng Việt tự nhiên (dùng cho tính năng Hỏi Huấn luyện viên AI)."""
        meta_info = {"model": "", "latency_ms": 0, "ok": False, "error": ""}
        if not self.is_enabled():
            meta_info["error"] = "LLM đang tắt hoặc chưa có API Key"
            return "", meta_info
        data_url = None
        if screenshot is not None:
            data_url, _ = encode_screenshot_data_url(
                screenshot,
                max_width=int(self.cfg.get("vision_max_width", 1280)),
                jpeg_quality=int(self.cfg.get("vision_jpeg_quality", 78)),
            )
        sys_msg = system_prompt or (
            "Bạn là huấn luyện viên TFT Set 19 cấp Thách Đấu. "
            "Trả lời trực diện, thực chiến, ngắn gọn bằng tiếng Việt (tối đa 4-5 câu, có gợi ý hành động cụ thể)."
        )
        headers, payload, info = self.build_payload(prompt, tier=tier, image_data_url=data_url, system_prompt=sys_msg)
        meta_info["model"] = info["model"]
        if not info["base_url"]:
            meta_info["error"] = "Thiếu llm_base_url"
            return "", meta_info
        t0 = time.monotonic()
        try:
            r = self._post_chat(info, headers, payload)
            meta_info["latency_ms"] = int((time.monotonic() - t0) * 1000)
            if r.status_code != 200:
                meta_info["error"] = f"HTTP {r.status_code}: {r.text[:160]}"
                return "", meta_info
            raw = _extract_message_text(r.json()["choices"][0]["message"].get("content"))
            text = raw.split("</think>")[-1].strip()
            meta_info["ok"] = bool(text)
            return text, meta_info
        except Exception as ex:
            meta_info["latency_ms"] = int((time.monotonic() - t0) * 1000)
            meta_info["error"] = f"{type(ex).__name__}: {str(ex)[:140]}"
            return "", meta_info
