from __future__ import annotations

import asyncio
import logging
import time
import uuid
from pathlib import Path

import aiohttp

logger = logging.getLogger("kanade.tts")


class TTSService:
    """Fast low-VRAM Kanade TTS: prefers resident HTTP daemon (:9880), falls back to CLI script."""

    def __init__(self, db, root: Path):
        self.db = db
        self.root = root

    @property
    def config(self) -> dict:
        return self.db.get_settings().get("tts", {}) or {}

    def enabled(self) -> bool:
        return bool(self.config.get("enabled"))

    def allowed(self, ctx: dict) -> bool:
        cfg = self.config
        if not cfg.get("enabled"):
            return False
        qq = str(ctx.get("sender") or "")
        if ctx.get("private"):
            ops = [str(x) for x in (self.db.get_settings()["bot"].get("ops") or [])]
            owner = str(self.db.get_settings()["bot"].get("owner_qq") or "")
            return bool(qq) and (qq == owner or qq in ops)
        groups = [str(x) for x in (cfg.get("groups") or [])]
        group = str(ctx.get("group_id") or "")
        return not groups or group in groups

    def clean(self, text: str) -> str:
        text = " ".join(str(text or "").split())
        limit = int(self.config.get("max_chars") or 20)
        return text[:limit]

    async def health(self) -> dict:
        url = str(self.config.get("http_url") or "http://127.0.0.1:9880").rstrip("/") + "/health"
        try:
            timeout = aiohttp.ClientTimeout(total=3)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return {"online": bool(data.get("ready")), **data}
        except Exception as exc:
            return {"online": False, "error": str(exc)}
        return {"online": False}

    async def _synthesize_http(self, text: str, lang: str, out: Path) -> bool:
        base_url = str(self.config.get("http_url") or "http://127.0.0.1:9880").rstrip("/")
        if not base_url:
            return False
        payload = {
            "model": "kzj-v2Pro",
            "input": text,
            "voice": lang or "ja",
            "response_format": "wav",
            "speed": 1.0,
        }
        started = time.time()
        try:
            timeout = aiohttp.ClientTimeout(total=float(self.config.get("timeout_seconds") or 45))
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(f"{base_url}/v1/audio/speech", json=payload) as resp:
                    if resp.status != 200:
                        logger.warning("http tts status=%s", resp.status)
                        return False
                    blob = await resp.read()
                    if len(blob) < 1024:
                        return False
                    out.write_bytes(blob)
                    logger.info("http tts ok %.2fs -> %s (%s bytes)", time.time() - started, out.name, len(blob))
                    return True
        except Exception as exc:
            logger.debug("http tts unavailable (%s), trying CLI fallback", exc)
            return False

    async def synthesize(self, text: str, lang: str = "") -> Path | None:
        cfg = self.config
        text = self.clean(text)
        if not text:
            return None
        base = Path(str(cfg.get("home") or r"D:\AstrBot_TTS"))
        out_dir = Path(str(cfg.get("out_dir") or base / "out" / "kanade"))
        out_dir.mkdir(parents=True, exist_ok=True)
        out = out_dir / f"say_{int(time.time())}_{uuid.uuid4().hex[:6]}.wav"
        eff_lang = str(lang or cfg.get("text_lang") or "ja")

        # Fast path: resident low-VRAM HTTP server (127.0.0.1:9880)
        if await self._synthesize_http(text, eff_lang, out):
            return out

        # Fallback: subprocess CLI script
        script = Path(str(cfg.get("script") or base / "say_kzj.py"))
        python = Path(str(cfg.get("python") or base / "venv" / "Scripts" / "python.exe"))
        if not script.exists():
            raise RuntimeError(f"语音服务未响应且脚本不存在：{script}")
        exe = str(python if python.exists() else Path("python"))
        args = [
            exe, str(script),
            "--text", text,
            "--lang", eff_lang,
            "--out", str(out),
        ]
        timeout = float(cfg.get("timeout_seconds") or 180)
        started = time.time()
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                cwd=str(base),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning("tts timeout after %.0fs", timeout)
            return None
        log = (stdout or b"").decode("utf-8", "replace")
        if not out.exists() or out.stat().st_size < 1024:
            logger.warning("tts produced no audio (exit=%s): %s", proc.returncode, log[-500:])
            return None
        logger.info("cli tts ok %.1fs -> %s (%s bytes)", time.time() - started, out.name, out.stat().st_size)
        return out

    def prune(self, keep: int = 200) -> None:
        cfg = self.config
        out_dir = Path(str(cfg.get("out_dir") or r"D:\AstrBot_TTS\out\kanade"))
        if not out_dir.exists():
            return
        files = sorted(out_dir.glob("say_*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
        for item in files[keep:]:
            try:
                item.unlink()
            except OSError:
                pass
