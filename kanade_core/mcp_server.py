# -*- coding: utf-8 -*-
"""
Kanade Core — Unified MCP Server & Antigravity MCP App Backend

Exposes:
  - UI Resource: ui://kanade-core/console.html (text/html;profile=mcp-app)
  - Entrypoint Tool: open_kanade_console (inline + aux_pane + global sidebar)
  - Model Tools: overview, service control, players, memories, providers, whosin,
                 persona/settings, live2d catalog, tts synthesis, logs/sessions
  - App-Only Tools: app_load_tab, app_get_motion_media, app_run_action
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import aiohttp
from mcp import types
from mcp.server.fastmcp import FastMCP

# Ensure D:\KanadeCore is importable regardless of working directory
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Configure logging strictly to stderr so stdout stays 100% pure MCP JSON-RPC!
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="[%(asctime)s] [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("kanade.mcp")

from app.config import DATA_DIR, DB_PATH, LOG_DIR, LOG_PATH
from app.db import Database
from app.live2d import Live2DService
from app.provider import ProviderService
from app.tts import TTSService
from app.whosin import mask_config
from app.whosin.booking import active_bookings, parse_booking

APP_URI = "ui://kanade-core/console.html"
DEFAULT_HTML_PATH = ROOT / "mcp_app" / "dist" / "kanade_console.html"

PANE_META = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Kanade Core"},
            {"type": "global", "title": "Kanade Core"},
        ]
    },
}
INLINE_META = {"ui": {"resourceUri": APP_URI}}
APP_ONLY_META = {"ui": {"visibility": ["app"]}}

mcp = FastMCP("kanade-core")

_db: Database | None = None
_providers: ProviderService | None = None
_tts: TTSService | None = None
_live2d: Live2DService | None = None


def _ensure_services() -> tuple[Database, ProviderService, TTSService, Live2DService]:
    global _db, _providers, _tts, _live2d
    if _db is None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        _db = Database(DB_PATH)
        _db.init()
        _providers = ProviderService(_db)
        _tts = TTSService(_db, ROOT)
        _live2d = Live2DService(_db)
    assert _db and _providers and _tts and _live2d
    return _db, _providers, _tts, _live2d


def _public_provider(p: dict) -> dict:
    key = str(p.get("api_key") or "")
    return {
        "id": p.get("id"),
        "name": p.get("name"),
        "base_url": p.get("base_url"),
        "model": p.get("model"),
        "enabled": bool(p.get("enabled")),
        "is_default": bool(p.get("is_default")),
        "key_set": bool(key),
        "key_hint": ("…" + key[-4:]) if len(key) >= 4 else "",
    }


def _safe_settings(settings: dict) -> dict:
    bot = dict(settings.get("bot") or {})
    bot["onebot_token_set"] = bool(bot.pop("onebot_token", ""))
    dash = dict(settings.get("dashboard") or {})
    dash.pop("password_hash", None)
    return {
        "bot": bot,
        "persona": {"system_prompt": str((settings.get("persona") or {}).get("system_prompt") or "")},
        "dashboard": dash,
        "tools": dict(settings.get("tools") or {}),
        "tts": dict(settings.get("tts") or {}),
        "live2d": dict(settings.get("live2d") or {}),
        "ticket": dict(settings.get("ticket") or {}),
        "whosin": mask_config(settings.get("whosin") or {}),
    }


async def _probe_http(url: str, timeout_s: float = 2.0) -> dict:
    t0 = time.perf_counter()
    try:
        timeout = aiohttp.ClientTimeout(total=timeout_s)
        async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as sess:
            async with sess.get(url) as resp:
                ms = int((time.perf_counter() - t0) * 1000)
                body = None
                if "application/json" in (resp.headers.get("Content-Type") or ""):
                    try:
                        body = await resp.json()
                    except Exception:
                        body = None
                return {"online": resp.status < 500, "status": resp.status, "latency_ms": ms, "data": body}
    except Exception as exc:
        return {"online": False, "error": str(exc)[:120]}


async def _collect_overview() -> dict:
    db, providers, tts, live2d = _ensure_services()
    settings = db.get_settings()
    raw_stats = db.stats()
    daily_norm = [
        {"date": d.get("date") or d.get("day") or "", "day": d.get("date") or d.get("day") or "", "count": d.get("count", 0)}
        for d in (raw_stats.get("daily") or [])
    ]
    stats = {
        **raw_stats,
        "players": raw_stats.get("total_players", 0),
        "memories": raw_stats.get("total_memories", 0),
        "messages": raw_stats.get("total_messages", 0),
        "sessions": raw_stats.get("total_sessions", 0),
        "daily": daily_norm,
    }
    default_p = providers.default_provider()
    motions = live2d.list_motions()

    kc_probe, astr_probe, nap_probe, tts_probe = await asyncio.gather(
        _probe_http("http://127.0.0.1:6201/api/health", 1.8),
        _probe_http("http://127.0.0.1:6185", 1.8),
        _probe_http("http://127.0.0.1:6099", 1.8),
        tts.health(),
    )

    recent = db.recent_messages(10)
    sessions = db.list_sessions()[:8]
    bookings = active_bookings(db.list_bookings(50))

    return {
        "bot_name": (settings.get("bot") or {}).get("name") or "小奏",
        "wake_prefixes": (settings.get("bot") or {}).get("wake_prefixes") or ["/", "小奏"],
        "stats": stats,
        "services": {
            "kanade_core": {
                "url": "http://127.0.0.1:6201",
                "online": bool(kc_probe.get("online")),
                "latency_ms": kc_probe.get("latency_ms"),
            },
            "astrbot": {
                "url": "http://127.0.0.1:6185",
                "online": bool(astr_probe.get("online")),
                "latency_ms": astr_probe.get("latency_ms"),
            },
            "napcat": {
                "url": "http://127.0.0.1:6099",
                "online": bool(nap_probe.get("online")),
                "latency_ms": nap_probe.get("latency_ms"),
            },
            "kanade_tts": {
                "url": "http://127.0.0.1:9880",
                "online": bool(tts_probe.get("online")),
                "voice": tts_probe.get("voice") or "kzj-v2Pro",
                "vram": tts_probe.get("vram") or {},
                "load_sec": tts_probe.get("load_sec"),
            },
            "live2d": {
                "online": sum(1 for m in motions if m["ready"]) > 0,
                "ready_count": sum(1 for m in motions if m["ready"]),
                "total_count": len(motions),
            },
        },
        "default_provider": _public_provider(default_p) if default_p else None,
        "active_bookings_count": len(bookings),
        "recent": recent,
        "sessions": sessions,
        "timestamp": int(time.time()),
    }


def _tail_file(path: Path, lines: int = 80) -> list[str]:
    if not path.exists():
        return [f"(日志文件不存在: {path})"]
    try:
        raw = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return raw[-max(1, min(lines, 300)):]
    except Exception as exc:
        return [f"(读取日志失败: {exc})"]


def _start_kanade_core_backend() -> dict:
    py = Path(sys.executable)
    out_log = LOG_DIR / "mcp-backend.out.log"
    err_log = LOG_DIR / "mcp-backend.err.log"
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    creation = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    with open(out_log, "ab") as f_out, open(err_log, "ab") as f_err:
        proc = subprocess.Popen(
            [str(py), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "6201"],
            cwd=str(ROOT),
            stdout=f_out,
            stderr=f_err,
            stdin=subprocess.DEVNULL,
            creationflags=creation,
        )
    return {"ok": True, "action": "started", "pid": proc.pid, "url": "http://127.0.0.1:6201"}


def _stop_kanade_core_backend() -> dict:
    cmd = (
        "$p = Get-NetTCPConnection -LocalPort 6201 -State Listen -ErrorAction SilentlyContinue "
        "| Select-Object -ExpandProperty OwningProcess -Unique; "
        "if ($p) { $p | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }; "
        "Write-Output ($p -join ',') }"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=10)
    killed = (res.stdout or "").strip()
    return {"ok": True, "action": "stopped", "killed_pids": killed or "none"}


def _trigger_tts_watchdog() -> dict:
    cmd = "Start-ScheduledTask -TaskName KanadeLocalTTSWatchdog -ErrorAction SilentlyContinue"
    subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=10)
    return {"ok": True, "action": "triggered_watchdog", "task": "KanadeLocalTTSWatchdog"}


def _ok_result(summary_text: str, data: dict) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=summary_text)],
        structuredContent=data,
    )


# ==========================================================================
# 1. MCP App UI Resource
# ==========================================================================

@mcp.resource(
    APP_URI,
    name="Kanade Core Console",
    description="Kanade Core 交互式控制台界面（《还在收敛的解》蓝图双配色主题）",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def kanade_console_html() -> str:
    custom = os.environ.get("KANADE_MCP_APP_HTML", "").strip()
    path = Path(custom) if custom else DEFAULT_HTML_PATH
    if not path.exists():
        return (
            "<!doctype html><html><body style='background:#0e0f12;color:#f3efe6;font-family:monospace;padding:24px'>"
            "<h2>Kanade Core MCP App HTML 未构建</h2>"
            f"<p>Missing: {path}</p></body></html>"
        )
    return path.read_text(encoding="utf-8")


# ==========================================================================
# 2. Entrypoint Tool (Inline + Aux Pane + Global Sidebar)
# ==========================================================================

@mcp.tool(
    name="open_kanade_console",
    title="Kanade Core",
    description=(
        "打开 Kanade Core 交互式控制台（《还在收敛的解》蓝图配色主题），"
        "查看并操作运行遥测、店务包场点数、679 玩家档案、374 长期记忆、模型源、常驻日语语音与 18 组官方 Live2D 动图。"
    ),
    meta=PANE_META,
)
async def open_kanade_console(tab: str = "overview") -> types.CallToolResult:
    valid_tabs = {"overview", "whosin", "players", "memories", "providers", "voice_live2d", "sessions", "settings", "logs"}
    active_tab = tab if tab in valid_tabs else "overview"
    ov = await _collect_overview()
    svcs = ov["services"]
    summary = (
        f"Kanade Core 控制台已打开（当前模块：{active_tab}）\n"
        f"- 数据库：玩家 {ov['stats'].get('players', 0)} · 记忆 {ov['stats'].get('memories', 0)} · 消息 {ov['stats'].get('messages', 0)}\n"
        f"- 服务状态：KanadeCore(6201)={'在线' if svcs['kanade_core']['online'] else '离线'} | "
        f"AstrBot(6185)={'在线' if svcs['astrbot']['online'] else '离线'} | "
        f"NapCat(6099)={'在线' if svcs['napcat']['online'] else '离线'} | "
        f"小奏语音(9880)={'在线' if svcs['kanade_tts']['online'] else '离线'} | "
        f"Live2D={svcs['live2d']['ready_count']}/{svcs['live2d']['total_count']}"
    )
    return _ok_result(summary, {"activeTab": active_tab, "overview": ov})


# ==========================================================================
# 3. Model-Usable MCP Tools
# ==========================================================================

@mcp.tool(
    name="kanade_overview",
    title="Kanade Core Telemetry",
    description="获取 Kanade Core 与本机小奏生态（KanadeCore 6201、AstrBot 6185、NapCat 6099、小奏低显存语音 9880、18 组官方 Live2D 动图）的实时健康与统计摘要。",
)
async def kanade_overview() -> types.CallToolResult:
    ov = await _collect_overview()
    return _ok_result(json.dumps(ov, ensure_ascii=False, indent=2), ov)


@mcp.tool(
    name="kanade_service_control",
    title="Control Kanade Services",
    description="查看或启停本机服务：service 可选 'kanade_core'（6201 Web 控制台）或 'tts'（9880 小奏常驻语音）；action 可选 'status' / 'start' / 'stop'。",
)
async def kanade_service_control(service: str = "kanade_core", action: str = "status") -> types.CallToolResult:
    _, _, tts, _ = _ensure_services()
    svc = (service or "kanade_core").strip().lower()
    act = (action or "status").strip().lower()

    if svc == "kanade_core":
        if act == "start":
            probe = await _probe_http("http://127.0.0.1:6201/api/health", 1.5)
            if probe.get("online"):
                res = {"ok": True, "action": "already_running", "url": "http://127.0.0.1:6201"}
            else:
                res = _start_kanade_core_backend()
                await asyncio.sleep(2.0)
                res["probe"] = await _probe_http("http://127.0.0.1:6201/api/health", 2.0)
        elif act == "stop":
            res = _stop_kanade_core_backend()
        else:
            res = await _probe_http("http://127.0.0.1:6201/api/health", 2.0)
        return _ok_result(json.dumps(res, ensure_ascii=False), res)

    if svc == "tts":
        if act == "start":
            res = _trigger_tts_watchdog()
            await asyncio.sleep(1.5)
            res["health"] = await tts.health()
        else:
            res = await tts.health()
        return _ok_result(json.dumps(res, ensure_ascii=False), res)

    return _ok_result(f"未知服务：{svc}（支持 kanade_core / tts）", {"ok": False, "error": "unknown_service"})


@mcp.tool(
    name="kanade_players",
    title="Manage Kanade Players",
    description="查询或更新音游窝玩家档案（679 位）：action 可选 'list' / 'get' / 'update'。",
)
async def kanade_players(
    action: str = "list",
    query: str = "",
    qq: str = "",
    name: str = "",
    role: str = "",
    profile: str = "",
    notes_csv: str = "",
    limit: int = 30,
) -> types.CallToolResult:
    db, _, _, _ = _ensure_services()
    act = (action or "list").strip().lower()
    if act == "get" and qq:
        p = db.get_player(qq)
        return _ok_result(json.dumps(p or {"error": "not_found"}, ensure_ascii=False), {"player": p})
    if act == "update" and qq:
        existing = db.get_player(qq) or {}
        payload = {
            "name": name or existing.get("name") or qq,
            "role": role if role != "" else (existing.get("role") or ""),
            "profile": profile if profile != "" else (existing.get("profile") or ""),
            "tags": existing.get("tags") or [],
            "notes": [x.strip() for x in notes_csv.split("|") if x.strip()] if notes_csv else (existing.get("notes") or []),
            "site_nick": existing.get("site_nick") or "",
            "group_role": existing.get("group_role") or "",
            "count": existing.get("count") or 0,
            "active_hours": existing.get("active_hours") or {},
            "last_seen": existing.get("last_seen") or 0,
            "source": existing.get("source") or "mcp",
        }
        db.upsert_player(qq, payload)
        updated = db.get_player(qq)
        return _ok_result(f"已更新玩家档案 {qq}", {"ok": True, "player": updated})
    players = db.list_players(q=query, limit=max(1, min(limit, 100)))
    return _ok_result(f"共匹配 {len(players)} 位玩家", {"players": players, "count": len(players)})


@mcp.tool(
    name="kanade_memories",
    title="Manage Kanade Memories",
    description="管理小奏长期记忆库（374 条）：action 可选 'list' / 'add' / 'delete'。",
)
async def kanade_memories(
    action: str = "list",
    query: str = "",
    content: str = "",
    scope: str = "group",
    memory_id: int = 0,
) -> types.CallToolResult:
    db, _, _, _ = _ensure_services()
    act = (action or "list").strip().lower()
    if act == "add" and content.strip():
        mid = db.add_memory(content.strip(), scope=scope or "group", source="mcp")
        return _ok_result(f"已写入记忆 #{mid}", {"ok": True, "id": mid})
    if act == "delete" and memory_id > 0:
        db.delete_memory(memory_id)
        return _ok_result(f"已删除记忆 #{memory_id}", {"ok": True, "deleted_id": memory_id})
    items = db.list_memories(q=query)
    return _ok_result(f"共 {len(items)} 条记忆（返回前 80 条）", {"memories": items[:80], "total": len(items)})


@mcp.tool(
    name="kanade_providers",
    title="Manage Model Providers",
    description="管理远程模型源：action 可选 'list' / 'toggle' / 'set_default' / 'test'（密钥全程脱敏）。",
)
async def kanade_providers(
    action: str = "list",
    provider_id: str = "",
    enabled: bool = True,
) -> types.CallToolResult:
    db, providers, _, _ = _ensure_services()
    act = (action or "list").strip().lower()
    if act == "set_default" and provider_id:
        db.set_default_provider(provider_id)
        return _ok_result(f"已将默认模型源切换为 {provider_id}", {"ok": True, "providers": [_public_provider(p) for p in db.list_providers()]})
    if act == "toggle" and provider_id:
        existing = db.get_provider(provider_id)
        if not existing:
            return _ok_result(f"模型源不存在：{provider_id}", {"ok": False})
        existing["enabled"] = bool(enabled)
        db.upsert_provider(existing)
        return _ok_result(f"模型源 {provider_id} 已{'启用' if enabled else '停用'}", {"ok": True, "providers": [_public_provider(p) for p in db.list_providers()]})
    if act == "test":
        try:
            res = await providers.test(provider_id=provider_id)
            return _ok_result(f"测试通过（{res['latency_ms']}ms）：{res['reply']}", {"ok": True, **res})
        except Exception as exc:
            return _ok_result(f"测试失败：{exc}", {"ok": False, "error": str(exc)})
    plist = [_public_provider(p) for p in db.list_providers()]
    return _ok_result(json.dumps(plist, ensure_ascii=False, indent=2), {"providers": plist})


@mcp.tool(
    name="kanade_whosin",
    title="Manage Whosin Venue Operations",
    description="管理直流会馆店务：action 可选 'status' / 'add_booking' / 'delete_booking' / 'add_points' / 'delete_points'。",
)
async def kanade_whosin(
    action: str = "status",
    booking_text: str = "",
    booking_id: int = 0,
    qq: str = "",
    delta: int = 0,
) -> types.CallToolResult:
    db, _, _, _ = _ensure_services()
    act = (action or "status").strip().lower()
    if act == "add_booking" and booking_text.strip():
        parsed = parse_booking(booking_text.strip())
        if not parsed:
            return _ok_result("包场格式无法解析（示例：包场 舞萌 10日14时~16时）", {"ok": False, "error": "invalid_booking"})
        bid = db.add_booking(parsed["kind"], parsed["machine"], parsed["start_ms"], parsed["end_ms"], "mcp", booking_text.strip())
        return _ok_result(f"已登记包场 #{bid}", {"ok": True, "id": bid, "booking": parsed})
    if act == "delete_booking" and booking_id > 0:
        db.delete_booking(booking_id)
        return _ok_result(f"已删除包场 #{booking_id}", {"ok": True, "deleted_id": booking_id})
    if act == "add_points" and qq.strip() and delta != 0:
        bal = db.add_points(qq.strip(), int(delta))
        return _ok_result(f"QQ {qq} 点数变更 {delta:+d}，当前余额 {bal}", {"ok": True, "qq": qq.strip(), "balance": bal})
    if act == "delete_points" and qq.strip():
        db.delete_points(qq.strip())
        return _ok_result(f"已清除 QQ {qq} 点数记录", {"ok": True, "qq": qq.strip()})

    bookings = db.list_bookings(50)
    points = db.list_points(80)
    presence = db.get_state("presence_snapshot", None)
    data = {
        "bookings": bookings,
        "active_bookings": active_bookings(bookings),
        "points": points,
        "presence": presence,
        "config": mask_config((db.get_settings() or {}).get("whosin") or {}),
    }
    return _ok_result(
        f"店务状态：包场 {len(bookings)} 条（生效 {len(data['active_bookings'])} 条），点数账户 {len(points)} 个",
        data,
    )


@mcp.tool(
    name="kanade_live2d",
    title="Kanade Official Live2D Catalog",
    description="查看 18 组官方 Project SEKAI 宵崎奏 Live2D 预渲染动图清单与状态。",
)
async def kanade_live2d() -> types.CallToolResult:
    _, _, _, live2d = _ensure_services()
    motions = live2d.list_motions()
    ready = sum(1 for m in motions if m["ready"])
    lines = [f"官方宵崎奏 Live2D 动图库：{ready}/{len(motions)} 组就绪"]
    for m in motions:
        lines.append(f"- {m['id']} ({m['label']}) | {m['motion']} + {m['facial']} | {m['size_kb']} KB")
    return _ok_result("\n".join(lines), {"ready_count": ready, "total_count": len(motions), "motions": motions})


@mcp.tool(
    name="kanade_tts_speak",
    title="Synthesize Kanade Voice (Low-VRAM TTS)",
    description="调用本机常驻低显存小奏语音服务（127.0.0.1:9880）合成日语 WAV 语音并返回耗时与文件路径。",
)
async def kanade_tts_speak(text: str = "おはよう…今日も無理しないでね。", lang: str = "ja") -> types.CallToolResult:
    _, _, tts, _ = _ensure_services()
    t0 = time.perf_counter()
    out = await tts.synthesize(text, lang=lang)
    ms = int((time.perf_counter() - t0) * 1000)
    if not out:
        return _ok_result("语音合成失败：请检查本机 9880 语音服务是否在线。", {"ok": False, "elapsed_ms": ms})
    health = await tts.health()
    data = {"ok": True, "file": str(out), "bytes": out.stat().st_size, "elapsed_ms": ms, "vram": health.get("vram") or {}}
    return _ok_result(f"语音合成完成（{ms}ms，{data['bytes']} bytes）：{out}", data)


@mcp.tool(
    name="kanade_logs",
    title="Inspect Kanade & AstrBot Logs",
    description="查看运行日志：source 可选 'kanade' / 'astrbot' / 'tts'，lines 默认 80。",
)
async def kanade_logs(source: str = "kanade", lines: int = 80) -> types.CallToolResult:
    src = (source or "kanade").strip().lower()
    mapping = {
        "kanade": LOG_PATH,
        "astrbot": Path.home() / ".astrbot" / "logs" / "backend.log",
        "tts": Path(r"D:\AstrBot_TTS\watchdog.log"),
    }
    target = mapping.get(src, LOG_PATH)
    rows = _tail_file(target, lines=lines)
    return _ok_result("\n".join(rows[-30:]), {"source": src, "path": str(target), "lines": rows})


# ==========================================================================
# 4. App-Only Interactive Tools (Called by MCP App UI via app.callServerTool)
# ==========================================================================

@mcp.tool(name="app_load_tab", meta=APP_ONLY_META)
async def app_load_tab(tab: str = "overview", query: str = "", limit: int = 60) -> types.CallToolResult:
    db, _, tts, live2d = _ensure_services()
    t = (tab or "overview").strip().lower()

    if t == "overview":
        data = await _collect_overview()
        return _ok_result("overview loaded", {"tab": t, "data": data})
    if t == "whosin":
        bookings = db.list_bookings(60)
        data = {
            "bookings": bookings,
            "active_bookings": active_bookings(bookings),
            "points": db.list_points(80),
            "presence": db.get_state("presence_snapshot", None),
            "config": mask_config((db.get_settings() or {}).get("whosin") or {}),
        }
        return _ok_result("whosin loaded", {"tab": t, "data": data})
    if t == "players":
        players = db.list_players(q=query, limit=max(1, min(limit, 80)))
        total = db.stats().get("total_players", len(players))
        return _ok_result("players loaded", {"tab": t, "data": {"players": players, "total": total}})
    if t == "memories":
        items = db.list_memories(q=query)
        return _ok_result("memories loaded", {"tab": t, "data": {"memories": items[:100], "total": len(items)}})
    if t == "providers":
        plist = [_public_provider(p) for p in db.list_providers()]
        return _ok_result("providers loaded", {"tab": t, "data": {"providers": plist}})
    if t == "voice_live2d":
        health = await tts.health()
        motions = live2d.list_motions()
        return _ok_result(
            "voice_live2d loaded",
            {"tab": t, "data": {"tts_health": health, "motions": motions, "tts_cfg": (db.get_settings() or {}).get("tts") or {}}},
        )
    if t == "sessions":
        sessions = db.list_sessions()[:30]
        tasks = db.list_tasks()
        tickets = db.list_tickets(limit=40)
        audit = db.list_audit(40)
        return _ok_result(
            "sessions loaded",
            {"tab": t, "data": {"sessions": sessions, "tasks": tasks, "tickets": tickets, "audit": audit}},
        )
    if t == "settings":
        return _ok_result("settings loaded", {"tab": t, "data": _safe_settings(db.get_settings())})
    if t == "logs":
        src = query.strip().lower() if query.strip() else "kanade"
        mapping = {
            "kanade": LOG_PATH,
            "astrbot": Path.home() / ".astrbot" / "logs" / "backend.log",
            "tts": Path(r"D:\AstrBot_TTS\watchdog.log"),
        }
        target = mapping.get(src, LOG_PATH)
        return _ok_result("logs loaded", {"tab": t, "data": {"source": src, "path": str(target), "lines": _tail_file(target, 120)}})

    return _ok_result("unknown tab", {"tab": t, "data": {}})


@mcp.tool(name="app_get_motion_media", meta=APP_ONLY_META)
async def app_get_motion_media(motion_id: str = "shy", kind: str = "gif") -> types.CallToolResult:
    _, _, _, live2d = _ensure_services()
    if kind == "png":
        p = live2d.get_preview_path(motion_id)
        mime = "image/png"
    else:
        p = live2d.get_gif_path(motion_id)
        mime = "image/gif"
    if not p or not p.exists():
        return _ok_result("not found", {"ok": False, "motion_id": motion_id})
    raw = p.read_bytes()
    # Stay safely under the 1 MiB CallToolResult trajectory limit!
    if len(raw) > 700_000 and kind != "png":
        # Fallback to crisp PNG preview if a GIF exceeds safe base64 threshold
        png = live2d.get_preview_path(motion_id)
        if png and png.exists():
            raw = png.read_bytes()
            mime = "image/png"
    b64 = base64.b64encode(raw).decode("ascii")
    return _ok_result(
        f"loaded {motion_id} ({mime}, {len(raw)} bytes)",
        {"ok": True, "motion_id": motion_id, "mime": mime, "bytes": len(raw), "data_url": f"data:{mime};base64,{b64}"},
    )


@mcp.tool(name="app_run_action", meta=APP_ONLY_META)
async def app_run_action(action: str, payload_json: str = "{}") -> types.CallToolResult:
    db, providers, tts, _ = _ensure_services()
    try:
        payload = json.loads(payload_json or "{}")
    except Exception:
        payload = {}

    act = (action or "").strip().lower()
    try:
        if act == "start_kanade_core":
            res = _start_kanade_core_backend()
            await asyncio.sleep(2.0)
            res["probe"] = await _probe_http("http://127.0.0.1:6201/api/health", 2.0)
            return _ok_result("started", res)
        if act == "stop_kanade_core":
            return _ok_result("stopped", _stop_kanade_core_backend())
        if act == "start_tts":
            res = _trigger_tts_watchdog()
            await asyncio.sleep(1.5)
            res["health"] = await tts.health()
            return _ok_result("tts_started", res)
        if act == "add_memory":
            text = str(payload.get("content") or "").strip()
            if not text:
                return _ok_result("empty", {"ok": False, "error": "记忆内容不能为空"})
            mid = db.add_memory(text, scope=str(payload.get("scope") or "group"), source="mcp-app")
            return _ok_result("added", {"ok": True, "id": mid})
        if act == "delete_memory":
            db.delete_memory(int(payload.get("id") or 0))
            return _ok_result("deleted", {"ok": True})
        if act == "update_player":
            qq = str(payload.get("qq") or "").strip()
            if not qq:
                return _ok_result("missing qq", {"ok": False, "error": "缺少 QQ"})
            ex = db.get_player(qq) or {}
            notes_raw = payload.get("notes")
            if isinstance(notes_raw, str):
                notes = [x.strip() for x in notes_raw.splitlines() if x.strip()]
            elif isinstance(notes_raw, list):
                notes = [str(x).strip() for x in notes_raw if str(x).strip()]
            else:
                notes = ex.get("notes") or []
            db.upsert_player(
                qq,
                {
                    "name": str(payload.get("name") or ex.get("name") or qq),
                    "role": str(payload.get("role") if "role" in payload else (ex.get("role") or "")),
                    "profile": str(payload.get("profile") if "profile" in payload else (ex.get("profile") or "")),
                    "tags": ex.get("tags") or [],
                    "notes": notes,
                    "site_nick": ex.get("site_nick") or "",
                    "group_role": ex.get("group_role") or "",
                    "count": ex.get("count") or 0,
                    "active_hours": ex.get("active_hours") or {},
                    "last_seen": ex.get("last_seen") or 0,
                    "source": ex.get("source") or "mcp-app",
                },
            )
            return _ok_result("updated", {"ok": True, "player": db.get_player(qq)})
        if act == "toggle_provider":
            pid = str(payload.get("id") or "")
            ex = db.get_provider(pid)
            if not ex:
                return _ok_result("not found", {"ok": False, "error": "模型源不存在"})
            ex["enabled"] = bool(payload.get("enabled"))
            db.upsert_provider(ex)
            return _ok_result("toggled", {"ok": True})
        if act == "set_default_provider":
            pid = str(payload.get("id") or "")
            db.set_default_provider(pid)
            return _ok_result("set_default", {"ok": True})
        if act == "test_provider":
            pid = str(payload.get("id") or "")
            res = await providers.test(provider_id=pid)
            return _ok_result("tested", {"ok": True, **res})
        if act == "add_booking":
            text = str(payload.get("text") or "").strip()
            parsed = parse_booking(text)
            if not parsed:
                return _ok_result("invalid", {"ok": False, "error": "格式示例：包场 舞萌 10日14时~16时"})
            bid = db.add_booking(parsed["kind"], parsed["machine"], parsed["start_ms"], parsed["end_ms"], "mcp-app", text)
            return _ok_result("booked", {"ok": True, "id": bid})
        if act == "delete_booking":
            db.delete_booking(int(payload.get("id") or 0))
            return _ok_result("deleted", {"ok": True})
        if act == "add_points":
            qq = str(payload.get("qq") or "").strip()
            delta = int(payload.get("delta") or 0)
            if not qq or delta == 0:
                return _ok_result("invalid", {"ok": False, "error": "请输入 QQ 号和非零点数"})
            bal = db.add_points(qq, delta)
            return _ok_result("points", {"ok": True, "balance": bal})
        if act == "test_tts":
            text = str(payload.get("text") or "おはよう…今日も無理しないでね。").strip()
            t0 = time.perf_counter()
            out = await tts.synthesize(text, lang=str(payload.get("lang") or "ja"))
            ms = int((time.perf_counter() - t0) * 1000)
            if not out:
                return _ok_result("fail", {"ok": False, "error": "9880 语音服务未就绪"})
            return _ok_result("tts_ok", {"ok": True, "file": str(out), "bytes": out.stat().st_size, "elapsed_ms": ms})
        if act == "session_messages":
            umo = str(payload.get("umo") or "")
            return _ok_result("msgs", {"ok": True, "messages": db.get_messages(umo, 60)})
        if act == "save_settings":
            patch: dict[str, Any] = {}
            if "bot" in payload and isinstance(payload["bot"], dict):
                patch["bot"] = payload["bot"]
            if "persona" in payload and isinstance(payload["persona"], dict):
                patch["persona"] = payload["persona"]
            if "tts" in payload and isinstance(payload["tts"], dict):
                patch["tts"] = payload["tts"]
            if "live2d" in payload and isinstance(payload["live2d"], dict):
                patch["live2d"] = payload["live2d"]
            if patch:
                db.patch_settings(patch)
            return _ok_result("saved", {"ok": True})
    except Exception as exc:
        logger.exception("app_run_action %s failed", act)
        return _ok_result(f"error: {exc}", {"ok": False, "error": str(exc)})

    return _ok_result(f"unknown action: {act}", {"ok": False, "error": f"未知操作：{act}"})


if __name__ == "__main__":
    _ensure_services()
    mcp.run(transport="stdio")
