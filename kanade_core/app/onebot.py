from __future__ import annotations

import asyncio
import base64
import logging
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger("kanade.onebot")


class OneBotClient:
    def __init__(self, ws: WebSocket, db, agent, commands=None, on_state=None):
        self.ws = ws
        self.db = db
        self.agent = agent
        self.commands = commands
        self.on_state = on_state
        self.self_id = ""
        self.connected = True
        self.pending: dict[str, asyncio.Future] = {}
        self.tasks: set[asyncio.Task] = set()
        self.seen: set[str] = set()
        self.send_lock = asyncio.Lock()

    def _settings(self) -> dict:
        return self.db.get_settings()

    def _allowed(self, mtype: str, group_id: str, user_id: str) -> bool:
        settings = self._settings()["bot"]
        if mtype == "group":
            groups = [str(x) for x in (settings.get("allowed_groups") or [])]
            return not groups or group_id in groups
        privates = [str(x) for x in (settings.get("allowed_private") or [])]
        return not privates or user_id in privates

    def _strip_prefix(self, text: str) -> str:
        stripped = str(text or "").lstrip()
        prefixes = [str(x) for x in (self._settings()["bot"].get("wake_prefixes") or []) if str(x)]
        prefixes.sort(key=len, reverse=True)
        for prefix in prefixes:
            if stripped.startswith(prefix):
                return stripped[len(prefix):].lstrip()
        return stripped

    def _wake(self, evt: dict) -> tuple[bool, str]:
        text = str(evt.get("text") or "")
        if evt["type"] == "private":
            return True, text
        at_self = bool(evt.get("at_self"))
        prefixes = [str(x) for x in (self._settings()["bot"].get("wake_prefixes") or []) if str(x)]
        prefixes.sort(key=len, reverse=True)
        for prefix in prefixes:
            stripped = text.lstrip()
            if stripped.startswith(prefix):
                return True, stripped[len(prefix):].lstrip()
        return (True, text) if at_self else (False, text)

    @staticmethod
    def _parse_message(event: dict, self_id: str) -> tuple[str, bool, list[dict], str]:
        segments = event.get("message")
        if isinstance(segments, str):
            return segments, False, [], ""
        text_parts: list[str] = []
        images: list[dict] = []
        reply_id = ""
        at_self = False
        for seg in segments or []:
            if not isinstance(seg, dict):
                continue
            stype = seg.get("type")
            data = seg.get("data") or {}
            if stype == "text":
                text_parts.append(str(data.get("text") or ""))
            elif stype == "at":
                if str(data.get("qq") or "") == self_id:
                    at_self = True
                else:
                    text_parts.append(f"@{data.get('qq')}")
            elif stype == "image":
                images.append({"data": dict(data)})
                text_parts.append("[图片]")
            elif stype == "reply":
                reply_id = str(data.get("id") or "")
                text_parts.append("[引用]")
            elif stype == "face":
                text_parts.append("[表情]")
        return "".join(text_parts).strip(), at_self, images, reply_id

    async def run(self) -> None:
        logger.info("OneBot WebSocket connected")
        try:
            while True:
                data = await self.ws.receive_json()
                if not isinstance(data, dict):
                    continue
                echo = data.get("echo")
                if echo is not None and echo in self.pending:
                    future = self.pending.pop(str(echo))
                    if not future.done():
                        future.set_result(data)
                    continue
                post_type = data.get("post_type")
                if post_type == "message":
                    task = asyncio.create_task(self._handle_message(data))
                    self.tasks.add(task)
                    task.add_done_callback(self.tasks.discard)
                elif post_type == "meta_event":
                    if data.get("self_id"):
                        self.self_id = str(data["self_id"])
                    if data.get("meta_event_type") == "heartbeat":
                        try:
                            await self.ws.send_json(
                                {"action": "get_status", "echo": f"hb-{time.time()}"}
                            )
                        except Exception:
                            pass
        except Exception as exc:
            logger.info("OneBot WebSocket closed: %s", exc)
        finally:
            self.connected = False
            for future in self.pending.values():
                if not future.done():
                    future.set_exception(RuntimeError("OneBot disconnected"))
            self.pending.clear()
            if self.on_state:
                self.on_state("disconnected")
            logger.info("OneBot WebSocket closed")

    async def _handle_message(self, event: dict) -> None:
        try:
            self_id = str(event.get("self_id") or self.self_id or "")
            if self_id:
                self.self_id = self_id
            message_type = str(event.get("message_type") or "")
            if message_type not in ("group", "private"):
                return
            mtype = "group" if message_type == "group" else "private"
            group_id = str(event.get("group_id") or "")
            user_id = str(event.get("user_id") or "")
            if message_type == "private":
                logger.info("incoming private from %s (self=%s)", user_id, self_id)
            if not user_id or (self_id and user_id == self_id):
                return
            sender = event.get("sender") or {}
            sender_name = str(sender.get("card") or sender.get("nickname") or user_id)
            sender_role = str(sender.get("role") or "")
            text, at_self, images, reply_id = self._parse_message(event, self_id)
            if reply_id and not images:
                images = await self._reply_images(reply_id)
            if not text:
                return
            if not self._allowed(mtype, group_id, user_id):
                return
            message_id = str(event.get("message_id") or "")
            if message_id:
                if message_id in self.seen:
                    return
                self.seen.add(message_id)
                if len(self.seen) > 500:
                    self.seen = set(list(self.seen)[-200:])
            umo = f"napcat:{mtype}:{group_id if mtype == 'group' else user_id}"
            evt = {
                "umo": umo,
                "platform": "napcat",
                "type": mtype,
                "group_id": group_id,
                "sender_id": user_id,
                "sender_name": sender_name,
                "sender_role": sender_role,
                "text": text,
                "at_self": at_self,
                "images": images,
                "message_id": message_id,
                "raw": event,
            }
            self.db.add_message(umo, "napcat", mtype, group_id, user_id, sender_name, "user", text)
            tickets = getattr(self.commands, "tickets", None) if self.commands is not None else None
            if mtype == "group" and tickets is not None and tickets.wants_ack(group_id, text):
                if await tickets.on_ack(group_id, user_id, sender_name, self):
                    return
            if mtype == "group" and tickets is not None and self.commands is not None and tickets.is_target(group_id):
                bare = self._strip_prefix(text)
                if bare.startswith("工单") or bare.startswith("删除工单"):
                    evt["text"] = bare
                    result = await self.commands.dispatch(evt, self)
                    if result is not None:
                        if result.text:
                            await self.send_text(evt, result.text)
                        if result.image:
                            await self.send_image(evt, result.image)
                        return
            wake, cleaned = self._wake(evt)
            if not wake:
                return
            evt["text"] = cleaned or text
            if self.commands is not None:
                result = await self.commands.dispatch(evt, self)
                if result is not None:
                    if result.text:
                        await self.send_text(evt, result.text)
                    if result.image:
                        await self.send_image(evt, result.image)
                    return
            logger.info("message %s %s -> agent: %s", mtype, umo, evt["text"][:120])
            await self.agent.respond(evt, self)
        except Exception:
            logger.exception("handle message failed")

    async def _reply_images(self, message_id: str) -> list[dict]:
        """Fetch image segments from the quoted message (引用图片识图)."""
        try:
            try:
                mid: object = int(message_id)
            except (TypeError, ValueError):
                mid = message_id
            result = await self._action("get_msg", {"message_id": mid}, timeout=15.0)
        except Exception as exc:
            logger.info("get_msg failed: %s", exc)
            return []
        data = result.get("data") or {}
        segments = data.get("message")
        images: list[dict] = []
        if isinstance(segments, list):
            for seg in segments:
                if isinstance(seg, dict) and seg.get("type") == "image":
                    images.append({"data": dict(seg.get("data") or {})})
        return images[:4]

    @staticmethod
    def _private_id(evt: dict) -> int:
        for key in ("sender_id", "user_id"):
            val = str(evt.get(key) or "")
            if val.isdigit():
                return int(val)
        parts = str(evt.get("umo") or "").split(":", 2)
        if len(parts) == 3 and parts[2].isdigit():
            return int(parts[2])
        raise ValueError("无法解析私聊目标 id")

    async def _action(self, action: str, params: dict, timeout: float = 30.0) -> dict:
        if not self.connected:
            raise RuntimeError("OneBot not connected")
        echo = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self.pending[echo] = future
        async with self.send_lock:
            await self.ws.send_json({"action": action, "params": params, "echo": echo})
        try:
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self.pending.pop(echo, None)

    async def send_image(self, evt: dict, path) -> bool:
        try:
            p = Path(path)
            if not p.exists() or not p.is_file():
                return False
            encoded = base64.b64encode(p.read_bytes()).decode("ascii")
            segment = {"type": "image", "data": {"file": "base64://" + encoded}}
            if evt["type"] == "group":
                action = "send_group_msg"
                params = {"group_id": int(evt["group_id"]), "message": [segment]}
            else:
                action = "send_private_msg"
                params = {"user_id": self._private_id(evt), "message": [segment]}
            result = await self._action(action, params)
            return str(result.get("status")) in ("ok", "async")
        except Exception:
            logger.exception("send image failed")
            return False

    async def send_record(self, evt: dict, path) -> bool:
        try:
            p = Path(path)
            if not p.exists() or not p.is_file():
                return False
            encoded = base64.b64encode(p.read_bytes()).decode("ascii")
            segment = {"type": "record", "data": {"file": "base64://" + encoded}}
            if evt["type"] == "group":
                action = "send_group_msg"
                params = {"group_id": int(evt["group_id"]), "message": [segment]}
            else:
                action = "send_private_msg"
                params = {"user_id": self._private_id(evt), "message": [segment]}
            result = await self._action(action, params, timeout=60.0)
            return str(result.get("status")) in ("ok", "async")
        except Exception:
            logger.exception("send record failed")
            return False

    async def send_to_target(self, targets: list[str], text: str) -> bool:
        """Send to ``napcat:GroupMessage:<id>`` / ``napcat:FriendMessage:<id>`` targets."""
        sent = 0
        for target in targets or []:
            parts = str(target).split(":", 2)
            if len(parts) != 3 or parts[0] != "napcat":
                continue
            kind, target_id = parts[1], parts[2]
            try:
                if kind == "GroupMessage":
                    action, params = "send_group_msg", {"group_id": int(target_id), "message": [{"type": "text", "data": {"text": text}}]}
                elif kind == "FriendMessage":
                    action, params = "send_private_msg", {"user_id": int(target_id), "message": [{"type": "text", "data": {"text": text}}]}
                else:
                    continue
                result = await self._action(action, params)
                if str(result.get("status")) in ("ok", "async"):
                    sent += 1
            except Exception:
                logger.exception("send to target failed: %s", target)
        return sent > 0

    async def send_text(self, evt: dict, text: str) -> None:
        try:
            if evt["type"] == "group":
                action = "send_group_msg"
                params = {"group_id": int(evt["group_id"]), "message": [{"type": "text", "data": {"text": text}}]}
            else:
                action = "send_private_msg"
                params = {"user_id": self._private_id(evt), "message": [{"type": "text", "data": {"text": text}}]}
            result = await self._action(action, params)
            st = str(result.get("status"))
            if st not in ("ok", "async"):
                logger.warning("send failed: %s", result)
            else:
                logger.info("sent as %s -> %s (msg_id=%s)", action, params.get("user_id") or params.get("group_id"), (result.get("data") or {}).get("message_id"))
        except Exception:
            logger.exception("send message failed")
