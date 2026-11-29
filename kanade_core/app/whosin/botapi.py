from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from urllib.parse import urlsplit

import aiohttp

logger = logging.getLogger("kanade.whosin.botapi")

USER_AGENT = "KanadeCore-Whosin/1.0 (+local desktop)"
DEFAULT_SITE = "https://dcstream.top"


class WhosinError(RuntimeError):
    """A user-safe error for the whosin domain layer."""

    def __init__(self, message: str, code: str = "ERROR"):
        super().__init__(message)
        self.code = code


def public_error(code: str, fallback: str = "") -> str:
    mapping = {
        "NO_KEY": "机器人还没有配置站点 Bot 明钥，请在「店务」设置里填写。",
        "UNAUTHORIZED": "站点拒绝了机器人明钥，请让维护者检查 Bot 管理权限。",
        "FORBIDDEN": "这个动作没有站点授权。",
        "BAD_DATA": "站点返回的数据格式异常，请稍后再试。",
        "NOT_BOUND": "这个 QQ 还没绑定会馆账号：打开会馆网站 →「管理页」→「QQ绑定」完成绑定后再试。",
        "NOT_IN": "你现在不在店里哦。",
        "NOT_FOUND": "没有查到你的在店记录：可能不在店，或这个 QQ 还没绑定。",
        "NO_TOKEN": "机器人还没配置站点令牌，请联系维护者。",
        "BAD_QQ": "无法识别你的 QQ 号。",
        "network": "站点暂时无法访问，请稍后再试。",
        "timeout": "站点响应超时，请稍后再试。",
    }
    return mapping.get(str(code), fallback or "操作失败，请稍后再试。")


def _ms(value: Any) -> int:
    if value is None or value == "":
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)
    except (TypeError, ValueError):
        return 0


def map_role(value: Any) -> str:
    role = str(value or "").lower()
    if role in ("admin", "owner", "administrator"):
        return "admin"
    if role in ("staff", "employee", "operator"):
        return "staff"
    return "player"


def parse_present_users(raw: Any) -> list[dict]:
    """Normalize the several shapes returned by the venue Bot API."""
    if isinstance(raw, dict):
        raw = raw.get("data") or raw.get("users") or raw.get("list") or []
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("nickname") or item.get("name") or item.get("qqid") or "群友")
        entered = _ms(item.get("enteredAt") or item.get("entered_at") or item.get("entered"))
        out.append(
            {
                "key": str(item.get("id") or item.get("qqid") or f"{name}:{entered}"),
                "id": str(item.get("id") or ""),
                "qqid": str(item.get("qqid") or ""),
                "name": name,
                "role": map_role(item.get("role")),
                "entered_ms": entered,
                "multiplier": item.get("chargeMultiplier") or item.get("multiplier") or 1,
                "balance": item.get("balance"),
            }
        )
    return out


class BotApiClient:
    def __init__(self, config: dict):
        self.config = dict(config or {})

    @property
    def configured(self) -> bool:
        return bool(str(self.config.get("bot_api_key") or "").strip())

    def _urls(self) -> list[str]:
        raw = [str(x).strip() for x in (self.config.get("target_urls") or []) if str(x).strip()]
        if not raw:
            raw = [DEFAULT_SITE]
        urls: list[str] = []
        for item in raw:
            parts = urlsplit(item if "://" in item else "https://" + item)
            if not parts.scheme or not parts.netloc:
                continue
            origin = f"{parts.scheme}://{parts.netloc}"
            if origin not in urls:
                urls.append(origin)
        return urls or [DEFAULT_SITE]

    async def action(self, action: str, payload: str = "", qqid: str = "") -> Any:
        key = str(self.config.get("bot_api_key") or "").strip()
        if not key:
            raise WhosinError(public_error("NO_KEY"), "NO_KEY")
        timeout = max(3, int(self.config.get("timeout_seconds") or 10))
        last_error = ""
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=timeout),
            headers={"User-Agent": USER_AGENT},
        ) as session:
            for raw_url in self._urls():
                url = raw_url.rstrip("/") + "/api/botAction"
                try:
                    async with session.post(
                        url,
                        json={
                            "qqid": str(qqid or self.config.get("bot_qqid") or ""),
                            "key": key,
                            "action": str(action),
                            "payload": str(payload or ""),
                        },
                    ) as resp:
                        text = await resp.text()
                        if resp.status in (401, 403):
                            raise WhosinError(public_error("UNAUTHORIZED"), "UNAUTHORIZED")
                        if resp.status != 200:
                            last_error = f"HTTP {resp.status}"
                            continue
                        try:
                            data = await resp.json(content_type=None)
                        except Exception:
                            data = None
                        if not isinstance(data, dict):
                            last_error = "BAD_DATA"
                            continue
                        if data.get("success") is False:
                            code = str(data.get("error") or data.get("code") or "ERROR")
                            raise WhosinError(public_error(code, str(data.get("message") or "")), code)
                        return data.get("data", data)
                except WhosinError:
                    raise
                except Exception as exc:
                    last_error = repr(exc)
                    logger.warning("whosin api %s failed via %s: %s", action, url, exc)
        if "timeout" in last_error.lower():
            raise WhosinError(public_error("timeout"), "timeout")
        raise WhosinError(public_error("network", f"站点访问失败：{last_error[:120]}"), "network")

    async def present_users(self, qqid: str = "") -> list[dict]:
        data = await self.action("getPresentUsers", "", qqid)
        return parse_present_users(data)

    async def bind_qq(self, code: str, qqid: str) -> Any:
        return await self.action("bindQq", str(code), qqid)
