from __future__ import annotations

import logging
import math
import time
from pathlib import Path

from ..config import DATA_DIR
from .botapi import BotApiClient, WhosinError, public_error
from .render import render_present_card
from .venue import VenueClient

logger = logging.getLogger("kanade.whosin")

SECRET_KEYS = ("bot_api_key", "cookie", "login_password")


def mask_config(config: dict) -> dict:
    safe = {k: v for k, v in dict(config or {}).items() if k not in SECRET_KEYS}
    for key in SECRET_KEYS:
        value = str((config or {}).get(key) or "")
        safe[f"{key}_set"] = bool(value)
        safe[f"{key}_hint"] = ("…" + value[-4:]) if len(value) >= 4 else ""
    return safe


def format_present(users: list[dict], prefix: str = "【Kanade】") -> str:
    players = [u for u in users if u.get("role") == "player"]
    staff = [u for u in users if u.get("role") in ("staff", "admin")]
    if not players:
        return prefix + "店内无玩家，快来吧唧！"
    lines = ["玩家：" + "、".join(str(u.get("name") or "群友") for u in players)]
    if staff:
        staff.sort(key=lambda u: 0 if u.get("role") == "admin" else 1)
        lines.append("管理/STAFF：" + "、".join(str(u.get("name") or "群友") for u in staff))
    return prefix + "\n".join(lines)


class WhosinService:
    def __init__(self, db):
        self.db = db

    @property
    def config(self) -> dict:
        return self.db.get_settings().get("whosin", {})

    @property
    def enabled(self) -> bool:
        return bool(self.config.get("enabled", True))

    @property
    def configured(self) -> bool:
        return bool(str(self.config.get("bot_api_key") or "").strip())

    def api(self) -> BotApiClient:
        return BotApiClient(self.config)

    async def present_users(self, qqid: str = "") -> list[dict]:
        if not self.enabled:
            raise WhosinError("店务模块未启用。", "DISABLED")
        return await self.api().present_users(qqid)

    async def present_text(self, qqid: str = "") -> tuple[str, list[dict]]:
        users = await self.present_users(qqid)
        return format_present(users, str(self.config.get("presence_prefix") or "【Kanade】")), users

    def render_card(self, users: list[dict]) -> Path | None:
        if not self.config.get("enable_image", True):
            return None
        try:
            path = DATA_DIR / "whosin" / f"present_{int(time.time())}.png"
            return render_present_card(users, path, str(self.config.get("presence_prefix") or "【Kanade】"))
        except Exception as exc:
            logger.warning("render_present_card failed: %r", exc)
            return None

    async def bind(self, code: str, qqid: str) -> str:
        code = str(code or "").strip().lower()
        if not code:
            return "格式：/bd 验证码（验证码在网站「个人信息」页）"
        if len(code) < 8 or len(code) > 64:
            return "验证码格式不对：应为 8—64 位字母或数字。"
        data = await self.api().bind_qq(code, qqid)
        if isinstance(data, dict) and data.get("success") is False:
            return public_error(str(data.get("error") or ""), str(data.get("message") or "绑定失败。"))
        return "✅ QQ 绑定成功。"

    async def leave(self, qqid: str) -> str:
        if not self.enabled:
            return "店务模块未启用。"
        venue = VenueClient(self.config)
        try:
            if not qqid.isdigit():
                return "无法识别你的 QQ 号。"
            result = await venue.force_leave(int(qqid))
            if not result.get("success"):
                code = str(result.get("error") or "")
                return public_error(code, "离店失败，请稍后再试。")
            name = str(result.get("nickname") or "你")
            entered = result.get("enteredAt")
            left = result.get("leftAt")
            try:
                left_ms = int(left) if left is not None else int(time.time() * 1000)
                minutes = max(0, math.ceil((left_ms - int(entered)) / 60000))
            except (TypeError, ValueError):
                minutes = 0
            charge = result.get("charge")
            if charge is None:
                charge = await venue.latest_charge_fen(int(qqid))
            if charge is None:
                fee_text = "以站点实际扣费为准"
            else:
                fee_text = f"{int(charge) / 100:.2f} 元"
            return f"{name}离店了\n游玩{minutes}分钟\n扣费{fee_text}（线上余额）"
        finally:
            await venue.close()

    async def pricing(self) -> str:
        if not self.enabled:
            return "店务模块未启用。"
        venue = VenueClient(self.config)
        try:
            return await venue.pricing_text()
        finally:
            await venue.close()
