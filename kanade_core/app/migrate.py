from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path

from .config import DATA_DIR, DEFAULT_PERSONA

logger = logging.getLogger("kanade.migrate")

ASTRBOT_DATA = Path.home() / ".astrbot" / "data"
ASTRBOT_PLUGIN = ASTRBOT_DATA / "plugin_data" / "astrbot_plugin_dcs_whosin"
ASTRBOT_CONFIG = ASTRBOT_DATA / "config" / "astrbot_plugin_dcs_whosin_config.json"


def _read_json(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def _first_key(value) -> str:
    if isinstance(value, list) and value:
        return str(value[0])
    if isinstance(value, str):
        return value
    return ""


def _read_persona() -> str:
    db_path = ASTRBOT_DATA / "data_v4.db"
    if not db_path.exists():
        return ""
    con = None
    try:
        con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        cur = con.cursor()
        cur.execute("PRAGMA table_info(personas)")
        cols = [row[1] for row in cur.fetchall()]
        if not cols:
            return ""
        rows = cur.execute("SELECT * FROM personas").fetchall()
        candidates = []
        for row in rows:
            data = dict(row)
            name = str(data.get("name") or data.get("persona_id") or data.get("id") or "")
            prompt = str(data.get("system_prompt") or "")
            if prompt:
                candidates.append((name, prompt))
        for name, prompt in candidates:
            if "小奏" in name:
                return prompt
        return candidates[0][1] if candidates else ""
    except Exception as exc:
        logger.warning("read AstrBot persona failed: %s", exc)
        return ""
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def import_astrbot(db, settings: dict, force: bool = False) -> dict:
    summary = {
        "providers": 0,
        "players": 0,
        "memories": 0,
        "persona": False,
        "settings": False,
        "whosin": {"bookings": 0, "assets": 0, "config": False, "points": 0},
        "errors": [],
    }
    if not ASTRBOT_DATA.exists():
        summary["errors"].append("AstrBot 数据目录不存在")
        return summary

    # providers
    if force or not db.list_providers():
        cfg = _read_json(ASTRBOT_DATA / "cmd_config.json")
        sources = {str(s.get("id")): s for s in (cfg.get("provider_sources") or []) if isinstance(s, dict)}
        providers = [p for p in (cfg.get("provider") or []) if isinstance(p, dict)]
        agent_runner = cfg.get("agent_runner") or {}
        default_id = str((agent_runner.get("config") or {}).get("model", {}).get("provider_id") or "")
        imported = 0
        for provider in providers:
            if not provider.get("enable", True):
                continue
            source = sources.get(str(provider.get("provider_source_id") or ""), {})
            base = str(provider.get("api_base") or source.get("api_base") or "").rstrip("/")
            model = str(provider.get("model") or source.get("model") or "")
            api_key = _first_key(provider.get("key")) or _first_key(source.get("key"))
            if not base or not model or not api_key:
                continue
            try:
                db.upsert_provider(
                    {
                        "id": str(provider.get("id") or model),
                        "name": str(provider.get("id") or model),
                        "base_url": base,
                        "api_key": api_key,
                        "model": model,
                        "headers": provider.get("custom_headers") or source.get("custom_headers") or {},
                        "extra_body": provider.get("custom_extra_body") or source.get("custom_extra_body") or {},
                        "enabled": True,
                        "is_default": str(provider.get("id") or "") == default_id,
                    }
                )
                imported += 1
            except Exception as exc:
                summary["errors"].append(f"provider {provider.get('id')}: {exc}")
        if imported and not any(p.get("is_default") for p in db.list_providers()):
            first = db.list_providers()[0]
            db.set_default_provider(first["id"])
        summary["providers"] = imported
        if imported:
            summary["settings"] = True

    # persona
    current_prompt = str(settings["persona"].get("system_prompt") or "")
    if force or not current_prompt or current_prompt == DEFAULT_PERSONA:
        prompt = _read_persona()
        if prompt:
            settings["persona"]["system_prompt"] = prompt
            summary["persona"] = True

    # players
    if force or not db.list_players(limit=1):
        players_path = ASTRBOT_PLUGIN / "players.json"
        data = _read_json(players_path)
        count = 0
        if isinstance(data, dict):
            for qq, item in data.items():
                if not isinstance(item, dict):
                    continue
                db.upsert_player(
                    str(qq),
                    {
                        "names": item.get("names") or [],
                        "profile": item.get("profile") or "",
                        "tags": item.get("tags") or [],
                        "notes": item.get("notes") or [],
                        "site_role": item.get("site_role") or "",
                        "is_owner": bool(item.get("is_owner")),
                        "updated_at": item.get("updated") or "",
                        "count": item.get("count") or 0,
                        "active_hours": item.get("active_hours") or [],
                        "group_role": item.get("group_role") or "",
                        "site_nick": item.get("site_nick") or "",
                        "last_seen": item.get("last_seen") or "",
                        "source": "astrbot:players.json",
                    },
                )
                count += 1
        summary["players"] = count

    # memories
    if force or not db.list_memories():
        count = 0
        for filename in ("long_term_memory.txt", "manual_memory.txt"):
            path = ASTRBOT_PLUGIN / filename
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                text = line.strip()
                if text.startswith("- "):
                    text = text[2:].strip()
                if text and text not in [m["content"] for m in db.list_memories()]:
                    db.add_memory(text, "group", f"astrbot:{filename}")
                    count += 1
        summary["memories"] = count

    # settings from AstrBot
    if force or not (settings["bot"].get("allowed_groups") or settings["bot"].get("allowed_private")):
        cfg = _read_json(ASTRBOT_DATA / "cmd_config.json")
        whitelist = (cfg.get("platform_settings") or {}).get("id_whitelist") or []
        groups = []
        privates = []
        for entry in whitelist:
            text = str(entry)
            if text.isdigit():
                groups.append(text)
            elif "FriendMessage:" in text:
                qq = text.rsplit(":", 1)[-1]
                if qq.isdigit():
                    privates.append(qq)
        plugin_cfg = _read_json(ASTRBOT_CONFIG)
        owner = ""
        ops: list[str] = []
        for qq in plugin_cfg.get("ops_admin_qqs") or []:
            qq = str(qq)
            if qq.isdigit():
                ops.append(qq)
        if ops:
            owner = ops[0]
        else:
            main_admin = str(plugin_cfg.get("main_admin_qq") or "")
            if main_admin.isdigit():
                owner = main_admin
        if owner:
            settings["bot"]["owner_qq"] = owner
            settings["bot"]["ops"] = [q for q in ops if q != owner]
        settings["bot"]["allowed_groups"] = groups
        settings["bot"]["allowed_private"] = privates
        settings["bot"]["wake_prefixes"] = ["/", "小奏"]
        settings["tools"]["pc_admin_qq"] = owner or (ops[0] if ops else "")
        settings["tools"]["pc_groups_all"] = []
        settings["tools"]["pc_groups_admin"] = []
        settings["tools"]["pc_enabled"] = False
        settings["tools"]["opencode_enabled"] = False
        if not settings["tools"].get("opencode_exe"):
            settings["tools"]["opencode_exe"] = str(
                Path.home() / "AppData" / "Roaming" / "npm" / "node_modules" / "opencode-ai" / "bin" / "opencode.exe"
            )
        summary["settings"] = True

    if summary["players"] == 0 and not db.list_players(limit=1):
        summary["errors"].append("未找到 AstrBot 玩家档案")
    summary["whosin"] = import_whosin(db, settings, force=force)
    db.save_settings(settings)
    return summary


def import_whosin(db, settings: dict, force: bool = False) -> dict:
    """Import only durable, non-secret whosin data.

    Secrets (Bot API key, site password, Cookie, certificate password) and
    certificates are deliberately never copied.  They must be entered again
    through the local dashboard.
    """
    result = {"bookings": 0, "assets": 0, "config": False, "points": 0}
    whosin = settings.setdefault("whosin", {})
    source = ASTRBOT_PLUGIN

    config_path = ASTRBOT_DATA / "config" / "astrbot_plugin_dcs_whosin_config.json"
    cfg = _read_json(config_path)
    if cfg and (force or not whosin.get("target_urls") or not whosin.get("bot_qqid")):
        allow = (
            "bot_qqid", "target_urls", "fallback_ips", "timeout_seconds",
            "allowed_groups", "allow_private_chat", "enable_image",
            "cooldown_seconds", "group_interval_seconds",
            "presence_notify_enable", "presence_check_interval_seconds",
            "presence_prefix", "presence_targets", "presence_min_gap_seconds",
            "booking_enable", "booking_admins", "attend_cooldown_seconds",
            "bind_cooldown_seconds", "mj_enable", "mj_sticker_index",
        )
        for key in allow:
            if key in cfg:
                whosin[key] = cfg[key]
        if "bz_admins" in cfg:
            whosin["points_admins"] = cfg.get("bz_admins") or []
        result["config"] = True

    # Durable caches and the single local sticker asset.
    target_dir = DATA_DIR / "whosin"
    (target_dir / "stickers").mkdir(parents=True, exist_ok=True)
    for name in ("chart_data_maimai.json", "chart_data_chunithm.json"):
        src = source / name
        if src.exists():
            (target_dir / name).write_bytes(src.read_bytes())
            result["assets"] += 1
    sticker = source / "mj_sticker_0.gif"
    if sticker.exists():
        (target_dir / "stickers" / "0.gif").write_bytes(sticker.read_bytes())
        result["assets"] += 1

    if force or not db.list_bookings():
        bookings = _read_json(source / "bookings.json")
        items = bookings.get("bookings") if isinstance(bookings, dict) else []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            try:
                db.add_booking(
                    str(item.get("kind") or "场"),
                    str(item.get("machine") or ""),
                    int(item.get("start_ms") or 0),
                    int(item.get("end_ms") or 0),
                    str(item.get("by") or "astrbot"),
                )
                result["bookings"] += 1
            except (TypeError, ValueError):
                continue

    points = _read_json(source / "points.json")
    if isinstance(points, dict) and (force or not db.list_points(limit=1)):
        for qq, value in points.items():
            try:
                db.add_points(str(qq), int(value))
                result["points"] += 1
            except (TypeError, ValueError):
                continue
    return result
