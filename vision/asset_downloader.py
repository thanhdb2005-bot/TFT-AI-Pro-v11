"""Tải tự động toàn bộ bộ icon Tướng & Trang bị TFT trực tiếp từ Riot Data Dragon CDN.

- Hỗ trợ tải đa luồng (8 luồng song song, ~3-5 giây cho cả bộ icon).
- Tự động bỏ qua file đã tải (resume/cache) và lưu chỉ mục tại data/assets/manifest.json.
- Hỗ trợ thư mục mẫu tùy biến từ ảnh chụp thật trong trận (data/assets/custom_champions/, data/assets/custom_items/)
  để đạt độ chính xác cao nhất khi nhận diện mô hình 3D trên bàn đấu & hàng chờ.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None

from core.config import DATA_DIR, _resolve_dirs
from core.meta_fetcher import BASE_COMPONENTS, UA_HEADERS

ASSETS_DIR = DATA_DIR / "assets"
CHAMP_DIR = ASSETS_DIR / "champions"
ITEM_DIR = ASSETS_DIR / "items"
CUSTOM_CHAMP_DIR = ASSETS_DIR / "custom_champions"
CUSTOM_ITEM_DIR = ASSETS_DIR / "custom_items"
MANIFEST_FILE = ASSETS_DIR / "manifest.json"


def _slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", (name or "").strip()).strip("_")
    return s or "unknown"


def _get_json(url: str, timeout: float = 14.0) -> Optional[Any]:
    if requests is None:
        return None
    try:
        r = requests.get(url, headers=UA_HEADERS, timeout=timeout)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


def _download_file(url: str, dest: Path, force: bool = False, timeout: float = 12.0) -> bool:
    if dest.exists() and dest.stat().st_size > 200 and not force:
        return True
    if requests is None:
        return False
    try:
        r = requests.get(url, headers=UA_HEADERS, timeout=timeout)
        if r.status_code == 200 and len(r.content) > 200:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            return True
    except Exception:
        pass
    return False


class DataDragonAssetManager:
    """Quản lý tải, lưu trữ và lập chỉ mục icon Tướng & Trang bị từ Riot Data Dragon."""

    def __init__(self, assets_dir: Optional[Path] = None):
        self.assets_dir = Path(assets_dir) if assets_dir else (_resolve_dirs()[2] / "assets")
        self.champ_dir = self.assets_dir / "champions"
        self.item_dir = self.assets_dir / "items"
        self.custom_champ_dir = self.assets_dir / "custom_champions"
        self.custom_item_dir = self.assets_dir / "custom_items"
        self.manifest_file = self.assets_dir / "manifest.json"
        for d in (self.champ_dir, self.item_dir, self.custom_champ_dir, self.custom_item_dir):
            d.mkdir(parents=True, exist_ok=True)

    def load_manifest(self) -> Dict[str, Any]:
        if self.manifest_file.exists():
            try:
                return json.loads(self.manifest_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"patch": "", "champions": {}, "items": {}}

    def _filter_current_set_champions(self, raw_data: Dict[str, Any], target_set: Optional[int] = None) -> Dict[str, Dict[str, Any]]:
        """Lọc chỉ các tướng thuộc mùa mới nhất (hoặc target_set) để tránh trùng tên tướng giữa các mùa cũ."""
        by_set: Dict[int, Dict[str, Dict[str, Any]]] = {}
        fallback: Dict[str, Dict[str, Any]] = {}
        for cid, info in (raw_data or {}).items():
            if not isinstance(info, dict):
                continue
            name = (info.get("name") or "").strip()
            img_full = ((info.get("image") or {}).get("full") or "").strip()
            if not name or not img_full:
                continue
            m = re.search(r"TFT(?:Set)?(\d+)[_/]", cid, re.I)
            if m:
                snum = int(m.group(1))
                by_set.setdefault(snum, {})[cid] = info
            else:
                fallback[cid] = info

        if target_set and target_set in by_set and len(by_set[target_set]) >= 25:
            return by_set[target_set]
        if by_set:
            rich_sets = [k for k, v in by_set.items() if len(v) >= 25]
            latest_set = max(rich_sets) if rich_sets else max(by_set.keys())
            return by_set[latest_set]
        return fallback

    def sync(
        self,
        target_set: Optional[int] = None,
        force: bool = False,
        max_workers: int = 8,
        log: Callable[[str], None] = print,
    ) -> Dict[str, Any]:
        """Tải toàn bộ icon tướng & trang bị mới nhất từ Riot Data Dragon về data/assets/."""
        log("[Assets] Đang kiểm tra phiên bản mới nhất trên Riot Data Dragon...")
        versions = _get_json("https://ddragon.leagueoflegends.com/api/versions.json")
        if not isinstance(versions, list) or not versions:
            msg = "Không kết nối được ddragon.leagueoflegends.com (kiểm tra mạng)."
            log(f"[Assets] {msg}")
            return {"ok": False, "error": msg, "champions": 0, "items": 0}

        ver = str(versions[0])
        champ_json = _get_json(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/en_US/tft-champion.json")
        item_json = _get_json(f"https://ddragon.leagueoflegends.com/cdn/{ver}/data/en_US/tft-item.json")

        raw_champs = (champ_json or {}).get("data") or {}
        raw_items = (item_json or {}).get("data") or {}
        selected_champs = self._filter_current_set_champions(raw_champs, target_set=target_set)

        tasks: List[Tuple[str, str, Path, Dict[str, Any]]] = []
        comp_low = {c.lower() for c in BASE_COMPONENTS}

        # Chuẩn bị danh sách tải Tướng
        seen_champ_names = set()
        for cid, info in selected_champs.items():
            name = (info.get("name") or "").strip()
            img_full = ((info.get("image") or {}).get("full") or "").strip()
            if not name or not img_full or name.lower() in seen_champ_names:
                continue
            seen_champ_names.add(name.lower())
            url = f"https://ddragon.leagueoflegends.com/cdn/{ver}/img/tft-champion/{img_full}"
            dest = self.champ_dir / f"{_slug(name)}.png"
            cost = info.get("tier") or info.get("cost") or 1
            tasks.append(("champion", name, dest, {"url": url, "id": cid, "cost": int(cost) if str(cost).isdigit() else 1}))

        # Chuẩn bị danh sách tải Trang bị (ưu tiên 8 mảnh cơ bản + 36 đồ hoàn chỉnh + Ấn/Tạo tác)
        seen_item_names = set()
        for iid, info in raw_items.items():
            if not isinstance(info, dict):
                continue
            name = (info.get("name") or "").strip()
            img_full = ((info.get("image") or {}).get("full") or "").strip()
            if not name or not img_full or name.lower() in seen_item_names:
                continue
            # Bỏ qua vật phẩm debug/augment/consumable rác nếu có
            if any(skip in iid.lower() for skip in ("augment", "tutorial", "debug", "placeholder")):
                continue
            seen_item_names.add(name.lower())
            url = f"https://ddragon.leagueoflegends.com/cdn/{ver}/img/tft-item/{img_full}"
            dest = self.item_dir / f"{_slug(name)}.png"
            is_comp = name.lower() in comp_low
            tasks.append(("item", name, dest, {"url": url, "id": iid, "is_component": is_comp}))

        log(f"[Assets] Patch {ver}: chuẩn bị tải {sum(1 for t in tasks if t[0]=='champion')} tướng & "
            f"{sum(1 for t in tasks if t[0]=='item')} trang bị ({max_workers} luồng)...")

        manifest = {"patch": ver, "champions": {}, "items": {}}
        ok_champ = 0
        ok_item = 0

        def _worker(task):
            kind, name, dest, meta = task
            ok = _download_file(meta["url"], dest, force=force)
            return kind, name, dest, meta, ok

        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            futs = [pool.submit(_worker, t) for t in tasks]
            for fut in as_completed(futs):
                kind, name, dest, meta, ok = fut.result()
                if not ok:
                    continue
                rel = dest.relative_to(self.assets_dir).as_posix()
                if kind == "champion":
                    manifest["champions"][name] = {"file": rel, "id": meta["id"], "cost": meta["cost"]}
                    ok_champ += 1
                else:
                    manifest["items"][name] = {"file": rel, "id": meta["id"], "is_component": meta["is_component"]}
                    ok_item += 1

        self.manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log(f"[Assets] Hoàn tất tải icon Patch {ver}: {ok_champ} tướng, {ok_item} trang bị -> {self.assets_dir}")
        return {"ok": True, "patch": ver, "champions": ok_champ, "items": ok_item, "assets_dir": str(self.assets_dir)}

    def list_templates(self) -> Tuple[Dict[str, List[Path]], Dict[str, List[Path]]]:
        """Trả ({ten_tuong: [path_custom..., path_ddragon]}, {ten_do: [path_custom..., path_ddragon]})."""
        mf = self.load_manifest()
        champs: Dict[str, List[Path]] = {}
        items: Dict[str, List[Path]] = {}

        # 1. Nạp mẫu tùy biến chụp trong trận trước (độ ưu tiên khớp cao nhất cho mô hình 3D bàn đấu)
        for p in sorted(self.custom_champ_dir.glob("*.png")):
            nm = re.sub(r"__\d+$", "", p.stem).replace("_", " ").strip()
            if nm:
                champs.setdefault(nm, []).append(p)
        for p in sorted(self.custom_item_dir.glob("*.png")):
            nm = re.sub(r"__\d+$", "", p.stem).replace("_", " ").strip()
            if nm:
                items.setdefault(nm, []).append(p)

        # 2. Nạp icon từ manifest Riot Data Dragon
        for name, info in (mf.get("champions") or {}).items():
            fp = self.assets_dir / info.get("file", "")
            if fp.is_file():
                champs.setdefault(name, []).append(fp)
        for name, info in (mf.get("items") or {}).items():
            fp = self.assets_dir / info.get("file", "")
            if fp.is_file():
                items.setdefault(name, []).append(fp)

        return champs, items
