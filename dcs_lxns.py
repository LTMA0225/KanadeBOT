"""落雪查分器（lxns）曲库读取：曲目列表、谱面物量与谱师。

只读公开接口，覆盖 maimai / chunithm，输出结构与旧曲库保持一致，
方便上层直接复用。
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

import aiohttp

BASE = "https://maimai.lxns.net/api/v0"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; dcs-whosin)", "Accept": "application/json"}

_DIFF_KEYS = ("basic", "advanced", "expert", "master", "ultima", "worldsend")


class LxnsError(Exception):
    pass


async def _get_json(path: str, total: int = 25):
    url = BASE + path
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=total), headers=HEADERS, trust_env=False
        ) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    raise LxnsError(f"落雪接口返回 {resp.status}")
                return await resp.json(content_type=None)
    except LxnsError:
        raise
    except asyncio.TimeoutError:
        raise LxnsError("落雪接口超时")
    except Exception as exc:
        raise LxnsError(f"连不上落雪接口（{type(exc).__name__}）")


async def fetch_song_list(game: str) -> List[Dict[str, Any]]:
    data = await _get_json(f"/{game}/song/list", 45)
    songs = data.get("songs") if isinstance(data, dict) else None
    if not isinstance(songs, list) or not songs:
        raise LxnsError("落雪曲库为空")
    return songs


async def fetch_song(game: str, song_id: int) -> Optional[Dict[str, Any]]:
    try:
        data = await _get_json(f"/{game}/song/{song_id}", 20)
    except LxnsError:
        return None
    return data if isinstance(data, dict) else None


def _collect_diffs(song: Dict[str, Any], game: str) -> List[Dict[str, Any]]:
    """把谱面难度规整成按 index 递增的列表。"""
    if game == "maimai":
        out: List[Dict[str, Any]] = []
        diffs = song.get("difficulties") or {}
        if isinstance(diffs, dict):
            for key in ("standard", "dx", "utage"):
                for d in diffs.get(key) or []:
                    if isinstance(d, dict):
                        out.append(dict(d, _type=key))
        return sorted(out, key=lambda d: int(d.get("difficulty") or 0))
    diffs = song.get("difficulties") or []
    if isinstance(diffs, list):
        return [d for d in diffs if isinstance(d, dict)]
    return []


def normalize(song: Dict[str, Any], game: str) -> Optional[Dict[str, Any]]:
    """转成旧曲库结构；每首取一个难度轨道（maimai 取谱面最全的那种）。"""
    title = str(song.get("title") or "").strip()
    if not title:
        return None
    diffs = _collect_diffs(song, game)
    if not diffs:
        return None

    if game == "maimai":
        counts: Dict[str, int] = {}
        for d in diffs:
            t = str(d.get("_type") or "dx")
            counts[t] = counts.get(t, 0) + 1
        track = max(counts, key=lambda k: counts[k])
        diffs = [d for d in diffs if str(d.get("_type") or "dx") == track]

    levels: List[str] = []
    ds: List[Any] = []
    charts: List[Dict[str, Any]] = []
    for d in sorted(diffs, key=lambda x: int(x.get("difficulty") or 0)):
        levels.append(str(d.get("level") or ""))
        lv = d.get("level_value")
        ds.append(float(lv) if lv not in (None, "") else None)
        notes = d.get("notes") or {}
        row: Dict[str, Any] = {}
        if isinstance(notes, dict) and notes.get("total"):
            if game == "maimai":
                row["notes"] = [
                    int(notes.get("tap") or 0), int(notes.get("hold") or 0),
                    int(notes.get("slide") or 0), int(notes.get("touch") or 0),
                    int(notes.get("break") or 0),
                ]
            else:
                row["notes"] = [
                    int(notes.get("tap") or 0), int(notes.get("hold") or 0),
                    int(notes.get("slide") or 0), int(notes.get("air") or 0),
                    int(notes.get("flick") or 0),
                ]
        if d.get("note_designer"):
            row["charter"] = str(d.get("note_designer"))
        charts.append(row)

    item: Dict[str, Any] = {
        "id": str(song.get("id") or ""),
        "title": title,
        "level": levels,
        "ds": ds,
        "charts": charts,
        "basic_info": {
            "title": title,
            "artist": str(song.get("artist") or ""),
            "bpm": song.get("bpm"),
            "genre": str(song.get("genre") or ""),
            "from": str(song.get("version") or ""),
        },
    }
    if game == "maimai":
        item["type"] = str(diffs[0].get("_type") or "dx")
    return item


async def build_chart_library(game: str) -> List[Dict[str, Any]]:
    """拉取整个曲库并带上物量（并发有上限），失败则返回不带物量的版本。"""
    songs = await fetch_song_list(game)
    base = [n for n in (normalize(s, game) for s in songs if isinstance(s, dict)) if n]
    sem = asyncio.Semaphore(8)

    async def fill(item: Dict[str, Any]) -> None:
        async with sem:
            detail = await fetch_song(game, int(item["id"])) if str(item["id"]).isdigit() else None
        if not detail:
            return
        full = normalize(detail, game)
        if full and full.get("charts"):
            item["charts"] = full["charts"]
            if not any(x is not None for x in item.get("ds") or []):
                item["ds"] = full.get("ds")

    await asyncio.gather(*(fill(it) for it in base))
    return base
