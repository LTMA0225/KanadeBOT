from __future__ import annotations

import html
import logging
import re
from typing import Any

import aiohttp

from .botapi import USER_AGENT, WhosinError, public_error

logger = logging.getLogger("kanade.whosin.venue")

_VISIT_ROW = re.compile(
    r'<div class="visitListing">\s*<p>([^<]*)</p>\s*<p>([^<]*)</p>\s*<p>([^<]*)</p>',
    re.S,
)


def _first_url(config: dict) -> str:
    for value in config.get("target_urls") or []:
        text = str(value).strip()
        if text:
            return text.rstrip("/")
    return "https://dcstream.top/whosin"


def _money_to_fen(text: str) -> int | None:
    raw = html.unescape(str(text or "")).strip()
    if not raw or raw in ("-", "—"):
        return None
    negative = raw.startswith(("−", "-"))
    cleaned = raw.replace("¥", "").replace("￥", "").replace("−", "").replace("-", "").strip()
    try:
        value = int(round(float(cleaned[:-1]) * 1_000_000)) if cleaned.endswith("万") else int(round(float(cleaned) * 100))
    except (TypeError, ValueError):
        return None
    return -value if negative else value


def _text_from_html(body: str) -> str:
    body = re.sub(r"<script\b.*?</script>", " ", body, flags=re.I | re.S)
    body = re.sub(r"<style\b.*?</style>", " ", body, flags=re.I | re.S)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html.unescape(body)
    return re.sub(r"[ \t\r\f\v]+", " ", body).strip()


class VenueClient:
    """Small HTTPS client for the venue pages that are not covered by Bot API."""

    def __init__(self, config: dict):
        self.config = dict(config or {})
        self._cookie = str(self.config.get("cookie") or "").strip()
        self._session: aiohttp.ClientSession | None = None

    def _timeout(self) -> aiohttp.ClientTimeout:
        return aiohttp.ClientTimeout(total=max(3, int(self.config.get("timeout_seconds") or 10)))

    async def _login(self) -> str:
        if self._cookie:
            return self._cookie
        username = str(self.config.get("login_username") or "").strip()
        password = str(self.config.get("login_password") or "").strip()
        if not username or not password:
            raise WhosinError("这项功能需要在「店务」设置里填写站点账号与密码。", "NO_LOGIN")
        url = _first_url(self.config) + "/api/login"
        if not url.startswith("https://"):
            raise WhosinError("站点必须是 HTTPS，出于安全考虑不会发送账号密码。", "INSECURE")
        async with aiohttp.ClientSession(timeout=self._timeout(), headers={"User-Agent": USER_AGENT}) as session:
            async with session.post(url, json={"username": username, "password": password}) as resp:
                body = await resp.text()
                if resp.status in (401, 403):
                    raise WhosinError("站点登录失败，请检查账号密码。", "LOGIN_FAILED")
                if resp.status != 200:
                    raise WhosinError(public_error("network"), "network")
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    data = {}
                if isinstance(data, dict) and data.get("success") is False:
                    raise WhosinError("站点登录失败，请检查账号密码。", "LOGIN_FAILED")
                match = re.search(r"session=([^;,\s]+)", resp.headers.get("Set-Cookie", ""))
                if match:
                    self._cookie = f"session={match.group(1)}"
                    return self._cookie
        raise WhosinError("站点登录后没有返回会话 Cookie。", "LOGIN_FAILED")

    async def _request(self, method: str, path: str, **kwargs) -> aiohttp.ClientResponse:
        cookie = await self._login()
        url = _first_url(self.config) + path
        headers = {"User-Agent": USER_AGENT, "Cookie": cookie}
        headers.update(kwargs.pop("headers", {}) or {})
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout())
        return await self._session.request(method, url, headers=headers, **kwargs)

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()

    async def force_leave(self, user_id: int) -> dict:
        async with await self._request("POST", "/api/forceleave", json={"userId": int(user_id)}) as resp:
            body = await resp.text()
            try:
                data = await resp.json(content_type=None)
            except Exception:
                data = None
            if isinstance(data, dict):
                return data
            return {"success": False, "error": f"HTTP_{resp.status}"}

    async def latest_charge_fen(self, user_id: int) -> int | None:
        async with await self._request("GET", f"/manage/users/{int(user_id)}/visits") as resp:
            if resp.status != 200:
                return None
            body = await resp.text()
        match = _VISIT_ROW.search(body)
        return _money_to_fen(match.group(3)) if match else None

    async def pricing_text(self, limit: int = 1200) -> str:
        async with await self._request("GET", "/chargecalc") as resp:
            if resp.status != 200:
                raise WhosinError("价格页暂时无法访问。", "network")
            body = await resp.text()
        text = _text_from_html(body)
        # Keep the useful price lines; fall back to a bounded page excerpt.
        lines = [line.strip() for line in re.split(r"(?<=[。；;])\s+|\n+", text) if line.strip()]
        picked = [line for line in lines if "元" in line or "价格" in line or "计费" in line]
        return ("\n".join(picked[:12]) or text)[:limit]
