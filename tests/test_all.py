import time
"""Bộ kiểm thử toàn diện cho TFT-AI-Pro v2 (MetaHub, TacticalEngine, MatchMemory, Validator, Agent Auto-Play, Web API, Dataset)."""

import json
import os
import platform
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controller.agent_loop import TFTAgent
from core.brain import TFTBrain
from core.config import DEFAULT_CONFIG, seed_data_dir
from core.llm_client import build_rag_prompt, extract_think_and_json
from core.memory import MatchMemory
from core.meta_fetcher import MetaHub
from core.models import AugmentOption, GameState, RoundPlan, ShopSlot, UnitState
from core.validator import merge_and_validate
from training.generate_dataset import generate_dataset
from vision.coords import CoordMapper
from vision.ocr_reader import ScreenReader


def run_all_tests():
    proj_root = Path(__file__).resolve().parent.parent
    prev_data_dir = os.environ.get("TFT_AI_DATA_DIR")
    prev_bundle_dir = os.environ.get("TFT_AI_BUNDLE_DATA_DIR")
    with tempfile.TemporaryDirectory() as isolated_data_dir:
        os.environ["TFT_AI_DATA_DIR"] = isolated_data_dir
        os.environ["TFT_AI_BUNDLE_DATA_DIR"] = str(proj_root / "data")
        seed_data_dir(proj_root / "data", Path(isolated_data_dir))
        try:
            _run_all_tests_impl()
        finally:
            if prev_data_dir is None:
                os.environ.pop("TFT_AI_DATA_DIR", None)
            else:
                os.environ["TFT_AI_DATA_DIR"] = prev_data_dir
            if prev_bundle_dir is None:
                os.environ.pop("TFT_AI_BUNDLE_DATA_DIR", None)
            else:
                os.environ["TFT_AI_BUNDLE_DATA_DIR"] = prev_bundle_dir


def _run_all_tests_impl():
    cfg = dict(DEFAULT_CONFIG)
    cfg["use_llm_when_available"] = False  # test deterministic hybrid logic first
    meta = MetaHub(cache_path=Path(tempfile.gettempdir()) / "nonexistent_meta_cache.json")

    # 1. Test MetaHub recipes & bilingual Vietnamese->English normalization
    assert meta.craft_result("B.F. Sword", "Chain Vest") == "Edge of Night"
    assert meta.craft_result("Áo Choàng Bạc", "Giáp Lưới") == "Gargoyle Stoneplate"
    assert meta.normalize_name("Nước Mắt Nữ Thần") == "Tear of the Goddess"
    assert len(meta.comps) >= 6
    print("[PASS] 1. MetaHub recipes & bilingual VI->EN mapping")

    # 2. Test TacticalEngine: Comp matching, BIS crafting, 4x7 positioning, economy
    brain = TFTBrain(cfg, meta=meta)
    st_43 = GameState(
        stage="4-3",
        phase="planning",
        level=7,
        xp_cur=38,
        xp_max=60,
        gold=56,
        hp=58,
        max_units=7,
        streak=3,
        board=[
            UnitState("Ekko", stars=2, cost=3, items=["Evenshroud"]),
            UnitState("Neeko", stars=1, cost=3),
            UnitState("Evelynn", stars=3, cost=1),
            UnitState("Gragas", stars=2, cost=2),
            UnitState("Viego", stars=1, cost=3),
        ],
        bench=[
            UnitState("K'Sante", stars=2, cost=1, slot=0),
            UnitState("Qiyana", stars=2, cost=4, items=["Edge of Night"], slot=1),
            UnitState("Swain", stars=1, cost=2, slot=2),
        ],
        items_bench=["Tear of the Goddess", "Sparring Gloves", "Chain Vest", "Negatron Cloak"],
        shop=[
            ShopSlot(0, "Kennen", 1),
            ShopSlot(1, "Bard", 3),
            ShopSlot(2, "Qiyana", 4),
            ShopSlot(3, "Graves", 1),
            ShopSlot(4, "Neeko", 3),
        ],
    )
    plan = brain.decide(st_43)
    assert plan.target_comp == "Renegade Qiyana", f"Expected Renegade Qiyana, got {plan.target_comp}"
    assert plan.carry == "Qiyana"
    assert "Qiyana" in plan.buy and "Kennen" in plan.buy
    assert "Swain" in plan.sell and "Qiyana" not in plan.sell
    assert any(c["item"] == "Hand of Justice" and c["holder"] == "Qiyana" for c in plan.items_to_craft), plan.items_to_craft
    assert any(c["item"] == "Gargoyle Stoneplate" and c["holder"] == "Ekko" for c in plan.items_to_craft), plan.items_to_craft
    assert "Ekko" in plan.positions and plan.positions["Ekko"][0] == 0  # Tank front row 0
    print(f"[PASS] 2. TacticalEngine comp/items/shop/grid -> {plan.target_comp} | craft={plan.items_to_craft}")

    # 3. Test Validator blocking dumb LLM hallucinations (wrong buy, selling locked carry, saving at low HP)
    mem = MatchMemory(locked_comp="Renegade Qiyana", locked_carry="Qiyana", lock_confidence=0.8, lock_stage="3-2")
    st_low = GameState(
        stage="4-6", level=8, gold=34, hp=22, max_units=8,
        board=[UnitState("Ekko", 2, 3), UnitState("Qiyana", 2, 4, items=["Edge of Night"])],
        bench=[UnitState("Qiyana", 1, 4, slot=0), UnitState("Swain", 1, 2, slot=1)],
        shop=[ShopSlot(0, "Kennen", 1), ShopSlot(1, "Gragas", 2)],
    )
    tactical_low = brain.tactical.build_plan(st_low, mem)
    dumb_llm = {
        "action": "save",               # Dumb at 22 HP!
        "buy": ["Jhin", "Kennen"],      # Jhin is NOT in shop!
        "sell": ["Qiyana", "Swain"],    # Trying to sell locked carry Qiyana!
        "carry": "Ahri",                # Trying to flip-flop carry!
    }
    merged = merge_and_validate(st_low, tactical_low, dumb_llm, "nghĩ linh tinh", mem, meta, cfg)
    assert merged.action == "roll", f"Validator must block save at 22 HP, got {merged.action}"
    assert "Jhin" not in merged.buy and "Kennen" in merged.buy
    assert "Qiyana" not in merged.sell and "Swain" in merged.sell
    assert merged.carry == "Qiyana"
    assert len(merged.warnings) >= 2
    print(f"[PASS] 3. Validator blocked all 4 LLM hallucinations -> warnings={len(merged.warnings)}")

    # 4. Test Contested Pivot Detection (3 enemies contesting Ahri -> shifts away from K/DA Ahri)
    mem_open = MatchMemory()
    st_pivot = GameState(
        stage="3-2", level=6, gold=40, hp=75, max_units=6,
        board=[UnitState("Neeko", 1, 3), UnitState("Ekko", 2, 3), UnitState("Evelynn", 2, 1)],
        items_bench=["B.F. Sword", "Chain Vest", "Tear of the Goddess", "Sparring Gloves"],
        contested_units={"Ahri": 3, "Qiyana": 0},
    )
    plan_pivot = brain.tactical.build_plan(st_pivot, mem_open)
    assert plan_pivot.target_comp != "K/DA Ahri Akali"
    print(f"[PASS] 4. Contested Pivot Detection -> chose '{plan_pivot.target_comp}' instead of contested Ahri")

    # 5. Test Augment Selection + RAG prompt parsing
    st_aug = GameState(
        stage="3-2", phase="augment", level=6, gold=30, hp=78, max_units=6,
        board=[UnitState("Kayle", 2, 2), UnitState("Olaf", 2, 1), UnitState("Mordekaiser", 1, 3)],
        augment_choices=[
            AugmentOption(1, "Recombobulator", "Transform board", "B"),
            AugmentOption(2, "Rolling For Days", "Gain 10 free rerolls", "S"),
            AugmentOption(3, "Cognitive Tax", "Gain 8 gold", "B"),
        ],
    )
    plan_aug = brain.decide(st_aug)
    assert plan_aug.augment_pick == 2, f"Expected augment 2 (Rolling For Days), got {plan_aug.augment_pick}"
    prompt = build_rag_prompt(st_aug, brain.memory, plan_aug)
    assert "Rolling For Days" in prompt
    th, obj = extract_think_and_json("<think>chọn lõi 2</think>\n```json\n{\"pick\": 2}\n```")
    assert th == "chọn lõi 2" and obj == {"pick": 2}
    print("[PASS] 5. Augment ranking & LLM response parser")

    # 6. Test OCR Fuzzy Matcher (English + Vietnamese typos) & Dual-Platform Coords
    coords_win = CoordMapper("windows_16_9", 1920, 1080)
    coords_and = CoordMapper("android_wide", 2400, 1080)
    reader = ScreenReader(meta, coords_win)
    assert reader.fuzzy_match("Qiyanna 4v", reader._unit_vocab) == "Qiyana"
    assert reader.fuzzy_match("Ekk0", reader._unit_vocab) == "Ekko"
    assert coords_win.board_px(0, 3) != coords_and.board_px(0, 3)
    print("[PASS] 6. OCR fuzzy matching & Windows/Android coordinate mapping")

    # 7. Test Full Autonomous Agent Loop (Advisor -> Auto-Play dry-run across multiple rounds)
    agent = TFTAgent(cfg, brain=TFTBrain(cfg, meta=meta), dry_run=True, log=lambda m: None)
    agent.set_mode("advisor")
    p_adv = agent.step_with_state(st_43)
    assert p_adv.target_comp == "Renegade Qiyana"
    agent.set_mode("autoplay")
    p_auto = agent.step_with_state(st_43)
    assert p_auto.target_comp == "Renegade Qiyana"
    p_auto_aug = agent.step_with_state(st_aug)
    assert p_auto_aug.augment_pick == 2
    print("[PASS] 7. TFTAgent Dual Mode (Advisor + Autonomous Auto-Play execution)")

    # 8. Test Web Dashboard HTTP API (GET /, /api/state, POST /api/mode, POST /api/simulate)
    from ui.web_dashboard import start_web_dashboard
    srv = start_web_dashboard(agent, host="127.0.0.1", port=18787)
    try:
        html = urllib.request.urlopen("http://127.0.0.1:18787/").read().decode("utf-8")
        assert "TFT-AI-Pro v11" in html and "applyProfile()" in html and "toggleVoice()" in html and "solveAnvil()" in html
        st_api = json.loads(urllib.request.urlopen("http://127.0.0.1:18787/api/state").read().decode("utf-8"))
        assert st_api["mode"] == "autoplay"
        req = urllib.request.Request(
            "http://127.0.0.1:18787/api/mode",
            data=json.dumps({"mode": "advisor"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        res = json.loads(urllib.request.urlopen(req).read().decode("utf-8"))
        assert res["ok"] is True and res["mode"] == "advisor"
    finally:
        srv.shutdown()
    print("[PASS] 8. Web Dashboard HTTP API (PC + Android HUD)")

    # 9. Test Dataset Generator for Qwen3 LoRA fine-tuning
    tmp_jsonl = Path(tempfile.gettempdir()) / "test_tft_train.jsonl"
    generate_dataset(num_samples=25, seed=7, out_path=tmp_jsonl)
    lines = tmp_jsonl.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 25
    sample_rec = json.loads(lines[0])
    assert len(sample_rec["messages"]) == 3 and "<think>" in sample_rec["messages"][2]["content"]
    tmp_jsonl.unlink(missing_ok=True)
    print("[PASS] 9. Dataset generator (Qwen3 SFT JSONL)")


    # 10. Test OpenCV Template Matching end-to-end on a synthetic 1920x1080 TFT screen!
    import cv2
    import numpy as np
    from PIL import Image
    from vision.asset_downloader import DataDragonAssetManager
    from vision.template_matcher import VisualTemplateMatcher

    with tempfile.TemporaryDirectory() as tmp_assets:
        mgr = DataDragonAssetManager(Path(tmp_assets))

        def _make_distinct_icon(seed: int, base_bgr: tuple) -> np.ndarray:
            r = np.random.default_rng(seed)
            img = np.zeros((64, 64, 3), dtype=np.uint8)
            img[:, :] = base_bgr
            # Add distinct geometric pattern so TM_CCOEFF_NORMED + HSV hist separates icons cleanly
            cv2.circle(img, (int(r.integers(18, 46)), int(r.integers(18, 46))), int(r.integers(10, 22)),
                       (int(r.integers(0, 255)), int(r.integers(0, 255)), int(r.integers(0, 255))), -1)
            cv2.rectangle(img, (8, 8), (int(r.integers(28, 56)), int(r.integers(28, 56))),
                          (int(r.integers(0, 255)), int(r.integers(0, 255)), int(r.integers(0, 255))), 3)
            cv2.line(img, (6, 58), (58, int(r.integers(6, 30))), (255, 255, 255), 3)
            return img

        champ_specs = {
            "Ekko": (101, (180, 140, 40)),
            "Qiyana": (202, (40, 180, 140)),
            "Ahri": (303, (160, 40, 200)),
            "Kennen": (404, (200, 60, 60)),
        }
        item_specs = {
            "B.F. Sword": (505, (30, 190, 230)),
            "Chain Vest": (606, (170, 170, 170)),
            "Edge of Night": (707, (190, 50, 160)),
        }
        mf = {"patch": "19.1c-test", "champions": {}, "items": {}}
        champ_imgs = {}
        for nm, (sd, col) in champ_specs.items():
            ic = _make_distinct_icon(sd, col)
            champ_imgs[nm] = ic
            fp = mgr.champ_dir / f"{nm}.png"
            cv2.imwrite(str(fp), ic)
            mf["champions"][nm] = {"file": f"champions/{nm}.png", "cost": 3}

        item_imgs = {}
        for nm, (sd, col) in item_specs.items():
            ic = _make_distinct_icon(sd, col)
            item_imgs[nm] = ic
            fn = nm.replace(" ", "_").replace(".", "") + ".png"
            fp = mgr.item_dir / fn
            cv2.imwrite(str(fp), ic)
            mf["items"][nm] = {"file": f"items/{fn}", "is_component": nm != "Edge of Night"}

        mgr.manifest_file.write_text(json.dumps(mf), encoding="utf-8")

        # Synthesize a 1920x1080 TFT board frame with dark noisy background + placed units/items/shop + 3★ gold badge
        canvas = np.full((1080, 1920, 3), (28, 34, 42), dtype=np.uint8)
        cm = CoordMapper("windows_16_9", 1920, 1080)

        def _paste(icon_bgr, cx, cy, size):
            res = cv2.resize(icon_bgr, (size, size), interpolation=cv2.INTER_AREA)
            x1, y1 = cx - size // 2, cy - size // 2
            canvas[y1:y1 + size, x1:x1 + size] = res

        # Place Ekko on board (0, 3) with Green HP bar + Gold 3★ badge + Edge of Night equipped
        bx, by = cm.board_px(0, 3)
        _paste(champ_imgs["Ekko"], bx, by, 60)
        # Draw green HP bar + bright gold 3-star badge above Ekko
        canvas[by - 78:by - 70, bx - 30:bx + 30] = (40, 230, 50)   # green HP bar (BGR)
        canvas[by - 95:by - 80, bx - 26:bx + 26] = (20, 225, 250)  # gold 3★ badge (BGR)
        # Draw equipped item Edge of Night right above HP bar at slot 0
        strip_w = int(1920 * 0.038)
        _paste(item_imgs["Edge of Night"], bx - strip_w + 14, by - int(1080 * 0.072), 20)

        # Place Qiyana on bench slot 1
        qx, qy = cm.bench_px(1)
        _paste(champ_imgs["Qiyana"], qx, qy, 56)

        # Place B.F. Sword & Chain Vest on item bench slots 0 and 1
        ix0, iy0 = cm.item_px(0)
        ix1, iy1 = cm.item_px(1)
        _paste(item_imgs["B.F. Sword"], ix0, iy0, 32)
        _paste(item_imgs["Chain Vest"], ix1, iy1, 32)

        # Place Ahri & Kennen portraits in Shop slots 0 and 2
        sx0, sy0 = cm.shop_px(0)
        sx2, sy2 = cm.shop_px(2)
        _paste(champ_imgs["Ahri"], sx0, sy0 - 20, 68)
        _paste(champ_imgs["Kennen"], sx2, sy2 - 20, 68)

        pil_screen = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
        matcher = VisualTemplateMatcher(meta, cm, config=cfg, asset_mgr=mgr)
        assert matcher.is_ready()

        st_vis = GameState(stage="4-2", phase="planning", level=7, max_units=7, gold=40, hp=65)
        st_vis = matcher.enrich_state(pil_screen, st_vis)

        board_names = [u.name for u in st_vis.board]
        bench_names = [u.name for u in st_vis.bench]
        shop_names = [s.name for s in st_vis.shop]
        assert "Ekko" in board_names, f"Board mismatch: {board_names}"
        ekko_u = next(u for u in st_vis.board if u.name == "Ekko")
        assert ekko_u.stars == 3, f"Expected 3★ Ekko, got {ekko_u.stars}★"
        assert "Edge of Night" in ekko_u.items, f"Equipped items mismatch: {ekko_u.items}"
        assert "Qiyana" in bench_names, f"Bench mismatch: {bench_names}"
        assert "B.F. Sword" in st_vis.items_bench and "Chain Vest" in st_vis.items_bench, f"Items bench mismatch: {st_vis.items_bench}"
        assert "Ahri" in shop_names and "Kennen" in shop_names, f"Shop portraits mismatch: {shop_names}"
        print(f"[PASS] 10. OpenCV Template Matching E2E -> board={[(u.name, u.stars, u.items) for u in st_vis.board]}, "
              f"bench={bench_names}, items={st_vis.items_bench}, shop={shop_names}")


    # 11. Test Vision Image Encoder & Gemini 3.x Multimodal Payload Compliance (no temperature for Gemini 3.x!)
    from vision.image_encoder import encode_screenshot_data_url
    from core.llm_client import LLMClient
    from core.presets import apply_brain_preset

    cfg_v4 = dict(DEFAULT_CONFIG)
    apply_brain_preset(cfg_v4, "apex_gemini", api_key="TEST_KEY_123")
    big_img = Image.new("RGB", (2560, 1440), color=(30, 50, 90))
    data_url, nbytes = encode_screenshot_data_url(big_img, max_width=1280, jpeg_quality=78)
    assert data_url and data_url.startswith("data:image/jpeg;base64,") and 1000 < nbytes < 150000
    client = LLMClient(cfg_v4)
    hdrs, pay_smart, info_s = client.build_payload("test prompt", tier="smart", image_data_url=data_url)
    assert info_s["model"] == "gemini-3-flash-preview"
    assert "temperature" not in pay_smart, "Gemini 3.x must omit temperature!"
    assert pay_smart["reasoning_effort"] == "medium"
    assert isinstance(pay_smart["messages"][1]["content"], list) and pay_smart["messages"][1]["content"][1]["type"] == "image_url"
    _, pay_fast, info_f = client.build_payload("test prompt", tier="fast", image_data_url=None)
    assert info_f["model"] == "gemini-3.5-flash-lite" and pay_fast["reasoning_effort"] == "low"
    # Offline preset (Ollama Qwen) should keep temperature and omit reasoning_effort
    cfg_off = dict(DEFAULT_CONFIG)
    apply_brain_preset(cfg_off, "offline_16gb_pro")
    _, pay_off, info_off = LLMClient(cfg_off).build_payload("test", tier="smart", image_data_url=data_url)
    assert info_off["model"] == "qwen2.5vl:7b" and "temperature" in pay_off and "reasoning_effort" not in pay_off
    print(f"[PASS] 11. Vision Encoder ({nbytes}B JPEG) & Gemini 3.x / Ollama Multimodal Payload Compliance")

    # 12. Test Dual-Speed BrainRouter escalation triggers & graceful fallback
    from core.brain_router import BrainRouter
    router = BrainRouter(cfg_v4)
    mem_r = MatchMemory()
    # Normal round (3-3, 82 HP, board visible) -> fast tier
    st_norm = GameState(stage="3-3", phase="planning", level=6, gold=42, hp=82, max_units=6, board=[UnitState("Ekko", 2, 3)])
    tp_norm = brain.tactical.build_plan(st_norm, mem_r)
    tier_n, vis_n, reason_n = router.select_route(st_norm, mem_r, tp_norm, has_screenshot=True)
    assert tier_n == "fast" and vis_n is False, f"Expected fast, got {tier_n}/{vis_n}"
    # Critical round (4-2 roll-down OR Augment OR HP <= 35 OR empty board) -> smart + vision!
    st_crit = GameState(stage="4-2", phase="augment", level=8, gold=44, hp=30, max_units=8, board=[UnitState("Ekko", 2, 3)], augment_choices=[AugmentOption(1, "Rolling For Days")])
    tp_crit = brain.tactical.build_plan(st_crit, mem_r)
    tier_c, vis_c, reason_c = router.select_route(st_crit, mem_r, tp_crit, has_screenshot=True)
    assert tier_c == "smart" and vis_c is True and "Lõi" in reason_c and "Máu" in reason_c
    # No API key on cloud preset -> instant tactical fallback without network wait!
    cfg_nokey = dict(DEFAULT_CONFIG)
    apply_brain_preset(cfg_nokey, "apex_gemini", api_key="")
    tier_nk, vis_nk, _ = BrainRouter(cfg_nokey).select_route(st_crit, mem_r, tp_crit, has_screenshot=True)
    assert tier_nk == "tactical" and vis_nk is False
    print(f"[PASS] 12. Dual-Speed BrainRouter (normal->fast, critical->smart_vision, no-key->tactical)")

    # 13. Test Vision-LLM Patch Application (enemy carry counter-positioning + live Web API /api/brain & /api/deep_analyze)
    st_vp = GameState(stage="4-5", level=8, gold=30, hp=45, max_units=8, board=[UnitState("Ekko", 2, 3), UnitState("Qiyana", 2, 4)])
    tp_vp = brain.tactical.build_plan(st_vp, MatchMemory())
    tp_vp.positions["Qiyana"] = [3, 6]  # Qiyana on right corner
    llm_vis_resp = {
        "action": "roll",
        "carry": "Qiyana",
        "vision_notes": "Thấy carry địch đứng góc phải nên đảo Qiyana sang trái.",
        "vision_patch": {"enemy_carry_side": "right", "observed_items": ["B.F. Sword", "Chain Vest"]},
    }
    res_vp = merge_and_validate(st_vp, tp_vp, llm_vis_resp, "vision ok", MatchMemory(), meta, cfg_v4)
    assert res_vp.positions["Qiyana"] == [3, 0], f"Expected counter-positioned col 0, got {res_vp.positions['Qiyana']}"
    assert res_vp.vision_notes.startswith("Thấy carry địch")
    assert st_vp.items_bench == ["B.F. Sword", "Chain Vest"]

    # Test /api/brain preset switch & /api/deep_analyze via HTTP
    srv2 = start_web_dashboard(agent, host="127.0.0.1", port=18788)
    try:
        req_b = urllib.request.Request(
            "http://127.0.0.1:18788/api/brain",
            data=json.dumps({"preset": "ultra_gemini_pro"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        rb = json.loads(urllib.request.urlopen(req_b).read().decode("utf-8"))
        assert rb["ok"] is True and rb["smart_model"] == "gemini-3.1-pro-preview"
        req_d = urllib.request.Request(
            "http://127.0.0.1:18788/api/deep_analyze",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        rd = json.loads(urllib.request.urlopen(req_d).read().decode("utf-8"))
        assert "brain_tier" in rd and "latency_ms" in rd
    finally:
        srv2.shutdown()
    print("[PASS] 13. Vision Patch Counter-Positioning & Live Web API (/api/brain, /api/deep_analyze)")


    # 14. Test MetaTFT v5 dict-name cleaning & Gemini JSON 'reason' extraction
    from core.meta_fetcher import _clean_api_name
    assert _clean_api_name({"name": "DA_KDA19", "type": "trait", "score": 4.86}) == "K/DA"
    assert _clean_api_name({"name": "DA_Lillia19", "type": "unit", "score": 4.46}) == "Lillia"
    assert _clean_api_name("TFT19_Item_InfinityEdge") == "Infinity Edge"
    merged_reason = merge_and_validate(
        st_43,
        brain.tactical.build_plan(st_43, MatchMemory()),
        {"action": "save", "carry": "Qiyana", "reason": "Giữ mốc 50 vàng ở 4-3 để slow roll Qiyana 3 sao."},
        "",  # Empty <think>, simulating Gemini native thinking!
        MatchMemory(),
        meta,
        cfg_v4,
    )
    assert "[AI] Giữ mốc 50 vàng" in merged_reason.reasoning, merged_reason.reasoning
    print("[PASS] 14. MetaTFT dict-name parser fix & Gemini native JSON 'reason' display")

    # 15. Test Interactive Coach Q&A, Quick 3-Augment Picker & Match History Analytics
    from core.match_history import MatchHistoryStore
    with tempfile.TemporaryDirectory() as hdir:
        hs = MatchHistoryStore(Path(hdir) / "hist.json")
        hs.add(1, "Renegade Qiyana", "Qiyana", "advisor")
        hs.add(4, "K/DA Ahri Akali", "Ahri", "advisor")
        hs.add(6, "Classical Jhin Flex", "Jhin", "autoplay")
        sm = hs.summary()
        assert sm["games"] == 3 and sm["top4_rate"] == 66.7 and sm["win_rate"] == 33.3

    coach_res = brain.ask_coach("Có nên xoay bài không?", st_43)
    assert coach_res["ok"] and len(coach_res["answer"]) > 15
    aug_res = brain.evaluate_augments(["Recombobulator", "Rolling For Days", "Cognitive Tax"], st_43)
    assert aug_res["ok"] and aug_res["pick"] == 2 and aug_res["picked_name"] == "Rolling For Days"
    print(f"[PASS] 15. Coach Q&A, Quick 3-Augment Picker (#{aug_res['pick']} {aug_res['picked_name']}) & MatchHistory")

    # 16. Test v5 Live Web APIs (/api/coach, /api/augment, /api/quick_update, /api/history) & Hotkeys import
    from controller.hotkeys import WindowsHotkeyManager
    hk_test = WindowsHotkeyManager({}, log=lambda m: None)
    assert hk_test.start() is (platform.system() == "Windows")
    hk_test.stop()
    srv3 = start_web_dashboard(agent, host="127.0.0.1", port=18789)
    try:
        for ep, payload, check_key in [
            ("/api/coach", {"question": "Đồ chuẩn cho Qiyana là gì?"}, "answer"),
            ("/api/augment", {"augments": ["Cognitive Tax", "Jeweled Lotus", "Recombobulator"]}, "picked_name"),
            ("/api/quick_update", {"contested": {"Qiyana": 2}, "items_bench": ["B.F. Sword", "Chain Vest"]}, "target_comp"),
            ("/api/history", {"placement": 2, "notes": "test v5"}, "summary"),
        ]:
            rq = urllib.request.Request(
                f"http://127.0.0.1:18789{ep}",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            rp = json.loads(urllib.request.urlopen(rq).read().decode("utf-8"))
            assert check_key in rp, f"Missing {check_key} in {ep}: {rp}"
    finally:
        srv3.shutdown()
    print("[PASS] 16. v5 Live Web APIs (/api/coach, /api/augment, /api/quick_update, /api/history) & Hotkeys")


    # 17. Test WindowTracker & InputDriver Window Offset + Alt-Tab Guard + Human Mouse Override
    from vision.window_tracker import WindowTracker, WindowRect
    from controller.input_driver import InputDriver

    wt = WindowTracker()
    assert wt.find_game_window() is None  # non-Windows safe no-op
    fake_cursor = [100, 100]
    fake_focused = [True]
    drv = InputDriver(
        platform="windows",
        dry_run=False,
        human_override_sec=2.0,
        human_override_px=25,
        cursor_pos_fn=lambda: tuple(fake_cursor),
        is_focused_fn=lambda: fake_focused[0],
        pause_on_alt_tab=True,
        vanguard_safe_mode=False,
        log=lambda m: None,
    )
    drv.set_window_offset(120, 40)
    assert drv._to_screen(10, 20) == (130, 60)
    # Alt-Tab away -> can_act() must return False!
    fake_focused[0] = False
    assert drv.can_act() is False
    fake_focused[0] = True
    # Simulate bot placed mouse at (100, 100), then human moves mouse to (260, 180) -> triggers override!
    drv._last_bot_pos = (100, 100)
    fake_cursor[0], fake_cursor[1] = 260, 180
    assert drv.check_human_override() is True and drv.human_override_remaining() > 0.5
    assert drv.can_act() is False
    print("[PASS] 17. Window Offset, Alt-Tab Guard & Human Mouse Override")

    # 18. Test Full Match Lifecycle Detector (accept, lobby, carousel, planning, combat, ended, loading)
    from vision.lifecycle import LifecycleDetector
    lc = LifecycleDetector()
    assert lc.detect(None, ocr_center_text="Chấp nhận trận đấu", stage="", shop_count=0) == "accept"
    assert lc.detect(None, ocr_center_text="Victory - Chơi lại", stage="", shop_count=0) == "ended"
    assert lc.detect(None, ocr_center_text="Tìm trận", stage="", shop_count=0) == "lobby"
    assert lc.detect(None, ocr_center_text="", stage="3-4", shop_count=0) == "carousel"
    assert lc.detect(None, ocr_center_text="", stage="4-2", shop_count=5) == "planning"
    assert lc.detect(None, ocr_center_text="", stage="4-2", shop_count=0, prev_phase="planning") == "combat"
    dark_img = Image.new("RGB", (320, 180), color=(8, 8, 10))
    assert lc.detect(dark_img, ocr_center_text="", stage="", shop_count=0) == "loading"
    print("[PASS] 18. Full Match Lifecycle Detector (7 phases verified)")

    # 19. Test Auto-Scouting Engine (presses 1/3 + Space, aggregates contested units & enemy carry side)
    from controller.scouter import OpponentScouter
    pressed_keys = []
    class _MockDriver:
        def press_key(self, key, **kw):
            pressed_keys.append(key)
            return True
    class _MockCap:
        def grab(self):
            return Image.new("RGB", (640, 360), color=(40, 60, 80))
    class _MockLLM:
        def is_enabled(self):
            return True
        def query(self, prompt, tier="fast", screenshot=None):
            return "", {"enemy_units": ["Qiyana", "Ekko"], "enemy_carry_side": "right", "notes": "Nhà địch đánh Qiyana góc phải"}, {"ok": True}

    cfg_sc = dict(DEFAULT_CONFIG)
    cfg_sc["platform"] = "windows"
    cfg_sc["vanguard_safe_mode"] = False
    cfg_sc["enable_auto_scout"] = True
    scouter = OpponentScouter(_MockCap(), _MockDriver(), _MockLLM(), cfg_sc, log=lambda m: None)
    st_sc = GameState(stage="4-1", phase="planning", level=7, gold=40, hp=65)
    assert scouter.should_auto_scout(st_sc) is True
    sc_res = scouter.scout_now(st_sc, num_boards=2)
    assert sc_res["ok"] and pressed_keys == ["1", "3", "space"]
    assert st_sc.contested_units["Qiyana"] == 2 and st_sc.enemy_carry_side == "right"
    assert scouter.should_auto_scout(st_sc) is False  # doesn't double-scout same stage
    print(f"[PASS] 19. Opponent Auto-Scouting ({pressed_keys} -> contested={st_sc.contested_units}, side={st_sc.enemy_carry_side})")

    # 20. Test Bounded Debug Snapshot Manager (auto-prunes to max_files!)
    from vision.debug_snapshot import DebugSnapshotManager
    with tempfile.TemporaryDirectory() as ddir:
        dsm = DebugSnapshotManager(Path(ddir), max_files=3, min_interval_sec=0.0)
        assert dsm.should_save("3-2", "planning", shop_count=0, board_count=5) == "empty_shop"
        assert dsm.should_save("3-2", "combat", shop_count=0, board_count=0) is None
        sample_im = Image.new("RGB", (1920, 1080), color=(20, 30, 40))
        for idx_s in range(5):
            dsm.save(sample_im, f"test_{idx_s}", {"stage": f"3-{idx_s}"})
        assert dsm.count() == 3, f"Expected pruned to 3, got {dsm.count()}"
    print("[PASS] 20. Bounded Debug Snapshot Manager (rotation & disk cap verified)")

    # 21. Test ClickThroughOverlay import safety & /api/scout endpoint
    from ui.clickthrough_overlay import ClickThroughOverlay
    ct = ClickThroughOverlay(None, agent)
    assert ct.create() is False  # non-Windows safe no-op
    srv4 = start_web_dashboard(agent, host="127.0.0.1", port=18790)
    try:
        st_v6 = json.loads(urllib.request.urlopen("http://127.0.0.1:18790/api/state").read().decode("utf-8"))
        assert "debug_snapshots" in st_v6 and "game_focused" in st_v6 and "human_override_sec" in st_v6
        rq_sc = urllib.request.Request(
            "http://127.0.0.1:18790/api/scout",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        rp_sc = json.loads(urllib.request.urlopen(rq_sc).read().decode("utf-8"))
        assert "ok" in rp_sc
    finally:
        srv4.shutdown()
    print("[PASS] 21. ClickThroughOverlay safety & v6 Web API (/api/scout, telemetry)")


    # 22. Test Set 19 Opening Encounters (Beat Drop vs Prismatic Tour) & Unlockable Tracker
    from core.set19_mechanics import Set19Tracker
    s19 = Set19Tracker()
    assert s19.detect_encounter_from_text("Khởi đầu trận: Beat Drop - nhận hòm đồ ở 40 máu") == "beat_drop"
    assert s19.panic_hp_adjustment() == -4
    assert s19.set_encounter("prismatic_tour") is True and s19.panic_hp_adjustment() == +4
    alerts = s19.evaluate_unlockables(
        GameState(stage="3-2", level=6, gold=52, board=[UnitState("Ekko", 2, 3)], bench=[UnitState("Qiyana", 1, 4)]),
        target_core_units=["Qiyana", "Ekko"],
    )
    assert any("Qiyana" in a for a in alerts) and "Mốc tích lũy 50 vàng (Mở khóa nhịp Fast 8)" in s19.unlocked_ready
    print(f"[PASS] 22. Set 19 Opening Encounters & Unlockable Tracker -> {alerts[0]}")

    # 23. Test Radiant Item Priority & Magnetic Remover Warning
    st_rad = GameState(
        stage="4-1", level=7, gold=40, hp=60, max_units=7,
        board=[
            UnitState("Qiyana", 2, 4, items=["Edge of Night", "Hand of Justice", "Bloodthirster"]),
            UnitState("Ekko", 2, 3),
        ],
        items_bench=["Radiant Guinsoo's Rageblade", "Magnetic Remover"],
    )
    pl_rad = brain.tactical.build_plan(st_rad, MatchMemory())
    assert any(c["item"] == "Radiant Guinsoo's Rageblade" for c in pl_rad.items_to_craft), pl_rad.items_to_craft
    assert any("Magnetic Remover" in w for w in pl_rad.warnings), pl_rad.warnings
    print("[PASS] 23. Radiant Item Priority & Magnetic Remover Advice")

    # 24. Test Smart Incremental Roll-Down (roll 1 step -> re-scan shop -> buy hit unit -> repeat!)
    roll_events = []
    shop_seq = [
        [ShopSlot(0, "Qiyana", 4), ShopSlot(1, "Bard", 3)],
        [ShopSlot(0, "Ekko", 3), ShopSlot(1, "Taric", 1)],
    ]
    class _RollDriver:
        platform = "windows"
        def press_key(self, key, **kw):
            roll_events.append(f"key:{key}")
            return True
        def click(self, x, y, **kw):
            roll_events.append(f"click:{kw.get('label','')}")
            return True
        def drag(self, *a, **kw):
            return True
    class _RollCap:
        def grab(self):
            return Image.new("RGB", (1920, 1080), color=(20, 20, 20))
    class _RollReader:
        def read_state(self, img, prev_state=None):
            slots = shop_seq.pop(0) if shop_seq else []
            return GameState(stage="4-2", phase="planning", level=7, gold=20, hp=25, shop=slots)

    ag_roll = TFTAgent(cfg, brain=TFTBrain(cfg, meta=meta), dry_run=True, log=lambda m: None)
    ag_roll.driver = _RollDriver()
    ag_roll.capture = _RollCap()
    ag_roll.reader = _RollReader()
    st_r0 = GameState(stage="4-2", phase="planning", level=7, gold=24, hp=24, bench=[UnitState("Kennen", 1, 1)])
    pl_r0 = RoundPlan(action="roll", roll_budget=6, buy=[], target_comp="Renegade Qiyana", carry="Qiyana")
    done_r = ag_roll.execute_plan(st_r0, pl_r0)
    assert any("Roll trúng mua Qiyana" in x for x in done_r) and any("Roll trúng mua Ekko" in x for x in done_r), done_r
    print(f"[PASS] 24. Smart Incremental Roll-Down -> {done_r}")

    # 25. Test Post-Match Autopsy & Patch Watcher + /api/quick_update encounter
    from core.match_history import analyze_match_autopsy
    autopsy_str = analyze_match_autopsy(
        placement=6,
        state=GameState(stage="5-1", level=7, gold=44, hp=0, contested_units={"Qiyana": 3}),
        memory=MatchMemory(),
    )
    assert "44v" in autopsy_str and "3 nhà tranh" in autopsy_str, autopsy_str
    pw_offline = meta.check_new_patch()
    assert "current_patch" in pw_offline and "has_update" in pw_offline

    srv5 = start_web_dashboard(agent, host="127.0.0.1", port=18791)
    try:
        rq_enc = urllib.request.Request(
            "http://127.0.0.1:18791/api/quick_update",
            data=json.dumps({"encounter": "beat_drop", "contested": {"Qiyana": 1}}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        rp_enc = json.loads(urllib.request.urlopen(rq_enc).read().decode("utf-8"))
        assert "target_comp" in rp_enc
        rq_h = urllib.request.Request(
            "http://127.0.0.1:18791/api/history",
            data=json.dumps({"placement": 6, "notes": "test autopsy"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        rp_h = json.loads(urllib.request.urlopen(rq_h).read().decode("utf-8"))
        assert rp_h["ok"] and len(rp_h["record"]["autopsy"]) > 5
    finally:
        srv5.shutdown()
    print(f"[PASS] 25. Post-Match Autopsy ('{autopsy_str}') & Patch Watcher")


    # 26. Test Augment Reroll Evaluation (weak/mismatched augments -> reroll slots; strong S-tier -> no reroll)
    st_aug_weak = GameState(
        stage="3-2", phase="augment", level=6, gold=34, hp=72,
        board=[UnitState("Ekko", 2, 3), UnitState("Qiyana", 1, 4)],
        augment_choices=[
            AugmentOption(1, "Recombobulator", tier_overall="B", avg_place=4.55),
            AugmentOption(2, "Cognitive Tax", tier_overall="B", avg_place=4.48),
            AugmentOption(3, "Tiny Titans", tier_overall="B", avg_place=4.45),
        ],
    )
    pl_aug_weak = brain.tactical.build_plan(st_aug_weak, MatchMemory())
    assert 1 in pl_aug_weak.augment_rerolls and 2 in pl_aug_weak.augment_rerolls, pl_aug_weak.augment_rerolls

    st_aug_strong = GameState(
        stage="3-2", phase="augment", level=6, gold=34, hp=72,
        board=[UnitState("Ekko", 2, 3), UnitState("Qiyana", 1, 4)],
        augment_choices=[
            AugmentOption(1, "Recombobulator", tier_overall="B", avg_place=4.55),
            AugmentOption(2, "Jeweled Lotus", tier_overall="S", avg_place=4.08),
            AugmentOption(3, "Cognitive Tax", tier_overall="B", avg_place=4.48),
        ],
    )
    pl_aug_strong = brain.tactical.build_plan(st_aug_strong, MatchMemory())
    assert pl_aug_strong.augment_pick == 2 and pl_aug_strong.augment_rerolls == [], pl_aug_strong
    print(f"[PASS] 26. Augment Reroll Decision (weak -> reroll {pl_aug_weak.augment_rerolls}; strong -> pick #2 without reroll)")

    # 27. Test Auto-Play Augment Reroll -> Re-capture -> Vision Re-evaluation -> Final Pick!
    aug_clicks = []
    class _AugDriver:
        platform = "windows"
        def click(self, x, y, **kw):
            aug_clicks.append((x, y, kw.get("label", "")))
            return True
        def drag(self, *a, **kw):
            return True
        def press_key(self, *a, **kw):
            return True
    class _AugCap:
        def grab(self):
            return Image.new("RGB", (1920, 1080), color=(30, 30, 50))
    class _AugReader:
        def read_state(self, img, prev_state=None):
            # After rerolling slot #1, slot #1 becomes Level Up! (S-tier)
            return GameState(
                stage="3-2", phase="augment", level=6, gold=34, hp=72,
                augment_choices=[
                    AugmentOption(1, "Level Up!", tier_overall="S", avg_place=3.95),
                    AugmentOption(2, "Cognitive Tax", tier_overall="B", avg_place=4.48),
                    AugmentOption(3, "Recombobulator", tier_overall="B", avg_place=4.55),
                ],
            )

    ag_aug = TFTAgent(cfg, brain=TFTBrain(cfg, meta=meta), dry_run=True, log=lambda m: None)
    ag_aug.driver = _AugDriver()
    ag_aug.capture = _AugCap()
    ag_aug.reader = _AugReader()
    st_a0 = GameState(
        stage="3-2", phase="augment", level=6, gold=34, hp=72,
        augment_choices=[
            AugmentOption(1, "Recombobulator", tier_overall="B", avg_place=4.55),
            AugmentOption(2, "Cognitive Tax", tier_overall="B", avg_place=4.48),
            AugmentOption(3, "Tiny Titans", tier_overall="A", avg_place=4.25),
        ],
    )
    pl_a0 = RoundPlan(augment_pick=3, augment_rerolls=[1])
    done_a = ag_aug.execute_plan(st_a0, pl_a0)
    assert any("Roll lại lõi #1" in x for x in done_a) and any("Chọn lõi #1" in x for x in done_a), done_a
    assert 1 in st_a0.augment_rerolled_slots
    print(f"[PASS] 27. Auto-Play Augment Reroll -> Re-capture -> Final Pick -> {done_a}")


    # 28. Test State-Diff Cache & QuotaGuard HTTP 429 Backoff (Fix #1 + Feature 1)
    from core.quota_guard import QuotaGuard, compute_state_fingerprint
    br_q = TFTBrain(cfg, meta=meta)
    st_q1 = GameState(stage="3-2", level=6, gold=34, hp=72, board=[UnitState("Ekko", 2, 3)])
    p1 = br_q.decide(st_q1)
    p2 = br_q.decide(st_q1)
    assert p1.cached_hit is False and p2.cached_hit is True and br_q.quota.cache_hits == 1
    qg = QuotaGuard(base_backoff_sec=0.05, max_backoff_sec=0.2)
    w1 = qg.record_rate_limit()
    assert w1 == 0.05 and qg.is_cooling_down() is True
    qg.record_success()
    assert qg.is_cooling_down() is False
    print("[PASS] 28. State-Diff Cache (0 duplicate API calls) & QuotaGuard 429 Backoff")

    # 29. Test Fix #3 (Validator preserves augment_rerolls) & Fix #6a (Set 19 summary injected into LLM prompt)
    tp_rr = RoundPlan(augment_pick=3, augment_rerolls=[1, 2])
    merged_rr = merge_and_validate(st_aug_weak, tp_rr, None, "", MatchMemory(), meta, cfg)
    assert merged_rr.augment_rerolls == [1, 2], merged_rr.augment_rerolls
    prompt_s19 = build_rag_prompt(st_43, MatchMemory(), brain.tactical.build_plan(st_43, MatchMemory()), set19_summary="Opening Encounter: Beat Drop")
    assert "Beat Drop" in prompt_s19
    print("[PASS] 29. Validator preserves augment_rerolls & Set 19 summary injected into RAG prompt")

    # 30. Test Fix #2 (Radiant single-item drag), Fix #4 (Swap units_out/units_in & Board Reposition), Fix #5 (hover + E sell)
    v9_ops = []
    class _V9Driver:
        platform = "windows"
        dry_run = False
        def hover(self, x, y, **kw):
            v9_ops.append(f"hover:{kw.get('label','')}")
            return True
        def click(self, x, y, **kw):
            v9_ops.append(f"click:{kw.get('label','')}")
            return True
        def drag(self, x1, y1, x2, y2, **kw):
            v9_ops.append(f"drag:{kw.get('label','')}")
            return True
        def press_key(self, key, **kw):
            v9_ops.append(f"key:{key}:{kw.get('label','')}")
            return True
        def human_override_remaining(self):
            return 0.0
        def set_window_offset(self, ox, oy):
            pass
        def can_act(self):
            return True

    ag_v9 = TFTAgent(cfg, brain=TFTBrain(cfg, meta=meta), dry_run=False, log=lambda m: None)
    ag_v9.driver = _V9Driver()
    st_v9 = GameState(
        stage="4-2", phase="planning", level=7, gold=30, hp=60, max_units=7,
        board=[UnitState("Swain", 1, 2, slot=2), UnitState("Qiyana", 2, 4, slot=27)],  # Qiyana at (3,6)
        bench=[UnitState("Ekko", 2, 3, slot=0), UnitState("Taric", 1, 1, slot=1)],
        items_bench=["Radiant Edge of Night", "Champion Duplicator"],
    )
    pl_v9 = RoundPlan(
        action="save",
        sell=["Taric"],
        units_in=["Ekko"],
        units_out=["Swain"],
        carry="Qiyana",
        positions={"Qiyana": [3, 0], "Ekko": [0, 2]},  # Counter-position Qiyana from (3,6) -> (3,0)!
        items_to_craft=[{"item": "Radiant Edge of Night", "comp1": "Radiant Edge of Night", "comp2": "(Đồ Ánh Sáng/Tạo tác)", "holder": "Qiyana"}],
        use_consumables=[{"item": "Champion Duplicator", "target": "Qiyana", "reason": "test"}],
    )
    done_v9 = ag_v9.execute_plan(st_v9, pl_v9)
    assert any("hover:" in op for op in v9_ops) and any("key:e:" in op for op in v9_ops), v9_ops
    assert any("Hoán đổi Ekko" in d for d in done_v9), done_v9
    assert any("Đảo Qiyana -> (3,0)" in d for d in done_v9), done_v9
    assert any("Lắp Radiant Edge of Night" in d for d in done_v9), done_v9
    assert any("Dùng Champion Duplicator" in d for d in done_v9), done_v9
    print(f"[PASS] 30. Hover+E Sell, Swap In/Out, Board Reposition, Radiant Single-Drag & Consumables -> {done_v9}")

    # 31. Test Feature 3b: Bench Relief during Smart Roll-Down (bench >= 8 sells cheapest 1★ trash before rolling!)
    relief_ops = []
    class _RelDriver(_V9Driver):
        def hover(self, x, y, **kw):
            relief_ops.append(f"hover:{kw.get('label','')}")
            return True
        def press_key(self, key, **kw):
            relief_ops.append(f"key:{key}:{kw.get('label','')}")
            return True
    ag_rel = TFTAgent(cfg, brain=TFTBrain(cfg, meta=meta), dry_run=False, log=lambda m: None)
    ag_rel.driver = _RelDriver()
    ag_rel.capture = _RollCap()
    ag_rel.reader = _RollReader()
    full_bench = [UnitState(f"Core{i}", 2, 3, slot=i) for i in range(7)] + [UnitState("Taric", 1, 1, slot=7), UnitState("Graves", 1, 1, slot=8)]
    st_rel = GameState(stage="4-2", phase="planning", level=7, gold=12, hp=28, bench=full_bench)
    pl_rel = RoundPlan(action="roll", roll_budget=4, buy=[], target_comp="Renegade Qiyana", carry="Qiyana")
    done_rel = ag_rel.execute_plan(st_rel, pl_rel)
    assert any("Xả hàng chờ bán Taric" in d for d in done_rel), done_rel
    print(f"[PASS] 31. Bench Space Relief during Smart Roll-Down -> {done_rel}")

    # 32. Test Feature 4 (Traits Panel Parser + Scoring) & Feature 5b (Champion Duplicator planner)
    parsed_tr = reader.parse_traits_text("5 K/DA\nTrue Damage 3\n2/4 Bruiser")
    assert parsed_tr.get("K/DA") == 5 and parsed_tr.get("True Damage") == 3 and parsed_tr.get("Bruiser") == 2, parsed_tr
    st_dup = GameState(
        stage="4-1", level=8, gold=30, hp=60,
        board=[UnitState("Qiyana", 1, 4)],
        bench=[UnitState("Qiyana", 1, 4)],
        items_bench=["Champion Duplicator"],
    )
    pl_dup = brain.tactical.build_plan(st_dup, MatchMemory())
    assert any(c["item"] == "Champion Duplicator" and c["target"] == "Qiyana" for c in pl_dup.use_consumables), pl_dup.use_consumables
    print(f"[PASS] 32. Traits Panel OCR Parser ({parsed_tr}) & Champion Duplicator Planner")

    # 33. Test Feature 2 (Dry-Run Visual Preview builder) & Feature 6 (1-Click Gameplay Profiles)
    from core.profiles import apply_gameplay_profile
    prev_steps = ag_v9.build_action_preview(st_v9, pl_v9)
    assert len(prev_steps) >= 2 and prev_steps[0]["step"] == 1
    cfg_prof = dict(DEFAULT_CONFIG)
    apply_gameplay_profile(cfg_prof, "quota_saver")
    assert cfg_prof["enable_carousel_vision"] is False and cfg_prof["smart_hp_threshold"] == 30
    print(f"[PASS] 33. Dry-Run Visual Preview ({len(prev_steps)} steps) & 1-Click Gameplay Profiles")

    # 34. Test Feature 5a (Carousel Vision Advice once per carousel stage)
    br_car = TFTBrain(cfg_v4, meta=meta)
    class _MockCarLLM:
        calls = 0
        def is_enabled(self): return True
        def query(self, prompt, tier="fast", screenshot=None):
            self.calls += 1
            return "", {"pick_item": "Sparring Gloves", "clock_pos": "3h", "advice": "Nhặt Găng Đấu Tập ở hướng 3h cho Qiyana"}, {"ok": True, "model": "gemini-3.5-flash-lite", "rate_limited": False}
    br_car.llm = _MockCarLLM()
    st_car = GameState(stage="3-4", phase="carousel", level=6, gold=30, hp=65, board=[UnitState("Qiyana", 1, 4)])
    pl_car = br_car.decide(st_car, screenshot=Image.new("RGB", (640, 360), color=(40, 20, 60)))
    assert "3h" in pl_car.carousel_advice and br_car.llm.calls == 1
    print(f"[PASS] 34. Carousel Vision Advice -> '{pl_car.carousel_advice}'")

    # 35. Test v9 Live Web APIs (/api/profile, /api/dry_run, safe HTTP 400 on malformed JSON)
    srv6 = start_web_dashboard(agent, host="127.0.0.1", port=18792)
    try:
        # Bad JSON must return HTTP 400 cleanly (Fix #8c)
        rq_bad = urllib.request.Request("http://127.0.0.1:18792/api/mode", data=b"{not-valid-json", headers={"Content-Type": "application/json"}, method="POST")
        got_400 = False
        try:
            urllib.request.urlopen(rq_bad)
        except urllib.error.HTTPError as he:
            got_400 = (he.code == 400)
        assert got_400, "Expected HTTP 400 on malformed JSON!"

        rq_pr = urllib.request.Request("http://127.0.0.1:18792/api/profile", data=json.dumps({"profile": "pc_autoplay"}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        rp_pr = json.loads(urllib.request.urlopen(rq_pr).read().decode("utf-8"))
        assert rp_pr["ok"] and rp_pr["profile"] == "vanguard_safe_pro"

        rq_dr = urllib.request.Request("http://127.0.0.1:18792/api/dry_run", data=json.dumps({"enabled": True}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        rp_dr = json.loads(urllib.request.urlopen(rq_dr).read().decode("utf-8"))
        assert rp_dr["ok"] and rp_dr["dry_run"] is True

        st_v9_api = json.loads(urllib.request.urlopen("http://127.0.0.1:18792/api/state").read().decode("utf-8"))
        assert "quota" in st_v9_api and "preview_actions" in st_v9_api and st_v9_api["dry_run"] is True
    finally:
        srv6.shutdown()
    print("[PASS] 35. v9 Live Web APIs (/api/profile, /api/dry_run, Quota Telemetry & Safe HTTP 400)")


    # 36. Test Vanguard-Safe Guard (Windows real input strictly blocked, autoplay blocked, passive scout uses 0 keystrokes!)
    from core.vanguard_guard import vanguard_safety_audit
    cfg_vg = dict(DEFAULT_CONFIG)
    cfg_vg["platform"] = "windows"
    cfg_vg["vanguard_safe_mode"] = True
    audit = vanguard_safety_audit(cfg_vg)
    assert audit["compliant"] is True and audit["zero_input_injection"] is True and audit["zero_memory_read"] is True
    drv_vg = InputDriver(platform="windows", dry_run=False, vanguard_safe_mode=True, log=lambda m: None)
    assert drv_vg.can_act() is False and drv_vg.click(100, 100) is False and drv_vg.press_key("d") is False
    ag_vg = TFTAgent(cfg_vg, brain=TFTBrain(cfg_vg, meta=meta), dry_run=False, log=lambda m: None)
    assert ag_vg.set_mode("autoplay") is False and ag_vg.mode == "advisor"
    # Passive Scout must take 1 screenshot and press 0 keys!
    vg_keys = []
    class _ZeroKeyDrv:
        def press_key(self, k, **kw): vg_keys.append(k); return True
    sc_vg = OpponentScouter(_MockCap(), _ZeroKeyDrv(), _MockLLM(), cfg_vg, log=lambda m: None)
    st_vg = GameState(stage="4-1", phase="planning")
    assert sc_vg.should_auto_scout(st_vg) is False
    res_vg = sc_vg.scout_now(st_vg)
    assert res_vg["ok"] and res_vg["passive"] is True and vg_keys == [] and res_vg["shots"] == 1
    print("[PASS] 36. Vanguard-Safe Lock (0 input injection, autoplay blocked on Win, Passive Scout 0 keys)")

    # 37. Test Bugfix #1 (DPI Awareness safe import) & Bugfix #2 (paste_api_key.py clean CLI)
    from vision.dpi import enable_windows_dpi_awareness
    dpi_ok = enable_windows_dpi_awareness()
    assert (dpi_ok is False) if platform.system() != "Windows" else isinstance(dpi_ok, bool)
    proj_root = Path(__file__).resolve().parent.parent
    bat6 = (proj_root / "6-Dan-API-Key-Tu-Clipboard.bat").read_text(encoding="utf-8")
    assert "paste_api_key.py" in bat6 and "Get-Clipboard" not in bat6
    req_txt = (proj_root / "requirements.txt").read_text(encoding="utf-8")
    assert "pyautogui" not in req_txt.lower(), "pyautogui must not be installed by default!"
    print("[PASS] 37. DPI Awareness helper, Fixed 6-bat (paste_api_key.py) & Zero-PyAutoGUI requirements")

    # 38. Test Bugfix #3 (3D Trapezoidal Board Grid — row 3 wider than row 0!) & 4-Point Calibration Interpolation
    from vision.coords import PROFILES, build_profile_from_calibration_points
    cm_3d = CoordMapper("windows_16_9", 1920, 1080)
    r0_w = cm_3d.board_px(0, 6)[0] - cm_3d.board_px(0, 0)[0]
    r3_w = cm_3d.board_px(3, 6)[0] - cm_3d.board_px(3, 0)[0]
    assert r3_w > r0_w + 100, f"Expected trapezoidal 3D board (r3={r3_w} > r0={r0_w})"
    cal_prof = build_profile_from_calibration_points(
        PROFILES["windows_16_9"],
        (0.32, 0.41), (0.68, 0.41), (0.26, 0.65), (0.74, 0.65),
        (0.29, 0.91), (0.71, 0.91), (0.22, 0.74), (0.77, 0.74), (0.15, 0.68), (0.15, 0.30),
    )
    assert len(cal_prof["points"]["board"]) == 4 and len(cal_prof["points"]["shop_click"]) == 5 and len(cal_prof["points"]["bench"]) == 9
    print(f"[PASS] 38. 3D Trapezoidal Grid (row0={r0_w}px -> row3={r3_w}px) & 4-Point Calibration Interpolation")

    # 39. Test Bugfix #5 (StateLedger reconciles Vision observed_board & consolidates 3x1★ -> 2★)
    from core.state_ledger import StateLedger
    st_led = GameState(stage="3-5", level=7, max_units=7, board=[], bench=[])
    merged_led = merge_and_validate(
        st_led,
        brain.tactical.build_plan(st_led, MatchMemory()),
        {
            "action": "save",
            "carry": "Qiyana",
            "vision_patch": {"observed_board": [{"name": "Qiyana", "stars": 2, "items": ["Edge of Night"]}, "Ekko"]},
        },
        "vision board fix",
        MatchMemory(),
        meta,
        cfg_v4,
    )
    assert len(st_led.board) == 2 and st_led.board[0].name == "Qiyana" and st_led.board[0].stars == 2
    st_up = GameState(board=[UnitState("Ekko", 1, 3)], bench=[UnitState("Ekko", 1, 3), UnitState("Ekko", 1, 3)])
    StateLedger(meta).consolidate_star_ups(st_up)
    assert len(st_up.board) == 1 and st_up.board[0].stars == 2 and len(st_up.bench) == 0
    print("[PASS] 39. Hybrid StateLedger (Vision observed_board applied & 3x1★ -> 2★ star-up consolidation)")

    # 40. Test Bugfix #6 (Board Repositioning Mutual Swap A<->B drags ONCE without reversing!)
    swap_drags = []
    class _SwapDrv(_V9Driver):
        def drag(self, x1, y1, x2, y2, **kw):
            swap_drags.append(kw.get("label", ""))
            return True
    ag_sw = TFTAgent(cfg, brain=TFTBrain(cfg, meta=meta), dry_run=False, log=lambda m: None)
    ag_sw.driver = _SwapDrv()
    st_sw = GameState(
        stage="4-5", phase="planning", level=7, max_units=7,
        board=[UnitState("Qiyana", 2, 4, slot=21), UnitState("Ahri", 2, 4, slot=27)],  # (3,0) and (3,6)
    )
    pl_sw = RoundPlan(action="save", carry="Qiyana", positions={"Qiyana": [3, 6], "Ahri": [3, 0]})
    ag_sw.execute_plan(st_sw, pl_sw)
    assert len(swap_drags) == 1, f"Expected single drag for mutual swap A<->B, got {swap_drags}"
    print(f"[PASS] 40. Mutual Swap Reversal Bug Fixed ({swap_drags})")

    # 41. Test Innovation #3 (Hypergeometric Roll & Pool Calculator)
    from core.odds_calc import analyze_carry_roll_odds
    od = analyze_carry_roll_odds("Qiyana", unit_cost=4, level=8, gold=30, owned_copies=1, contested_players=1, xp_to_next=16)
    assert 0.0 < od["prob_hit_1_pct"] <= 100.0 and od["needed_copies"] == 2 and od["prob_after_level_pct"] is not None
    od_empty = analyze_carry_roll_odds("Qiyana", unit_cost=4, level=8, gold=20, owned_copies=2, contested_players=4)
    assert "KHÔNG ĐỦ" in od_empty["pool_warning"] or "cạn bể" in od_empty["pool_warning"]
    print(f"[PASS] 41. Hypergeometric Roll Odds -> {od['summary']}")

    # 42. Test Innovation #4 (CommunityDragon Zero-Hardcode Dynamic Parser)
    from core.cdragon_sync import parse_cdragon_payload
    mock_cd_en = {
        "sets": {
            "19": {
                "number": 19,
                "champions": [{"apiName": "TFT19_Zoe", "name": "Zoe", "cost": 4, "traits": ["Prismatic"]}],
                "traits": [{"apiName": "TFT19_Prismatic", "name": "Prismatic", "effects": [{"minUnits": 3}, {"minUnits": 5}]}],
            }
        },
        "items": [
            {"apiName": "TFT19_Augment_Tour", "name": "Prismatic Encore", "desc": "<b>Gain</b> 12 gold."},
            {"apiName": "TFT_Item_RadiantSword", "name": "Radiant Deathblade"},
        ],
    }
    mock_cd_vi = {
        "sets": {"19": {"number": 19, "champions": [{"apiName": "TFT19_Zoe", "name": "Zoe"}], "traits": [{"apiName": "TFT19_Prismatic", "name": "Lăng Kính"}]}},
        "items": [{"apiName": "TFT_Item_RadiantSword", "name": "Kiếm Tử Thần Ánh Sáng"}],
    }
    parsed_cd = parse_cdragon_payload(mock_cd_en, mock_cd_vi, target_set=19)
    assert parsed_cd["ok"] and parsed_cd["unit_costs"]["Zoe"] == 4 and parsed_cd["trait_breakpoints"]["Prismatic"] == [3, 5]
    assert parsed_cd["vi_to_en"]["lăng kính"] == "Prismatic" and "Radiant Deathblade" in parsed_cd["radiant_items"]
    print(f"[PASS] 42. CommunityDragon Dynamic Parser (Set {parsed_cd['set_number']}, breakpoints={parsed_cd['trait_breakpoints']})")

    # 43. Test Innovation #5 (Voice Assistant Callout Builder + Deduplication)
    from ui.voice_assistant import VoiceAssistant
    va = VoiceAssistant(enabled=True, audio_chime=False, cooldown_sec=60.0, log=lambda m: None)
    pl_va = RoundPlan(action="roll", roll_budget=16, buy=["Qiyana"], items_to_craft=[{"item": "Hand of Justice", "holder": "Qiyana"}])
    spoken1 = va.announce(st_43, pl_va)
    spoken2 = va.announce(st_43, pl_va)  # dedup within cooldown
    assert spoken1 and "Mua Qiyana" in spoken1 and "Hand of Justice" in spoken1 and spoken2 is None
    print(f"[PASS] 43. Voice Callout Assistant ('{spoken1}') & Anti-Spam Cooldown")

    # 44. Test Innovation #6 (Offline Match Replay Sandbox Record & Replay + /api/voice, /api/replay_run)
    from core.replay_sandbox import MatchReplayRecorder, replay_match_file
    with tempfile.TemporaryDirectory() as rdir:
        rec = MatchReplayRecorder(Path(rdir), max_files=5)
        rfile = rec.start_new_match()
        rec.record_step(st_43, brain.decide(st_43))
        st_44 = GameState(stage="4-5", level=8, gold=24, hp=42, board=[UnitState("Qiyana", 2, 4)])
        rec.record_step(st_44, brain.decide(st_44))
        rep = replay_match_file(rfile, TFTBrain(cfg, meta=meta))
        assert rep["ok"] and rep["total_steps"] == 2

    srv7 = start_web_dashboard(agent, host="127.0.0.1", port=18793)
    try:
        st_v10 = json.loads(urllib.request.urlopen("http://127.0.0.1:18793/api/state").read().decode("utf-8"))
        assert st_v10["vanguard"]["compliant"] is True and "replays" in st_v10 and "voice_enabled" in st_v10
        rq_v = urllib.request.Request("http://127.0.0.1:18793/api/voice", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        rp_v = json.loads(urllib.request.urlopen(rq_v).read().decode("utf-8"))
        assert rp_v["ok"] is True
    finally:
        srv7.shutdown()
    print("[PASS] 44. Offline Match Replay Sandbox & v10 Web API (/api/voice, Vanguard audit)")


    # 45. Test MatchmakingTracker (8 alive -> excl 4 -> 3 next; elimination resets queue; counter hints)
    from core.matchmaking import MatchmakingTracker
    mm = MatchmakingTracker(["A", "B", "C", "D", "E", "F", "G"])
    for nm in ("A", "B", "C", "D"):
        assert mm.record_fight(nm) is True
    poss = [o.name for o in mm.possible_next()]
    assert set(poss) == {"E", "F", "G"} and len(poss) == 3, poss
    mm.update_scout("E", carry_side="right", tags=["corner_beam", "aoe_cc"], key_units=["Qiyana"])
    mm.update_scout("F", carry_side="right", tags=["backline_jumper"], key_units=["Qiyana"])
    hints = mm.aggregate_counter_hints()
    assert hints["dominant_carry_side"] == "right" and hints["contested_from_tracker"]["Qiyana"] == 2 and len(hints["tips"]) >= 3
    mm.eliminate("A")
    assert mm.recent_queue == [] and len(mm.possible_next()) == 6
    print("[PASS] 45. MatchmakingTracker (excl-4 -> 3 possible next, scout hints & elimination reset)")

    # 46. Test TeamPlannerCodec (Single + Dual-Line + Round-trip decode + Custom Comp Importer)
    from core.team_planner import TeamPlannerCodec, save_custom_comp_entry
    with tempfile.TemporaryDirectory() as tpdir:
        codec = TeamPlannerCodec(Path(tpdir) / "tp.json", set_number=19)
        codec.register_units(["Qiyana", "Ekko", "Neeko", "Ahri", "Akali", "K'Sante", "Gragas", "Evelynn"])
        c_single = codec.encode(["Qiyana", "Ekko", "Neeko", "Ahri"])
        assert c_single.startswith("02") and c_single.endswith("TFTSet19") and len(c_single) == 2 + 30 + 8, c_single
        decoded = codec.decode(c_single)
        assert decoded == ["Qiyana", "Ekko", "Neeko", "Ahri"], decoded
        c_dual = codec.encode_dual_line(["Qiyana", "Ekko", "Neeko"], ["Ahri", "Akali", "Ekko"])
        dec_dual = codec.decode(c_dual)
        assert "Qiyana" in dec_dual and "Ahri" in dec_dual and "Akali" in dec_dual and len(dec_dual) == 5, dec_dual
        cpath = Path(tpdir) / "custom_meta.json"
        saved_c = save_custom_comp_entry("My Flex", ["Qiyana", "Ekko", "Ahri"], carry="Qiyana", custom_path=cpath)
        assert saved_c["name"] == "My Flex" and cpath.exists()
    print(f"[PASS] 46. TeamPlannerCodec (Single + Dual-Line + Decode -> {c_single[:14]}...)")

    # 47. Test Level 11 Support & 5-Card Shop Pool Badges
    from core.odds_calc import LEVEL_SHOP_ODDS, prob_hit_at_least_k, shop_pool_badges
    assert 11 in LEVEL_SHOP_ODDS
    p_lvl10 = prob_hit_at_least_k(10, 5, rolls=5, needed_copies=1)
    p_lvl11 = prob_hit_at_least_k(11, 5, rolls=5, needed_copies=1)
    assert p_lvl11 > p_lvl10, f"Expected lvl11 5-cost odds > lvl10 ({p_lvl11} vs {p_lvl10})"
    st_shop5 = GameState(stage="4-2", level=8, shop=[ShopSlot(i, u, 4) for i, u in enumerate(["Qiyana", "Ahri", "Akali", "Ezreal", "Zed"])])
    badges = shop_pool_badges(st_shop5, meta)
    assert len(badges) == 5 and badges[2]["text"] == "10/10", badges
    print(f"[PASS] 47. Level 11 Odds ({round(p_lvl10*100,1)}% -> {round(p_lvl11*100,1)}%) & 5-Card Shop Pool Badges")

    # 48. Test Item Utility Anti-Overlap, Flexible 3rd Item Delta & Early Slam Stage 2
    from core.items_intel import analyze_team_utility, score_item_delta
    util_st = analyze_team_utility(["Sunfire Cape", "Evenshroud"], "ad_as")
    assert "anti_heal" in util_st["covered"] and "sunder" in util_st["covered"]
    sd_dup = score_item_delta("Red Buff", "ad_as", ["Red Buff"], set(util_st["covered"]), set())
    sd_clean = score_item_delta("Guinsoo's Rageblade", "ad_as", ["Guinsoo's Rageblade"], set(util_st["covered"]), set())
    assert sd_dup["redundant"] is True and sd_clean["delta"] < sd_dup["delta"]
    st_slam = GameState(stage="2-2", level=4, gold=14, hp=92, board=[UnitState("Olaf", 2, 1)], items_bench=["Chain Vest", "Giant's Belt", "B.F. Sword", "Recurve Bow"])
    pl_slam = brain.tactical.build_plan(st_slam, MatchMemory())
    assert len(pl_slam.item_utility.get("early_slams") or []) >= 1 or len(pl_slam.items_to_craft) >= 1
    print(f"[PASS] 48. Item Anti-Overlap (Red Buff dup delta={sd_dup['delta']} vs Rageblade={sd_clean['delta']}) & Early Slam")

    # 49. Test Sell-to-Interest Calculator & Streak Bonus / Stage 2 Lose-Streak Protection
    from core.tactical_engine import streak_bonus_gold
    assert streak_bonus_gold(2) == 1 and streak_bonus_gold(-4) == 2 and streak_bonus_gold(6) == 3
    st_int = GameState(
        stage="2-5", level=4, gold=19, hp=78, streak=-4,
        board=[UnitState("Ekko", 1, 3)],
        bench=[UnitState("Taric", 1, 1), UnitState("Qiyana", 1, 4)],
    )
    pl_int = brain.tactical.build_plan(st_int, MatchMemory())
    assert pl_int.interest_plan["can_make_interest"] is True and "Taric" in pl_int.interest_plan["sell_to_make_interest"]
    assert pl_int.action == "save"  # protects -4 lose streak at Stage 2 with 78 HP
    print(f"[PASS] 49. Sell-to-Interest ('{pl_int.interest_plan['tip']}') & Lose-Streak Protection")

    # 50. Test Stage-Aware Augment Scoring (4-2 prefers combat & penalizes 2nd econ augment!)
    st_aug_42 = GameState(
        stage="4-2", phase="augment", level=8, gold=40, hp=62,
        board=[UnitState("Ezreal", 2, 4), UnitState("Sett", 2, 3)],
        augments_chosen=["Hedge Fund"],  # already took 1 econ augment!
        augment_choices=[
            AugmentOption(1, "Rich Get Richer", tier_overall="A", avg_place=4.20),
            AugmentOption(2, "Cybernetic Bulk", tier_overall="A", avg_place=4.15),
        ],
    )
    pl_aug_42 = brain.tactical.build_plan(st_aug_42, MatchMemory())
    assert pl_aug_42.augment_pick == 2, f"Expected combat augment #2 at 4-2 with existing econ, got {pl_aug_42.augment_pick}"
    print("[PASS] 50. Stage-Aware Augment Scoring (4-2 prefers combat over 2nd econ)")

    # 51. Test 4-Tier Shop Highlighting (star_up gold, core green, trait cyan hidden at lvl 9, pivot purple, Baron special)
    meta.unit_traits["Taric"] = ["Guardian", "Disco"]
    meta.trait_breakpoints["Guardian"] = [2, 4, 6]
    st_shop_hi = GameState(
        stage="3-2", level=6, gold=30, hp=70,
        board=[UnitState("Ekko", 1, 3), UnitState("Kennen", 1, 1)],
        bench=[UnitState("Kennen", 1, 1)],  # 2 copies of Kennen -> star_up!
        traits={"Guardian": 1},             # Taric completes Guardian 2 -> trait!
        shop=[
            ShopSlot(0, "Kennen", 1),       # star_up (gold)
            ShopSlot(1, "Qiyana", 4),       # core (green)
            ShopSlot(2, "Taric", 1),        # trait (cyan)
            ShopSlot(3, "Ezreal", 4),       # pivot (purple)
            ShopSlot(4, "Olaf", 1),         # none
        ],
    )
    pl_hi = brain.tactical.build_plan(st_shop_hi, MatchMemory())
    assert pl_hi.shop_highlights[0]["tier"] == "star_up"
    assert pl_hi.shop_highlights[1]["tier"] == "core"
    assert pl_hi.shop_highlights[2]["tier"] == "trait"
    assert pl_hi.shop_highlights[3]["tier"] == "pivot"
    st_shop_hi.level = 9  # trait highlight must auto-hide at level >= 9!
    pl_hi9 = brain.tactical.build_plan(st_shop_hi, MatchMemory())
    assert pl_hi9.shop_highlights[2]["tier"] != "trait"
    print("[PASS] 51. 4-Tier Shop Coloring (star_up/core/trait/pivot) + auto-hide +Trait at lvl 9")

    # 52. Test Board Strength, Win Prob %, Cap Gap & XP Table
    assert 5.0 <= pl_hi.board_strength["win_prob_pct"] <= 95.0
    st_cap = GameState(stage="4-5", level=7, xp_cur=20, xp_max=48, gold=52, hp=68, board=[UnitState("Qiyana", 3, 4, items=["Edge of Night", "Hand of Justice", "Bloodthirster"])])
    pl_cap = brain.tactical.build_plan(st_cap, MatchMemory())
    assert pl_cap.xp_plan["gold_to_level"] == 28 and "3★" in pl_cap.board_strength["cap_gap_advice"]
    assert pl_cap.roadmap and "early" in pl_cap.roadmap and "mid" in pl_cap.roadmap and "late" in pl_cap.roadmap
    print(f"[PASS] 52. Board Strength (Win ~{pl_cap.board_strength['win_prob_pct']}%), Cap Gap, XP Plan & 3-Stage Roadmap")

    # 53. Test Anvil / Emblem / Spatula Solver
    from core.anvil_solver import solve_anvil_options
    res_anv = solve_anvil_options(["K/DA Emblem", "Spatula", "Chain Vest"], st_43, meta, brain.tactical, MatchMemory())
    assert res_anv["ok"] and len(res_anv["ranked"]) == 3 and res_anv["recommended"] in ("K/DA Emblem", "Spatula", "Chain Vest")
    print(f"[PASS] 53. Anvil/Emblem/Spatula Solver -> top='{res_anv['recommended']}' (+{res_anv['ranked'][0]['score_gain']})")

    # 54. Test Set 19 Unlockables (17 rules, Akali cross-lock, Alistar lvl7 Chain Vest, Pyke 85g, Baron Mystical Instrument, A-Side/B-Side, Spotlight Hex)
    s19_v11 = Set19Tracker()
    assert len(s19_v11.rules) >= 17
    s19_v11.update_counters({"kda_unique_stars": 10, "mystical_instruments": 3})
    s19_v11.toggle_spotlight_hex(3, 2)
    st_s19 = GameState(
        stage="4-1", level=7, gold=80, hp=42,
        board=[UnitState("Malzahar", 2, 4), UnitState("Qiyana", 2, 4)],
        items_bench=["Chain Vest"],
        traits={"True Damage": 4, "Gu Feng": 4},
        shop=[ShopSlot(0, "Mystical Instrument", 2)],
    )
    al_s19 = s19_v11.evaluate_unlockables(st_s19, ["Qiyana"], target_comp_name="True Damage Qiyana")
    assert s19_v11.highlight_mystical_instruments is True
    assert any("KHÓA CHÉO AKALI" in a for a in al_s19), al_s19
    assert any("Alistar" in a for a in al_s19), al_s19
    assert any("Pyke" in a for a in al_s19), al_s19
    assert any("B-Side" in t for t in s19_v11.trait_advice) and any("Cấp 11" in t for t in s19_v11.trait_advice)
    print(f"[PASS] 54. Set 19 Deep Mechanics ({len(s19_v11.rules)} rules, Akali cross-lock, Alistar, Pyke, Baron, B-Side)")

    # 55. Test Spotlight Hex Placement & Corner-Beam Counter-Positioning
    brain.tactical.set19.toggle_spotlight_hex(3, 2)
    pl_spot = brain.tactical.build_plan(
        GameState(stage="4-2", level=7, max_units=7, board=[UnitState("Qiyana", 2, 4), UnitState("Ekko", 2, 3)]),
        MatchMemory(),
    )
    assert pl_spot.positions["Qiyana"] == [3, 2], pl_spot.positions
    brain.tactical.set19.reset()

    # 56. Test Fast Roll-Down Mode (passive rapid gold drops -> routes straight to tactical <30ms!)
    from core.brain_router import BrainRouter
    rt_fast = BrainRouter(dict(cfg_v4, enable_fast_rolldown=True))
    assert rt_fast.observe_gold(GameState(stage="4-2", gold=50), now=100.0) is False
    assert rt_fast.observe_gold(GameState(stage="4-2", gold=46), now=101.0) is False
    assert rt_fast.observe_gold(GameState(stage="4-2", gold=42), now=101.8) is True
    tier_rd, vis_rd, rsn_rd = rt_fast.select_route(GameState(stage="4-2", gold=42), MatchMemory(), pl_spot, has_screenshot=True)
    # Wait: select_route checks time.monotonic() so test via active timestamp
    rt_now = time.monotonic()
    rt_fast.reset_rolldown()
    rt_fast.observe_gold(GameState(stage="4-2", gold=50), now=rt_now - 1.5)
    rt_fast.observe_gold(GameState(stage="4-2", gold=46), now=rt_now - 0.8)
    rt_fast.observe_gold(GameState(stage="4-2", gold=42), now=rt_now - 0.1)
    tier_rd, vis_rd, rsn_rd = rt_fast.select_route(GameState(stage="4-2", gold=42), MatchMemory(), pl_spot, has_screenshot=True)
    assert tier_rd == "tactical" and vis_rd is False and "Fast Roll-Down" in rsn_rd, (tier_rd, vis_rd, rsn_rd)
    print("[PASS] 55-56. Spotlight Hex Placement & Passive Fast Roll-Down Mode (<30ms)")

    # 57. Test Patch Buff/Nerf Delta Comparator
    from core.meta_fetcher import compute_patch_deltas
    deltas = compute_patch_deltas(
        [{"name": "Comp A", "tier": "A", "avg_place": 4.25}, {"name": "Comp B", "tier": "S", "avg_place": 3.90}],
        [{"name": "Comp A", "tier": "S", "avg_place": 3.95}, {"name": "Comp B", "tier": "B", "avg_place": 4.35}, {"name": "Comp C", "tier": "A", "avg_place": 4.10}],
    )
    by_n = {d["name"]: d["patch_badge"] for d in deltas}
    assert by_n == {"Comp A": "BUFF", "Comp B": "NERF", "Comp C": "NEW"}, by_n
    print(f"[PASS] 57. Patch Buff/Nerf Delta Badges -> {by_n}")

    # 58. Test Multi-Match Leak Detector & Optional Riot Official API Lobby Scout Parser
    from core.leak_detector import detect_gameplay_leaks
    from core.lobby_scout import summarize_match_tendencies
    with tempfile.TemporaryDirectory() as ldir:
        lp = Path(ldir) / "match_20261210_170000.jsonl"
        sample_rows = [
            {"state": {"stage": "2-3", "gold": 19, "hp": 84, "level": 4, "bench": [{"name": "Taric", "stars": 1, "items": []}], "items_bench": ["A"]}, "plan": {"action": "save"}},
            {"state": {"stage": "3-2", "gold": 32, "hp": 68, "level": 6, "bench": [], "items_bench": ["A", "B", "C", "D"]}, "plan": {"action": "save"}},
            {"state": {"stage": "4-5", "gold": 20, "hp": 28, "level": 7, "bench": [], "items_bench": []}, "plan": {"action": "roll"}},
        ]
        lp.write_text("\n".join(json.dumps(r) for r in sample_rows) + "\n", encoding="utf-8")
        hp_f = Path(ldir) / "match_history.json"
        hp_f.write_text(json.dumps([{"placement": 7, "autopsy": "Chết ôm 40v chưa roll hết; Bị 3 nhà tranh bài"}]), encoding="utf-8")
        lk = detect_gameplay_leaks(Path(ldir), hp_f)
        assert lk["replays_analyzed"] == 1 and len(lk["leaks"]) >= 4, lk
    tend = summarize_match_tendencies(
        [{"info": {"participants": [{"puuid": "p1", "placement": 2, "level": 9, "units": [{"tier": 2}]}]}}],
        "p1",
    )
    assert "Fast 8/9" in tend["tag"] and tend["avg_place"] == 2.0, tend
    print(f"[PASS] 58. Multi-Match Leak Detector ({len(lk['leaks'])} leaks found) & Official Lobby Scout Parser")

    # 59. Test low_ram_minimal Profile & Single-File EXE Builder Script (no pyautogui)
    cfg_lr = dict(DEFAULT_CONFIG)
    apply_gameplay_profile(cfg_lr, "low_ram_minimal")
    assert cfg_lr["enable_replay_recording"] is False and cfg_lr["enable_debug_snapshots"] is False and cfg_lr["vanguard_safe_mode"] is True
    bexe = (proj_root / "tools" / "build_exe.py").read_text(encoding="utf-8")
    assert "--onefile" in bexe and "pyautogui" in bexe and "--exclude-module" in bexe
    print("[PASS] 59. low_ram_minimal Profile & PyInstaller Single-File EXE Builder (excludes pyautogui)")

    # 60. Test Pin Comp, Loot Tables, Matchmaking, Anvil & v11 Live Web APIs
    srv8 = start_web_dashboard(agent, host="127.0.0.1", port=18794)
    try:
        lt = json.loads(urllib.request.urlopen("http://127.0.0.1:18794/api/loot_tables").read().decode("utf-8"))
        assert len(lt.get("tables") or []) >= 4
        lk_api = json.loads(urllib.request.urlopen("http://127.0.0.1:18794/api/leaks").read().decode("utf-8"))
        assert lk_api["ok"] is True
        for ep, payload, key in [
            ("/api/loot_toggle", {}, "show_loot_table"),
            ("/api/pin_comp", {"comp": "K/DA Ahri Akali"}, "pinned_comp"),
            ("/api/pin_comp", {"comp": "K/DA Ahri Akali"}, "pinned_comp"),  # unpin
            ("/api/spotlight_hex", {"row": 3, "col": 0}, "spotlight_hexes"),
            ("/api/matchmaking", {"action": "fight", "name": "Nhà 1"}, "matchmaking"),
            ("/api/anvil", {"options": ["Spatula", "K/DA Emblem", "Chain Vest"]}, "recommended"),
        ]:
            rq = urllib.request.Request(f"http://127.0.0.1:18794{ep}", data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
            rp = json.loads(urllib.request.urlopen(rq).read().decode("utf-8"))
            assert key in rp, f"Missing {key} in {ep}: {rp}"
        st_v11 = json.loads(urllib.request.urlopen("http://127.0.0.1:18794/api/state").read().decode("utf-8"))
        assert "matchmaking" in st_v11 and "team_codes" in st_v11["plan"] and st_v11["vanguard"]["compliant"] is True
    finally:
        srv8.shutdown()
    print("[PASS] 60. v11 Live Web APIs (/api/loot_tables, /api/leaks, /api/pin_comp, /api/matchmaking, /api/anvil)")


    # 61. Test frozen .exe / Android APK persistent DATA_DIR resolution & non-destructive seeding
    from core.config import _resolve_dirs, seed_data_dir
    with tempfile.TemporaryDirectory() as pdir:
        p = Path(pdir)
        mei = p / "_MEI12345"
        (mei / "data").mkdir(parents=True)
        (mei / "data" / "config.json").write_text('{"llm_api_key": ""}', encoding="utf-8")
        (mei / "data" / "loot_tables.json").write_text('{"tables": [1]}', encoding="utf-8")
        exe_dir = p / "PortableApp"
        exe_dir.mkdir()
        fake_exe = exe_dir / "TFT-AI-Pro.exe"
        fake_exe.write_text("exe", encoding="utf-8")

        b_dir, bd_dir, d_dir = _resolve_dirs(frozen=True, meipass=str(mei), executable=str(fake_exe), env={})
        assert b_dir == mei.resolve() and d_dir == (exe_dir / "data").resolve(), (b_dir, d_dir)
        copied1 = seed_data_dir(bd_dir, d_dir)
        assert copied1 == 2 and (d_dir / "config.json").exists()
        # Simulate user saving API key -> re-seeding must NEVER overwrite existing file!
        (d_dir / "config.json").write_text('{"llm_api_key": "KEEP_ME"}', encoding="utf-8")
        copied2 = seed_data_dir(bd_dir, d_dir)
        assert copied2 == 0 and "KEEP_ME" in (d_dir / "config.json").read_text(encoding="utf-8")

        # Android env override
        and_data = p / "android_files"
        _, _, d_and = _resolve_dirs(frozen=False, env={"TFT_AI_DATA_DIR": str(and_data)})
        assert d_and == and_data.resolve()
    print("[PASS] 61. Persistent Portable/Android DATA_DIR & Non-Destructive Seeding")

    # 62. Test Zero-Pillow JPEG bytes & data URL pass-through + raw-bytes safe OCR/DebugSnapshot
    from vision.image_encoder import encode_screenshot_data_url
    fake_jpg = b"\xff\xd8\xff\xe0TEST_JPEG_BYTES\xff\xd9"
    durl, sz = encode_screenshot_data_url(fake_jpg)
    assert durl and durl.startswith("data:image/jpeg;base64,") and sz == len(fake_jpg)
    durl2, sz2 = encode_screenshot_data_url(durl)
    assert durl2 == durl and sz2 >= len(fake_jpg) - 2
    st_raw_safe = reader.read_state(fake_jpg, prev_state=GameState(stage="3-2", gold=25))
    assert st_raw_safe.stage == "3-2" and st_raw_safe.gold == 25
    with tempfile.TemporaryDirectory() as dd_raw:
        saved_raw = DebugSnapshotManager(Path(dd_raw), min_interval_sec=0.0).save(fake_jpg, "raw_test", {"stage": "3-2"})
        assert saved_raw and saved_raw.read_bytes() == fake_jpg
    print("[PASS] 62. Zero-Pillow JPEG Bytes Encoding & Safe Raw-Frame OCR/Snapshot")

    # 63. Test android_apk ScreenCapture push buffer & POST /api/screen_frame (raw JPEG + base64 JSON)
    import base64
    from vision.capture import ScreenCapture
    cap_apk = ScreenCapture(platform="android_apk")
    assert cap_apk.grab() is None
    assert cap_apk.push_jpeg(fake_jpg, width=1280, height=576) is True
    assert cap_apk.grab() == fake_jpg and cap_apk.resolution() == (1280, 576)

    srv_f = start_web_dashboard(agent, host="127.0.0.1", port=18795)
    try:
        rq_bin = urllib.request.Request(
            "http://127.0.0.1:18795/api/screen_frame?analyze=0",
            data=fake_jpg,
            headers={"Content-Type": "image/jpeg"},
            method="POST",
        )
        rp_bin = json.loads(urllib.request.urlopen(rq_bin).read().decode("utf-8"))
        assert rp_bin["ok"] is True and rp_bin["bytes"] == len(fake_jpg) and rp_bin["analyzed"] is False

        rq_b64 = urllib.request.Request(
            "http://127.0.0.1:18795/api/screen_frame",
            data=json.dumps({"image_base64": base64.b64encode(fake_jpg).decode("ascii"), "analyze": False}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        rp_b64 = json.loads(urllib.request.urlopen(rq_b64).read().decode("utf-8"))
        assert rp_b64["ok"] is True and rp_b64["bytes"] == len(fake_jpg)
    finally:
        srv_f.shutdown()
    print("[PASS] 63. Android APK Frame Buffer & POST /api/screen_frame (raw JPEG + base64)")

    # 64. Test android_bridge.py lifecycle (start_server -> submit_frame_jpeg -> stop_server)
    import android_bridge
    with tempfile.TemporaryDirectory() as ab_dir:
        url_ab = android_bridge.start_server(data_dir=ab_dir, bundled_data_dir=str(proj_root / "data"), port=18796)
        try:
            assert url_ab == "http://127.0.0.1:18796" and android_bridge.is_running() is True
            resp_j = json.loads(android_bridge.submit_frame_jpeg(fake_jpg, force_smart=False))
            assert resp_j["ok"] is True and "comp" in resp_j and "action" in resp_j
        finally:
            android_bridge.stop_server()
            assert android_bridge.is_running() is False
    print("[PASS] 64. android_bridge.py Chaquopy Entry Lifecycle Verified")

    # 65. Test EXE builder (Lite + Full), Inno Setup, GitHub Actions CI & Android Kotlin/Gradle files
    from tools.build_exe import build_pyinstaller_cmd
    cmd_full = build_pyinstaller_cmd("full")
    cmd_lite = build_pyinstaller_cmd("lite", noconsole=True)
    for pkg in ("rapidocr_onnxruntime", "onnxruntime", "shapely", "pyclipper"):
        assert any(cmd_full[i] == "--collect-all" and cmd_full[i + 1] == pkg for i in range(len(cmd_full) - 1)), (
            f"Missing --collect-all {pkg} in PyInstaller full cmd"
        )
    assert "pyautogui" in cmd_full and "--exclude-module" in cmd_full
    assert "cv2" in cmd_lite and "--noconsole" in cmd_lite and "--collect-all" not in cmd_lite

    required_pkg_files = [
        "requirements-lite.txt",
        "android_bridge.py",
        "installer/TFT-AI-Pro-Setup.iss",
        "installer/BUILD_GUIDE.md",
        ".github/workflows/build-release.yml",
        "tools/__init__.py",
        "android_app/settings.gradle.kts",
        "android_app/build.gradle.kts",
        "android_app/gradle.properties",
        "android_app/app/build.gradle.kts",
        "android_app/app/src/main/AndroidManifest.xml",
        "android_app/app/src/main/res/xml/network_security_config.xml",
        "android_app/app/src/main/res/values/strings.xml",
        "android_app/app/src/main/res/values/themes.xml",
        "android_app/app/src/main/res/drawable/ic_launcher_tft.xml",
        "android_app/app/src/main/java/com/tftaipro/v11/PythonBackend.kt",
        "android_app/app/src/main/java/com/tftaipro/v11/FloatingHudService.kt",
        "android_app/app/src/main/java/com/tftaipro/v11/MainActivity.kt",
    ]
    for rel in required_pkg_files:
        assert (proj_root / rel).is_file(), f"Missing packaging file: {rel}"
    print("[PASS] 65. EXE (Lite/Full + onnxruntime/shapely/pyclipper), Inno Setup, GitHub Actions & Android Project Integrity")

    # 66. Test default Windows Vanguard-Safe config.json, Setup.exe workflow, and .exe CLI flags (--paste-key, --calibrate)
    repo_cfg = json.loads((proj_root / "data" / "config.json").read_text(encoding="utf-8"))
    assert repo_cfg["platform"] == "windows", repo_cfg
    assert repo_cfg["mode"] == "advisor" and repo_cfg["vanguard_safe_mode"] is True and repo_cfg["llm_api_key"] == ""

    wf_text = (proj_root / ".github" / "workflows" / "build-release.yml").read_text(encoding="utf-8")
    assert "TFT-AI-Pro-Setup.iss" in wf_text and "TFT-AI-Pro-v11-Setup.exe" in wf_text

    import main as app_main
    import tools.paste_api_key as paste_mod
    import tools.calibrate_wizard as cal_mod

    orig_argv = list(sys.argv)
    orig_read_clipboard = paste_mod.read_clipboard
    orig_grab = cal_mod.ScreenCapture.grab
    orig_tmp_data = os.environ.get("TFT_AI_DATA_DIR")
    with tempfile.TemporaryDirectory() as cli_dir:
        try:
            os.environ["TFT_AI_DATA_DIR"] = cli_dir
            seed_data_dir(proj_root / "data", Path(cli_dir))

            sys.argv = ["TFT-AI-Pro-v11-Full.exe", "--help"]
            help_rc = None
            try:
                app_main.main()
            except SystemExit as exc:
                help_rc = exc.code
            assert help_rc == 0, f"Expected SystemExit(0) for --help, got {help_rc}"

            paste_mod.read_clipboard = lambda: "AIzaSyUnitTestExePasteKey123456"
            sys.argv = ["TFT-AI-Pro-v11-Full.exe", "--paste-key"]
            paste_rc = None
            try:
                app_main.main()
            except SystemExit as exc:
                paste_rc = exc.code
            assert paste_rc == 0, f"Expected SystemExit(0) for --paste-key, got {paste_rc}"
            saved_cfg = json.loads((Path(cli_dir) / "config.json").read_text(encoding="utf-8"))
            assert saved_cfg["llm_api_key"] == "AIzaSyUnitTestExePasteKey123456"
            assert saved_cfg["platform"] == "windows" and saved_cfg["vanguard_safe_mode"] is True

            # Verify direct invocation with --paste-key in argv also succeeds cleanly
            assert paste_mod.main(["--paste-key"]) == 0

            # Verify --calibrate forwards cleanly without argparse error (SystemExit(2))
            cal_mod.ScreenCapture.grab = lambda self: None
            sys.argv = ["TFT-AI-Pro-v11-Full.exe", "--calibrate", "--platform", "windows"]
            cal_rc = None
            try:
                app_main.main()
            except SystemExit as exc:
                cal_rc = exc.code
            assert cal_rc == 1, f"Expected SystemExit(1) when capture returns None, got {cal_rc}"
            assert cal_mod.main(["--calibrate", "--platform", "windows"]) == 1
        finally:
            sys.argv = orig_argv
            paste_mod.read_clipboard = orig_read_clipboard
            cal_mod.ScreenCapture.grab = orig_grab
            if orig_tmp_data is None:
                os.environ.pop("TFT_AI_DATA_DIR", None)
            else:
                os.environ["TFT_AI_DATA_DIR"] = orig_tmp_data
    print("[PASS] 66. Default Windows Vanguard-Safe config.json, Setup.exe CI & EXE --paste-key / --calibrate Flags")

    # 67. Test v11.1.0 In-Game Fixes (Fast RapidOCR, Pre-Lifecycle Shop, Combat Advisor, Vision Reconciliation, HUD Hash, Diagnostics)
    from PIL import ImageDraw
    from core.quota_guard import compute_screenshot_hud_hash
    from vision.capture import ScreenCapture
    from vision.window_tracker import WindowTracker

    im_hud = Image.new("RGB", (1920, 1080), color=(18, 24, 34))
    dr_hud = ImageDraw.Draw(im_hud)
    st_box = coords_win.box_px("stage")
    dr_hud.text((st_box[0] + 6, st_box[1] + 4), "3-2", fill=(245, 240, 220))

    class _PreShopMatcher:
        def is_ready(self):
            return True
        def enrich_shop_and_items(self, pil_img, state, bgr=None):
            state.shop = [ShopSlot(slot=0, name="Qiyana", cost=4)]
            return state
        def enrich_state(self, pil_img, state, prev_state=None, include_shop_items=True, bgr=None):
            if include_shop_items:
                self.enrich_shop_and_items(pil_img, state, bgr=bgr)
            state.board = [UnitState("Ekko", stars=2, cost=3, slot=2)]
            return state

    reader_fast = ScreenReader(meta, coords_win, config=cfg, template_matcher=_PreShopMatcher())
    t_ocr0 = time.monotonic()
    st_fast = reader_fast.read_state(im_hud)
    ocr_ms = int((time.monotonic() - t_ocr0) * 1000)
    assert ocr_ms < 5000, f"OCR took too long: {ocr_ms}ms"
    assert st_fast.phase == "planning" and len(st_fast.shop) == 1 and len(st_fast.board) == 1

    # Verify advisor mode still runs step_with_state during combat phase (never stalls HUD)
    combat_updates = []
    ag_comb = TFTAgent(
        cfg,
        brain=TFTBrain(cfg, meta=meta),
        on_update=lambda s, p: (combat_updates.append((s.phase, p.target_comp)), ag_comb.stop()),
        log=lambda m: None,
    )
    ag_comb.capture.grab = lambda: im_hud
    ag_comb.reader.read_state = lambda img, prev_state=None: GameState(
        stage="4-1", phase="combat", level=7, gold=34, hp=62, board=[UnitState("Qiyana", 2, 4)]
    )
    ag_comb.run_forever()
    assert len(combat_updates) == 1 and combat_updates[0][0] == "combat"

    # Verify Vision-LLM vision_patch reconciles empty OCR state, preserves buy list, and rebuilds craft/shop highlights
    st_empty = GameState(stage="2-1", phase="planning", level=4, gold=0, hp=100)
    tac_empty = brain.tactical.build_plan(st_empty, MatchMemory())
    llm_vis_patch = {
        "action": "level",
        "buy": ["Qiyana", "Ekko"],
        "carry": "Qiyana",
        "vision_patch": {
            "stage": "4-1",
            "level": 7,
            "gold": 42,
            "hp": 68,
            "observed_shop": ["Qiyana", "Ekko", "Ahri"],
            "observed_board": [{"name": "Ekko", "stars": 2}, {"name": "Qiyana", "stars": 2}],
            "observed_items": ["Tear of the Goddess", "Sparring Gloves"],
        },
    }
    merged_vis = merge_and_validate(st_empty, tac_empty, llm_vis_patch, "nhìn ảnh", MatchMemory(), meta, cfg)
    assert st_empty.stage == "4-1" and st_empty.level == 7 and st_empty.gold == 42 and st_empty.hp == 68
    assert "Qiyana" in merged_vis.buy and "Ekko" in merged_vis.buy
    assert any(c["item"] == "Hand of Justice" for c in merged_vis.items_to_craft), merged_vis.items_to_craft
    assert bool(merged_vis.shop_highlights)

    # Verify HUD screenshot hash invalidates when bottom Shop strip changes
    h1 = compute_screenshot_hud_hash(im_hud)
    im_hud2 = im_hud.copy()
    ImageDraw.Draw(im_hud2).rectangle([500, 920, 760, 1020], fill=(240, 200, 80))
    h2 = compute_screenshot_hud_hash(im_hud2)
    assert h1 and h2 and h1 != h2

    # Verify set_api_key, WindowTracker focus helper, and black-frame detection
    with tempfile.TemporaryDirectory() as key_dir:
        prev_kd = os.environ.get("TFT_AI_DATA_DIR")
        os.environ["TFT_AI_DATA_DIR"] = key_dir
        try:
            seed_data_dir(proj_root / "data", Path(key_dir))
            r_key = ag_comb.set_api_key("AIzaSyValidKeyForHudDialog123456")
            assert r_key["ok"] is True
            assert json.loads((Path(key_dir) / "config.json").read_text(encoding="utf-8"))["llm_api_key"] == "AIzaSyValidKeyForHudDialog123456"
        finally:
            if prev_kd is None:
                os.environ.pop("TFT_AI_DATA_DIR", None)
            else:
                os.environ["TFT_AI_DATA_DIR"] = prev_kd

    assert isinstance(WindowTracker().is_game_or_overlay_focused(), bool)
    cap_blk = ScreenCapture("windows")
    cap_blk._check_black_frame(Image.new("RGB", (320, 180), color=(0, 0, 0)))
    assert cap_blk.last_black_frame is True
    cap_blk._check_black_frame(Image.new("RGB", (320, 180), color=(120, 140, 160)))
    assert cap_blk.last_black_frame is False
    print(f"[PASS] 67. v11.1.0 Runtime Fixes (OCR={ocr_ms}ms, Pre-Lifecycle Shop, Combat Advisor, Vision Reconcile, HUD Hash & Diagnostics)")

    print("\nALL 67 END-TO-END TEST SUITES PASSED 100%!")


if __name__ == "__main__":
    run_all_tests()


