from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime

from .provider import extract_text
from .vision import build_parts, fetch_image

logger = logging.getLogger("kanade.agent")


class BotAgent:
    def __init__(self, db, providers, toolbox):
        self.db = db
        self.providers = providers
        self.toolbox = toolbox

    def _context_block(self, evt: dict, settings: dict) -> str:
        parts = []
        try:
            limit = int(settings["bot"].get("context_messages", 20) or 20)
        except (TypeError, ValueError):
            limit = 20
        rows = self.db.get_messages(evt["umo"], limit=limit + 1)
        if rows and rows[-1].get("role") == "user" and str(rows[-1].get("sender_id") or "") == str(evt.get("sender_id") or ""):
            rows = rows[:-1]
        if rows:
            lines = []
            for row in rows[-limit:]:
                who = row.get("sender_name") or row.get("sender_id") or "群友"
                if row.get("role") == "assistant":
                    lines.append(f"小奏: {row.get('content')}")
                else:
                    lines.append(f"[{who}(QQ:{row.get('sender_id')})] {row.get('content')}")
            parts.append("群聊上下文（仅作参考，不要逐条复述）：\n" + "\n".join(lines))
        memories = self.db.list_memories()
        if memories:
            body = "\n".join(f"- {m['content']}" for m in memories)
            max_chars = int(settings["bot"].get("memory_max_chars", 3000) or 3000)
            parts.append("长期记忆（群通用知识）：\n" + body[-max_chars:])
        player = self.db.get_player(str(evt.get("sender_id") or ""))
        if player:
            profile = str(player.get("profile") or "").strip()
            notes = player.get("notes") or []
            if profile or notes:
                text = profile[:300]
                if notes:
                    text += "；备注：" + "；".join(str(n) for n in notes[:3])[:200]
                parts.append(f"当前对话者档案（{player.get('qq')}）：{text}")
        return "\n\n".join(parts)

    async def _load_images(self, evt: dict) -> list[dict]:
        settings = self.db.get_settings()
        if not settings["tools"].get("vision_enabled", True):
            return []
        raw = [x for x in (evt.get("images") or []) if isinstance(x, dict)][:3]
        if not raw:
            return []
        from .vision import to_data_url

        results = await asyncio.gather(*(fetch_image(item) for item in raw), return_exceptions=True)
        out = []
        for item in results:
            if isinstance(item, Exception) or not item:
                continue
            blob, mime = item
            out.append({"data_url": to_data_url(blob, mime), "bytes": len(blob)})
        if raw and not out:
            logger.info("images received but could not be loaded (%s)", len(raw))
        return out

    async def _finalize_without_tools(self, messages: list[dict]) -> str:
        final_messages = list(messages)
        final_messages.append(
            {
                "role": "system",
                "content": (
                    "工具调用阶段已结束。请根据以上对话和工具结果，用中文直接回答用户。"
                    "不要再调用工具，也不要只回复省略号；如果信息不足，就说明你看到了什么、还缺什么。"
                ),
            }
        )
        try:
            response = await self.providers.chat(final_messages, None)
            text = extract_text(response)
        except Exception as exc:
            logger.warning("no-tool summary failed: %s", exc)
            return ""
        logger.info("no-tool summary: %d chars", len(text))
        return text

    async def respond(self, evt: dict, onebot) -> None:
        settings = self.db.get_settings()
        persona = str(settings["persona"].get("system_prompt") or "").strip()
        name = str(settings["bot"].get("name") or "小奏")
        context = self._context_block(evt, settings)
        system = persona
        system += f"\n\n你现在在 {'群聊' if evt['type'] == 'group' else '私聊'} 中，你的名字是「{name}」。"
        if context:
            system += "\n\n<system_reminder>\n" + context + "\n</system_reminder>"
        user_text = f"[说话者：{evt.get('sender_name') or '群友'}（QQ:{evt.get('sender_id')}）] {evt.get('text') or ''}"
        user_content: object = user_text
        attachments = await self._load_images(evt)
        if attachments:
            hint = "\n（对方发来了图片，请结合图片内容回答；看不清就说看不清）"
            user_content = build_parts(user_text + hint, attachments)
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_content},
        ]
        tool_schemas = self.toolbox.schemas()
        final_text = ""
        tool_rounds = 0
        round_no = 0
        try:
            while True:
                round_no += 1
                if round_no % 10 == 0:
                    logger.info("tool round %d (messages=%d)", round_no, len(messages))
                if round_no > 0 and round_no % 12 == 0:
                    messages.append(
                        {
                            "role": "system",
                            "content": "已经调用了较多工具。请尽快给出结论；除非确实必要，不要再调用工具。",
                        }
                    )
                    logger.info("tool loop nudge at round %d", round_no)
                response = await self.providers.chat(messages, tool_schemas)
                choice = response["choices"][0]["message"]
                tool_calls = choice.get("tool_calls") or []
                content = choice.get("content") or ""
                if tool_calls:
                    tool_rounds = round_no
                    messages.append(
                        {
                            "role": "assistant",
                            "content": content,
                            "tool_calls": tool_calls,
                        }
                    )
                    for call in tool_calls:
                        fn = call.get("function") or {}
                        name_tool = str(fn.get("name") or "")
                        raw_args = fn.get("arguments") or "{}"
                        try:
                            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                        except Exception:
                            args = {}
                        result = await self.toolbox.execute(
                            name_tool,
                            args,
                            {
                                "sender": evt.get("sender_id"),
                                "sender_name": evt.get("sender_name"),
                                "group_id": evt.get("group_id"),
                                "umo": evt.get("umo"),
                                "private": evt.get("type") == "private",
                                "onebot": onebot,
                                "evt": evt,
                            },
                        )
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.get("id") or "",
                                "name": name_tool,
                                "content": str(result)[:8000],
                            }
                        )
                    continue
                final_text = str(content).strip()
                break
        except Exception as exc:
            logger.exception("LLM request failed")
            final_text = "…小奏这边出了点问题，稍后再试。"
            self.db.add_audit(evt["umo"], str(evt.get("sender_id") or ""), "llm_error", "", repr(exc))
        if not final_text:
            logger.info("no final text after %d tool rounds; requesting no-tool summary", tool_rounds)
            final_text = await self._finalize_without_tools(messages)
        if not final_text or final_text.strip(" .。…·~～!！?？") == "":
            final_text = "刚才工具调用比较多，我没来得及汇总。你告诉我想先看哪一部分，我直接回答。"
        prefix = str(settings["bot"].get("reply_prefix") or "")
        final_text = prefix + final_text
        try:
            max_chars = int(settings["bot"].get("max_reply_chars", 1200) or 1200)
        except (TypeError, ValueError):
            max_chars = 1200
        final_text = final_text[:max_chars]
        self.db.add_message(
            evt["umo"],
            evt["platform"],
            evt["type"],
            evt.get("group_id") or "",
            "bot",
            name,
            "assistant",
            final_text,
        )
        logger.info("reply to %s: %s", evt.get("sender_name"), final_text[:160].replace("\n", " "))
        await onebot.send_text(evt, final_text)
