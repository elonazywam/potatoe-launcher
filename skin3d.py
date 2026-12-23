
import math
from PIL import Image, ImageDraw

def _rot(p, yaw, pitch):
    x, y, z = p[0], p[1]-16.0, p[2]
    cy, sy = math.cos(yaw), math.sin(yaw)
    x, z = x*cy - z*sy, x*sy + z*cy
    cp, sp = math.cos(pitch), math.sin(pitch)
    y, z = y*cp - z*sp, y*sp + z*cp
    return x, y+16.0, z

def _faces(x0,x1,y0,y1,z0,z1,uvs):
    (uf,ub,ur,ul,ut,ud) = uvs
    return [
        ([(x0,y1,z1),(x1,y1,z1),(x1,y0,z1),(x0,y0,z1)], uf),
        ([(x1,y1,z0),(x0,y1,z0),(x0,y0,z0),(x1,y0,z0)], ub),
        ([(x0,y1,z1),(x0,y1,z0),(x0,y0,z0),(x0,y0,z1)], ur),
        ([(x1,y1,z0),(x1,y1,z1),(x1,y0,z1),(x1,y0,z0)], ul),
        ([(x0,y1,z1),(x1,y1,z1),(x1,y1,z0),(x0,y1,z0)], ut),
        ([(x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)], ud),
    ]

def _model(slim=False):
    f = []
    f += _faces(-4,4,24,32,-4,4,((8,8,16,16),(24,8,32,16),(0,8,8,16),(16,8,24,16),(8,0,16,8),(16,0,24,8)))
    f += _faces(-4.3,4.3,23.7,32.3,-4.3,4.3,((40,8,48,16),(56,8,64,16),(32,8,40,16),(48,8,56,16),(40,0,48,8),(48,0,56,8)))
    f += _faces(-4,4,12,24,-2,2,((20,20,28,32),(32,20,40,32),(16,20,20,32),(28,20,32,32),(20,16,28,20),(28,16,36,20)))
    f += _faces(-4.25,4.25,11.75,24.25,-2.25,2.25,((20,36,28,48),(32,36,40,48),(16,36,20,48),(28,36,32,48),(20,32,28,36),(28,32,36,36)))
    rx0 = -7 if slim else -8
    f += _faces(rx0,-4,12,24,-2,2,((44,20,48,32),(52,20,56,32),(40,20,44,32),(48,20,52,32),(44,16,48,20),(48,16,52,20)))
    f += _faces(rx0-0.25,-3.75,11.75,24.25,-2.25,2.25,((44,36,48,48),(52,36,56,48),(40,36,44,48),(48,36,52,48),(44,32,48,36),(48,32,52,36)))
    lx1 = 7 if slim else 8
    f += _faces(4,lx1,12,24,-2,2,((36,52,40,64),(44,52,48,64),(32,52,36,64),(40,52,44,64),(36,48,40,52),(40,48,44,52)))
    f += _faces(3.75,lx1+0.25,11.75,24.25,-2.25,2.25,((52,52,56,64),(60,52,64,64),(48,52,52,64),(56,52,60,64),(52,48,56,52),(56,48,60,52)))
    f += _faces(-4,0,0,12,-2,2,((4,20,8,32),(12,20,16,32),(0,20,4,32),(8,20,12,32),(4,16,8,20),(8,16,12,20)))
    f += _faces(-4.25,0.25,-0.25,12.25,-2.25,2.25,((4,36,8,48),(12,36,16,48),(0,36,4,48),(8,36,12,48),(4,32,8,36),(8,32,12,36)))
    f += _faces(0,4,0,12,-2,2,((20,52,24,64),(28,52,32,64),(16,52,20,64),(24,52,28,64),(20,48,24,52),(24,48,28,52)))
    f += _faces(-0.25,4.25,-0.25,12.25,-2.25,2.25,((4,52,8,64),(12,52,16,64),(0,52,4,64),(8,52,12,64),(4,48,8,52),(8,48,12,52)))
    return f

def render(skin: Image.Image, slim=False, yaw=0.55, pitch=0.15, width=280, height=380):
    skin = skin.convert("RGBA")
    faces = _model(bool(slim))
    rotated = []
    for pts, uv in faces:
        rpts = [_rot(p, yaw, pitch) for p in pts]
        # normalna przybliżona do widoczności (z > 0)
        v1 = (rpts[1][0]-rpts[0][0], rpts[1][1]-rpts[0][1], rpts[1][2]-rpts[0][2])
        v2 = (rpts[3][0]-rpts[0][0], rpts[3][1]-rpts[0][1], rpts[3][2]-rpts[0][2])
        nz = v1[0]*v2[1] - v1[1]*v2[0]
        if nz <= 0:
            continue
        zavg = sum(p[2] for p in rpts)/4.0
        rotated.append((zavg, rpts, uv))
    rotated.sort(key=lambda x: x[0])
    img = Image.new("RGBA", (width, height), (0,0,0,0))
    scale = min(width/18.0, height/34.0)
    cx, cy = width/2.0, height*0.55
    def proj(p):
        return (cx + p[0]*scale, cy - (p[1]-16.0)*scale)
    for _z, rpts, (u0,v0,u1,v1) in rotated:
        poly = [proj(p) for p in rpts]
        xs = [p[0] for p in poly]; ys = [p[1] for p in poly]
        bx0, by0 = int(min(xs)), int(min(ys))
        bx1, by1 = int(max(xs))+1, int(max(ys))+1
        if bx1 <= bx0 or by1 <= by0:
            continue
        tw, th = int(u1-u0), int(v1-v0)
        if tw <= 0 or th <= 0:
            continue
        face = skin.crop((u0,v0,u1,v1)).resize((max(1,tw*4), max(1,th*4)), Image.NEAREST)
        mask = Image.new("L", (bx1-bx0, by1-by0), 0)
        d = ImageDraw.Draw(mask)
        d.polygon([(p[0]-bx0, p[1]-by0) for p in poly], fill=255)
        patch = face.resize((bx1-bx0, by1-by0), Image.NEAREST)
        img.paste(patch, (bx0, by0), mask)
    return img
