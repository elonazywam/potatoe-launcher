"""Ikony i banery rysowane w locie (bez plików graficznych)."""
import colorsys
import hashlib
import math
import random

from PIL import Image, ImageDraw, ImageFont

_S = 8  # nadpróbkowanie dla gładkich krawędzi


def _rgb(color):
    if isinstance(color, str):
        c = color.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + (255,)
    return color


def icon(name: str, size: int = 24, color="#DDDDDD") -> Image.Image:
    """Ikona na przezroczystym tle. name: home, mods, skin, console, settings, play, folder, plus."""
    big = 100 * _S
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = _rgb(color)

    def P(*pts):
        return [(x * _S, y * _S) for x, y in pts]

    def R(x0, y0, x1, y1):
        return (x0 * _S, y0 * _S, x1 * _S, y1 * _S)

    if name == "home":
        d.polygon(P((50, 10), (94, 50), (80, 50), (80, 88), (20, 88), (20, 50), (6, 50)), fill=c)
        d.rectangle(R(41, 58, 59, 88), fill=(0, 0, 0, 0))
    elif name == "mods":
        for box in ((12, 12, 46, 46), (54, 12, 88, 46), (12, 54, 46, 88)):
            d.rounded_rectangle(R(*box), radius=8 * _S, fill=c)
        d.polygon(P((71, 50), (92, 71), (71, 92), (50, 71)), fill=c)
    elif name == "skin":
        d.ellipse(R(32, 10, 68, 46), fill=c)
        d.ellipse(R(14, 54, 86, 130), fill=c)
        im.paste((0, 0, 0, 0), (0, 96 * _S, big, big))
    elif name == "console":
        d.rounded_rectangle(R(8, 16, 92, 84), radius=12 * _S, outline=c, width=7 * _S)
        d.line(P((27, 36), (43, 50), (27, 64)), fill=c, width=7 * _S, joint="curve")
        d.line(P((52, 66), (74, 66)), fill=c, width=7 * _S)
    elif name == "settings":
        for k in range(8):
            a = math.radians(k * 45)
            cx, cy = 50 + 34 * math.cos(a), 50 + 34 * math.sin(a)
            hw, hl = 8, 9
            pts = []
            for dx, dy in ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)):
                x = cx + dx * math.cos(a) - dy * math.sin(a)
                y = cy + dx * math.sin(a) + dy * math.cos(a)
                pts.append((x, y))
            d.polygon(P(*pts), fill=c)
        d.ellipse(R(22, 22, 78, 78), fill=c)
        d.ellipse(R(38, 38, 62, 62), fill=(0, 0, 0, 0))
    elif name == "play":
        d.polygon(P((28, 14), (28, 86), (88, 50)), fill=c)
    elif name == "folder":
        d.rounded_rectangle(R(6, 28, 94, 86), radius=8 * _S, fill=c)
        d.rounded_rectangle(R(6, 16, 42, 40), radius=6 * _S, fill=c)
    elif name == "profiles":
        for y0 in (16, 44, 72):
            d.ellipse(R(8, y0, 24, y0 + 16), fill=c)
            d.rounded_rectangle(R(34, y0 + 2, 92, y0 + 14), radius=6 * _S, fill=c)
    elif name == "stop":
        d.rounded_rectangle(R(20, 20, 80, 80), radius=10 * _S, fill=c)
    elif name == "search":
        d.ellipse(R(12, 12, 66, 66), outline=c, width=9 * _S)
        d.line(P((58, 58), (88, 88)), fill=c, width=11 * _S)
    elif name == "download":
        d.rounded_rectangle(R(43, 10, 57, 56), radius=4 * _S, fill=c)
        d.polygon(P((22, 46), (78, 46), (50, 76)), fill=c)
        d.rounded_rectangle(R(14, 82, 86, 92), radius=4 * _S, fill=c)
    elif name == "star":
        pts = []
        for k in range(10):
            r = 44 if k % 2 == 0 else 18
            a = math.radians(-90 + k * 36)
            pts.append((50 + r * math.cos(a), 52 + r * math.sin(a)))
        d.polygon(P(*pts), fill=c)
    elif name == "clock":
        d.ellipse(R(10, 10, 90, 90), outline=c, width=8 * _S)
        d.line(P((50, 28), (50, 52), (68, 62)), fill=c, width=8 * _S, joint="curve")
    elif name == "edit":
        d.polygon(P((64, 14), (86, 36), (38, 84), (12, 90), (18, 62)), fill=c)
        d.line(P((58, 20), (80, 42)), fill=(0, 0, 0, 0), width=4 * _S)
    elif name == "trash":
        d.rounded_rectangle(R(24, 32, 76, 90), radius=7 * _S, fill=c)
        d.rounded_rectangle(R(14, 18, 86, 28), radius=4 * _S, fill=c)
        d.rounded_rectangle(R(36, 8, 64, 20), radius=4 * _S, fill=c)
        for x in (38, 48, 58):
            d.rectangle(R(x, 42, x + 4, 80), fill=(0, 0, 0, 0))
    elif name == "refresh":
        d.arc(R(14, 14, 86, 86), start=40, end=320, fill=c, width=10 * _S)
        d.polygon(P((90, 8), (92, 44), (58, 32)), fill=c)
    elif name == "plus":
        d.rounded_rectangle(R(43, 14, 57, 86), radius=4 * _S, fill=c)
        d.rounded_rectangle(R(14, 43, 86, 57), radius=4 * _S, fill=c)
    return im.resize((size, size), Image.LANCZOS)


def _colors(name: str):
    h = int(hashlib.md5(name.encode("utf-8")).hexdigest()[:6], 16) / 0xFFFFFF
    a = colorsys.hsv_to_rgb(h, 0.55, 0.55)
    b = colorsys.hsv_to_rgb((h + 0.12) % 1.0, 0.65, 0.22)
    return tuple(int(v * 255) for v in a), tuple(int(v * 255) for v in b)


def banner(name: str, w: int, h: int, radius: int = 14) -> Image.Image:
    """Baner z gradientem w kolorze zależnym od nazwy i dużą literą. Zaokrąglone rogi."""
    ca, cb = _colors(name or "?")
    mask = Image.linear_gradient("L").rotate(90).resize((w, h))   # poziomy gradient 0..255
    im = Image.composite(Image.new("RGB", (w, h), cb), Image.new("RGB", (w, h), ca), mask).convert("RGBA")
    letter = (name.strip()[:1] or "?").upper()
    try:
        font = ImageFont.load_default(size=int(h * 0.9))
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    try:
        l, t, r, b = od.textbbox((0, 0), letter, font=font)
        od.text((w - (r - l) - int(w * 0.06) - l, (h - (b - t)) // 2 - t), letter, font=font, fill=(255, 255, 255, 46))
    except Exception:  # noqa: BLE001
        pass
    im.alpha_composite(ov)
    m = Image.new("L", (w * 4, h * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), radius=radius * 4, fill=255)
    im.putalpha(m.resize((w, h), Image.LANCZOS))
    return im


def tile(name: str, size: int = 56, radius: int = 14) -> Image.Image:
    """Kwadratowa ikonka profilu: gradient + litera na środku."""
    ca, cb = _colors(name or "?")
    mask = Image.linear_gradient("L").resize((size, size))
    im = Image.composite(Image.new("RGB", (size, size), cb), Image.new("RGB", (size, size), ca), mask).convert("RGBA")
    letter = (name.strip()[:1] or "?").upper()
    try:
        font = ImageFont.load_default(size=int(size * 0.55))
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    d = ImageDraw.Draw(im)
    try:
        l, t, r, b = d.textbbox((0, 0), letter, font=font)
        d.text(((size - (r - l)) // 2 - l, (size - (b - t)) // 2 - t), letter, font=font, fill=(255, 255, 255, 235))
    except Exception:  # noqa: BLE001
        pass
    m = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=radius * 4, fill=255)
    im.putalpha(m.resize((size, size), Image.LANCZOS))
    return im


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def scene(w: int, h: int, seed: int = 7):
    """Własnoręcznie rysowana, pikselowa scena (zachód słońca, drzewa, trawa). Zwraca (obraz RGB, y linii gruntu)."""
    px = max(3, w // 170)
    lw, lh = w // px + 2, h // px + 2
    rnd = random.Random(seed)
    im = Image.new("RGB", (lw, lh))
    d = ImageDraw.Draw(im)
    top, mid, low = (244, 168, 150), (252, 222, 160), (196, 226, 190)
    for y in range(lh):
        t = y / (lh - 1)
        col = _lerp(top, mid, t / 0.55) if t < 0.55 else _lerp(mid, low, (t - 0.55) / 0.45)
        d.line((0, y, lw, y), fill=col)

    # słońce z poświatą
    sx, sy = int(lw * 0.30), int(lh * 0.40)
    glow = Image.radial_gradient("L").resize((lw, lw)).point(lambda v: max(0, 255 - v * 2))
    ov = Image.new("RGB", (lw, lw), (255, 250, 225))
    im.paste(ov, (sx - lw // 2, sy - lw // 2), glow)
    d.ellipse((sx - 5, sy - 5, sx + 5, sy + 5), fill=(255, 252, 235))

    ground = int(lh * 0.80)
    # odległe wzgórza
    for layer, (col, amp, base) in enumerate((((150, 190, 140), 4, 0.70), ((110, 165, 100), 3, 0.75))):
        ph = rnd.random() * 6
        for x in range(lw):
            hh = int(lh * base + amp * math.sin(x / (9 + layer * 4) + ph))
            d.line((x, hh, x, ground), fill=col)

    # grunt: trawa + ziemia z szumem
    for y in range(ground, lh):
        for x in range(lw):
            if y == ground:
                col = (140, 205, 80) if (x + rnd.randint(0, 2)) % 3 else (120, 190, 70)
            elif y == ground + 1:
                col = (96, 168, 58)
            else:
                base = (134, 96, 67)
                n = rnd.randint(-14, 14)
                col = (base[0] + n, base[1] + n, base[2] + n)
                if rnd.random() < 0.04:
                    col = (112, 112, 112)
            im.putpixel((x, y), col)

    def leaves(x0, y0, x1, y1, density=0.9):
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                if rnd.random() < density:
                    k = rnd.random()
                    col = (60, 140, 40) if k < 0.45 else (92, 176, 52) if k < 0.85 else (160, 215, 70)
                    if 0 <= xx < lw and 0 <= yy < lh:
                        im.putpixel((xx, yy), col)

    # drzewa po bokach i liście zwisające z góry
    for tx in (int(lw * 0.06), int(lw * 0.94)):
        d.rectangle((tx - 2, int(lh * 0.38), tx + 2, ground - 1), fill=(104, 76, 44))
        leaves(tx - 14, int(lh * 0.10), tx + 15, int(lh * 0.46))
    leaves(0, 0, int(lw * 0.16), int(lh * 0.22), 0.95)
    leaves(int(lw * 0.84), 0, lw, int(lh * 0.22), 0.95)
    leaves(int(lw * 0.62), 0, int(lw * 0.70), int(lh * 0.08), 0.85)

    # kwiatki i trawa
    for _ in range(14):
        fx = rnd.randint(2, lw - 3)
        fy = ground - 1
        im.putpixel((fx, fy), (216, 52, 52) if rnd.random() < 0.6 else (240, 210, 70))
    out = im.resize((lw * px, lh * px), Image.NEAREST).crop((0, 0, w, h))
    return out, ground * px


def hero(skin: Image.Image, slim: bool, nick: str, w: int, h: int, radius: int = 22) -> Image.Image:
    """Duży baner: scena + stojąca postać z Twoim skinem + tabliczka z nickiem."""
    import core  # tu, żeby uniknąć cyklicznego importu przy starcie
    bg, ground = scene(w, h)
    im = bg.convert("RGBA")
    char_h = int(h * 0.60)
    scale = max(2, char_h // 32)
    pv = core.render_preview(skin, slim, False, scale=scale)
    # cień pod postacią
    sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    cx = w // 2
    sd.ellipse((cx - 9 * scale, ground - scale, cx + 9 * scale, ground + 2 * scale), fill=(0, 0, 0, 90))
    im.alpha_composite(sh)
    top = ground - pv.height + scale
    im.alpha_composite(pv, (cx - pv.width // 2, top))
    # tabliczka z nickiem
    try:
        font = ImageFont.load_default(size=max(12, h // 16))
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    d = ImageDraw.Draw(im)
    try:
        l, t, r, b = d.textbbox((0, 0), nick, font=font)
        tw, th = r - l, b - t
        pad = 8
        x0 = cx - tw // 2 - pad
        y0 = top - th - 3 * pad
        d.rectangle((x0, y0, x0 + tw + 2 * pad, y0 + th + 2 * pad), fill=(30, 30, 34, 200))
        d.text((x0 + pad - l, y0 + pad - t), nick, font=font, fill=(255, 255, 255, 255))
    except Exception:  # noqa: BLE001
        pass
    m = Image.new("L", (w * 3, h * 3), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * 3 - 1, h * 3 - 1), radius=radius * 3, fill=255)
    im.putalpha(m.resize((w, h), Image.LANCZOS))
    return im
