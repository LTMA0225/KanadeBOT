from __future__ import annotations

import asyncio
import json
import sys
import uuid

import aiohttp

WS_URL = "ws://127.0.0.1:6201/onebot/ws"
SELF_ID = 100000001
GROUP_ID = 200000001
USER_ID = 100000002
TEXT = "/小奏，你好，简单介绍一下你自己。"


async def main() -> None:
    async with aiohttp.ClientSession(trust_env=False) as session:
        async with session.ws_connect(WS_URL, timeout=30, heartbeat=20) as ws:
            event = {
                "post_type": "message",
                "message_type": "group",
                "self_id": SELF_ID,
                "group_id": GROUP_ID,
                "user_id": USER_ID,
                "message_id": int(asyncio.get_running_loop().time() * 1000) % 2_000_000_000,
                "sender": {"user_id": USER_ID, "nickname": "测试员", "card": "测试员"},
                "message": [{"type": "text", "data": {"text": TEXT}}],
            }
            await ws.send_json(event)
            print("sent:", TEXT)
            loop = asyncio.get_running_loop()
            deadline = loop.time() + 90
            while True:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    print("timeout: no action received")
                    return
                try:
                    msg = await ws.receive_json(timeout=remaining)
                except asyncio.TimeoutError:
                    print("timeout: no action received")
                    return
                if not isinstance(msg, dict):
                    continue
                if msg.get("action") == "send_group_msg":
                    text = "".join(
                        str(seg.get("data", {}).get("text", ""))
                        for seg in (msg.get("params", {}).get("message") or [])
                        if isinstance(seg, dict) and seg.get("type") == "text"
                    )
                    print("reply:", text)
                    await ws.send_json(
                        {
                            "status": "ok",
                            "retcode": 0,
                            "data": {"message_id": int(loop.time() * 1000) % 2_000_000_000},
                            "echo": msg.get("echo"),
                        }
                    )
                    return


if __name__ == "__main__":
    if "--help" in sys.argv:
        print("Usage: python scripts/mock_onebot.py  # sends one test group message to 6201")
        sys.exit(0)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
