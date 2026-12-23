"""Podgląd skina 3D (rzut ortogonalny) - czysty Pillow, bez OpenGL. Obracany myszką (yaw/pitch)."""
import math

from PIL import Image

# (u0, v0) - róg obszaru tekstury, (x0, y0, z0) - minimalny róg, (w, h, d) - rozmiar, grow - nakładka
# Układ: x w prawo patrząc na postać z przodu, y w górę, z w stronę patrzącego (przód postaci = +z).


def _parts(slim: bool):
    aw = 3 if slim else 4
    p = []

    def add(uv, pos, size, grow=0.0, arm=None):
        p.append((uv, pos, size, grow))

    # głowa, tułów, nogi, ręce (prawa ręka postaci = lewa strona obrazu = x ujemne)
    add((0, 0), (-4, 24, -4), (8, 8, 8))
    add((32, 0), (-4, 24, -4), (8, 8, 8), 0.5)
    add((16, 16), (-4, 12, -2), (8, 12, 4))
    add((16, 32), (-4, 12, -2), (8, 12, 4), 0.25)
    add((0, 16), (-4, 0, -2), (4, 12, 4))
    add((0, 32), (-4, 0, -2), (4, 12, 4), 0.25)
    add((16, 48), (0, 0, -2), (4, 12, 4))
    add((0, 48), (0, 0, -2), (4, 12, 4), 0.25)
    add((40, 16), (-4 - aw, 12, -2), (aw, 12, 4))
    add((40, 32), (-4 - aw, 12, -2), (aw, 12, 4), 0.25)
    add((32, 48), (4, 12, -2), (aw, 12, 4))
    add((48, 48), (4, 12, -2), (aw, 12, 4), 0.25)
    return p


def _faces(uv, pos, size, grow):
    u0, v0 = uv
    w, h, d = size
    x0, y0, z0 = pos[0] - grow, pos[1] - grow, pos[2] - grow
    W, H, D = w + 2 * grow, h + 2 * grow, d + 2 * grow
    x1, y1, z1 = x0 + W, y0 + H, z0 + D
    # nazwa: (tekstura (x, y, w, h), początek O, wektor U, wektor V, normalna)
    return [
        ((u0 + d, v0 + d, w, h), (x0, y1, z1), (W / w, 0, 0), (0, -H / h, 0), (0, 0, 1)),               # przód
        ((u0 + 2 * d + w, v0 + d, w, h), (x1, y1, z0), (-W / w, 0, 0), (0, -H / h, 0), (0, 0, -1)),     # tył
        ((u0, v0 + d, d, h), (x0, y1, z0), (0, 0, D / d), (0, -H / h, 0), (-1, 0, 0)),                  # prawy bok postaci
        ((u0 + d + w, v0 + d, d, h), (x1, y1, z1), (0, 0, -D / d), (0, -H / h, 0), (1, 0, 0)),          # lewy bok postaci
        ((u0 + d, v0, w, d), (x0, y1, z0), (W / w, 0, 0), (0, 0, D / d), (0, 1, 0)),                    # góra
        ((u0 + d + w, v0, w, d), (x0, y0, z1), (W / w, 0, 0), (0, 0, -D / d), (0, -1, 0)),              # dół
    ]


def _rot(v, yaw, pitch):
    x, y, z = v
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x * cy + z * sy, -x * sy + z * cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y * cp - z * sp, y * sp + z * cp
    return x, y, z


def render(skin: Image.Image, slim: bool = False, yaw: float = 0.5, pitch: float = 0.15,
           width: int = 300, height: int = 420, ss: int = 2) -> Image.Image:
    """Zwraca obraz RGBA postaci obróconej o yaw/pitch (radiany)."""
    skin = skin.convert("RGBA")
    W, H = width * ss, height * ss
    scale = H / 38.0
    cx, cy = W / 2, H / 2 + 16 * scale   # środek postaci (y=16) na środku obrazu
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    light = (0.35, 0.65, 0.68)
    ln = math.sqrt(sum(c * c for c in light))
    items = []
    for uv, pos, size, grow in _parts(slim):
        for tex, o, u, v, n in _faces(uv, pos, size, grow):
            nr = _rot(n, yaw, pitch)
            if nr[2] <= 1e-6:
                continue  # tył ściany - niewidoczny
            # środek ściany: O + u*w/2 + v*h/2
            c = tuple(o[i] + u[i] * tex[2] / 2 + v[i] * tex[3] / 2 for i in range(3))
            depth = _rot(c, yaw, pitch)[2] + (0.02 if grow else 0)
            items.append((depth, tex, o, u, v, nr))
    items.sort(key=lambda t: t[0])
    for _depth, tex, o, u, v, nr in items:
        tx, ty, tw, th = tex
        piece = skin.crop((tx, ty, tx + tw, ty + th))
        if piece.getchannel("A").getextrema()[1] == 0:
            continue
        o2 = _rot(o, yaw, pitch)
        u2 = _rot(u, yaw, pitch)
        v2 = _rot(v, yaw, pitch)
        # ekran: x w prawo, y w dół
        ax, ay = cx + o2[0] * scale, cy - o2[1] * scale
        ux, uy = u2[0] * scale, -u2[1] * scale
        vx, vy = v2[0] * scale, -v2[1] * scale
        det = ux * vy - uy * vx
        if abs(det) < 1e-6:
            continue
        pts = [(ax, ay), (ax + ux * tw, ay + uy * tw), (ax + vx * th, ay + vy * th),
               (ax + ux * tw + vx * th, ay + uy * tw + vy * th)]
        minx, maxx = int(min(p[0] for p in pts)) - 1, int(max(p[0] for p in pts)) + 2
        miny, maxy = int(min(p[1] for p in pts)) - 1, int(max(p[1] for p in pts)) + 2
        bw, bh = max(1, maxx - minx), max(1, maxy - miny)
        # odwrotne przekształcenie: ekran (X, Y) -> tekstura (s, t)
        a = vy / det
        b = -vx / det
        d_ = -uy / det
        e = ux / det
        px, py = minx - ax, miny - ay
        c0 = a * px + b * py
        f0 = d_ * px + e * py
        face = piece.transform((bw, bh), Image.AFFINE, (a, b, c0, d_, e, f0), resample=Image.NEAREST)
        shade = 0.55 + 0.45 * max(0.0, (nr[0] * light[0] + nr[1] * light[1] + nr[2] * light[2]) / ln)
        if shade < 0.999:
            r, g, bl, al = face.split()
            lut = [int(i * shade) for i in range(256)]
            face = Image.merge("RGBA", (r.point(lut), g.point(lut), bl.point(lut), al))
        canvas.alpha_composite(face, (minx, miny)) if minx >= 0 and miny >= 0 and minx + bw <= W and miny + bh <= H \
            else _paste_clipped(canvas, face, minx, miny)
    return canvas.resize((width, height), Image.LANCZOS)


def _paste_clipped(canvas, face, x, y):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(face, (x, y))
    canvas.alpha_composite(layer)
