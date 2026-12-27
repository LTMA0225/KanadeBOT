
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

try:
    from .dcs_presence import map_role
except ImportError:
    from dcs_presence import map_role

FLT = timezone(timedelta(hours=8))

def _parse_iso_ms(value: Any) -> Optional[int]:
    if not isinstance(value, str) or not value:
        return None
    text = value[2:] if value.startswith("$D") else value
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=FLT)
    return int(dt.timestamp() * 1000)

def parse_present_users(data: Any) -> Optional[List[Dict[str, Any]]]:
    if not isinstance(data, list):
        return None
    users: List[Dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("nickname") or "").strip()
        entered = _parse_iso_ms(item.get("enteredAt"))
        if not name or entered is None:
            continue
        uid = item.get("id")
        try:
            user_id = int(uid) if uid is not None else None
        except (TypeError, ValueError):
            user_id = None
        qqid = str(item.get("qqid") or "").strip()
        # key 优先用稳定标识：id > qqid > 昵称。
        # 站点个别记录既没有 id 也没有 qqid，且 enteredAt 会随每次请求抖动，
        # 所以入场时间不再参与 key，只用来算时长，避免进/离店反复触发。
        if user_id is not None:
            key = f"id:{user_id}"
        elif qqid:
            key = f"qq:{qqid}"
        else:
            key = f"n:{name}"
        users.append({
            "key": key,
            "id": user_id,
            "name": name,
            "role": map_role(item.get("role")),
            "entered_ms": entered,
            "multiplier": item.get("chargeMultiplier"),
            "balance": item.get("balance"),
            "qqid": qqid,
        })
    return users

async def bot_action(
    urls: List[str],
    fallback_ips: List[str],
    timeout: int,
    key: str,
    qqid: str,
    action: str,
    payload: str = "",
) -> Dict[str, Any]:
    import aiohttp

    try:
        from . import dcs_api as api
    except ImportError:
        import dcs_api as api

    body = {"qqid": str(qqid), "key": key, "action": action, "payload": str(payload or "")}
    last_err: Dict[str, Any] = {"ok": False, "error": "network", "message": "连接会馆网站失败，请稍后再试"}

    for route in api._build_routes(list(urls), list(fallback_ips or [])):
        if not route.secure:
            continue
        url = route.origin + "/api/botAction"
        try:
            timeout_cfg = aiohttp.ClientTimeout(total=max(3, int(timeout)))
            async with aiohttp.ClientSession(timeout=timeout_cfg, trust_env=False) as session:
                async with api._request(
                    session,
                    "POST",
                    url,
                    route.connect_ip,
                    json=body,
                    headers={"User-Agent": api.USER_AGENT},
                ) as resp:
                    text = await resp.text()
                    try:
                        data = json.loads(text) if text else None
                    except Exception:
                        data = None
                    if not isinstance(data, dict):
                        last_err = {"ok": False, "error": f"http_{resp.status}", "message": "网站返回异常"}
                        continue
                    if resp.status == 200 and data.get("success"):
                        return {"ok": True, "data": data.get("data")}
                    error = {
                        400: "BAD_REQUEST",
                        401: "UNAUTHORIZED",
                        403: "FORBIDDEN",
                        415: "BAD_REQUEST",
                        500: "SERVER_ERROR",
                    }.get(resp.status, f"http_{resp.status}")
                    last_err = {"ok": False, "error": error, "message": str(data.get("message") or "")}
                    if resp.status in (400, 401, 403, 415):
                        return last_err
        except Exception:
            continue
    return last_err

def public_api_error(result: Dict[str, Any]) -> str:
    code = str((result or {}).get("error") or "")
    if code == "NO_KEY":
        return "机器人未配置 Bot 明钥，请联系维护者。"
    if code == "UNAUTHORIZED":
        return "机器人密钥无效，请联系维护者。"
    if code == "FORBIDDEN":
        return "机器人缺少该功能权限，请联系维护者。"
    if code == "network":
        return "站点暂时无法访问，请稍后再试。"
    if code == "BAD_DATA":
        return "站点数据异常，请稍后再试。"
    return "站点返回异常，请稍后再试。"
