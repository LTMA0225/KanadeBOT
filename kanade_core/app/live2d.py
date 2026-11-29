from __future__ import annotations

import json
from pathlib import Path


class Live2DService:
    """Manages pre-rendered official Project SEKAI Kanade Live2D GIF motion assets."""

    def __init__(self, db):
        self.db = db

    @property
    def config(self) -> dict:
        return self.db.get_settings().get("live2d", {}) or {}

    def catalog_path(self) -> Path:
        return Path(str(self.config.get("catalog_path") or r"D:\kzj_live2d\motions_catalog.json"))

    def assets_dir(self) -> Path:
        return Path(str(self.config.get("assets_dir") or r"D:\kzj_live2d\assets\motions"))

    def previews_dir(self) -> Path:
        return self.assets_dir().parent / "previews"

    def list_motions(self) -> list[dict]:
        cpath = self.catalog_path()
        adir = self.assets_dir()
        pdir = self.previews_dir()
        if not cpath.exists():
            return []
        try:
            raw = json.loads(cpath.read_text(encoding="utf-8"))
        except Exception:
            return []
        out = []
        for item in raw.get("motions", []):
            mid = str(item.get("id") or "").strip().lower()
            if not mid:
                continue
            gif = adir / f"{mid}.gif"
            png = pdir / f"{mid}.png"
            out.append(
                {
                    "id": mid,
                    "label": str(item.get("label") or mid),
                    "aliases": list(item.get("aliases") or []),
                    "motion": str(item.get("motion") or ""),
                    "facial": str(item.get("facial") or ""),
                    "duration": float(item.get("duration") or 2.2),
                    "ready": gif.exists(),
                    "size_kb": round(gif.stat().st_size / 1024, 1) if gif.exists() else 0.0,
                    "gif_path": str(gif),
                    "preview_path": str(png) if png.exists() else "",
                }
            )
        return out

    def get_gif_path(self, motion_id: str) -> Path | None:
        mid = str(motion_id or "").strip().lower()
        for item in self.list_motions():
            if item["id"] == mid or mid in [a.lower() for a in item["aliases"]] or mid == item["label"].lower():
                p = Path(item["gif_path"])
                return p if p.exists() else None
        return None

    def get_preview_path(self, motion_id: str) -> Path | None:
        mid = str(motion_id or "").strip().lower()
        for item in self.list_motions():
            if item["id"] == mid:
                p = Path(item["preview_path"]) if item["preview_path"] else Path("")
                return p if p.exists() and p.is_file() else None
        return None
