# Procedural leaf-cluster texture with real alpha (no download needed).
#   python3 tools/make_leaf_texture.py   ->  assets/textures/leaf_cluster.png
# A dense bunch of individually shaded, veined leaves on a transparent card.
# trees.py maps it onto many small cards per twig tip; the alpha cut-out is
# what breaks the canopy into leaves instead of opaque paper pinwheels.
import math, os, random
from PIL import Image, ImageDraw, ImageFilter

S, OUT = 2048, 1024                      # draw at 2x, downsample for clean edges
R = random.Random(7)
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

def leaf_polygon(cx, cy, length, width, ang):
    pts = []
    n = 18
    for k in range(n + 1):                # one side, base -> tip
        t = k / n
        w = width * math.sin(math.pi * t ** 0.85) * (1.0 - 0.25 * t)
        pts.append((t * length, w))
    for k in range(n, -1, -1):            # other side, tip -> base
        t = k / n
        w = width * math.sin(math.pi * t ** 0.85) * (1.0 - 0.25 * t)
        pts.append((t * length, -w))
    ca, sa = math.cos(ang), math.sin(ang)
    return [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]

def shade(base, k):
    return tuple(max(0, min(255, int(c * k))) for c in base)

leaves = []
for _ in range(62):                      # denser toward the middle
    r = (R.random() ** 0.62) * 0.33 * S
    a = R.uniform(0, math.tau)
    cx, cy = S / 2 + r * math.cos(a), S / 2 + r * math.sin(a)
    # leaves point roughly outward from the middle, with scatter
    ang = a + R.gauss(0, 0.9)
    length = R.uniform(0.15, 0.21) * S
    leaves.append((R.random(), cx, cy, length, length * R.uniform(0.34, 0.46), ang))
leaves.sort()                              # random paint order

d = ImageDraw.Draw(img)
for _, cx, cy, length, width, ang in leaves:
    g = R.uniform(0.62, 1.12)
    base = (int(70 * g * R.uniform(0.9, 1.1)), int(120 * g), int(44 * g * R.uniform(0.9, 1.15)))
    if R.random() < 0.035:                 # the odd yellowing leaf
        base = (int(150 * g), int(150 * g), int(48 * g))
    poly = leaf_polygon(cx, cy, length, width, ang)
    d.polygon(poly, fill=base + (255,))
    # half-leaf shading: darker underside edge, lighter centre band
    inner = leaf_polygon(cx, cy, length * 0.92, width * 0.55, ang)
    d.polygon(inner, fill=shade(base, 1.18) + (255,))
    # midrib + side veins
    ca, sa = math.cos(ang), math.sin(ang)
    tipx, tipy = cx + length * 0.96 * ca, cy + length * 0.96 * sa
    d.line([(cx, cy), (tipx, tipy)], fill=shade(base, 1.45) + (255,), width=max(2, int(width * 0.06)))
    for k in range(1, 6):
        t = k / 6.0
        px, py = cx + length * t * ca, cy + length * t * sa
        for sgn in (-1, 1):
            vx = px + (width * 0.8 * (1 - t * 0.6)) * (-sa * sgn) + length * 0.10 * ca
            vy = py + (width * 0.8 * (1 - t * 0.6)) * (ca * sgn) + length * 0.10 * sa
            d.line([(px, py), (vx, vy)], fill=shade(base, 1.25) + (255,), width=max(1, int(width * 0.035)))

img = img.filter(ImageFilter.GaussianBlur(1.2))
# clean alpha: soft edge, no halo
a = img.split()[3].point(lambda v: 255 if v > 150 else int(v * 255 / 150))
img.putalpha(a)
img = img.resize((OUT, OUT), Image.LANCZOS)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "textures", "leaf_cluster.png")
os.makedirs(os.path.dirname(out), exist_ok=True)
img.save(out, optimize=True)
print("wrote", os.path.normpath(out), os.path.getsize(out) // 1024, "KB")
