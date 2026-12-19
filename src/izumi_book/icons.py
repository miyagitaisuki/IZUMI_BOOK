"""Generate & serve 14 Google Gradient pedagogy icons for IZUMI BOOK.

All icons are procedurally drawn with Pillow (pure Python, zero external copyrighted
assets, public-repo safe) using the Style v2 Google Gradient palette from ``design.py``.
Each icon is rendered at 4x supersampling (256x256) and downscaled with LANCZOS to 96x96
RGBA PNG so edges stay crisp at 300 DPI when placed inline at ~3.8-4.2 mm in DOCX.
"""
from __future__ import annotations

import io
import math
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from .design import ICON_GRADIENTS

ICON_DIR = Path(__file__).resolve().parent / "icons_png"
_SS = 256      # supersampled drawing canvas
_OUT = 96      # final crisp PNG size (24pt @ 288dpi -> ~4mm inline)

ICON_META: dict[str, tuple[str, str]] = {
    "listen":    ("Tập nghe",          "gemini"),
    "speak":     ("Tập nói",           "dialogue"),
    "read":      ("Tập đọc",           "teal"),
    "write":     ("Tập viết",          "vocab"),
    "dialogue":  ("Hội thoại",         "dialogue"),
    "vocab":     ("Từ vựng",           "vocab"),
    "grammar":   ("Ngữ pháp",          "grammar"),
    "kanji":     ("Kanji",             "purple"),
    "culture":   ("Văn hóa",           "pink"),
    "alert":     ("Chú ý",             "alert"),
    "important": ("Quan trọng",        "preview"),
    "tip":       ("Mẹo / Ghi chú",     "dialogue"),
    "practice":  ("Luyện tập",         "vocab"),
    "goal":      ("Mục tiêu",          "gemini"),
}


def _hex_rgb(code: str) -> tuple[int, int, int]:
    c = code.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _lerp_rgb(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        round(c1[0] + (c2[0] - c1[0]) * t),
        round(c1[1] + (c2[1] - c1[1]) * t),
        round(c1[2] + (c2[2] - c1[2]) * t),
    )


def _gradient_canvas(top_hex: str, bot_hex: str, alpha: int = 255) -> Image.Image:
    """Create a smooth diagonal (top-left -> bottom-right) gradient RGBA image."""
    c1, c2 = _hex_rgb(top_hex), _hex_rgb(bot_hex)
    img = Image.new("RGBA", (_SS, _SS))
    px = img.load()
    denom = float(2 * (_SS - 1))
    for y in range(_SS):
        for x in range(_SS):
            t = (x * 0.55 + y * 1.45) / denom
            r, g, b = _lerp_rgb(c1, c2, t)
            px[x, y] = (r, g, b, alpha)
    return img


def _soft_tint(hex_code: str, mix_white: float = 0.62) -> str:
    r, g, b = _lerp_rgb(_hex_rgb(hex_code), (255, 255, 255), mix_white)
    return f"{r:02X}{g:02X}{b:02X}"


def _paint_mask(mask_fn: Callable[[ImageDraw.ImageDraw], None], top_hex: str, bot_hex: str, alpha: int = 255) -> Image.Image:
    mask = Image.new("L", (_SS, _SS), 0)
    mask_fn(ImageDraw.Draw(mask))
    grad = _gradient_canvas(top_hex, bot_hex, alpha=alpha)
    a = grad.getchannel("A")
    grad.putalpha(ImageChops.multiply(a, mask))
    return grad


def _layer(base: Image.Image, mask_fn: Callable[[ImageDraw.ImageDraw], None], top_hex: str, bot_hex: str, alpha: int = 255) -> None:
    base.alpha_composite(_paint_mask(mask_fn, top_hex, bot_hex, alpha=alpha))


def _draw_listen(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.45)
    # Soft headband arch
    _layer(img, lambda d: d.arc((38, 36, 218, 214), start=180, end=360, fill=255, width=26), soft, top)
    # Ear cups (duotone gradient)
    _layer(img, lambda d: (
        d.rounded_rectangle((32, 120, 86, 214), radius=24, fill=255),
        d.rounded_rectangle((170, 120, 224, 214), radius=24, fill=255),
    ), top, bot)
    # Inner soft pads
    _layer(img, lambda d: (
        d.rounded_rectangle((70, 134, 94, 200), radius=12, fill=255),
        d.rounded_rectangle((162, 134, 186, 200), radius=12, fill=255),
    ), soft, top, alpha=210)
    return img


def _draw_speak(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.5)
    # Stand arc & stem (soft)
    _layer(img, lambda d: (
        d.arc((58, 72, 198, 194), start=0, end=180, fill=255, width=20),
        d.rounded_rectangle((118, 184, 138, 222), radius=10, fill=255),
        d.rounded_rectangle((84, 212, 172, 232), radius=10, fill=255),
    ), soft, top)
    # Capsule body
    _layer(img, lambda d: d.rounded_rectangle((88, 28, 168, 164), radius=40, fill=255), top, bot)
    # Soft white grille slits
    g = ImageDraw.Draw(img)
    for y in (70, 96, 122):
        g.rounded_rectangle((106, y, 150, y + 10), radius=5, fill=(255, 255, 255, 195))
    return img


def _draw_read(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.5)
    # Left page (darker accent)
    _layer(img, lambda d: d.polygon([(30, 62), (124, 80), (124, 214), (30, 196)], fill=255), top, bot)
    # Right page (softer tint)
    _layer(img, lambda d: d.polygon([(132, 80), (226, 62), (226, 196), (132, 214)], fill=255), soft, top)
    # Rounded spine base
    _layer(img, lambda d: d.rounded_rectangle((116, 76, 140, 218), radius=12, fill=255), top, bot)
    # Text hint bars
    g = ImageDraw.Draw(img)
    for i in range(3):
        y = 108 + i * 24
        g.rounded_rectangle((48, y, 104, y + 9), radius=4, fill=(255, 255, 255, 200))
        g.rounded_rectangle((152, y, 208, y + 9), radius=4, fill=(255, 255, 255, 220))
    return img


def _draw_write(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.52)
    # Writing line underline
    _layer(img, lambda d: d.rounded_rectangle((36, 206, 220, 228), radius=11, fill=255), soft, top)
    # Pencil body polygon
    _layer(img, lambda d: d.polygon([(72, 166), (176, 62), (212, 98), (108, 202)], fill=255), top, bot)
    # Eraser cap
    _layer(img, lambda d: d.polygon([(180, 58), (202, 36), (238, 72), (216, 94)], fill=255), soft, top)
    # Tip cone
    _layer(img, lambda d: d.polygon([(52, 204), (72, 166), (108, 202)], fill=255), bot, bot)
    return img


def _draw_dialogue(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.48)
    # Back bubble (top-right, softer)
    _layer(img, lambda d: (
        d.rounded_rectangle((96, 36, 228, 134), radius=34, fill=255),
        d.polygon([(184, 128), (216, 128), (222, 158)], fill=255),
    ), soft, top)
    # Front bubble (bottom-left, vibrant)
    _layer(img, lambda d: (
        d.rounded_rectangle((28, 86, 182, 194), radius=38, fill=255),
        d.polygon([(52, 188), (88, 188), (44, 226)], fill=255),
    ), top, bot)
    # Three soft dots inside front bubble
    g = ImageDraw.Draw(img)
    for cx in (72, 105, 138):
        g.ellipse((cx - 10, 130, cx + 10, 150), fill=(255, 255, 255, 225))
    return img


def _draw_vocab(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.5)
    # Back card
    _layer(img, lambda d: d.rounded_rectangle((56, 30, 222, 188), radius=30, fill=255), soft, top)
    # Front card
    _layer(img, lambda d: d.rounded_rectangle((34, 62, 198, 222), radius=30, fill=255), top, bot)
    # Lines on front card
    g = ImageDraw.Draw(img)
    g.rounded_rectangle((62, 102, 148, 122), radius=10, fill=(255, 255, 255, 230))
    g.rounded_rectangle((62, 140, 170, 156), radius=8, fill=(255, 255, 255, 195))
    g.rounded_rectangle((62, 172, 136, 188), radius=8, fill=(255, 255, 255, 170))
    return img


def _draw_grammar(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.45)
    # 3 layered rounded structure blocks
    _layer(img, lambda d: d.rounded_rectangle((34, 42, 222, 88), radius=20, fill=255), soft, top)
    _layer(img, lambda d: d.rounded_rectangle((34, 104, 168, 150), radius=20, fill=255), top, bot)
    _layer(img, lambda d: d.rounded_rectangle((182, 104, 222, 150), radius=20, fill=255), soft, top)
    _layer(img, lambda d: d.rounded_rectangle((64, 166, 222, 212), radius=20, fill=255), top, bot)
    return img


def _draw_kanji(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.62)
    # Rounded square frame (soft background)
    _layer(img, lambda d: d.rounded_rectangle((34, 34, 222, 222), radius=38, fill=255), soft, top)
    # Outer border ring (stronger gradient)
    _layer(img, lambda d: d.rounded_rectangle((34, 34, 222, 222), radius=38, outline=255, width=18), top, bot)
    # Crosshair guide lines (white dashed feel)
    g = ImageDraw.Draw(img)
    for y in range(62, 194, 24):
        g.rounded_rectangle((124, y, 132, y + 12), radius=4, fill=(255, 255, 255, 200))
    for x in range(62, 194, 24):
        g.rounded_rectangle((x, 124, x + 12, 132), radius=4, fill=(255, 255, 255, 200))
    # Stylized kanji stroke "文" hint
    _layer(img, lambda d: (
        d.rounded_rectangle((116, 62, 140, 88), radius=8, fill=255),
        d.rounded_rectangle((70, 92, 186, 112), radius=10, fill=255),
        d.line([(88, 120), (170, 188)], fill=255, width=18),
        d.line([(168, 120), (86, 188)], fill=255, width=18),
    ), top, bot)
    return img


def _draw_culture(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.45)
    # Columns
    _layer(img, lambda d: (
        d.rounded_rectangle((62, 92, 92, 222), radius=10, fill=255),
        d.rounded_rectangle((164, 92, 194, 222), radius=10, fill=255),
    ), top, bot)
    # Lower crossbeam
    _layer(img, lambda d: d.rounded_rectangle((42, 108, 214, 134), radius=12, fill=255), soft, top)
    # Top curved kasagi beam
    _layer(img, lambda d: d.rounded_rectangle((28, 52, 228, 86), radius=16, fill=255), top, bot)
    # Center tablet
    _layer(img, lambda d: d.rounded_rectangle((116, 80, 140, 114), radius=6, fill=255), bot, bot)
    return img


def _draw_alert(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    # Smooth rounded warning triangle (circles at corners prevent apex notch)
    _layer(img, lambda d: (
        d.polygon([(128, 36), (222, 200), (34, 200)], fill=255),
        d.line([(128, 36), (222, 200), (34, 200), (128, 36)], fill=255, width=28),
        d.ellipse((114, 22, 142, 50), fill=255),
        d.ellipse((208, 186, 236, 214), fill=255),
        d.ellipse((20, 186, 48, 214), fill=255),
    ), top, bot)
    g = ImageDraw.Draw(img)
    g.rounded_rectangle((115, 86, 141, 152), radius=13, fill=(255, 255, 255, 240))
    g.ellipse((114, 166, 142, 194), fill=(255, 255, 255, 240))
    return img


def _draw_important(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    # Smooth 5-point star with rounded tips (no inner miter notch)
    cx, cy, r_out, r_in = 128, 132, 92, 46
    pts: list[tuple[float, float]] = []
    tips: list[tuple[float, float]] = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = r_out if i % 2 == 0 else r_in
        pt = (cx + r * math.cos(ang), cy + r * math.sin(ang))
        pts.append(pt)
        if i % 2 == 0:
            tips.append(pt)
    _layer(img, lambda d: (
        d.polygon(pts, fill=255),
        d.ellipse((cx - r_in - 4, cy - r_in - 4, cx + r_in + 4, cy + r_in + 4), fill=255),
        d.line([*pts, pts[0]], fill=255, width=18),
        *[d.ellipse((px - 10, py - 10, px + 10, py + 10), fill=255) for px, py in tips],
    ), top, bot)
    # Soft inner sparkle
    soft = _soft_tint(top, 0.72)
    _layer(img, lambda d: d.ellipse((106, 110, 150, 154), fill=255), soft, soft, alpha=135)
    return img


def _draw_tip(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.5)
    # Bulb dome
    _layer(img, lambda d: (
        d.ellipse((58, 30, 198, 170), fill=255),
        d.rounded_rectangle((88, 132, 168, 184), radius=20, fill=255),
    ), top, bot)
    # Base screw rings (soft)
    _layer(img, lambda d: (
        d.rounded_rectangle((90, 192, 166, 210), radius=9, fill=255),
        d.rounded_rectangle((100, 216, 156, 232), radius=8, fill=255),
    ), soft, top)
    # Inner glow highlight
    g = ImageDraw.Draw(img)
    g.ellipse((94, 62, 162, 128), fill=(255, 255, 255, 115))
    return img


def _draw_practice(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.45)
    # Clipboard body
    _layer(img, lambda d: d.rounded_rectangle((46, 52, 210, 224), radius=28, fill=255), top, bot)
    # Top clip
    _layer(img, lambda d: d.rounded_rectangle((88, 28, 168, 70), radius=16, fill=255), soft, top)
    # Checkmark + bars in white
    g = ImageDraw.Draw(img)
    g.line([(78, 138), (112, 172), (176, 106)], fill=(255, 255, 255, 240), width=22, joint="curve")
    return img


def _draw_goal(top: str, bot: str) -> Image.Image:
    img = Image.new("RGBA", (_SS, _SS), (0, 0, 0, 0))
    soft = _soft_tint(top, 0.55)
    _layer(img, lambda d: d.ellipse((28, 28, 228, 228), fill=255), soft, top)
    _layer(img, lambda d: d.ellipse((62, 62, 194, 194), fill=255), "FFFFFF", "FFFFFF")
    _layer(img, lambda d: d.ellipse((74, 74, 182, 182), fill=255), top, bot)
    _layer(img, lambda d: d.ellipse((106, 106, 150, 150), fill=255), "FFFFFF", "FFFFFF")
    return img


_DRAWERS: dict[str, Callable[[str, str], Image.Image]] = {
    "listen":    _draw_listen,
    "speak":     _draw_speak,
    "read":      _draw_read,
    "write":     _draw_write,
    "dialogue":  _draw_dialogue,
    "vocab":     _draw_vocab,
    "grammar":   _draw_grammar,
    "kanji":     _draw_kanji,
    "culture":   _draw_culture,
    "alert":     _draw_alert,
    "important": _draw_important,
    "tip":       _draw_tip,
    "practice":  _draw_practice,
    "goal":      _draw_goal,
}


def list_icons() -> list[str]:
    return list(ICON_META.keys())


def render_icon(name: str) -> Image.Image:
    if name not in _DRAWERS:
        raise ValueError(f"Unknown icon '{name}'. Valid icons: {', '.join(ICON_META)}")
    _, grad_key = ICON_META[name]
    top, bot = ICON_GRADIENTS[grad_key]
    raw = _DRAWERS[name](top, bot)
    return raw.resize((_OUT, _OUT), Image.Resampling.LANCZOS)


def generate_all_icons(out_dir: Path | None = None) -> dict[str, Path]:
    target = out_dir or ICON_DIR
    target.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name in ICON_META:
        p = target / f"{name}.png"
        render_icon(name).save(p, format="PNG")
        paths[name] = p
    return paths


@lru_cache(maxsize=32)
def get_icon_bytes(name: str) -> bytes:
    """Return cached PNG bytes for an icon (in-memory, zero disk clutter)."""
    buf = io.BytesIO()
    render_icon(name).save(buf, format="PNG")
    return buf.getvalue()


def get_icon_path(name: str) -> Path:
    if name not in ICON_META:
        raise ValueError(f"Unknown icon '{name}'. Valid icons: {', '.join(ICON_META)}")
    p = ICON_DIR / f"{name}.png"
    if not p.exists():
        ICON_DIR.mkdir(parents=True, exist_ok=True)
        render_icon(name).save(p, format="PNG")
    return p


def render_contact_sheet(out_path: Path) -> Path:
    """Render a clean labeled contact sheet of all 14 icons for visual review."""
    cols = 7
    rows = math.ceil(len(ICON_META) / cols)
    cell_w, cell_h = 156, 132
    pad = 24
    sheet = Image.new("RGBA", (cols * cell_w + pad * 2, rows * cell_h + pad * 2), (255, 255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for idx, (name, (_, _)) in enumerate(ICON_META.items()):
        c = idx % cols
        r = idx // cols
        x0 = pad + c * cell_w
        y0 = pad + r * cell_h
        draw.rounded_rectangle((x0 + 8, y0 + 8, x0 + cell_w - 8, y0 + cell_h - 8), radius=16, fill=(248, 250, 252, 255))
        icon = render_icon(name).resize((72, 72), Image.Resampling.LANCZOS)
        sheet.alpha_composite(icon, (x0 + (cell_w - 72) // 2, y0 + 18))
        draw.text((x0 + cell_w // 2, y0 + 104), name, fill=(60, 64, 67, 255), anchor="mm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    return out_path
