# -*- coding: utf-8 -*-
"""
AstrBot Plugin: 小奏日语语音 + 日文原文与中文翻译自动双发 (astrbot_plugin_kanade_jp_tts)

Workflow:
  1. on_llm_request:
     When voice mode & AstrBot TTS are enabled, appends a high-priority bilingual format instruction
     so小奏 replies in natural Kanade-style Japanese + Simplified Chinese translation in ONE single LLM pass
     (zero extra latency!):
         日文：<natural colloquial Japanese>
         中文：<natural Simplified Chinese translation>
     Long guides / chart tables / URLs (> ~120 chars) stay pure Chinese without voice.
  2. on_decorating_result:
     - Only inspects LLM_RESULT text replies (never interferes with /j, /b50, /mj, images, etc.).
     - If voice mode is disabled or reply is a long technical/chart explanation or contains URLs:
       marks result as GENERAL_RESULT so AstrBot skips TTS cleanly without errors.
     - If LLM occasionally outputs short pure Chinese without Japanese: optionally translates to
       natural Kanade Japanese via the active LLM provider so voice is still spoken in Japanese!
     - Normalizes the plain text cleanly to:
           日文：<jp>
           中文：<zh>
     - Lets AstrBot's native ResultDecorateStage call `kanade_local_tts` (http://127.0.0.1:9880/v1),
       which automatically extracts ONLY the Japanese part for ~2s low-VRAM voice synthesis,
       and RespondStage (`dual_output: true`) automatically sends:
           1) Voice message (pure Japanese) FIRST
           2) Text message (Japanese original + Chinese translation) IMMEDIATELY AFTER!
"""

from __future__ import annotations

import re
import aiohttp

from astrbot.api import AstrBotConfig, logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.message_components import Plain
from astrbot.api.star import Context, Star, register
from astrbot.core.message.message_event_result import ResultContentType

_KANA_RE = re.compile(r"[\u3040-\u309F\u30A0-\u30FF]")
_URL_RE = re.compile(r"https?://", re.IGNORECASE)
_JP_PREFIX_RE = re.compile(r"^\s*【?\s*(?:日文|日语|原文|日文原文|JP)\s*】?\s*[:：]\s*", re.IGNORECASE)
_ZH_PREFIX_RE = re.compile(r"^\s*【?\s*(?:中文|中译|翻译|译文|中文翻译|ZH|CN)\s*】?\s*[:：]\s*", re.IGNORECASE)

_BILINGUAL_INSTRUCTION = (
    "\n\n【当前语音回复模式（最高优先级，覆盖上方“只用简体中文”与“一条大概要二十秒”说明）】\n"
    "- 本机已接入原生低显存极速语音引擎（约 2~3 秒自动出声）。严禁再调用 astrbot_execute_python、shell 或 send_message_to_user 手动生成/发送语音文件，也不要说“一条大概要二十秒、稍等一下”。\n"
    "- 无论是日常聊天、问候，还是群友点语音，短回复（约 1~3 句，非长资料/攻略/谱面表/链接）只需直接输出以下两行纯文本（不加 Markdown 符号，也不要加“日文：”“中文：”等前缀标签），系统会自动先发出小奏的日语语音，紧接着发出这两行文字：\n"
    "<用宵崎奏温柔轻声口语写的自然日语回复>\n"
    "<上面那句日语对应的自然简体中文翻译>\n"
    "- 仅当需要输出超过 120 字的详细资料、谱面数据清单、代码或网址链接时，才直接用正常简体中文回复，不写日文行。"
)


def parse_bilingual(text: str) -> tuple[str, str]:
    """Parse (jp_text, zh_text) from LLM reply if present; otherwise return ('', text)."""
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if not lines:
        return "", ""

    jp_parts: list[str] = []
    zh_parts: list[str] = []
    mode = None

    for ln in lines:
        if _JP_PREFIX_RE.match(ln):
            mode = "jp"
            cleaned = _JP_PREFIX_RE.sub("", ln).strip()
            if cleaned:
                jp_parts.append(cleaned)
        elif _ZH_PREFIX_RE.match(ln):
            mode = "zh"
            cleaned = _ZH_PREFIX_RE.sub("", ln).strip()
            if cleaned:
                zh_parts.append(cleaned)
        elif mode == "jp":
            if _KANA_RE.search(ln):
                jp_parts.append(ln)
            else:
                mode = "zh"
                zh_parts.append(ln)
        elif mode == "zh":
            zh_parts.append(ln)
        else:
            # No explicit labels yet: detect `JP line\n（ZH translation）` or `JP（ZH）`
            if _KANA_RE.search(ln):
                m_inline = re.match(r"^(.+?)\s*[（(]([^）)]+)[）)]\s*$", ln)
                if m_inline and not _KANA_RE.search(m_inline.group(2)):
                    jp_parts.append(m_inline.group(1).strip())
                    zh_parts.append(m_inline.group(2).strip())
                else:
                    jp_parts.append(ln)
            else:
                cleaned_paren = ln.strip("（）() ")
                if jp_parts and cleaned_paren:
                    zh_parts.append(cleaned_paren)
                else:
                    zh_parts.append(ln)

    jp = " ".join(jp_parts).strip()
    zh = " ".join(zh_parts).strip()
    return jp, zh


@register(
    "astrbot_plugin_kanade_jp_tts",
    "Kanade Local TTS",
    "小奏日语语音 + 日文原文与中文翻译自动双发插件",
    "1.0.0",
)
class KanadeJPVoicePlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig):
        super().__init__(context)
        self.config = config
        self.enabled: bool = bool(config.get("enable", True))
        self.max_tts_chars: int = int(config.get("max_tts_chars", 140))
        self.fallback_translate_zh: bool = bool(config.get("fallback_translate_zh", True))
        self.jp_prefix: str = str(config.get("jp_prefix", ""))
        self.zh_prefix: str = str(config.get("zh_prefix", ""))
        self.tts_health_url: str = str(config.get("tts_health_url", "http://127.0.0.1:9880/health"))

    def _astrbot_tts_enabled(self, event: AstrMessageEvent) -> bool:
        try:
            cfg = self.context.get_config(event.unified_msg_origin)
            return bool(cfg.get("provider_tts_settings", {}).get("enable", False))
        except Exception:
            return True

    @filter.command("语音开")
    async def cmd_voice_on(self, event: AstrMessageEvent):
        self.enabled = True
        yield event.plain_result("小奏日语语音 + 中日双语字幕模式已开启～")

    @filter.command("语音关")
    async def cmd_voice_off(self, event: AstrMessageEvent):
        self.enabled = False
        yield event.plain_result("小奏日语语音模式已暂时关闭，恢复纯中文文字回复。")

    @filter.command("语音状态")
    async def cmd_voice_status(self, event: AstrMessageEvent):
        status = "未连接（常驻看门狗 KanadeLocalTTSWatchdog 会自动拉起，或手动运行 D:\\AstrBot_TTS\\启动小奏语音服务.bat）"
        try:
            async with aiohttp.ClientSession() as sess:
                async with sess.get(self.tts_health_url, timeout=aiohttp.ClientTimeout(total=2)) as r:
                    if r.status == 200:
                        d = await r.json()
                        v = d.get("vram", {})
                        status = f"运行中 (voice={d.get('voice')}, 显存 {v.get('alloc_mb', '?')}MB)"
        except Exception:
            pass
        yield event.plain_result(
            f"小奏日语语音模式：{'开启' if self.enabled else '关闭'}\n"
            f"AstrBot TTS 总开关：{'开启' if self._astrbot_tts_enabled(event) else '关闭'}\n"
            f"本机语音服务：{status}"
        )

    @filter.on_llm_request()
    async def inject_bilingual_voice_rule(self, event: AstrMessageEvent, req):
        if not self.enabled or not self._astrbot_tts_enabled(event):
            return
        sp = req.system_prompt or ""
        if "【当前语音回复模式（最高优先级" not in sp:
            req.system_prompt = sp + _BILINGUAL_INSTRUCTION

    @filter.on_decorating_result()
    async def prepare_bilingual_voice_result(self, event: AstrMessageEvent):
        result = event.get_result()
        if result is None or not result.chain or not result.is_llm_result():
            return

        # Skip non-plain or mixed image/card replies
        plain_comps = [c for c in result.chain if isinstance(c, Plain) and c.text and c.text.strip()]
        if not plain_comps:
            return

        if not self.enabled or not self._astrbot_tts_enabled(event):
            result.result_content_type = ResultContentType.GENERAL_RESULT
            return

        raw_text = "\n".join(c.text.strip() for c in plain_comps).strip()
        # Long technical explanations / chart tables / URLs -> skip TTS cleanly!
        if (
            _URL_RE.search(raw_text)
            or len(raw_text.splitlines()) >= 6
            or (not _KANA_RE.search(raw_text) and len(raw_text) > self.max_tts_chars)
            or len(raw_text) > self.max_tts_chars * 2 + 40
        ):
            result.result_content_type = ResultContentType.GENERAL_RESULT
            return

        jp_text, zh_text = parse_bilingual(raw_text)

        # Fallback: if LLM output short pure Chinese (forgot JP), translate once into natural Kanade Japanese
        if not jp_text and zh_text and self.fallback_translate_zh:
            try:
                provider = self.context.get_using_provider(event.unified_msg_origin)
                if provider is not None:
                    tr_resp = await provider.text_chat(
                        prompt=f"请把下面这句话翻译成宵崎奏（温柔轻声的日本女高中生）自然口语日语，只输出日文这一句，不要解释、不要引号：\n{zh_text}",
                        session_id=None,
                        contexts=[],
                        system_prompt="你是精准的日中口语翻译助手，只输出自然日语译文。",
                    )
                    cand = (getattr(tr_resp, "completion_text", "") or "").strip().strip('"\'「」')
                    if cand and _KANA_RE.search(cand) and len(cand) <= self.max_tts_chars + 40:
                        jp_text = cand
            except Exception as e:
                logger.warning(f"[kanade_jp_tts] Fallback JP translation skipped: {e}")

        # If we have valid Japanese text (too long -> skip TTS)
        if not jp_text or len(jp_text) > self.max_tts_chars + 30:
            result.result_content_type = ResultContentType.GENERAL_RESULT
            return

        # Format the paired text message that AstrBot dual_output will send RIGHT AFTER the voice!
        if zh_text:
            formatted = f"{self.jp_prefix}{jp_text}\n{self.zh_prefix}{zh_text}"
        else:
            formatted = f"{self.jp_prefix}{jp_text}"

        # Replace plain components cleanly with the single normalized bilingual Plain component
        non_plain = [c for c in result.chain if not isinstance(c, Plain)]
        result.chain = [Plain(formatted), *non_plain]
