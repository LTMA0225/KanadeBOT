# -*- coding: utf-8 -*-
"""
AstrBot Plugin: 小奏官方 Live2D 动作动图插件 (astrbot_plugin_kanade_live2d)

Features:
  - Uses pre-rendered, high-quality official Project SEKAI Kanade Live2D GIF animations
    (zero runtime rendering latency, 0 MB idle background browser RAM).
  - Dual action matching with zero extra LLM calls:
      1. Optional invisible `[motion:<id>]` tag guided via `on_llm_request` and unconditionally
         stripped in `on_decorating_result(priority=10)` before TTS or message delivery.
      2. Bilingual JP + ZH emotion/context keyword scoring fallback with anti-repeat memory.
  - Seamless coexistence with `astrbot_plugin_kanade_jp_tts` (Japanese voice + 2-line bilingual text):
      * Default `send_mode = "separate"` sends the looping GIF cleanly right after voice & text
        via `on_after_message_sent` so QQ displays it as a large, savable animated sticker.
      * Optional `send_mode = "inline"` appends the GIF directly to the text bubble.
  - Built-in anti-spam per-session cooldown, long-reply/URL skip, and `/动作` manual commands.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import re
import time
from pathlib import Path

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import Image, Plain
from astrbot.api.star import Context, Star, register

_MOTION_TAG_RE = re.compile(
    r"\s*[\[【]\s*(?:motion|action|动作|表情)\s*[:：]\s*([a-zA-Z0-9_\-\u4e00-\u9fff]+)\s*[\]】]\s*",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://", re.IGNORECASE)


@register(
    "astrbot_plugin_kanade_live2d",
    "Kanade Local Live2D",
    "小奏官方 Live2D 动图表情动作插件（18 组官方骨骼动作与表情，零延迟预渲染动图）",
    "1.0.0",
)
class KanadeLive2DPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.enabled: bool = bool(config.get("enable", True))
        self.assets_dir = Path(str(config.get("assets_dir", r"D:\kzj_live2d\assets\motions")))
        self.catalog_path = Path(str(config.get("catalog_path", r"D:\kzj_live2d\motions_catalog.json")))
        self.send_mode: str = str(config.get("send_mode", "separate") or "separate").strip().lower()
        self.cooldown_seconds: int = max(0, int(config.get("cooldown_seconds", 20)))
        self.trigger_probability: float = min(1.0, max(0.0, float(config.get("trigger_probability", 0.75))))
        self.max_reply_chars: int = max(40, int(config.get("max_reply_chars", 180)))
        self.inject_llm_tag: bool = bool(config.get("inject_llm_tag", True))
        self.separate_delay_ms: int = max(0, min(3000, int(config.get("separate_delay_ms", 280))))

        self._motions: list[dict] = []
        self._by_id: dict[str, dict] = {}
        self._alias_map: dict[str, str] = {}
        self._last_sent_at: dict[str, float] = {}
        self._last_motion_id: dict[str, str] = {}

        self._load_catalog()

    def _load_catalog(self) -> None:
        self._motions.clear()
        self._by_id.clear()
        self._alias_map.clear()

        if not self.catalog_path.exists():
            logger.warning(f"[kanade_live2d] Catalog not found: {self.catalog_path}")
            return

        try:
            data = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.error(f"[kanade_live2d] Failed to load catalog {self.catalog_path}: {exc}")
            return

        for item in data.get("motions", []):
            mid = str(item.get("id", "")).strip().lower()
            if not mid:
                continue
            gif_path = self.assets_dir / f"{mid}.gif"
            entry = dict(item)
            entry["id"] = mid
            entry["gif_path"] = gif_path
            self._motions.append(entry)
            self._by_id[mid] = entry
            self._alias_map[mid] = mid
            label = str(item.get("label", "")).strip().lower()
            if label:
                self._alias_map[label] = mid
            for alias in item.get("aliases", []):
                a = str(alias).strip().lower()
                if a:
                    self._alias_map[a] = mid

        ready_cnt = sum(1 for m in self._motions if m["gif_path"].exists())
        logger.info(
            f"[kanade_live2d] Loaded {len(self._motions)} motions ({ready_cnt} GIFs ready) from {self.assets_dir}"
        )

    def _resolve_motion_id(self, token: str) -> str | None:
        key = (token or "").strip().lower()
        if not key:
            return None
        if key in ("random", "随机", "任意"):
            avail = [m["id"] for m in self._motions if m["gif_path"].exists()]
            return random.choice(avail) if avail else None
        if key in self._alias_map:
            return self._alias_map[key]
        # Substring fallback on label/aliases for natural commands like "/动作 打招呼"
        for alias, mid in self._alias_map.items():
            if key in alias or alias in key:
                return mid
        return None

    def _get_gif_path(self, motion_id: str) -> Path | None:
        entry = self._by_id.get(motion_id)
        if not entry:
            return None
        p: Path = entry["gif_path"]
        return p if p.exists() else None

    def _session_key(self, event: AstrMessageEvent) -> str:
        return str(getattr(event, "unified_msg_origin", "") or event.get_session_id() or "default")

    def _in_cooldown(self, session_key: str, now: float | None = None) -> bool:
        if self.cooldown_seconds <= 0:
            return False
        t = now if now is not None else time.monotonic()
        return (t - self._last_sent_at.get(session_key, 0.0)) < self.cooldown_seconds

    def _build_llm_tag_hint(self) -> str:
        ids = ", ".join(m["id"] for m in self._motions if m["gif_path"].exists())
        if not ids:
            return ""
        return (
            "\n\n【Live2D 动作表情（可选，系统会自动剥离标记，群友看不到）】\n"
            f"- 若当前回复带有明显情绪、问候、害羞、安慰或互动动作，可在整条回复最末尾单独追加一个标签 `[motion:ID]`"
            f"（可用 ID：{ids}）。\n"
            "- 不要把标签插进句子中间，也不要向用户解释或提及此标签；平淡短应答或长资料可不加。"
        )

    def _strip_motion_tags(self, text: str) -> tuple[str, str | None]:
        found_id: str | None = None

        def _repl(m: re.Match) -> str:
            nonlocal found_id
            cand = self._resolve_motion_id(m.group(1))
            if cand and found_id is None:
                found_id = cand
            return ""

        cleaned = _MOTION_TAG_RE.sub(_repl, text)
        # Clean stray empty lines left behind by removing the trailing tag
        lines = [ln.rstrip() for ln in cleaned.splitlines()]
        while lines and not lines[-1].strip():
            lines.pop()
        while lines and not lines[0].strip():
            lines.pop(0)
        return "\n".join(lines).strip(), found_id

    def _score_motion(self, reply_text: str, user_text: str, last_id: str | None) -> tuple[str | None, float]:
        r_low = (reply_text or "").lower()
        u_low = (user_text or "").lower()
        best_id: str | None = None
        best_score = 0.0

        for m in self._motions:
            if not m["gif_path"].exists():
                continue
            score = 0.0
            for kw in m.get("keywords_jp", []):
                k = kw.lower()
                if k and k in r_low:
                    score += 1.6
                elif k and k in u_low:
                    score += 0.65
            for kw in m.get("keywords_zh", []):
                k = kw.lower()
                if k and k in r_low:
                    score += 1.4
                elif k and k in u_low:
                    score += 0.65

            if score > 0 and m["id"] == last_id:
                score *= 0.65  # Avoid repeating the exact same GIF back-to-back

            if score > best_score:
                best_score = score
                best_id = m["id"]

        return best_id, best_score

    # -------------------- Commands --------------------

    @filter.command("动作开")
    async def cmd_motion_on(self, event: AstrMessageEvent):
        self.enabled = True
        yield event.plain_result("小奏 Live2D 自动配动作已开启～")

    @filter.command("动作关")
    async def cmd_motion_off(self, event: AstrMessageEvent):
        self.enabled = False
        yield event.plain_result("小奏 Live2D 自动配动作已关闭（仍可使用 /动作 手动触发）。")

    @filter.command("动作列表")
    async def cmd_motion_list(self, event: AstrMessageEvent):
        self._load_catalog()
        ready = [m for m in self._motions if m["gif_path"].exists()]
        if not ready:
            yield event.plain_result("尚未找到预渲染的 Live2D 动作图，请先运行 D:\\kzj_live2d\\重新生成小奏动作库.bat。")
            return
        lines = ["小奏可用的 Live2D 动作（发送 /动作 名称 即可触发）："]
        for m in ready:
            lines.append(f"- {m['label']}（{m['id']}）")
        lines.append("也可发送「/动作 随机」随机表演一个动作。")
        yield event.plain_result("\n".join(lines))

    @filter.command("动作状态")
    async def cmd_motion_status(self, event: AstrMessageEvent):
        ready_cnt = sum(1 for m in self._motions if m["gif_path"].exists())
        skey = self._session_key(event)
        last_id = self._last_motion_id.get(skey, "无")
        yield event.plain_result(
            f"小奏 Live2D 动作插件：{'开启' if self.enabled else '关闭'}\n"
            f"已就绪动图：{ready_cnt}/{len(self._motions)} 组\n"
            f"发送模式：{self.send_mode} | 冷却：{self.cooldown_seconds}s | 触发概率：{int(self.trigger_probability * 100)}%\n"
            f"本会话上次动作：{last_id}"
        )

    @filter.command(
        "动作",
        alias={
            "挥手", "害羞", "脸红", "歪头", "微笑", "开心", "星星眼",
            "点头", "思考", "困", "困倦", "疲惫", "难过", "低头",
            "摇头", "惊讶", "生气", "鼓腮", "安心",
        },
    )
    async def cmd_trigger_motion(self, event: AstrMessageEvent, name: str = ""):
        if not self._motions:
            self._load_catalog()
        target = (name or "").strip()
        if not target:
            raw = (getattr(event, "message_str", "") or "").strip()
            raw = re.sub(r"^(?:[/／]|小奏)\s*", "", raw).strip()
            first = raw.split()[0] if raw else ""
            target = "随机" if first in ("", "动作") else first
        mid = self._resolve_motion_id(target)
        if not mid:
            yield event.plain_result(f"没有找到叫「{target}」的动作哦，发送 /动作列表 可以查看全部动作。")
            return
        gif_path = self._get_gif_path(mid)
        if not gif_path:
            yield event.plain_result(f"动作「{mid}」的动图文件不存在，请先运行 D:\\kzj_live2d\\重新生成小奏动作库.bat。")
            return
        self._last_motion_id[self._session_key(event)] = mid
        yield event.chain_result([Image.fromFileSystem(str(gif_path))])

    # -------------------- Pipeline Hooks --------------------

    @filter.on_llm_request()
    async def inject_motion_hint(self, event: AstrMessageEvent, req):
        if not self.enabled or not self.inject_llm_tag or not self._motions:
            return
        if self._in_cooldown(self._session_key(event)):
            return
        hint = self._build_llm_tag_hint()
        if not hint:
            return
        sp = req.system_prompt or ""
        if "【Live2D 动作表情（可选" not in sp:
            req.system_prompt = sp + hint

    @filter.on_decorating_result(priority=10)
    async def process_live2d_motion(self, event: AstrMessageEvent):
        result = event.get_result()
        if result is None or not result.chain or not result.is_llm_result():
            return

        # 1. Always strip any [motion:xxx] tag from Plain segments so it NEVER leaks into QQ or TTS
        tagged_motion_id: str | None = None
        plain_texts: list[str] = []
        has_image_already = False

        for comp in result.chain:
            if isinstance(comp, Image):
                has_image_already = True
            elif isinstance(comp, Plain) and comp.text:
                cleaned, found = self._strip_motion_tags(comp.text)
                if found and tagged_motion_id is None:
                    tagged_motion_id = found
                comp.text = cleaned
                if cleaned:
                    plain_texts.append(cleaned)

        if not self.enabled or has_image_already or not plain_texts or not self._motions:
            return

        reply_text = "\n".join(plain_texts).strip()
        # Skip long guides / chart tables / URLs
        if (
            _URL_RE.search(reply_text)
            or len(reply_text.splitlines()) >= 6
            or len(reply_text) > self.max_reply_chars
        ):
            return

        skey = self._session_key(event)
        now = time.monotonic()
        if self._in_cooldown(skey, now):
            return

        # 2. Pick motion: explicit LLM tag first, otherwise bilingual keyword scoring
        chosen_id: str | None = None
        strong_trigger = False

        if tagged_motion_id and self._get_gif_path(tagged_motion_id):
            chosen_id = tagged_motion_id
            strong_trigger = True
        else:
            user_text = getattr(event, "message_str", "") or ""
            cand_id, score = self._score_motion(reply_text, user_text, self._last_motion_id.get(skey))
            if cand_id and score >= 1.4:
                chosen_id = cand_id
                strong_trigger = score >= 2.6

        if not chosen_id:
            return

        if not strong_trigger and random.random() > self.trigger_probability:
            return

        gif_path = self._get_gif_path(chosen_id)
        if not gif_path:
            return

        self._last_sent_at[skey] = now
        self._last_motion_id[skey] = chosen_id

        if self.send_mode == "inline":
            result.chain.append(Image.fromFileSystem(str(gif_path)))
            logger.info(f"[kanade_live2d] Attached inline motion={chosen_id} ({gif_path.name})")
        else:
            # Defer standalone sticker send to on_after_message_sent so Voice & 2-line Text go out cleanly first!
            event.set_extra("_kanade_live2d_pending_gif", str(gif_path))
            event.set_extra("_kanade_live2d_pending_id", chosen_id)

    @filter.after_message_sent()
    async def send_deferred_live2d_sticker(self, event: AstrMessageEvent):
        gif_path = event.get_extra("_kanade_live2d_pending_gif", None)
        if not gif_path or event.get_extra("_kanade_live2d_sent", False):
            return
        event.set_extra("_kanade_live2d_sent", True)
        event.set_extra("_kanade_live2d_pending_gif", None)

        motion_id = event.get_extra("_kanade_live2d_pending_id", "unknown")
        if not os.path.exists(gif_path):
            return
        try:
            if self.separate_delay_ms > 0:
                await asyncio.sleep(self.separate_delay_ms / 1000.0)
            await event.send(MessageChain([Image.fromFileSystem(gif_path)]))
            logger.info(f"[kanade_live2d] Sent Live2D sticker motion={motion_id} ({os.path.basename(gif_path)})")
        except Exception as exc:
            logger.warning(f"[kanade_live2d] Failed to send sticker {motion_id}: {exc}")
