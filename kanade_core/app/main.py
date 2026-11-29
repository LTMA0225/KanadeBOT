from __future__ import annotations

import json
import logging
import subprocess
import socket
import os
import re
from datetime import datetime
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .agent import BotAgent
from .commands import CommandRegistry
from .config import DATA_DIR, DB_PATH, LOG_DIR, LOG_PATH, ROOT, WEB_DIR, deep_merge
from .db import Database
from .logbuf import setup_logging, tail_logs
from .migrate import import_astrbot
from .onebot import OneBotClient
from .provider import ProviderError, ProviderService, extract_text
from .scheduler import WhosinScheduler
from .ticket import TicketService
from .tasks import TaskScheduler, next_cron_time
from .security import hash_password, new_token, verify_password
from .tools import ToolBox
from .tts import TTSService
from .live2d import Live2DService
from .whosin import WhosinService, mask_config
from .whosin.booking import active_bookings, format_confirm, format_notice, parse_booking

logger = logging.getLogger("kanade.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    setup_logging(str(LOG_PATH))
    db = Database(DB_PATH)
    db.init()

    settings = db.get_settings()
    if not settings["dashboard"].get("password_hash"):
        settings["dashboard"]["password_hash"] = hash_password("kanade")
        db.save_settings(settings)
        logger.warning("初始控制台账号：admin / kanade（请在设置里修改密码）")

    try:
        summary = import_astrbot(db, settings, force=False)
        settings = db.get_settings()
        logger.info("AstrBot 数据导入检查：%s", summary)
    except Exception:
        logger.exception("AstrBot 数据导入失败（不影响启动）")

    providers = ProviderService(db)
    toolbox = ToolBox(db, ROOT)
    agent = BotAgent(db, providers, toolbox)
    whosin = WhosinService(db)
    tickets = TicketService(db)
    commands = CommandRegistry(db, whosin, tickets)
    tts_service = TTSService(db, ROOT)
    live2d_service = Live2DService(db)
    app.state.db = db
    app.state.providers = providers
    app.state.toolbox = toolbox
    app.state.agent = agent
    app.state.whosin = whosin
    app.state.commands = commands
    app.state.tickets = tickets
    app.state.tts = tts_service
    app.state.live2d = live2d_service
    tickets.bind(app)
    app.state.onebot = None
    app.state.started_at = time.time()
    app.state.login_attempts = {}
    app.state.scheduler = WhosinScheduler(app)
    await app.state.scheduler.start()
    app.state.tasks = TaskScheduler(app)
    await app.state.tasks.start()
    await app.state.tickets.start()

    default_provider = providers.default_provider()
    logger.info(
        "Kanade Core started. dashboard=http://127.0.0.1:6201 onebot=ws://127.0.0.1:6201/onebot/ws provider=%s",
        (default_provider or {}).get("id") or "none",
    )
    yield
    await app.state.scheduler.stop()
    await app.state.tasks.stop()
    await app.state.tickets.stop()
    db.close()


app = FastAPI(title="Kanade Core", lifespan=lifespan, docs_url=None, redoc_url=None)
app.mount("/assets", StaticFiles(directory=str(WEB_DIR / "assets")), name="assets")


def db_of(request: Request) -> Database:
    return request.app.state.db


def require_auth(request: Request) -> str:
    token = request.cookies.get("kanade_session")
    if not token or not db_of(request).get_auth(token):
        raise HTTPException(status_code=401, detail="未登录")
    return token


def public_provider(provider: dict) -> dict:
    key = str(provider.get("api_key") or "")
    return {
        "id": provider.get("id"),
        "name": provider.get("name"),
        "base_url": provider.get("base_url"),
        "model": provider.get("model"),
        "enabled": bool(provider.get("enabled")),
        "is_default": bool(provider.get("is_default")),
        "headers": provider.get("headers") or {},
        "extra_body": provider.get("extra_body") or {},
        "key_set": bool(key),
        "key_hint": ("…" + key[-4:]) if len(key) >= 4 else "",
    }


def merge_provider(existing: dict | None, body: dict) -> dict:
    data = dict(existing or {})
    for key in ("id", "name", "base_url", "api_key", "model"):
        if key in body and (body[key] is not None and str(body[key]).strip() != ""):
            data[key] = str(body[key]).strip()
    if "enabled" in body:
        data["enabled"] = bool(body["enabled"])
    if "is_default" in body:
        data["is_default"] = bool(body["is_default"])
    for key in ("headers", "extra_body"):
        if key in body:
            value = body[key]
            if isinstance(value, str):
                value = json.loads(value or "{}")
            data[key] = value
    return data


@app.post("/api/login")
async def login(request: Request):
    payload = await request.json()
    username = str(payload.get("username") or "")
    password = str(payload.get("password") or "")
    attempts = request.app.state.login_attempts
    ip = request.client.host if request.client else "local"
    now = time.time()
    history = [t for t in attempts.get(ip, []) if now - t < 60]
    if len(history) >= 20:
        raise HTTPException(status_code=429, detail="尝试过于频繁，请稍后再试")
    history.append(now)
    attempts[ip] = history

    settings = db_of(request).get_settings()
    dashboard = settings["dashboard"]
    if username != str(dashboard.get("username") or "admin") or not verify_password(
        password, str(dashboard.get("password_hash") or "")
    ):
        raise HTTPException(status_code=401, detail="账号或密码错误")
    token = new_token()
    db_of(request).create_auth(token)
    response = JSONResponse({"ok": True, "username": username})
    response.set_cookie(
        "kanade_session", token, httponly=True, samesite="lax", max_age=7 * 86400, path="/"
    )
    return response


@app.post("/api/logout")
async def logout(request: Request):
    token = request.cookies.get("kanade_session")
    if token:
        db_of(request).delete_auth(token)
    response = JSONResponse({"ok": True})
    response.delete_cookie("kanade_session", path="/")
    return response


@app.get("/api/me")
async def me(request: Request, token: str = Depends(require_auth)):
    settings = db_of(request).get_settings()
    return {"username": settings["dashboard"].get("username") or "admin"}


@app.get("/api/overview")
async def overview(request: Request, token: str = Depends(require_auth)):
    db = db_of(request)
    settings = db.get_settings()
    providers = request.app.state.providers
    default = providers.default_provider()
    onebot = request.app.state.onebot
    return {
        "bot": settings["bot"].get("name"),
        "stats": db.stats(),
        "sessions": db.list_sessions()[:8],
        "recent": db.recent_messages(8),
        "provider": public_provider(default) if default else None,
        "onebot": {
            "connected": bool(onebot and onebot.connected),
            "self_id": getattr(onebot, "self_id", "") if onebot else "",
        },
        "tools": {
            "pc_enabled": bool(settings["tools"].get("pc_enabled")),
            "opencode_enabled": bool(settings["tools"].get("opencode_enabled")),
        },
        "uptime": max(0, int(time.time() - request.app.state.started_at)),
    }


@app.get("/api/sessions")
async def sessions(request: Request, token: str = Depends(require_auth)):
    return {"sessions": db_of(request).list_sessions()}


@app.get("/api/sessions/{umo}/messages")
async def session_messages(umo: str, request: Request, token: str = Depends(require_auth)):
    return {"messages": db_of(request).get_messages(umo, 100)}


@app.delete("/api/sessions/{umo}")
async def clear_session(umo: str, request: Request, token: str = Depends(require_auth)):
    db_of(request).clear_session(umo)
    return {"ok": True}


@app.get("/api/providers")
async def providers(request: Request, token: str = Depends(require_auth)):
    return {"providers": [public_provider(p) for p in db_of(request).list_providers()]}


@app.post("/api/providers")
async def add_provider(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    try:
        data = merge_provider(None, body)
        if not all(data.get(k) for k in ("id", "base_url", "api_key", "model")):
            raise ValueError("id/base_url/api_key/model 都不能为空")
        db_of(request).upsert_provider(data)
        if data.get("is_default"):
            db_of(request).set_default_provider(data["id"])
        return {"ok": True, "provider": public_provider(db_of(request).get_provider(data["id"]))}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/api/providers/{provider_id}")
async def update_provider(provider_id: str, request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    db = db_of(request)
    existing = db.get_provider(provider_id)
    if not existing:
        raise HTTPException(status_code=404, detail="模型源不存在")
    try:
        data = merge_provider(existing, body)
        data["id"] = provider_id
        db.upsert_provider(data)
        if data.get("is_default"):
            db.set_default_provider(provider_id)
        return {"ok": True, "provider": public_provider(db.get_provider(provider_id))}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/providers/{provider_id}")
async def delete_provider(provider_id: str, request: Request, token: str = Depends(require_auth)):
    db = db_of(request)
    db.delete_provider(provider_id)
    remaining = [p for p in db.list_providers() if p["enabled"]]
    if remaining and not any(p["is_default"] for p in remaining):
        db.set_default_provider(remaining[0]["id"])
    return {"ok": True}


@app.post("/api/providers/{provider_id}/default")
async def default_provider(provider_id: str, request: Request, token: str = Depends(require_auth)):
    db_of(request).set_default_provider(provider_id)
    return {"ok": True}


@app.post("/api/providers/{provider_id}/test")
async def test_provider(provider_id: str, request: Request, token: str = Depends(require_auth)):
    try:
        result = await request.app.state.providers.test(provider_id)
        return {"ok": True, **result}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/memories")
async def memories(request: Request, q: str = "", token: str = Depends(require_auth)):
    return {"memories": db_of(request).list_memories(q)}


@app.post("/api/memories")
async def add_memory(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    content = str(body.get("content") or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="内容不能为空")
    memory_id = db_of(request).add_memory(content[:500], str(body.get("scope") or "group"), "dashboard")
    return {"ok": True, "id": memory_id}


@app.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: int, request: Request, token: str = Depends(require_auth)):
    db_of(request).delete_memory(memory_id)
    return {"ok": True}


@app.get("/api/players")
async def players(request: Request, q: str = "", token: str = Depends(require_auth)):
    return {"players": db_of(request).list_players(q, limit=1000)}


@app.get("/api/players/{qq}")
async def player(qq: str, request: Request, token: str = Depends(require_auth)):
    item = db_of(request).get_player(qq)
    if not item:
        raise HTTPException(status_code=404, detail="玩家不存在")
    return item


@app.put("/api/players/{qq}")
async def update_player(qq: str, request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    db = db_of(request)
    item = db.get_player(qq)
    if not item:
        raise HTTPException(status_code=404, detail="玩家不存在")
    for key in ("names", "tags", "notes"):
        if key in body:
            item[key] = body[key]
    for key in ("profile", "site_role"):
        if key in body:
            item[key] = str(body[key] or "")
    if "is_owner" in body:
        item["is_owner"] = bool(body["is_owner"])
    db.upsert_player(qq, item)
    return {"ok": True, "player": db.get_player(qq)}


@app.get("/api/tools")
async def tools(request: Request, token: str = Depends(require_auth)):
    db = db_of(request)
    settings = db.get_settings()
    schemas = request.app.state.toolbox.schemas()
    return {
        "tools": [
            {"name": item["function"]["name"], "description": item["function"]["description"]}
            for item in schemas
        ],
        "settings": settings["tools"],
        "audit": db.list_audit(100),
    }


@app.put("/api/tools")
async def update_tools(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    allowed = {"pc_enabled", "pc_admin_qq", "pc_groups_all", "pc_groups_admin", "opencode_enabled", "opencode_exe"}
    patch = {k: v for k, v in body.items() if k in allowed}
    settings = db_of(request).patch_settings({"tools": patch})
    return {"ok": True, "settings": settings["tools"]}


@app.get("/api/settings")
async def get_settings(request: Request, token: str = Depends(require_auth)):
    settings = db_of(request).get_settings()
    safe = json.loads(json.dumps(settings, ensure_ascii=False))
    safe["dashboard"].pop("password_hash", None)
    safe["whosin"] = mask_config(safe.get("whosin", {}))
    return safe


@app.put("/api/settings")
async def update_settings(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    body.pop("dashboard", None)
    body.pop("whosin", None)
    settings = db_of(request).patch_settings(body)
    safe = json.loads(json.dumps(settings, ensure_ascii=False))
    safe["dashboard"].pop("password_hash", None)
    safe["whosin"] = mask_config(safe.get("whosin", {}))
    return {"ok": True, "settings": safe}


@app.post("/api/settings/password")
async def change_password(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    old = str(body.get("old") or "")
    new = str(body.get("new") or "")
    if len(new) < 6:
        raise HTTPException(status_code=400, detail="新密码至少 6 位")
    db = db_of(request)
    settings = db.get_settings()
    if not verify_password(old, str(settings["dashboard"].get("password_hash") or "")):
        raise HTTPException(status_code=400, detail="当前密码不正确")
    settings["dashboard"]["password_hash"] = hash_password(new)
    db.save_settings(settings)
    return {"ok": True}


@app.get("/api/logs")
async def logs(token: str = Depends(require_auth), tail: int = 200):
    return {"lines": tail_logs(tail)}


@app.post("/api/import/astrbot")
async def import_data(request: Request, token: str = Depends(require_auth)):
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    db = db_of(request)
    settings = db.get_settings()
    summary = import_astrbot(db, settings, force=bool(body.get("force")))
    return {"ok": True, "summary": summary}


@app.post("/api/test-chat")
async def test_chat(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    message = str(body.get("message") or "你好").strip()
    settings = db_of(request).get_settings()
    persona = str(settings["persona"].get("system_prompt") or "")[:2000]
    try:
        started = time.time()
        result = await request.app.state.providers.chat(
            [{"role": "system", "content": persona}, {"role": "user", "content": message}],
            provider_id=str(body.get("provider_id") or ""),
        )
        return {
            "ok": True,
            "reply": extract_text(result)[:1500],
            "latency_ms": int((time.time() - started) * 1000),
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _whosin_payload(request: Request) -> dict:
    db = db_of(request)
    settings = db.get_settings()
    cfg = settings.get("whosin", {})
    bookings = db.list_bookings()
    points = db.list_points()
    stats = db.stats()
    presence = request.app.state.scheduler.snapshot()
    return {
        "config": mask_config(cfg),
        "configured": bool(str(cfg.get("bot_api_key") or "").strip()),
        "enabled": bool(cfg.get("enabled", True)),
        "stats": {
            "players": stats["total_players"],
            "memories": stats["total_memories"],
            "bookings": stats["total_bookings"],
            "points": stats["total_points"],
        },
        "bookings": bookings,
        "active_bookings": active_bookings(bookings),
        "points": points,
        "presence": presence,
    }


@app.get("/api/whosin")
async def whosin_state(request: Request, token: str = Depends(require_auth)):
    return _whosin_payload(request)


@app.put("/api/whosin/config")
async def whosin_config(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    allowed = {
        "enabled", "bot_qqid", "target_urls", "fallback_ips", "timeout_seconds",
        "cookie", "login_username", "login_password", "allowed_groups",
        "allow_private_chat", "enable_image", "cooldown_seconds",
        "group_interval_seconds", "presence_notify_enable",
        "presence_check_interval_seconds", "presence_prefix", "presence_targets",
        "presence_min_gap_seconds", "booking_enable", "booking_admins",
        "points_admins", "attend_cooldown_seconds", "bind_cooldown_seconds",
        "mj_enable", "mj_sticker_index", "status_push_enable",
        "status_push_targets", "status_push_interval_seconds", "bot_api_key",
    }
    patch = {k: v for k, v in body.items() if k in allowed}
    # Empty secret fields mean "keep the stored value"; only explicit clear_secret wipes them.
    for secret in ("bot_api_key", "cookie", "login_password"):
        if secret in patch and not str(patch[secret] or "").strip():
            patch.pop(secret, None)
    if body.get("clear_secret"):
        for secret in ("bot_api_key", "cookie", "login_password"):
            patch[secret] = ""
    try:
        request.app.state.db.patch_settings({"whosin": patch})
        return {"ok": True, "whosin": _whosin_payload(request)}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/whosin/test")
async def whosin_test(request: Request, token: str = Depends(require_auth)):
    try:
        text, users = await request.app.state.whosin.present_text("")
        return {"ok": True, "text": text, "users": len(users), "players": sum(1 for u in users if u.get("role") == "player")}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/whosin/bookings")
async def whosin_add_booking(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    text = str(body.get("text") or "").strip()
    data, err = parse_booking(text)
    if err or not data:
        raise HTTPException(status_code=400, detail=err or "包场格式不对")
    db = db_of(request)
    booking_id = db.add_booking(data["kind"], data["machine"], data["start_ms"], data["end_ms"], "dashboard")
    row = next((x for x in db.list_bookings() if int(x["id"]) == booking_id), data)
    return {"ok": True, "booking": row, "text": format_confirm(row)}


@app.delete("/api/whosin/bookings/{booking_id}")
async def whosin_delete_booking(booking_id: int, request: Request, token: str = Depends(require_auth)):
    return {"ok": db_of(request).delete_booking(booking_id)}


@app.post("/api/whosin/points")
async def whosin_add_points(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    qq = str(body.get("qq") or "").strip()
    if not qq.isdigit() or not 5 <= len(qq) <= 12:
        raise HTTPException(status_code=400, detail="QQ 号格式不对")
    try:
        delta = int(body.get("delta"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="点数必须是整数")
    if delta == 0 or abs(delta) > 1000000:
        raise HTTPException(status_code=400, detail="点数需在 ±1,000,000 内且不能为 0")
    balance = db_of(request).add_points(qq, delta)
    return {"ok": True, "qq": qq, "balance": balance}


@app.delete("/api/whosin/points/{qq}")
async def whosin_delete_points(qq: str, request: Request, token: str = Depends(require_auth)):
    return {"ok": db_of(request).delete_points(qq)}


@app.post("/api/whosin/presence/tick")
async def whosin_presence_tick(request: Request, token: str = Depends(require_auth)):
    result = await request.app.state.scheduler.tick_presence()
    return {"ok": True, "result": result}


TASK_TARGET_RE = re.compile(r"^[A-Za-z0-9_]+:[A-Za-z]+:\S+$")


def check_task_target(target: str) -> str:
    target = target.strip()
    if not TASK_TARGET_RE.match(target):
        raise HTTPException(
            status_code=400,
            detail="发送目标格式像 napcat:GroupMessage:200000001 或 napcat:FriendMessage:100000002",
        )
    return target


@app.get("/api/tasks")
async def tasks_list(request: Request, token: str = Depends(require_auth)):
    return {"tasks": request.app.state.tasks.snapshot()}


@app.post("/api/tasks")
async def tasks_create(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    note = str(body.get("note") or "").strip()
    if not note:
        raise HTTPException(status_code=400, detail="任务说明不能为空")
    kind = "once" if str(body.get("kind") or "cron") == "once" else "cron"
    cron = str(body.get("cron") or "").strip()
    run_at = str(body.get("run_at") or "").strip()
    if kind == "cron":
        calc = next_cron_time(cron)
        if calc is None:
            raise HTTPException(status_code=400, detail="cron 表达式不对，例如 0 8 * * *")
    else:
        try:
            datetime.fromisoformat(run_at)
        except ValueError:
            raise HTTPException(status_code=400, detail="run_at 需要是 ISO 时间，例如 2026-12-01T09:30:00")
    task_id = db_of(request).add_task(
        kind=kind, cron=cron, run_at=run_at,
        name=str(body.get("name") or "").strip(),
        note=note, target=check_task_target(str(body.get("target") or "")),
        created_by="dashboard",
    )
    return {"ok": True, "id": task_id, "next_run": (next_cron_time(cron).strftime("%Y-%m-%d %H:%M") if kind == "cron" else run_at)}


@app.patch("/api/tasks/{task_id}")
async def tasks_update(task_id: int, request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    patch = {k: body[k] for k in ("name", "note", "cron", "run_at", "target", "enabled", "kind") if k in body}
    if "target" in patch:
        patch["target"] = check_task_target(str(patch["target"]))
    if not db_of(request).get_task(task_id):
        raise HTTPException(status_code=404, detail="任务不存在")
    db_of(request).update_task(task_id, **patch)
    return {"ok": True}


@app.delete("/api/tasks/{task_id}")
async def tasks_delete(task_id: int, request: Request, token: str = Depends(require_auth)):
    db_of(request).delete_task(task_id)
    return {"ok": True}


@app.post("/api/tasks/{task_id}/run")
async def tasks_run(task_id: int, request: Request, token: str = Depends(require_auth)):
    task = db_of(request).get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    result = await request.app.state.tasks.run_task(task)
    return {"ok": True, "result": result}


@app.get("/api/health")
async def health(request: Request):
    onebot = getattr(request.app.state, "onebot", None)
    return {
        "ok": True,
        "service": "Kanade Core",
        "version": "1.0.0",
        "onebot": bool(onebot and getattr(onebot, "connected", False)),
        "uptime": max(0, int(time.time() - request.app.state.started_at)),
    }


def _napcat_running() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 6099), timeout=0.4):
            return True
    except OSError:
        return False


def _start_napcat() -> bool:
    launcher = Path(os.environ.get("LOCALAPPDATA", "")) / "DCSBot" / "NapCat" / "launcher-user.bat"
    if not launcher.exists():
        return False
    creation = 0x08000000 if os.name == "nt" else 0
    subprocess.Popen(["cmd.exe", "/c", "launcher-user.bat"], cwd=str(launcher.parent), creationflags=creation)
    return True


@app.post("/api/onebot/reload")
async def reload_onebot(request: Request):
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(status_code=403, detail="local only")
    client = getattr(request.app.state, "onebot", None)
    if client is not None:
        try:
            await client.ws.close(code=1012)
        except Exception:
            pass
        return {"ok": True, "action": "closed"}
    if _napcat_running():
        return {"ok": True, "action": "napcat_running"}
    started = _start_napcat()
    return {"ok": started, "action": "start_napcat" if started else "no_napcat"}


@app.websocket("/onebot/ws")
async def onebot_ws(websocket: WebSocket):
    db = websocket.app.state.db
    settings = db.get_settings()
    expected = str(settings["bot"].get("onebot_token") or "")
    if expected:
        token = websocket.query_params.get("access_token") or websocket.headers.get("authorization") or ""
        token = token.replace("Bearer ", "").strip()
        if token != expected:
            await websocket.close(code=1008)
            return
    await websocket.accept()
    client = OneBotClient(
        websocket,
        db,
        websocket.app.state.agent,
        commands=websocket.app.state.commands,
    )
    websocket.app.state.onebot = client
    try:
        await client.run()
    except WebSocketDisconnect:
        pass
    finally:
        if websocket.app.state.onebot is client:
            websocket.app.state.onebot = None


@app.get("/api/tts/health")
async def tts_health(request: Request, token: str = Depends(require_auth)):
    return await request.app.state.tts.health()


@app.post("/api/tts/test")
async def tts_test(request: Request, token: str = Depends(require_auth)):
    body = await request.json()
    text = str(body.get("text") or "おはよう…今日も無理しないでね。").strip()
    lang = str(body.get("lang") or "ja").strip()
    started = time.time()
    out = await request.app.state.tts.synthesize(text, lang=lang)
    if not out:
        raise HTTPException(status_code=503, detail="语音合成失败，请确认本机 9880 语音服务在线")
    return {
        "ok": True,
        "file": str(out),
        "bytes": out.stat().st_size,
        "elapsed_ms": int((time.time() - started) * 1000),
    }


@app.get("/api/live2d/motions")
async def live2d_motions(request: Request, token: str = Depends(require_auth)):
    items = request.app.state.live2d.list_motions()
    return {
        "enabled": bool(request.app.state.live2d.config.get("enabled", True)),
        "ready_count": sum(1 for x in items if x["ready"]),
        "motions": items,
    }


@app.get("/api/live2d/gif/{motion_id}")
async def live2d_gif(motion_id: str, request: Request, token: str = Depends(require_auth)):
    path = request.app.state.live2d.get_gif_path(motion_id)
    if not path:
        raise HTTPException(status_code=404, detail="动作动图不存在")
    return FileResponse(str(path), media_type="image/gif")


@app.get("/")
async def index():
    return FileResponse(str(WEB_DIR / "index.html"))


@app.get("/login.html")
async def login_page():
    return FileResponse(str(WEB_DIR / "login.html"))


@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)
