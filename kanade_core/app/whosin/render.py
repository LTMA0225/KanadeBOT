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

# 统一 UI 主题：宵崎奏 · 晨光音盒浅色（Kanade Gentle Tone Light）
WIDTH, HEIGHT = 1600, 900
INK = (27, 40, 54, 255)
INK_SOFT = (54, 73, 92, 245)
MUTED = (86, 108, 128, 240)
ACCENT = (78, 121, 167, 255)
TEAL = (46, 139, 153, 255)
ROSE = (200, 109, 142, 255)
WHITE = (255, 255, 255, 255)
MIST = (244, 248, 251, 255)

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


def _veil(mask: Image.Image, base: Image.Image) -> Image.Image:
    mist = Image.new("RGBA", base.size, MIST)
    return Image.composite(mist, base, mask)


def _background() -> Image.Image:
    try:
        with Image.open(_BG) as raw:
            src = raw.convert("RGB")
        # 让宵崎奏与音盒完整呈现在右侧视觉焦点，左侧作为清新明亮的留白卡片区
        base = ImageOps.fit(src, (WIDTH, HEIGHT), method=Image.LANCZOS, centering=(0.24, 0.28)).convert("RGBA")
    except Exception:
        base = Image.new("RGBA", (WIDTH, HEIGHT), MIST)

    left = Image.new("L", (WIDTH, 1))
    for x in range(WIDTH):
        t = x / (WIDTH - 1)
        left.putpixel((x, 0), int(168 * max(0.0, 1 - t / 0.62)))
    left = left.resize((WIDTH, HEIGHT))

    bottom = Image.new("L", (1, HEIGHT))
    for y in range(HEIGHT):
        t = y / (HEIGHT - 1)
        bottom.putpixel((0, y), int(130 * max(0.0, (t - 0.78) / 0.22)))
    bottom = bottom.resize((WIDTH, HEIGHT))

    mask = ImageChops.lighter(left, bottom)
    return _veil(mask, base)


def _acrylic(base: Image.Image, box: tuple[int, int, int, int], radius: int = 20, bar_color=ACCENT) -> None:
    x0, y0, x1, y1 = box
    # 1. 真正的羽化半透明阴影（通过独立 RGBA 图层合成，避免 ImageDraw 覆盖通道）
    pad = 26
    sx0, sy0 = max(0, x0 - pad), max(0, y0 - pad)
    sx1, sy1 = min(base.width, x1 + pad), min(base.height, y1 + pad)
    shadow_layer = Image.new("RGBA", (sx1 - sx0, sy1 - sy0), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    sd.rounded_rectangle(
        [x0 - sx0 + 2, y0 - sy0 + 7, x1 - sx0 + 2, y1 - sy0 + 7],
        radius=radius,
        fill=(32, 58, 82, 42),
    )
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(10))
    bg_region = base.crop((sx0, sy0, sx1, sy1))
    base.paste(Image.alpha_composite(bg_region, shadow_layer), (sx0, sy0))

    # 2. 毛玻璃卡片填充（高斯模糊 + 珠光纯白叠层）
    crop = base.crop(box).filter(ImageFilter.GaussianBlur(16))
    tint = Image.new("RGBA", crop.size, (255, 255, 255, 214))
    glass = Image.alpha_composite(crop, tint)

    # 3. 细腻半透明描边与内高光（使用 RGBA overlay 正常 alpha 混合）
    overlay = Image.new("RGBA", crop.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    w, h = crop.size
    od.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, outline=(84, 126, 158, 92), width=2)
    od.rounded_rectangle([2, 2, w - 3, h - 3], radius=max(4, radius - 2), outline=(255, 255, 255, 225), width=1)
    od.rounded_rectangle([12, 16, 17, h - 16], radius=3, fill=bar_color)
    glass = Image.alpha_composite(glass, overlay)

    mask = Image.new("L", crop.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    base.paste(glass, (x0, y0), mask)


def _draw_circle_badge(base: Image.Image, cx: int, cy: int, r: int, label: str, fill_rgba, stroke_rgba, text_rgba, font_size: int = 17):
    overlay = Image.new("RGBA", (r * 2 + 4, r * 2 + 4), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse([2, 2, r * 2 + 2, r * 2 + 2], fill=fill_rgba, outline=stroke_rgba, width=2)
    font = _font_for(label, font_size)
    od.text((r + 2, r + 2), label, font=font, fill=text_rgba, anchor="mm")
    box = (cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2)
    region = base.crop(box)
    base.paste(Image.alpha_composite(region, overlay), (box[0], box[1]))


def _text(base: Image.Image, xy, text: str, size: int, fill, anchor="la", halo=False):
    d = ImageDraw.Draw(base, "RGBA")
    font = _font_for(text, size)
    if halo:
        d.text((xy[0], xy[1] + 1), text, font=font, fill=(255, 255, 255, 200), anchor=anchor)
    d.text(xy, text, font=font, fill=fill, anchor=anchor)


def render_present_card(users: list[dict], output: Path, prefix: str = "【Kanade】") -> Path:
    img = _background()

    players = [u for u in users if str(u.get("role")) == "player"]
    staff = [u for u in users if str(u.get("role")) in ("staff", "admin")]
    staff.sort(key=lambda u: 0 if u.get("role") == "admin" else 1)

    now = datetime.now()
    # 左侧信息主栏（x=48..856），完整保留右侧（x=880..1550）展示宵崎奏与晨光音盒
    col_x0, col_x1 = 48, 846

    # 顶部主标题卡片
    _acrylic(img, (col_x0, 42, col_x1, 206), 24, bar_color=TEAL)
    _text(img, (col_x0 + 34, 62), "音游窝 · 宵崎奏浅色一览", 19, TEAL)
    _text(img, (col_x0 + 32, 92), "在店一览", 52, INK)
    _text(img, (col_x0 + 36, 162), f"KANADE CORE / GENTLE TONE   ·   {now:%Y-%m-%d  %H:%M}", 16, MUTED)

    # 右侧在店人数统计徽章（内嵌在标题卡片右侧）
    _draw_circle_badge(
        img,
        col_x1 - 74,
        124,
        42,
        str(len(players)),
        fill_rgba=(46, 139, 153, 28),
        stroke_rgba=(46, 139, 153, 150),
        text_rgba=TEAL,
        font_size=30,
    )
    _text(img, (col_x1 - 134, 102), "在店玩家", 16, MUTED, anchor="ra")
    _text(img, (col_x1 - 134, 128), "PLAYERS", 14, ACCENT, anchor="ra")

    # 玩家列表（单列 / 双列自适应，始终保持在左半画幅，绝不遮挡奏宝正脸）
    list_y = 228
    if not players:
        _acrylic(img, (col_x0, list_y, col_x1, list_y + 132), 22, bar_color=ROSE)
        _text(img, ((col_x0 + col_x1) // 2, list_y + 46), "店内暂时没有玩家", 34, INK, "mm")
        _text(img, ((col_x0 + col_x1) // 2, list_y + 92), "欢迎过来一起打音游", 20, ACCENT, "mm")
    else:
        shown = players[:8]
        cols = 2 if len(shown) > 4 else 1
        gap_x, gap_y = 14, 12
        row_h = 84 if cols == 1 else 96
        card_w = (col_x1 - col_x0 - gap_x * (cols - 1)) // cols
        name_cap = 14 if cols == 1 else 9
        name_size = 28 if cols == 1 else 25
        for idx, user in enumerate(shown):
            row, col = divmod(idx, cols)
            bx0 = col_x0 + col * (card_w + gap_x)
            by0 = list_y + row * (row_h + gap_y)
            bx1 = bx0 + card_w
            by1 = by0 + row_h
            _acrylic(img, (bx0, by0, bx1, by1), 18, bar_color=ACCENT)
            _draw_circle_badge(
                img,
                bx0 + 48,
                (by0 + by1) // 2,
                19,
                str(idx + 1),
                fill_rgba=(78, 121, 167, 26),
                stroke_rgba=(78, 121, 167, 130),
                text_rgba=ACCENT,
            )
            name = str(user.get("name") or "群友")[:name_cap]
            _text(img, (bx0 + 80, by0 + 16), name, name_size, INK)
            _text(img, (bx0 + 80, by0 + 52), f"已游玩 {_minutes(int(user.get('entered_ms') or 0))} 分钟", 17, MUTED)
        if len(players) > len(shown):
            rows = (len(shown) + cols - 1) // cols
            _text(img, (col_x0 + 10, list_y + rows * (row_h + gap_y) + 4), f"另有 {len(players) - len(shown)} 位玩家在店中", 17, INK_SOFT, halo=True)

    # 左下角 Staff 卡片
    if staff:
        _acrylic(img, (col_x0, 718, col_x1, 804), 20, bar_color=ROSE)
        _text(img, (col_x0 + 34, 732), "STAFF / 管理在店", 16, ROSE)
        names = "、".join(str(u.get("name") or "群友")[:10] for u in staff[:5])
        _text(img, (col_x0 + 34, 758), names, 22, INK)

    # 右下角精致署名胶囊（不遮挡主体）
    _acrylic(img, (1126, 742, 1552, 804), 20, bar_color=TEAL)
    _text(img, (1158, 760), "25時、ナイトコードで。", 15, ACCENT)
    _text(img, (1158, 780), "優しい音色の記憶 · Yoisaki Kanade", 13, MUTED)

    # 底部细分隔线与脚标
    d = ImageDraw.Draw(img, "RGBA")
    d.line([(48, 836), (WIDTH - 48, 836)], fill=(78, 121, 167, 85), width=1)
    _text(img, (48, 850), f"{prefix}  数据来自会馆 Bot API · 宵崎奏浅色统一 UI", 16, INK_SOFT, halo=True)
    _text(img, (WIDTH - 48, 850), "dcstream.top  ·  Kanade Core", 16, ACCENT, anchor="ra", halo=True)

    output.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output, "PNG", optimize=True)
    files = sorted(output.parent.glob("present_*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[30:]:
        try:
            old.unlink()
        except OSError:
            pass
    return output
