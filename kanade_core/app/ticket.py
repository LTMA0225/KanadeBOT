from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime, timedelta

logger = logging.getLogger("kanade.ticket")

MAX_SUMMARY = 80
ACK_MAX_CHARS = 8
ACK_PREFIX = "收到"
DELETE_PREFIXES = ("工单删", "工单删除", "删除工单")

HELP_TEXT = (
    "工单用法：\n"
    "1. 工单 情况说明 —— 提交一条工单\n"
    "2. 群员回复「收到」—— 归档当天汇总并清掉本地记录\n"
    "3. 工单删 2026-11-14 —— 删掉指定日期的工单与汇总（任一日期）"
)


def _today(now: float | None = None) -> str:
    return datetime.fromtimestamp(now if now is not None else time.time()).strftime("%Y-%m-%d")


def _hhmm(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def summarize(raw: str) -> str:
    text = re.sub(r"\s+", " ", str(raw or "")).strip()
    if len(text) <= MAX_SUMMARY:
        return text
    return text[:MAX_SUMMARY] + "…"


def parse_day(text: str) -> str | None:
    match = re.search(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", str(text or ""))
    if not match:
        return None
    try:
        return datetime(int(match.group(1)), int(match.group(2)), int(match.group(3))).strftime("%Y-%m-%d")
    except ValueError:
        return None


class TicketService:
    """Player tickets with a daily digest and an explicit 「收到」 hand-off.

    The bot account is not a group admin, so digests are never recalled; an
    ack archives the local rows and the group is told so in one short line.
    """

    def __init__(self, db):
        self.db = db
        self.app = None
        self._task: asyncio.Task | None = None
        self._stopping = False

    # ---------- config ----------
    @property
    def config(self) -> dict:
        return self.db.get_settings().get("ticket", {})

    @property
    def enabled(self) -> bool:
        return bool(self.config.get("enabled", True))

    def target_groups(self) -> list[str]:
        cfg = self.config
        groups = [str(x) for x in (cfg.get("target_groups") or []) if str(x).strip()]
        if not groups:
            groups = [str(x) for x in (self.db.get_settings().get("whosin", {}).get("allowed_groups") or []) if str(x).strip()]
        return groups

    def is_target(self, group_id: str) -> bool:
        groups = self.target_groups()
        return not groups or str(group_id or "") in groups

    # ---------- commands ----------
    async def submit(self, evt: dict, body: str) -> str:
        if not self.enabled:
            return "工单模块还没开呢。"
        group_id = str(evt.get("group_id") or "")
        if evt.get("type") != "group" or not self.is_target(group_id):
            return "工单要在策划群里提交哦。"
        text = str(body or "").strip()
        if not text:
            return HELP_TEXT
        summary = summarize(text)
        day = _today()
        ticket_id = self.db.add_ticket(
            str(evt.get("sender_id") or ""),
            str(evt.get("sender_name") or ""),
            group_id,
            text[:800],
            summary,
            day,
        )
        total = len(self.db.list_tickets(day))
        return f"工单 #{ticket_id} 收到了，今天一共 {total} 条。十点会汇总给管理策划群。"

    def delete(self, evt: dict, body: str) -> str:
        if not self.enabled:
            return "工单模块还没开呢。"
        if evt.get("type") != "group" or not self.is_target(str(evt.get("group_id") or "")):
            return "工单要在策划群里删哦。"
        day = parse_day(body)
        if not day:
            days = self.db.ticket_days(limit=5)
            hint = "、".join(d["day"] for d in days) or "暂时还没有记录"
            return f"要删哪一天呢？格式：工单删 2026-11-14\n最近的日期：{hint}"
        removed = self.db.delete_tickets(day)
        had_digest = self.db.delete_digest(day)
        if not removed and not had_digest:
            return f"{day} 没有工单记录。"
        return f"{day} 的 {removed} 条工单和汇总记录已经删掉了。"

    # ---------- digest ----------
    def render_digest(self, day: str, attempt: int = 1) -> str:
        rows = self.db.list_tickets(day)
        head = f"【工单汇总 · {day}】共 {len(rows)} 条"
        if attempt > 1:
            head += f"（第 {attempt} 次发，还没人确认）"
        lines = [head]
        for index, row in enumerate(rows[:40], start=1):
            nick = str(row.get("nick") or row.get("qq") or "群友")
            lines.append(f"{index}. {_hhmm(row.get('created_at') or 0)} {nick}：{row.get('summary') or ''}")
        if len(rows) > 40:
            lines.append(f"…… 还有 {len(rows) - 40} 条没列出来")
        tail = self.config.get("ack_hint") or "回复「收到」就归档，删掉本地记录。"
        lines.append(tail)
        return "\n".join(lines)

    async def send_digest(self, onebot, day: str, attempt: int = 1) -> bool:
        groups = self.target_groups()
        if not groups or onebot is None or not getattr(onebot, "connected", False):
            return False
        targets = [f"napcat:GroupMessage:{g}" for g in groups]
        text = self.render_digest(day, attempt)
        ok = await onebot.send_to_target(targets, text)
        if ok:
            self.db.create_digest(day, groups[0])
            self.db.mark_digest_sent(day)
            if attempt > 1:
                self.db.bump_digest(day)
            logger.info("ticket digest sent: %s (attempt=%s)", day, attempt)
        return ok

    async def tick(self, onebot) -> dict:
        if not self.enabled:
            return {"skipped": "disabled"}
        cfg = self.config
        send_at = str(cfg.get("digest_time") or "10:00")
        try:
            hour, minute = (int(x) for x in send_at.split(":", 1))
        except ValueError:
            hour, minute = 10, 0
        now = datetime.now()
        today = now.strftime("%Y-%m-%d")
        sent: list[str] = []

        # 已到期但还没汇总的日期（昨天及更早）
        cutoff = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        for row in self.db.ticket_days(limit=60):
            if len(sent) >= 3:
                break
            day = str(row.get("day") or "")
            if not day or day > cutoff:
                continue
            digest = self.db.get_digest(day)
            if digest and digest.get("status") in ("acked", "archived"):
                continue
            attempt = int((digest or {}).get("reminder_count") or 0) + 2 if digest else 1
            if digest:
                # 每天只提醒一次，避免每小时刷屏
                last = float(digest.get("last_sent_at") or 0)
                last_day = datetime.fromtimestamp(last).strftime("%Y-%m-%d") if last else ""
                if last_day == today:
                    continue
            if await self.send_digest(onebot, day, attempt):
                sent.append(day)
        # 今天：过了汇总时间、有工单、还没发过
        if (now.hour, now.minute) >= (hour, minute):
            digest = self.db.get_digest(today)
            if not digest and self.db.list_tickets(today):
                if await self.send_digest(onebot, today, 1):
                    sent.append(today)

        # 超过保留天数的已归档记录清掉
        keep = max(1, int(cfg.get("keep_days") or 30))
        limit_day = (now - timedelta(days=keep)).strftime("%Y-%m-%d")
        for row in self.db.list_digests(limit=400, status="archived") + self.db.list_digests(limit=400, status="acked"):
            day = str(row.get("day") or "")
            if day and day < limit_day:
                self.db.delete_tickets(day)
                self.db.delete_digest(day)
        return {"sent": sent}

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._loop(), name="kanade-ticket")

    async def stop(self) -> None:
        self._stopping = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        await asyncio.sleep(20)
        while not self._stopping:
            state = getattr(getattr(self, "app", None), "state", None)
            client = getattr(state, "onebot", None) if state is not None else None
            try:
                await self.tick(client)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("ticket tick failed")
            interval = max(15, min(3600, int(self.config.get("check_interval_seconds") or 60)))
            await asyncio.sleep(interval)

    def bind(self, app) -> None:
        self.app = app

    # ---------- 「收到」拦截器 ----------
    def wants_ack(self, group_id: str, text: str) -> bool:
        if not self.enabled:
            return False
        body = str(text or "").strip()
        if not body or len(body) > ACK_MAX_CHARS or not body.startswith(ACK_PREFIX):
            return False
        if not self.is_target(group_id):
            return False
        return self.db.latest_pending_digest(group_id) is not None

    async def on_ack(self, group_id: str, qq: str, nick: str, onebot) -> bool:
        digest = self.db.latest_pending_digest(group_id)
        if not digest:
            return False
        day = str(digest.get("day") or "")
        if not self.db.ack_digest(day, qq):
            return False
        count = self.db.delete_tickets(day)
        if onebot is not None and getattr(onebot, "connected", False):
            await onebot.send_to_target(
                [f"napcat:GroupMessage:{group_id}"],
                f"{nick or qq} 收到，{day} 的 {count} 条工单已归档。",
            )
        logger.info("ticket digest acked: %s by %s", day, qq)
        return True
