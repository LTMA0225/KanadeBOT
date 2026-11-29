from __future__ import annotations

import math
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

_ASSETS = Path(__file__).resolve().parent / "assets"
_BG = _ASSETS / "bg_kanade.jpg"
_FONT_PLAY = _ASSETS / "ZCOOLKuaiLe-Regular.ttf"
_FONT_FALLBACK = r"C:\Windows\Fonts\msyh.ttc"
_FONT_FALLBACK_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"

WIDTH, HEIGHT = 1600, 900
INK = (24, 20, 30, 255)
INK_SOFT = (58, 54, 66, 230)
WHITE = (250, 249, 252, 255)
PINK = (238, 138, 182, 255)
CYAN = (112, 214, 232, 255)
MUTED = (218, 220, 230, 210)
SOFT = (234, 233, 239, 235)

try:
    from fontTools.ttLib import TTFont

    _CMAP = set(TTFont(str(_FONT_PLAY), fontNumber=0).getBestCmap().keys())
except Exception:
    _CMAP = None


def _fallback_font(size: int):
    try:
        return ImageFont.truetype(_FONT_FALLBACK_BOLD, size=size, index=0)
    except Exception:
        try:
            return ImageFont.truetype(_FONT_FALLBACK, size=size, index=0)
        except Exception:
            return ImageFont.load_default()


def _font_for(text: str, size: int):
    if _CMAP is not None and all((ord(ch) in _CMAP) or ch in " \u3000·・-—_/()（）" for ch in str(text)):
        try:
            return ImageFont.truetype(str(_FONT_PLAY), size=size)
        except Exception:
            pass
    return _fallback_font(size)


def _minutes(entered_ms: int) -> str:
    if not entered_ms:
        return "--"
    delta = max(0, int(time.time() * 1000) - int(entered_ms))
    return str(max(0, math.ceil(delta / 60000)))


def _shade(mask: Image.Image, base: Image.Image) -> Image.Image:
    black = Image.new("RGBA", base.size, (5, 6, 11, 255))
    return Image.composite(black, base, mask)


def _background() -> Image.Image:
    try:
        src = Image.open(_BG).convert("RGB")
        base = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.LANCZOS, centering=(0.42, 0.45)).convert("RGBA")
    except Exception:
        base = Image.new("RGBA", (WIDTH, HEIGHT), (12, 18, 30, 255))
    left = Image.new("L", (WIDTH, 1))
    for x in range(WIDTH):
        t = x / (WIDTH - 1)
        left.putpixel((x, 0), int(160 * max(0.0, 1 - t / 0.55)))
    left = left.resize((WIDTH, HEIGHT))
    top = Image.new("L", (1, HEIGHT))
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        top.putpixel((0, y), int(130 * max(0.0, 1 - t / 0.34)))
    top = top.resize((WIDTH, HEIGHT))
    bottom = Image.new("L", (1, HEIGHT))
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        bottom.putpixel((0, y), int(120 * max(0.0, (t - 0.62) / 0.38)))
    bottom = bottom.resize((WIDTH, HEIGHT))
    mask = ImageChops.lighter(ImageChops.lighter(left, top), bottom)
    return _shade(mask, base)


def _acrylic(base: Image.Image, box: tuple[int, int, int, int], radius: int = 22) -> None:
    x0, y0, x1, y1 = box
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([x0 + 6, y0 + 10, x1 + 6, y1 + 10], radius=radius, fill=(0, 0, 0, 78))
    crop = base.crop(box).filter(ImageFilter.GaussianBlur(16))
    tint = Image.new("RGBA", crop.size, (14, 16, 22, 126))
    glass = Image.alpha_composite(crop, tint)
    mask = Image.new("L", crop.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, crop.size[0] - 1, crop.size[1] - 1], radius=radius, fill=255)
    base.paste(glass, (x0, y0), mask)
    d.rounded_rectangle(box, radius=radius, outline=(255, 255, 255, 172), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], radius=max(4, radius - 3), outline=(255, 255, 255, 50), width=1)
    d.rounded_rectangle([x0 + 9, y0 + 16, x0 + 12, y1 - 16], radius=2, fill=PINK)


def _text(d: ImageDraw.ImageDraw, xy, text: str, size: int, fill, anchor="la", shadow=True):
    font = _font_for(text, size)
    if shadow:
        d.text((xy[0] + 2, xy[1] + 3), text, font=font, fill=(0, 0, 0, 120), anchor=anchor)
    d.text(xy, text, font=font, fill=fill, anchor=anchor)


def render_present_card(users: list[dict], output: Path, prefix: str = "【Kanade】") -> Path:
    img = _background()
    d = ImageDraw.Draw(img)

    players = [u for u in users if str(u.get("role")) == "player"]
    staff = [u for u in users if str(u.get("role")) in ("staff", "admin")]
    staff.sort(key=lambda u: 0 if u.get("role") == "admin" else 1)

    now = datetime.now()
    _text(d, (66, 52), "音游窝 · WHOSIN", 24, PINK)
    _text(d, (62, 88), "在店", 78, WHITE)
    _text(d, (68, 186), "KANADE CORE / PRESENT", 15, CYAN)
    _text(d, (68, 212), f"{now:%Y-%m-%d   %H:%M}", 21, MUTED)
    _text(d, (68, 248), "在店玩家", 23, WHITE)
    _text(d, (68 + 96, 244), str(len(players)), 29, PINK)

    x0, x1 = 600, 1540
    cols = 1
    gap, pad = 8, 8
    height = 78
    column_w = x1 - x0
    name_size = 32
    name_cap = 14
    y = 286
    if not players:
        _acrylic(img, (x0, y, x1, y + 120), 24)
        _text(d, ((x0 + x1) // 2, y + 42), "店内暂时没有玩家", 40, WHITE, "mm")
        _text(d, ((x0 + x1) // 2, y + 84), "快来吧唧！", 23, MUTED, "mm")
        y += 146
    else:
        for idx, user in enumerate(players[:6]):
            row, col = divmod(idx, cols)
            bx0 = x0 + col * (column_w + gap)
            by0 = y + row * (height + pad)
            bx1 = bx0 + column_w
            box = (bx0, by0, bx1, by0 + height)
            _acrylic(img, box, 22)
            d.ellipse([bx0 + 18, by0 + 29, bx0 + 54, by0 + 65], fill=(255, 255, 255, 26), outline=PINK, width=2)
            _text(d, (bx0 + 36, by0 + 47), str(idx + 1), 19, PINK, "mm")
            name = str(user.get("name") or "群友")[:name_cap]
            _text(d, (bx0 + 70, by0 + 11), name, name_size, WHITE)
            _text(d, (bx0 + 70, by0 + 52), f"已游玩 {_minutes(int(user.get('entered_ms') or 0))} 分钟", 20, (240, 239, 245, 240))
            role = str(user.get("role") or "")
            if role in ("staff", "admin"):
                label = "ADMIN" if role == "admin" else "STAFF"
                _text(d, (box[2] - 18, by0 + 26), label, 14, CYAN, "ra")
        if len(players) > 6:
            rows = (min(len(players), 6) + cols - 1) // cols
            _text(d, (x0, y + rows * (height + pad) + 4), f"另有 {len(players) - 6} 位玩家未展示", 19, MUTED)

    if staff:
        box = (66, 690, 556, 780)
        _acrylic(img, box, 20)
        _text(d, (88, 704), "STAFF / 管理", 17, CYAN)
        names = "、".join(str(u.get("name") or "群友")[:8] for u in staff[:4])
        _text(d, (88, 734), names, 23, WHITE)

    d.line([(68, 828), (WIDTH - 68, 828)], fill=(255, 255, 255, 70), width=1)
    _text(d, (68, 840), f"{prefix}  数据来自会馆 Bot API · 本机生成", 16, MUTED, shadow=False)

    output.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output, "PNG", optimize=True)
    files = sorted(output.parent.glob("present_*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[30:]:
        try:
            old.unlink()
        except OSError:
            pass
    return output
