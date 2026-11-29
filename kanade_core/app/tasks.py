from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta

logger = logging.getLogger("kanade.tasks")

WEEKDAYS = {"mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6, "sun": 0}
MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _parse_field(text: str, low: int, high: int, names: dict[str, int] | None = None) -> set[int]:
    out: set[int] = set()
    for part in str(text or "*").replace(" ", "").split(","):
        if not part:
            continue
        step = 1
        base = part
        if "/" in part:
            base, step_text = part.split("/", 1)
            try:
                step = max(1, int(step_text))
            except ValueError:
                step = 1
        if base in ("*", "?"):
            start, end = low, high
        elif "-" in base:
            a, b = base.split("-", 1)
            start, end = _num(a, names), _num(b, names)
        else:
            start = end = _num(base, names)
        if start is None or end is None:
            continue
        if end < start:
            start, end = end, start
        value = start
        while value <= end:
            if low <= value <= high:
                out.add(value)
            value += step
    if not out:
        out = set(range(low, high + 1))
    return out


def _num(text: str, names: dict[str, int] | None) -> int | None:
    text = str(text or "").strip().lower()
    if names and text in names:
        return names[text]
    try:
        return int(text)
    except ValueError:
        return None


def parse_cron(expr: str) -> dict | None:
    parts = str(expr or "").split()
    if len(parts) != 5:
        return None
    minute = _parse_field(parts[0], 0, 59)
    hour = _parse_field(parts[1], 0, 23)
    dom = _parse_field(parts[2], 1, 31)
    month = _parse_field(parts[3], 1, 12, MONTHS)
    dow = _parse_field(parts[4], 0, 6, WEEKDAYS)
    if not (minute and hour and dom and month and dow):
        return None
    return {"minute": minute, "hour": hour, "dom": dom, "month": month, "dow": dow}


def next_cron_time(expr: str, after: datetime | None = None) -> datetime | None:
    cron = parse_cron(expr)
    if not cron:
        return None
    base = (after or datetime.now()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    day = base.date()
    limit = day + timedelta(days=400)
    while day <= limit:
        weekday = (day.weekday() + 1) % 7  # python Mon=0 -> cron Sun=0
        if day.day in cron["dom"] and day.month in cron["month"] and weekday in cron["dow"]:
            for hour in sorted(cron["hour"]):
                for minute in sorted(cron["minute"]):
                    candidate = datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute)
                    if candidate >= base:
                        return candidate
        day += timedelta(days=1)
    return None


class TaskScheduler:
    """Ported 定时任务: cron / one-shot wake-ups that run through the agent."""

    def __init__(self, app):
        self.app = app
        self.db = app.state.db
        self._task: asyncio.Task | None = None
        self._stopping = False
        self._next_cache: dict[int, float] = {}

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stopping = False
        self._task = asyncio.create_task(self._loop(), name="kanade-tasks")
        logger.info("task scheduler started")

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
        await asyncio.sleep(8)
        while not self._stopping:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("task tick failed")
            await asyncio.sleep(20)

    async def tick(self) -> dict:
        now = time.time()
        ran = []
        for task in self.db.list_tasks():
            if not task.get("enabled"):
                continue
            tid = int(task["id"])
            kind = str(task.get("kind") or "cron")
            if kind == "once":
                run_at = str(task.get("run_at") or "")
                try:
                    due = datetime.fromisoformat(run_at).timestamp()
                except ValueError:
                    logger.warning("task %s has bad run_at: %s", tid, run_at)
                    self.db.update_task(tid, enabled=False, last_result="run_at 无法解析")
                    continue
            else:
                nxt = self._next_cache.get(tid)
                if nxt is None or nxt < now - 300:
                    # No cached slot (first look) or the slot is long gone: schedule from now,
                    # so a restart never floods the group with missed runs.
                    calc = next_cron_time(str(task.get("cron") or ""), datetime.fromtimestamp(now - 1))
                    if calc is None:
                        self.db.update_task(tid, enabled=False, last_result="cron 表达式无法解析")
                        continue
                    nxt = calc.timestamp()
                    self._next_cache[tid] = nxt
                due = nxt
                if due > now:
                    continue
                follow = next_cron_time(str(task.get("cron") or ""), datetime.fromtimestamp(due + 60))
                self._next_cache[tid] = follow.timestamp() if follow else due + 86400
            if due > now:
                continue
            result = await self.run_task(task)
            ran.append({"id": tid, "result": result})
            self.db.update_task(tid, last_run=now, last_result=result[:300])
            if kind == "once":
                self.db.update_task(tid, enabled=False)
        return {"ran": ran}

    async def run_task(self, task: dict) -> str:
        agent = getattr(self.app.state, "agent", None)
        onebot = getattr(self.app.state, "onebot", None)
        if agent is None or onebot is None or not getattr(onebot, "connected", False):
            return "跳过：bot 未连接"
        target = str(task.get("target") or "")
        parts = target.split(":", 2)
        if len(parts) < 3:
            return "跳过：没有有效的目标会话"
        mtype = "group" if "Group" in parts[1] else "private"
        conv_id = parts[2]
        evt = {
            "umo": target,
            "platform": parts[0] or "napcat",
            "type": mtype,
            "group_id": conv_id if mtype == "group" else "",
            "sender_id": conv_id if mtype == "private" else str(task.get("created_by") or "system"),
            "sender_name": "定时任务" if mtype == "group" else str(task.get("created_by_name") or "定时任务"),
            "sender_role": "",
            "text": f"[定时任务·{task.get('name') or task.get('id')}] {task.get('note') or ''}",
            "at_self": True,
            "images": [],
            "message_id": "",
            "raw": {},
        }
        try:
            await agent.respond(evt, onebot)
            return "已执行"
        except Exception as exc:
            logger.exception("task %s failed", task.get("id"))
            return f"失败：{exc}"

    def snapshot(self) -> list[dict]:
        out = []
        now = datetime.now()
        for task in self.db.list_tasks():
            item = dict(task)
            if item.get("kind") == "cron":
                nxt = next_cron_time(str(item.get("cron") or ""), now)
                item["next_run"] = nxt.strftime("%Y-%m-%d %H:%M") if nxt else ""
            else:
                item["next_run"] = str(item.get("run_at") or "")
            item["last_run_text"] = (
                datetime.fromtimestamp(task["last_run"]).strftime("%Y-%m-%d %H:%M")
                if task.get("last_run")
                else ""
            )
            out.append(item)
        return out
