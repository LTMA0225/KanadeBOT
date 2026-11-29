from __future__ import annotations

import base64
import binascii
import imghdr
import logging
import os
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

logger = logging.getLogger("kanade.vision")

MAX_IMAGE_BYTES = 8 * 1024 * 1024


def _mime_of(data: bytes) -> str:
    kind = imghdr.what(None, data)
    if kind in ("jpeg", "png", "gif", "bmp", "webp"):
        return f"image/{'jpeg' if kind == 'jpeg' else kind}"
    return "image/jpeg"


def decode_source(source: str) -> bytes | None:
    """Decode ``base64://`` payloads coming straight from OneBot."""
    text = str(source or "").strip()
    if not text.startswith("base64://"):
        return None
    try:
        return base64.b64decode(text[len("base64://"):])
    except (binascii.Error, ValueError):
        return None


async def fetch_image(item: dict) -> tuple[bytes, str] | None:
    """Return ``(bytes, mime)`` for an OneBot image segment, or ``None``."""
    import aiohttp

    data = item.get("data") if isinstance(item, dict) else None
    if not isinstance(data, dict):
        data = item or {}
    for key in ("base64",):
        raw = str(data.get(key) or "")
        if raw:
            try:
                blob = base64.b64decode(raw)
            except (binascii.Error, ValueError):
                blob = b""
            if blob:
                return blob, _mime_of(blob)
    for key in ("file", "url", "path"):
        source = str(data.get(key) or "").strip()
        if not source:
            continue
        decoded = decode_source(source)
        if decoded:
            return decoded, _mime_of(decoded)
        # Local file paths (NapCat fallback when rkey is unavailable) or file:// URIs.
        local: Path | None = None
        if source.startswith("file://"):
            try:
                raw_path = unquote(urlparse(source).path)
                if os.name == "nt" and raw_path.startswith("/"):
                    raw_path = raw_path[1:]
                local = Path(raw_path)
            except Exception:
                local = None
        elif os.path.isabs(source) or (len(source) > 2 and source[1] == ":"):
            local = Path(source)
        if local is not None:
            try:
                if local.is_file():
                    blob = local.read_bytes()
                    if blob and len(blob) <= MAX_IMAGE_BYTES:
                        return blob, _mime_of(blob)
            except OSError:
                pass
        if source.startswith(("http://", "https://")):
            try:
                timeout = aiohttp.ClientTimeout(total=20)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(source) as resp:
                        if resp.status != 200:
                            continue
                        blob = await resp.read()
                if blob and len(blob) <= MAX_IMAGE_BYTES:
                    return blob, _mime_of(blob)
            except Exception as exc:
                logger.info("download image failed: %s", exc)
    return None


def to_data_url(blob: bytes, mime: str = "") -> str:
    return f"data:{mime or _mime_of(blob)};base64," + base64.b64encode(blob).decode("ascii")


def build_parts(text: str, images: list[dict[str, Any]]) -> list[dict]:
    """Build OpenAI-compatible multimodal content parts."""
    parts: list[dict] = []
    if text:
        parts.append({"type": "text", "text": text})
    for item in images:
        parts.append({"type": "image_url", "image_url": {"url": item["data_url"]}})
    return parts
