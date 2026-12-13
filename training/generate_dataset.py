"""Tạo bộ dữ liệu huấn luyện (JSONL chuẩn Qwen3 chat template) từ MetaTFT + TFTactics + TacticalEngine.

Khắc phục 2 điểm yếu lớn nhất của mô hình 34306/LLM_TFT gốc:
- Chọn Carry chính (chỉ đạt 0.74 ở bản gốc) và Ghép đồ BIS (chỉ đạt 0.68).
- Thêm tình huống bị tranh bài (contested -> xoay bài), giữ khóa đội hình xuyên vòng và quyết định roll cứu máu.
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import DATA_DIR, load_config
from core.llm_client import SYSTEM_PROMPT_JSON, build_rag_prompt
from core.memory import MatchMemory
from core.meta_fetcher import BASE_COMPONENTS, MetaHub
from core.models import AugmentOption, GameState, ShopSlot, UnitState
from core.tactical_engine import TacticalEngine

STAGES = ["2-1", "2-5", "3-2", "3-5", "4-1", "4-2", "4-3", "4-6", "5-1", "5-3"]


def _random_state(meta: MetaHub, rng: random.Random) -> GameState:
    comp = rng.choice(meta.comps)
    stage = rng.choice(STAGES)
    s_num = int(stage.split("-")[0])
    level = min(9, max(4, s_num + rng.randint(2, 4)))
    hp = max(12, min(100, 115 - s_num * 15 + rng.randint(-20, 18)))
    gold = rng.randint(2, 68)
    streak = rng.randint(-5, 6)

    # Tạo sân gồm 1 phần tướng khung + vài tướng nhiễu
    all_units = list(meta.unit_costs.keys())
    board_pool = rng.sample(comp.core_units, k=min(len(comp.core_units), max(2, level - rng.randint(1, 3))))
    noise = [u for u in all_units if u not in comp.core_units]
    while len(board_pool) < min(level, 7) and noise:
        pick = rng.choice(noise)
        if pick not in board_pool:
            board_pool.append(pick)

    board = [
        UnitState(
            name=u,
            stars=rng.choices([1, 2, 3], weights=[55, 38, 7])[0] if s_num >= 3 else rng.choices([1, 2], weights=[75, 25])[0],
            cost=meta.unit_cost(u),
            items=rng.sample(comp.bis_items.get(u, []), k=min(len(comp.bis_items.get(u, [])), rng.randint(0, 2))) if u in comp.bis_items else [],
        )
        for u in board_pool[:level]
    ]

    bench_names = rng.sample(comp.core_units + rng.sample(noise, k=min(4, len(noise))), k=rng.randint(2, 5))
    bench = [UnitState(name=u, stars=1, cost=meta.unit_cost(u)) for u in bench_names]
    items_bench = rng.choices(BASE_COMPONENTS, k=rng.randint(2, 5))

    shop_names = rng.sample(comp.core_units + all_units, k=5)
    shop = [ShopSlot(slot=i, name=nm, cost=meta.unit_cost(nm)) for i, nm in enumerate(shop_names)]
    contested = {comp.carry: rng.choices([0, 1, 2, 3], weights=[55, 25, 15, 5])[0]}

    return GameState(
        stage=stage,
        phase="planning",
        level=level,
        xp_cur=rng.randint(0, 48),
        xp_max=60,
        gold=gold,
        hp=hp,
        max_units=level,
        streak=streak,
        board=board,
        bench=bench,
        items_bench=items_bench,
        shop=shop,
        contested_units=contested,
    )


def generate_dataset(num_samples: int = 3000, seed: int = 42, out_path: Path = None) -> Path:
    rng = random.Random(seed)
    cfg = load_config()
    meta = MetaHub()
    engine = TacticalEngine(meta, cfg)
    out = out_path or (DATA_DIR / "tft_train_v2.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)

    aug_names = list(meta.augments.keys())
    with open(out, "w", encoding="utf-8") as f:
        for i in range(num_samples):
            mem = MatchMemory()
            st = _random_state(meta, rng)

            # 15% mẫu là bài toán chọn Lõi công nghệ (Augment)
            if i % 7 == 0 and len(aug_names) >= 3:
                st.phase = "augment"
                picks = rng.sample(aug_names, 3)
                st.augment_choices = [
                    AugmentOption(
                        index=idx + 1,
                        name=nm,
                        tier_overall=str(meta.augments[nm].get("tier", "A")),
                        avg_place=meta.augments[nm].get("avg_place"),
                    )
                    for idx, nm in enumerate(picks)
                ]
                plan = engine.build_plan(st, mem)
                prompt = build_rag_prompt(st, mem, plan)
                assistant = f"<think>\n{plan.reasoning}\n</think>\n" + json.dumps({"pick": plan.augment_pick or 1}, ensure_ascii=False)
            else:
                plan = engine.build_plan(st, mem)
                prompt = build_rag_prompt(st, mem, plan)
                target_json = {
                    "action": plan.action,
                    "buy": plan.buy,
                    "sell": plan.sell,
                    "in": plan.units_in,
                    "out": plan.units_out,
                    "carry": plan.carry,
                    "items": plan.items_map,
                    "front": plan.front,
                }
                assistant = f"<think>\n{plan.reasoning}\n</think>\n" + json.dumps(target_json, ensure_ascii=False)

            rec = {
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT_JSON},
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": assistant},
                ]
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=3000)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    out = generate_dataset(args.samples, out_path=Path(args.out) if args.out else None)
    print(f"Đã tạo {args.samples} mẫu huấn luyện chất lượng cao tại: {out}")


if __name__ == "__main__":
    main()
