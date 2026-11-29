from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from pathlib import Path

from .config import DATA_DIR
from .ticket import TicketService
from .whosin import WhosinService
from .whosin.booking import (
    active_bookings,
    format_confirm,
    format_notice,
    parse_booking,
)

logger = logging.getLogger("kanade.commands")


@dataclass
class CommandResult:
    text: str = ""
    image: Path | None = None
    handled: bool = True


class CommandRegistry:
    """Small, explicit command layer between OneBot and the LLM agent.

    AstrBot's Star decorators are intentionally not copied; commands are
    ordinary async functions so they can be tested without a plugin runtime.
    """

    def __init__(self, db, whosin: WhosinService | None = None, tickets: TicketService | None = None):
        self.db = db
        self.whosin = whosin or WhosinService(db)
        self.tickets = tickets or TicketService(db)
        self._cooldown: dict[str, float] = {}
        self._group_last: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    # ---------- helpers ----------
    def _settings(self) -> dict:
        return self.db.get_settings()

    def _is_admin(self, evt: dict) -> bool:
        qq = str(evt.get("sender_id") or "")
        settings = self._settings()
        owner = str(settings["bot"].get("owner_qq") or "")
        ops = [str(x) for x in (settings["bot"].get("ops") or [])]
        return bool(qq) and (qq == owner or qq in ops or str(evt.get("sender_role") or "") in ("owner", "admin"))

    def _is_booking_admin(self, evt: dict) -> bool:
        qq = str(evt.get("sender_id") or "")
        extra = [str(x) for x in (self._settings().get("whosin", {}).get("booking_admins") or [])]
        return self._is_admin(evt) or bool(qq and qq in extra)

    def _is_points_admin(self, evt: dict) -> bool:
        qq = str(evt.get("sender_id") or "")
        extra = [str(x) for x in (self._settings().get("whosin", {}).get("points_admins") or [])]
        return self._is_admin(evt) or bool(qq and qq in extra)

    def _policy(self, evt: dict) -> bool:
        cfg = self._settings().get("whosin", {})
        if not cfg.get("enabled", True):
            return False
        if evt.get("type") == "private":
            return bool(cfg.get("allow_private_chat", False))
        groups = [str(x) for x in (cfg.get("allowed_groups") or [])]
        return not groups or str(evt.get("group_id") or "") in groups

    def _cool(self, key: str, seconds: int) -> bool:
        now = time.monotonic()
        last = self._cooldown.get(key, 0.0)
        if seconds > 0 and now - last < seconds:
            return False
        self._cooldown[key] = now
        return True

    async def _group_slot(self, group_id: str, seconds: int) -> None:
        if seconds <= 0 or not group_id:
            return
        lock = self._locks.setdefault(group_id, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            last = self._group_last.get(group_id, 0.0)
            wait = seconds - (now - last)
            if wait > 0:
                await asyncio.sleep(min(wait, 10))
            self._group_last[group_id] = time.monotonic()

    # ---------- dispatch ----------
    async def dispatch(self, evt: dict, onebot=None) -> CommandResult | None:
        self._onebot = onebot
        text = str(evt.get("text") or "").strip()
        if not text:
            return None
        low = text.lower()
        if low in ("help", "菜单", "帮助"):
            return CommandResult(self._help())
        if low in ("25h", "25時", "25时"):
            return CommandResult("25時、ナイトコードで。")
        if low == "status" or low == "状态":
            return CommandResult(self._status())

        if not self._policy(evt) and (low in ("j", "jg", "mj", "mjlist", "离店") or low.startswith(("bd ", "bz ", "包场", "取消包场", "memory", "记忆", "players", "玩家"))):
            return CommandResult("店务模块未启用，或当前会话不在白名单里。")

        if low == "j":
            return await self._query(evt)
        if low == "jg":
            return await self._pricing(evt)
        if low in ("mj", "表情"):
            return self._sticker()
        if low == "mjlist":
            return CommandResult(self._sticker_list())
        if low == "离店":
            return await self._leave(evt)
        if low.startswith("bd ") or low.startswith("bd"):
            return await self._bind(evt, text[2:].strip())
        if low.startswith("包场") or low.startswith("包机"):
            return await self._booking_add(evt, text)
        if low.startswith("取消包场") or low.startswith("取消包机"):
            return await self._booking_cancel(evt, text)
        if low.startswith("bz ") or low == "bz":
            return await self._points(evt, text)
        if low.startswith("memory") or low.startswith("记忆"):
            return self._memory(evt, text)
        if low.startswith("players") or low.startswith("玩家"):
            return self._players(evt, text)
        if low.startswith("工单删") or low.startswith("工单删除") or low.startswith("删除工单"):
            return CommandResult(self.tickets.delete(evt, text))
        if low.startswith("工单"):
            return CommandResult(await self.tickets.submit(evt, text[2:].strip()))
        if low == "imgclean" or low == "图片清理":
            return CommandResult("图片清理请在控制台「店务」中查看；当前版本不自动删除 QQ 原图。")
        return None

    # ---------- whosin commands ----------
    async def _query(self, evt: dict) -> CommandResult:
        cfg = self._settings().get("whosin", {})
        group_key = str(evt.get("group_id") or evt.get("sender_id") or "")
        if not self._cool(f"j:{group_key}:{evt.get('sender_id')}", int(cfg.get("cooldown_seconds") or 60)):
            return CommandResult("查询冷却中，稍后再试。")
        await self._group_slot(str(evt.get("group_id") or ""), int(cfg.get("group_interval_seconds") or 5))
        rows = self.db.list_bookings()
        active = active_bookings(rows)
        if cfg.get("booking_enable", True) and active:
            return CommandResult(format_notice(active, str(cfg.get("presence_prefix") or "【Kanade】")))
        try:
            text, users = await self.whosin.present_text(str(evt.get("sender_id") or ""))
            image = self.whosin.render_card(users)
            return CommandResult(text, image)
        except Exception as exc:
            logger.warning("whosin query failed: %s", exc)
            return CommandResult("查询失败：站点暂时不可用，或 Bot 明钥尚未配置。")

    async def _pricing(self, evt: dict) -> CommandResult:
        try:
            text = await self.whosin.pricing()
            return CommandResult(text or "价格页没有可读内容，请到网站查看。")
        except Exception as exc:
            logger.warning("pricing failed: %s", exc)
            return CommandResult("价格查询失败：请检查站点账号配置，或稍后再试。")

    async def _leave(self, evt: dict) -> CommandResult:
        qq = str(evt.get("sender_id") or "")
        cfg = self._settings().get("whosin", {})
        if not self._cool(f"leave:{qq}", int(cfg.get("attend_cooldown_seconds") or 30)):
            return CommandResult("离店操作冷却中，稍后再试。")
        try:
            return CommandResult(await self.whosin.leave(qq))
        except Exception as exc:
            logger.warning("leave failed: %s", exc)
            return CommandResult("离店失败：请确认站点账号配置，或稍后再试。")

    async def _bind(self, evt: dict, code: str) -> CommandResult:
        qq = str(evt.get("sender_id") or "")
        cfg = self._settings().get("whosin", {})
        if not self._cool(f"bind:{qq}", int(cfg.get("bind_cooldown_seconds") or 15)):
            return CommandResult("绑定操作冷却中，稍后再试。")
        try:
            return CommandResult(await self.whosin.bind(code, qq))
        except Exception as exc:
            logger.warning("bind failed: %s", exc)
            return CommandResult("绑定失败：请检查验证码或稍后再试。")

    def _sticker(self) -> CommandResult:
        cfg = self._settings().get("whosin", {})
        if not cfg.get("mj_enable", True):
            return CommandResult("表情功能未启用。")
        index = int(cfg.get("mj_sticker_index") or 0)
        path = DATA_DIR / "whosin" / "stickers" / f"{index}.gif"
        if path.exists():
            return CommandResult("", path)
        return CommandResult("本地还没有缓存这个表情，请先在控制台导入 whosin 素材。")

    def _sticker_list(self) -> str:
        folder = DATA_DIR / "whosin" / "stickers"
        files = sorted(folder.glob("*.*")) if folder.exists() else []
        if not files:
            return "本地还没有表情缓存。"
        return "本地表情：\n" + "\n".join(f"{p.stem}. {p.name}" for p in files[:20])

    async def _booking_add(self, evt: dict, text: str) -> CommandResult:
        if not self._is_booking_admin(evt):
            return CommandResult("这个指令只有管理员和群主能用哦。")
        data, err = parse_booking(text)
        if err or not data:
            return CommandResult(err or "包场格式不对。")
        booking_id = self.db.add_booking(data["kind"], data["machine"], data["start_ms"], data["end_ms"], str(evt.get("sender_id") or ""))
        row = next((x for x in self.db.list_bookings() if int(x["id"]) == booking_id), data)
        return CommandResult(format_confirm(row))

    async def _booking_cancel(self, evt: dict, text: str) -> CommandResult:
        if not self._is_booking_admin(evt):
            return CommandResult("这个指令只有管理员和群主能用哦。")
        keyword = text.replace("取消包场", "", 1).replace("取消包机", "", 1).strip()
        now_ms = int(time.time() * 1000)
        removed = 0
        for row in self.db.list_bookings():
            if int(row.get("end_ms") or 0) < now_ms:
                continue
            if keyword and keyword not in str(row.get("machine") or ""):
                continue
            if self.db.delete_booking(int(row["id"])):
                removed += 1
        return CommandResult(f"已取消 {removed} 条包场登记。" if removed else "没有找到可取消的包场。")

    async def _points(self, evt: dict, text: str) -> CommandResult:
        if not self._is_points_admin(evt):
            return CommandResult("这个指令只有管理员和群主能用哦。")
        parts = text.split()
        if len(parts) != 3:
            return CommandResult("格式：/bz QQ号 点数（点数可为负数）")
        qq, raw = parts[1], parts[2]
        if not qq.isdigit() or not 5 <= len(qq) <= 12:
            return CommandResult("QQ 号格式不对。")
        try:
            delta = int(raw)
        except ValueError:
            return CommandResult("点数必须是整数。")
        if not -1000000 <= delta <= 1000000 or delta == 0:
            return CommandResult("点数需在 ±1,000,000 内，且不能为 0。")
        balance = self.db.add_points(qq, delta)
        return CommandResult(f"已为 {qq} {'增加' if delta > 0 else '扣除'} {abs(delta)} 点，当前余额 {balance} 点。")

    def _memory(self, evt: dict, text: str) -> CommandResult:
        if not self._is_admin(evt):
            return CommandResult("这个指令只有管理员和群主能用哦。")
        if "now" in text.lower() or "立即" in text or "汇总" in text:
            return CommandResult("自动汇总任务未在当前轻量核心中启用；记忆可在控制台「记忆库」查看、添加或删除。")
        rows = self.db.list_memories()
        if not rows:
            return CommandResult("记忆库还是空的。")
        lines = [f"{i + 1}. {r['content'][:160]}" for i, r in enumerate(rows[:20])]
        return CommandResult(f"【记忆库】共 {len(rows)} 条，最近 {len(lines)} 条：\n" + "\n".join(lines))

    def _players(self, evt: dict, text: str) -> CommandResult:
        if not self._is_admin(evt):
            return CommandResult("这个指令只有管理员和群主能用哦。")
        keyword = text.replace("players", "", 1).replace("玩家", "", 1).strip()
        rows = self.db.list_players(keyword, limit=30)
        if not rows:
            return CommandResult("没有找到匹配的玩家档案。")
        lines = []
        for p in rows[:15]:
            names = " / ".join((p.get("names") or [])[:2]) or p["qq"]
            role = p.get("site_nick") or p.get("site_role") or p.get("group_role") or "群友"
            lines.append(f"{names}（{p['qq']}）· {role} · {p.get('count', 0)} 条发言")
        return CommandResult(f"【档案库】{len(rows)} 条匹配：\n" + "\n".join(lines))

    # ---------- static/help ----------
    def _status(self) -> str:
        cfg = self._settings().get("whosin", {})
        stats = self.db.stats()
        return (
            "【Kanade Core】\n"
            f"店务：{'已启用' if cfg.get('enabled', True) else '已关闭'} / Bot API：{'已配置' if cfg.get('bot_api_key') else '未配置'}\n"
            f"玩家：{stats['total_players']} · 记忆：{stats['total_memories']} · 包场：{stats['total_bookings']}\n"
            f"OneBot：{'在线' if getattr(getattr(self, '_onebot', None), 'connected', False) else '离线'}"
        )

    def _help(self) -> str:
        return (
            "【音游窝指令】\n"
            "/j 在店查询（含图片）\n"
            "/jg 时段价格\n"
            "/25h 25時、ナイトコードで。\n"
            "/mj 收藏表情 · /mjlist 列表\n"
            "/bd 验证码 QQ 绑定\n"
            "@我 离店 自助离店\n"
            "包场 舞萌 10日14时~16时 / 取消包场 [机台]\n"
            "/bz QQ号 点数（管理员）\n"
            "/memory · /players（管理员）\n"
            "工单 情况说明 · 工单删 2026-11-14\n"
            "其他消息交给小奏的 LLM 管线。"
        )
