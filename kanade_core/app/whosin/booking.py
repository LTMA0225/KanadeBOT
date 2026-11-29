from __future__ import annotations

import calendar
import re
import time
from datetime import datetime, timedelta
from typing import Any

_CN_TZ = None  # use the machine's local timezone; the venue is Asia/Shanghai
_PATTERN = re.compile(
    r"^包(?P<kind>[机场])\s*(?P<machine>.+?)\s*"
    r"(?:(?P<rel>今天|明天|后天)|(?:(?P<month>\d{1,2})月)?(?P<day>\d{1,2})日)\s*"
    r"(?P<sh>\d{1,2})(?:[:：](?P<sm>\d{2}))?\s*[时点]?\s*"
    r"[~～\-—－到至]\s*(?P<eh>\d{1,2})(?:[:：](?P<em>\d{2}))?\s*[时点]?\s*$"
)
_REL = {"今天": 0, "明天": 1, "后天": 2}


def _midnight(year: int, month: int, day: int) -> int:
    return int(datetime(year, month, day).timestamp() * 1000)


def parse_booking(text: str, now_ms: int | None = None) -> tuple[dict | None, str | None]:
    """Parse ``包场 舞萌 10日14时~16时`` into a DB-ready window.

    The return value is ``(booking, error)``; exactly one is non-None.
    """
    raw = str(text or "").strip()
    match = _PATTERN.match(raw)
    if not match:
        return None, (
            "格式示例：包场 舞萌 10日14时~16时\n"
            "支持包机/包场、今天/明天/后天、X月X日、X时或X:XX，可跨零点。"
        )

    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    now = datetime.fromtimestamp(now_ms / 1000)
    rel = match.group("rel")
    year, month, day = now.year, now.month, now.day
    if rel:
        target = now + timedelta(days=_REL[rel])
        year, month, day = target.year, target.month, target.day
    else:
        day = int(match.group("day"))
        month = int(match.group("month") or now.month)
        if not 1 <= month <= 12:
            return None, "月份不对（1—12）。"
        if not 1 <= day <= calendar.monthrange(year, month)[1]:
            return None, "日期不对。"
        base = _midnight(year, month, day)
        if base + 86400000 < now_ms:
            if match.group("month"):
                year += 1
            else:
                month += 1
                if month > 12:
                    year, month = year + 1, 1
            if day > calendar.monthrange(year, month)[1]:
                return None, "日期不对。"

    sh, sm = int(match.group("sh")), int(match.group("sm") or 0)
    eh, em = int(match.group("eh")), int(match.group("em") or 0)
    if not 0 <= sh <= 30 or not 0 <= eh <= 30 or not 0 <= sm <= 59 or not 0 <= em <= 59:
        return None, "时间不对。"
    base = _midnight(year, month, day)
    start_ms = base + sh * 3600000 + sm * 60000
    end_ms = base + eh * 3600000 + em * 60000
    if end_ms <= start_ms:
        end_ms += 86400000
    if end_ms - start_ms > 86400000:
        return None, "单次包场不能超过 24 小时。"
    machine = str(match.group("machine") or "").strip()
    if not machine:
        return None, "没有识别到机台名称。"
    return {
        "kind": match.group("kind"),
        "machine": machine,
        "start_ms": start_ms,
        "end_ms": end_ms,
    }, None


def active_bookings(rows: list[dict], now_ms: int | None = None) -> list[dict]:
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    out = []
    for item in rows or []:
        try:
            if int(item.get("start_ms") or 0) <= now_ms < int(item.get("end_ms") or 0):
                out.append(item)
        except (TypeError, ValueError):
            continue
    return out


def format_window(start_ms: int, end_ms: int) -> str:
    start = datetime.fromtimestamp(int(start_ms) / 1000)
    end = datetime.fromtimestamp(int(end_ms) / 1000)
    if start.date() == end.date():
        return f"{start.month}月{start.day}日 {start:%H:%M}~{end:%H:%M}"
    return f"{start.month}月{start.day}日 {start:%H:%M}~{end.month}月{end.day}日 {end:%H:%M}"


def format_notice(rows: list[dict], prefix: str = "【Kanade】") -> str:
    lines = [f"{prefix}本时段正有包场（包机）"]
    for item in rows:
        lines.append(f"· {item.get('machine', '')} {format_window(int(item.get('start_ms') or 0), int(item.get('end_ms') or 0))}")
    lines.append("（期间不提供在店人数查询）")
    return "\n".join(lines)


def format_confirm(row: dict) -> str:
    kind = "包场" if str(row.get("kind")) == "场" else "包机"
    return (
        f"✅ 已登记{kind}\n"
        f"机台：{row.get('machine', '')}\n"
        f"时间：{format_window(int(row.get('start_ms') or 0), int(row.get('end_ms') or 0))}\n"
        "（期间群内 /j 会提示包场；误登记可发「取消包场」）"
    )
