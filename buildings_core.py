# =============================================================================
#  CITY BUILD  --  M4 : BUILDING CORE  (massing, facades, windows, shopfronts)
#  standalone:  blender -b -P buildings_core.py -- --quality preview
# =============================================================================
import bpy
import bmesh
import math
import os
import random
import sys

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import CONFIG, U, rng, add_box, add_plane

BASE_Z = 0.15
FLOOR_H = U["floor_h"]
GROUND_H = 4.20


# -----------------------------------------------------------------------------
# style table
# -----------------------------------------------------------------------------
STYLES = {
    "curtain": dict(wall="glass_dark", frame="metal_dark", sill="metal_dark",
                    win_w=1.90, win_h=2.30, cols=2.60, balcony=0.0, fire=0.0,
                    cornice=0.0, shop=0.85, plinth="concrete_panel", roof="flat"),
    "stone_old": dict(wall="stone", frame="stone_dark", sill="stone",
                      win_w=1.15, win_h=2.05, cols=2.70, balcony=0.10, fire=0.35,
                      cornice=1.0, shop=0.55, plinth="stone_dark", roof="flat"),
    "brick_old": dict(wall="brick", frame="stone", sill="stone",
                      win_w=1.10, win_h=1.95, cols=2.55, balcony=0.10, fire=0.50,
                      cornice=1.0, shop=0.60, plinth="stone_dark", roof="flat"),
    "brick_modern": dict(wall="brick_pale", frame="metal_dark", sill="concrete",
                         win_w=1.30, win_h=1.80, cols=2.45, balcony=0.35, fire=0.0,
                         cornice=0.4, shop=0.50, plinth="concrete", roof="flat"),
    "plaster": dict(wall="plaster", frame="stone", sill="stone",
                    win_w=1.05, win_h=1.85, cols=2.60, balcony=0.45, fire=0.15,
                    cornice=1.0, shop=0.45, plinth="stone_dark", roof="flat"),
    "plaster_pink": dict(wall="plaster_pink", frame="stone", sill="stone",
                         win_w=1.05, win_h=1.85, cols=2.60, balcony=0.40, fire=0.10,
                         cornice=1.0, shop=0.40, plinth="stone_dark", roof="flat"),
    "plaster_teal": dict(wall="plaster_teal", frame="stone", sill="stone",
                         win_w=1.05, win_h=1.85, cols=2.60, balcony=0.40, fire=0.10,
                         cornice=1.0, shop=0.40, plinth="stone_dark", roof="flat"),
    "concrete_panel": dict(wall="concrete_panel", frame="metal_dark", sill="concrete",
                           win_w=1.35, win_h=1.75, cols=2.50, balcony=0.55, fire=0.0,
                           cornice=0.3, shop=0.35, plinth="concrete", roof="flat"),
    "industrial": dict(wall="brick_dark", frame="metal_dark", sill="concrete",
                       win_w=2.20, win_h=1.30, cols=3.60, balcony=0.0, fire=0.25,
                       cornice=0.2, shop=0.0, plinth="concrete", roof="flat"),
    "warehouse": dict(wall="metal_galv", frame="metal_dark", sill="metal",
                      win_w=2.40, win_h=1.10, cols=4.20, balcony=0.0, fire=0.0,
                      cornice=0.0, shop=0.0, plinth="concrete", roof="flat"),
}

# --- Los Angeles: stucco boxes, dingbat apartments, strip malls, glass modern.
# No fire escapes, no cornices; wide windows and white trim.
def _stucco(wall, **kw):
    d = dict(wall=wall, frame="trim_white", sill="trim_white", win_w=1.35,
             win_h=1.50, cols=3.30, balcony=0.15, fire=0.0, cornice=0.0,
             shop=0.0, plinth="concrete", roof="flat")
    d.update(kw)
    return d


STYLES.update({
    "stucco_cream":      _stucco("stucco_cream"),
    "stucco_peach":      _stucco("stucco_peach"),
    "stucco_white":      _stucco("stucco_white", win_w=1.50, balcony=0.30),
    "stucco_terracotta": _stucco("stucco_terracotta", frame="stucco_white"),
    "stucco_sage":       _stucco("stucco_sage"),
    "stucco_sky":        _stucco("stucco_sky"),
    "stucco_butter":     _stucco("stucco_butter"),
    # the classic LA "dingbat": two or three storeys of stucco and balconies
    "dingbat":           _stucco("stucco_white", frame="metal_dark", win_w=1.60,
                                 win_h=1.40, cols=3.00, balcony=0.70),
    "modern_la":         _stucco("stucco_white", frame="metal_dark", win_w=2.20,
                                 win_h=2.20, cols=3.60, balcony=0.55),
    "strip_mall":        _stucco("stucco_cream", frame="metal_dark", win_w=2.00,
                                 win_h=1.40, cols=5.20, balcony=0.0, shop=1.0,
                                 plinth="concrete"),
})

_LA_PICKS = {
    "downtown":   ["curtain", "curtain", "curtain", "concrete_panel", "modern_la"],
    "midtown":    ["dingbat", "dingbat", "stucco_cream", "stucco_peach",
                   "modern_la", "stucco_white", "concrete_panel", "stucco_sky"],
    "residential": ["stucco_cream", "stucco_peach", "stucco_white",
                    "stucco_terracotta", "stucco_sage", "stucco_butter",
                    "stucco_sky", "dingbat"],
    "industrial": ["warehouse", "warehouse", "industrial", "stucco_white"],
    "waterfront": ["stucco_white", "stucco_cream", "warehouse", "modern_la"],
    "parkland":   ["stucco_cream", "stucco_white"],
}


def pick_style(district, R):
    if C.is_la():
        return R.choice(_LA_PICKS.get(district, _LA_PICKS["residential"]))
    if district == "downtown":
        return R.choice(["curtain", "curtain", "stone_old", "concrete_panel"])
    if district == "midtown":
        return R.choice(["brick_old", "brick_modern", "plaster", "stone_old",
                         "concrete_panel", "plaster_pink"])
    if district == "residential":
        return R.choice(["brick_old", "plaster", "plaster_pink", "plaster_teal",
                         "brick_modern", "brick_old"])
    if district == "industrial":
        return R.choice(["industrial", "industrial", "warehouse"])
    if district == "waterfront":
        return R.choice(["brick_old", "stone_old", "warehouse", "brick_modern"])
    if district == "parkland":
        return R.choice(["plaster", "brick_modern"])
    return "plaster"


# -----------------------------------------------------------------------------
# bmesh primitives
# -----------------------------------------------------------------------------
def _box_bm(bm, cx, cy, cz, sx, sy, sz, rot=0.0):
    ca, sa = math.cos(rot), math.sin(rot)
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
    bot, top = [], []
    for (px, py) in corners:
        wx = cx + px * ca - py * sa
        wy = cy + px * sa + py * ca
        bot.append(bm.verts.new((wx, wy, cz - hz)))
        top.append(bm.verts.new((wx, wy, cz + hz)))
    bm.faces.new(list(reversed(bot)))
    bm.faces.new(top)
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((bot[i], bot[j], top[j], top[i]))


def _name_hash(name, salt=1):
    """Stable small integer from a building name. Used to vary materials
    without drawing from the shared random stream (keeps layouts unchanged)."""
    return sum(ord(ch) * (i + salt) for i, ch in enumerate(name))


def _vpoly_bm(bm, cx, cy, cz, ux, uy, nx, ny, pts, out=0.0):
    """Planar polygon on a facade; pts are (along-wall, up) offsets from (cx,cy,cz)."""
    ox, oy = nx * out, ny * out
    vs = [bm.verts.new((cx + ux * a + ox, cy + uy * a + oy, cz + b)) for (a, b) in pts]
    if len(vs) >= 3:
        bm.faces.new(vs)


_MURAL_BG = ("paint_blue", "paint_green", "paint_red", "paint_yellow",
             "stucco_sky", "stucco_terracotta", "stucco_butter", "stucco_sage")
_MURAL_ACC = ("paint_white", "paint_yellow", "paint_red", "paint_blue",
              "paint_green", "paint_black", "stucco_peach", "stucco_cream")
_MURAL_MAT = {   # weathered wall materials -> clean flat mural paint
    "paint_white": "mural_white", "stucco_white": "mural_white",
    "stucco_cream": "mural_cream", "paint_black": "mural_black",
    "paint_yellow": "mural_yellow", "paint_green": "mural_green",
    "paint_blue": "mural_blue", "paint_red": "mural_red",
    "stucco_sky": "mural_sky", "stucco_terracotta": "mural_terracotta",
    "stucco_butter": "mural_butter", "stucco_sage": "mural_sage",
    "stucco_peach": "mural_peach",
}


def _wall_detail(sets, px, py, ux, uy, nx, ny, length, height, base_z):
    """Blank LA wall dressing: concrete base band, control joints, downpipe."""
    def strip(mat, a, z0, z1, w, out):
        bm = sets.get(mat)
        if bm is None:
            bm = sets[mat] = bmesh.new()
        _vquad_bm(bm, px + ux * a, py + uy * a, (z0 + z1) * 0.5, ux, uy, nx, ny,
                  w, z1 - z0, out=out)
    strip("concrete", 0.0, base_z, base_z + 1.1, length, 0.04)          # base band
    nj = int(length / 6.0)
    for i in range(1, nj):                                              # control joints
        a = -length * 0.5 + i * length / nj
        strip("concrete_lot", a, base_z + 1.1, base_z + height - 0.3, 0.07, 0.018)
    end = length * 0.5 - 0.55                                           # downpipe
    strip("metal_shutter", end, base_z + 0.1, base_z + height - 0.25, 0.14, 0.08)


def _emit_mural(sets, name, face_i, px, py, ux, uy, nx, ny, length, height, base_z):
    """LA blank party wall: a mural or a faded ghost sign.

    Uses its own random generator seeded from the building name so the shared
    stream R (and therefore every existing layout) is untouched. `sets` maps
    material name -> bmesh and is flushed into objects by emit_building.
    """
    g = random.Random(_name_hash(name, 3) * 31 + face_i)
    _wall_detail(sets, px, py, ux, uy, nx, ny, length, height, base_z)
    if g.random() > 0.88:
        return                                  # a few walls stay plain
    mw = min(length * 0.74, 26.0)
    top = base_z + height - 0.9
    bot = base_z + 1.1
    mh = min(top - bot, g.uniform(5.5, 9.5))
    if mw < 5.0 or mh < 3.0:
        return
    cx0 = px + ux * g.uniform(-0.08, 0.08) * length
    cy0 = py + uy * g.uniform(-0.08, 0.08) * length
    cz = bot + mh * 0.5

    def lay(mat):
        mat = _MURAL_MAT.get(mat, mat)
        bm = sets.get(mat)
        if bm is None:
            bm = sets[mat] = bmesh.new()
        return bm

    layer = [0]
    def off():
        layer[0] += 1
        return 0.02 + layer[0] * 0.012

    def rect(mat, a0, a1, b0, b1):
        _vquad_bm(lay(mat), cx0 + ux * (a0 + a1) * 0.5, cy0 + uy * (a0 + a1) * 0.5,
                  cz + (b0 + b1) * 0.5, ux, uy, nx, ny, a1 - a0, b1 - b0, out=off())

    hw, hh = mw * 0.5, mh * 0.5
    if g.random() < 0.65:
        # --- colour-field mural: background, skyline bars, sun, stripes
        bg = g.choice(_MURAL_BG)
        rect(bg, -hw, hw, -hh, hh)
        accents = [m for m in _MURAL_ACC if m != bg]
        # stepped skyline of bars along the bottom
        x = -hw
        while x < hw - 0.6:
            bw = min(g.uniform(0.9, 2.6), hw - x)
            rect(g.choice(accents), x, x + bw, -hh, -hh + g.uniform(0.15, 0.55) * mh)
            x += bw
        # sun / moon disc
        r = g.uniform(0.14, 0.26) * mh
        dx = g.uniform(-0.55, 0.55) * hw
        dy = g.uniform(0.0, 0.35) * hh
        pts = [(dx + r * math.cos(t * math.pi / 8.0), dy + r * math.sin(t * math.pi / 8.0))
               for t in range(16)]
        _vpoly_bm(lay(g.choice(accents)), cx0, cy0, cz, ux, uy, nx, ny, pts, out=off())
        # two diagonal stripes
        for k in range(2):
            a0 = g.uniform(-0.8, 0.2) * hw
            wst = g.uniform(1.2, 3.2)
            y0 = hh * g.uniform(0.3, 0.7)
            pts = [(a0, -hh * 0.2), (a0 + wst, -hh * 0.2),
                   (a0 + wst + hh * 0.5, y0), (a0 + hh * 0.5, y0)]
            _vpoly_bm(lay(g.choice(accents)), cx0, cy0, cz, ux, uy, nx, ny, pts, out=off())
        # painted border
        t = 0.28
        border = g.choice(accents)
        rect(border, -hw, hw, hh - t, hh)
        rect(border, -hw, hw, -hh, -hh + t)
        rect(border, -hw, -hw + t, -hh, hh)
        rect(border, hw - t, hw, -hh, hh)
    else:
        # --- faded ghost sign: pale board, coloured header, rows of "lettering"
        rect(g.choice(("stucco_white", "paint_white", "stucco_cream")), -hw, hw, -hh, hh)
        head = g.choice(("paint_red", "paint_blue", "paint_green", "paint_black"))
        rect(head, -hw, hw, hh * 0.45, hh)
        ink = g.choice(("paint_black", "paint_red", "paint_blue"))
        for row in range(3):
            y1 = hh * 0.30 - row * hh * 0.34
            x = -hw * 0.82
            while x < hw * 0.82 - 0.7:
                bw = g.uniform(0.5, 2.4)
                bw = min(bw, hw * 0.82 - x)
                if g.random() < 0.82:
                    rect(ink, x, x + bw, y1 - hh * 0.20, y1)
                x += bw + g.uniform(0.25, 0.55)



def _ring_bm(bm, cx, cy, cz, sx, sy, sz, t):
    """Hollow rectangular ring (parapet / cornice band) made of four boxes.
    The middle stays open so the roof deck underneath is visible; the old
    solid slabs acted as a white lid over every roof."""
    if sx <= 2 * t + 0.2 or sy <= 2 * t + 0.2:
        _box_bm(bm, cx, cy, cz, sx, sy, sz)
        return
    _box_bm(bm, cx, cy - (sy - t) * 0.5, cz, sx, t, sz)
    _box_bm(bm, cx, cy + (sy - t) * 0.5, cz, sx, t, sz)
    _box_bm(bm, cx - (sx - t) * 0.5, cy, cz, t, sy - 2 * t, sz)
    _box_bm(bm, cx + (sx - t) * 0.5, cy, cz, t, sy - 2 * t, sz)


def _vquad_bm(bm, cx, cy, cz, ux, uy, nx, ny, w, h, out=0.0):
    """Vertical quad on a facade, facing along (nx, ny)."""
    ox, oy = nx * out, ny * out
    hw, hh = w * 0.5, h * 0.5
    p = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    vs = []
    for (a, b) in p:
        vs.append(bm.verts.new((cx + ux * a + ox, cy + uy * a + oy, cz + b)))
    bm.faces.new(vs)


def _mesh(name, bm, mat, collection, smooth=False, recalc=True):
    if recalc:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    C.link_object(ob, collection)
    if mat:
        ob.data.materials.append(C.M(mat))
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return ob


def _facades(rect):
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    w, h = x1 - x0, y1 - y0
    return [
        (cx, y0, 1.0, 0.0, 0.0, -1.0, w),
        (cx, y1, 1.0, 0.0, 0.0, 1.0, w),
        (x0, cy, 0.0, 1.0, -1.0, 0.0, h),
        (x1, cy, 0.0, 1.0, 1.0, 0.0, h),
    ]



def _wquad(bm, px, py, ux, uy, nx, ny, s0, s1, z0, z1):
    """Wall panel on a facade, wound so its normal is (nx, ny)."""
    vs = [bm.verts.new((px + ux * a, py + uy * a, b))
          for (a, b) in ((s0, z0), (s1, z0), (s1, z1), (s0, z1))]
    if uy * nx - ux * ny < 0:
        vs.reverse()
    bm.faces.new(vs)


def _shell_wall(bm, px, py, ux, uy, nx, ny, length, zb, zt, holes):
    """One facade as wall panels AROUND the window openings (real holes).

    `holes` are (s, z_centre, w, h). Each opening is padded by 6 cm so the reveal
    trim boxes (emit_window) show as a surround. Bands are cut at every hole
    edge in z; inside a band the wall is whatever the holes leave of [-L/2, L/2].
    """
    half = length * 0.5
    hs = []
    for (s, zc, ww, wh) in holes:
        a0, a1 = max(-half, s - ww * 0.5 - 0.06), min(half, s + ww * 0.5 + 0.06)
        b0, b1 = max(zb, zc - wh * 0.5 - 0.06), min(zt, zc + wh * 0.5 + 0.06)
        if a1 - a0 > 0.05 and b1 - b0 > 0.05:
            hs.append((a0, a1, b0, b1))
    zs = sorted({zb, zt} | {h[2] for h in hs} | {h[3] for h in hs})
    for za, zb2 in zip(zs[:-1], zs[1:]):
        if zb2 - za < 1e-3:
            continue
        iv = sorted((h[0], h[1]) for h in hs if h[2] <= za + 1e-4 and h[3] >= zb2 - 1e-4)
        cur = -half
        for (a0, a1) in iv:
            if a0 > cur + 1e-3:
                _wquad(bm, px, py, ux, uy, nx, ny, cur, a0, za, zb2)
            cur = max(cur, a1)
        if half > cur + 1e-3:
            _wquad(bm, px, py, ux, uy, nx, ny, cur, half, za, zb2)


# -----------------------------------------------------------------------------
# window / shopfront emitters
# -----------------------------------------------------------------------------
# T-021: blinds hang in the opening between the room backing and the glass. Whether a window has
# one is drawn from a hash of its position, NOT from the building's R, so adding
# or tuning them never shifts any other random choice in the city.
BLIND_P = 0.24
BLIND_MATS = ["fabric_cream", "trim_white"]


def _vframe_bm(bm, cx, cy, cz, ux, uy, sx, sy, sz, rot, t):
    """Vertical window/door frame: four bars around an open middle so the
    glass behind shows. (sx wide along (ux,uy), sy thick, sz tall.)"""
    if sx <= 2 * t + 0.1 or sz <= 2 * t + 0.1:
        _box_bm(bm, cx, cy, cz, sx, sy, sz, rot)
        return
    _box_bm(bm, cx, cy, cz + (sz - t) * 0.5, sx, sy, t, rot)
    _box_bm(bm, cx, cy, cz - (sz - t) * 0.5, sx, sy, t, rot)
    for sg in (-1, 1):
        _box_bm(bm, cx + ux * sg * (sx - t) * 0.5, cy + uy * sg * (sx - t) * 0.5,
                cz, t, sy, sz - 2 * t, rot)


def emit_window(bm_frame, bm_glass, bm_sill, bm_balcony, bm_rail,
                px, py, ux, uy, nx, ny, s, z, ww, wh, style, R,
                balcony=False, depth=0.10, bm_reveal=None, bm_room=None,
                recess=0.22, interior=True, mullion=True, blinds=None,
                dress=None, dress_avail=None, holes=None, shell=False):
    """One window.

    Glass is set back into a reveal rather than sitting flush, and a dark room
    volume is built behind it.  That gives real parallax at eye level: the
    opening reads as a hole into a space instead of a decal on a wall, which
    was the single biggest tell in the previous build.
    """
    rot = math.atan2(uy, ux)
    cx = px + ux * s
    cy = py + uy * s

    # T-021: hollow surround (head, sill, two jambs). This used to be ONE solid
    # slab the size of the whole opening, which covered the glass completely, so
    # every window read as a flat dark/tan card and the glass, reveals and rooms
    # built below were never visible.
    fb = 0.08
    for sgn in (-1, 1):
        _box_bm(bm_frame, cx + ux * (sgn * (ww * 0.5 + fb * 0.5)) + nx * 0.02,
                cy + uy * (sgn * (ww * 0.5 + fb * 0.5)) + ny * 0.02, z,
                fb, depth, wh + 2.0 * fb, rot)
        _box_bm(bm_frame, cx + nx * 0.02, cy + ny * 0.02,
                z + sgn * (wh * 0.5 + fb * 0.5), ww, depth, fb, rot)

    # --- reveal: jambs, head and cill faces lining the recess -------------
    target = bm_reveal if bm_reveal is not None else bm_frame
    inner = -recess * 0.5
    for sgn in (-1, 1):
        _box_bm(target,
                cx + ux * (sgn * (ww * 0.5 + 0.03)) + nx * inner,
                cy + uy * (sgn * (ww * 0.5 + 0.03)) + ny * inner,
                z, 0.07, recess, wh, rot)
    _box_bm(target, cx + nx * inner, cy + ny * inner, z + wh * 0.5 + 0.03,
            ww + 0.14, recess, 0.07, rot)
    _box_bm(target, cx + nx * inner, cy + ny * inner, z - wh * 0.5 - 0.03,
            ww + 0.14, recess, 0.07, rot)

    # --- room volume behind the opening -----------------------------------
    if interior and bm_room is not None:
        d = R.uniform(1.6, 3.0)
        _box_bm(bm_room, cx - nx * (d * 0.5 + recess), cy - ny * (d * 0.5 + recess),
                z - wh * 0.10, ww + 0.9, d, wh + 1.5, rot)
        # a slab of furniture / clutter catching the light near the glass
        if R.random() < 0.55:
            fh = R.uniform(0.5, 1.1)
            _box_bm(bm_room,
                    cx - nx * (recess + R.uniform(0.45, 1.0)),
                    cy - ny * (recess + R.uniform(0.45, 1.0)),
                    z - wh * 0.5 + fh * 0.5,
                    ww * R.uniform(0.35, 0.85), R.uniform(0.3, 0.7), fh,
                    rot + R.uniform(-0.3, 0.3))

    # T-021: the wall mass is a solid box, so glass set back by `recess` sat INSIDE
    # it and was hidden. The pane now sits just proud of the wall plane, over a
    # dark room-backing quad, with the frame bars standing off it: a window.
    # shell mode (LA): the wall has a real hole here, so the glass sits back in the
    # reveal, in front of the dark room backing, with blinds between them.
    if shell and holes is not None:
        holes.append((s, z, ww, wh))
        bdep = -(recess - 0.02)
        gdep = -(recess - 0.05)
    else:
        bdep, gdep = 0.008, 0.016
    if bm_room is not None:
        _vquad_bm(bm_room, cx + nx * bdep, cy + ny * bdep, z,
                  ux, uy, nx, ny, ww, wh, out=0.0)
    _vquad_bm(bm_glass, cx + nx * gdep, cy + ny * gdep, z,
              ux, uy, nx, ny, ww, wh, out=0.0)

    # blind hanging from the head rail, just behind the glass
    if blinds is not None:
        hr = random.Random((int(abs(cx) * 997) * 73856093)
                           ^ (int(abs(cy) * 997) * 19349663)
                           ^ (int((z + 100.0) * 100) * 83492791))
        if hr.random() < BLIND_P:
            bh = wh * hr.uniform(0.30, 1.0)
            bmat = hr.choice(BLIND_MATS)
            bmb = blinds.get(bmat)
            if bmb is None:
                bmb = blinds[bmat] = bmesh.new()
            bld = bdep + 0.012
            _vquad_bm(bmb, cx + nx * bld, cy + ny * bld,
                      z + wh * 0.5 - bh * 0.5, ux, uy, nx, ny, ww * 0.94, bh, out=0.0)

    # --- mullion / transom so large panes are not single sheets -----------
    if mullion and ww > 1.25:
        _box_bm(bm_frame, cx - nx * (recess - 0.02), cy - ny * (recess - 0.02),
                z, 0.06, 0.06, wh, rot)
    if mullion and wh > 1.9:
        _box_bm(bm_frame, cx - nx * (recess - 0.02), cy - ny * (recess - 0.02),
                z + wh * 0.18, ww, 0.06, 0.06, rot)
    # sill
    _box_bm(bm_sill, cx + nx * 0.09, cy + ny * 0.09, z - wh * 0.5 - 0.07,
            ww + 0.30, 0.20, 0.09, rot)

    # building_detail.Dress: muntins and shutters (LA houses). No R draws.
    if dress is not None:
        dress.window(cx, cy, ux, uy, nx, ny, z, ww, wh, rot, avail=dress_avail,
                     glass_out=(gdep + 0.012) if (shell and holes is not None) else None)

    if balcony and R.random() < 0.55:
        bw = ww + 0.55
        bd = 1.05
        _box_bm(bm_balcony, cx + nx * (bd * 0.5), cy + ny * (bd * 0.5),
                z - wh * 0.5 - 0.10, bw, bd, 0.13, rot)
        # railing: front + two sides + top rail
        fx = cx + nx * bd
        fy = cy + ny * bd
        _box_bm(bm_rail, fx, fy, z - wh * 0.5 + 0.42, bw, 0.06, 0.06, rot)
        _box_bm(bm_rail, fx, fy, z - wh * 0.5 + 0.05, bw, 0.05, 0.05, rot)
        for sgn in (-1, 1):
            sx_ = cx + ux * (sgn * bw * 0.5) + nx * (bd * 0.5)
            sy_ = cy + uy * (sgn * bw * 0.5) + ny * (bd * 0.5)
            _box_bm(bm_rail, sx_, sy_, z - wh * 0.5 + 0.24, 0.05, bd, 0.05, rot)
        for k in range(4):
            t = -bw * 0.5 + bw * (k + 0.5) / 4.0
            _box_bm(bm_rail, cx + ux * t + nx * bd, cy + uy * t + ny * bd,
                    z - wh * 0.5 + 0.24, 0.035, 0.035, 0.42, rot)


AWNING_MATS = ["fabric_red", "fabric_green", "fabric_blue", "fabric_cream",
               "fabric_black"]


def emit_shopfront(bm_frame, bm_glass, bm_bulk, bm_awning, bm_sign,
                   px, py, ux, uy, nx, ny, length, z0, R, style, extras=None,
                   bm_clutter=None):
    """extras (optional) unlocks the T-005 variety passes:
         extras["awnings"]  dict material -> bmesh : awning colour per tenancy
         extras["shutter"]  bmesh                  : closed roll-down shutters
       Without extras the original single-awning behaviour is unchanged."""
    rot = math.atan2(uy, ux)
    ex = extras or {}
    awn_sets = ex.get("awnings")
    shut_bm = ex.get("shutter")
    # --- split the frontage into separate tenancies ----------------------
    # A block is not one shop repeated: it is several businesses of different
    # widths, each with its own bay module, awning depth and door position.
    run = length - 0.8
    units = []
    remaining = run
    while remaining > 3.0:
        u = min(remaining, R.uniform(4.0, 9.5))
        if remaining - u < 3.0:
            u = remaining
        units.append(u)
        remaining -= u
    if not units:
        units = [run]

    cursor = -length * 0.5 + 0.4
    for unit_len in units:
        unit_mid = cursor + unit_len * 0.5
        bay_target = R.uniform(1.8, 3.2)
        bays = max(1, int(unit_len / bay_target))
        bw = unit_len / bays
        sill_h = R.uniform(0.55, 0.95)
        head_h = R.uniform(2.95, 3.55)
        gh = head_h - sill_h

        door_bay = R.randrange(bays)
        # closed tenancy: roll-down security shutter instead of glazing
        closed = (shut_bm is not None and bays >= 1 and
                  R.random() < (0.22 if C.is_la() else 0.14))
        # recessed entry: display windows project, the door stays at the wall
        proud = R.uniform(0.35, 0.60) if (not closed and bays >= 3 and
                                          R.random() < 0.35) else 0.0

        # bulkhead (stall riser) for this tenancy; split around the door when
        # the windows project so the door is never blocked
        if proud:
            for (a, b) in ((cursor, cursor + bw * door_bay),
                           (cursor + bw * (door_bay + 1), cursor + unit_len)):
                if b - a > 0.3:
                    m = (a + b) * 0.5
                    _box_bm(bm_bulk, px + nx * (0.10 + proud * 0.5) + ux * m,
                            py + ny * (0.10 + proud * 0.5) + uy * m,
                            z0 + sill_h * 0.5, b - a - 0.10, 0.24 + proud,
                            sill_h, rot)
            # side returns closing the recess either side of the door bay
            for edge in (cursor + bw * door_bay, cursor + bw * (door_bay + 1)):
                _box_bm(bm_frame, px + nx * (0.10 + proud * 0.5) + ux * edge,
                        py + ny * (0.10 + proud * 0.5) + uy * edge,
                        z0 + head_h * 0.5, 0.10, 0.24 + proud, head_h, rot)
        else:
            _box_bm(bm_bulk, px + nx * 0.10 + ux * unit_mid,
                    py + ny * 0.10 + uy * unit_mid, z0 + sill_h * 0.5,
                    unit_len - 0.18, 0.24, sill_h, rot)

        if closed:
            _box_bm(shut_bm, px + nx * 0.13 + ux * unit_mid,
                    py + ny * 0.13 + uy * unit_mid, z0 + head_h * 0.5,
                    unit_len - 0.20, 0.10, head_h, rot)
            _box_bm(shut_bm, px + nx * 0.19 + ux * unit_mid,
                    py + ny * 0.19 + uy * unit_mid, z0 + head_h + 0.12,
                    unit_len - 0.20, 0.24, 0.30, rot)
            # horizontal slat ribs so it reads as a roll-down shutter
            for k in range(int(head_h / 0.30)):
                _box_bm(shut_bm, px + nx * 0.185 + ux * unit_mid,
                        py + ny * 0.185 + uy * unit_mid, z0 + 0.15 + k * 0.30,
                        unit_len - 0.24, 0.03, 0.05, rot)
        for i in range(0 if closed else bays):
            s = cursor + bw * (i + 0.5)
            off = proud if (proud and i != door_bay) else 0.0
            cx = px + ux * s + nx * off
            cy = py + uy * s + ny * off
            if i == door_bay:
                if C.is_la():
                    _vframe_bm(bm_frame, cx + nx * 0.02, cy + ny * 0.02, z0 + 1.15,
                               ux, uy, min(bw - 0.10, 1.35), 0.14, 2.30, rot, 0.07)
                else:
                    _box_bm(bm_frame, cx + nx * 0.02, cy + ny * 0.02, z0 + 1.15,
                            min(bw - 0.10, 1.35), 0.14, 2.30, rot)
                _vquad_bm(bm_glass, cx, cy, z0 + 1.15, ux, uy, nx, ny,
                          min(bw - 0.26, 1.12), 2.08, out=0.07)
            else:
                if C.is_la():
                    _vframe_bm(bm_frame, cx + nx * 0.02, cy + ny * 0.02,
                               z0 + sill_h + gh * 0.5, ux, uy,
                               bw - 0.10, 0.12, gh + 0.12, rot, 0.08)
                else:
                    _box_bm(bm_frame, cx + nx * 0.02, cy + ny * 0.02,
                            z0 + sill_h + gh * 0.5, bw - 0.10, 0.12, gh + 0.12, rot)
                _vquad_bm(bm_glass, cx, cy, z0 + sill_h + gh * 0.5,
                          ux, uy, nx, ny, bw - 0.24, gh - 0.08, out=0.08)
                # T-013: interior clutter visible through the display glass —
                # a counter near the pane and a taller shelf unit deeper in.
                if bm_clutter is not None and R.random() < 0.75:
                    d1 = R.uniform(0.45, 0.85)
                    _box_bm(bm_clutter, cx - nx * d1, cy - ny * d1,
                            z0 + 0.45, bw * 0.72, 0.45, 0.90, rot)
                    if R.random() < 0.6:
                        d2 = R.uniform(1.0, 1.7)
                        _box_bm(bm_clutter, cx - nx * d2, cy - ny * d2,
                                z0 + 1.0, bw * 0.5, 0.30, 1.9, rot)

        # per-tenancy awning, varied depth, drop and (T-005) colour
        if R.random() < (0.40 if closed else 0.55):
            depth = R.uniform(1.1, 2.1) + proud
            drop = R.uniform(0.35, 0.75)
            az = z0 + head_h + R.uniform(-0.1, 0.25)
            target = bm_awning
            if awn_sets is not None:
                mat = R.choice(AWNING_MATS)
                if mat not in awn_sets:
                    awn_sets[mat] = bmesh.new()
                target = awn_sets[mat]
            _box_bm(target, px + nx * (depth * 0.5) + ux * unit_mid,
                    py + ny * (depth * 0.5) + uy * unit_mid, az,
                    unit_len - 0.3, depth, 0.09, rot)
            _box_bm(target, px + nx * depth + ux * unit_mid,
                    py + ny * depth + uy * unit_mid, az - drop * 0.5,
                    unit_len - 0.3, 0.07, drop, rot)

        # fascia above this unit
        _box_bm(bm_sign, px + nx * 0.14 + ux * unit_mid,
                py + ny * 0.14 + uy * unit_mid,
                z0 + head_h + R.uniform(0.35, 0.65),
                unit_len - 0.25, 0.16, R.uniform(0.60, 0.95), rot)
        cursor += unit_len


def emit_fire_escape(bm, px, py, ux, uy, nx, ny, length, z0, floors, R):
    rot = math.atan2(uy, ux)
    fx = px + nx * 1.15
    fy = py + ny * 1.15
    for f in range(floors):
        z = z0 + GROUND_H + f * FLOOR_H + 0.10
        _box_bm(bm, fx, fy, z, 2.60, 1.10, 0.07, rot)
        # railings
        _box_bm(bm, fx + nx * 0.52, fy + ny * 0.52, z + 0.55, 2.60, 0.05, 0.05, rot)
        _box_bm(bm, fx + nx * 0.52, fy + ny * 0.52, z + 0.20, 2.60, 0.04, 0.04, rot)
        for sgn in (-1, 1):
            _box_bm(bm, fx + ux * (sgn * 1.28), fy + uy * (sgn * 1.28),
                    z + 0.35, 0.05, 1.05, 0.05, rot)
        # stair flight to the next level
        if f < floors - 1:
            for k in range(7):
                t = k / 7.0
                _box_bm(bm,
                        fx + ux * (-1.0 + 2.0 * t) + nx * 0.0,
                        fy + uy * (-1.0 + 2.0 * t) + ny * 0.0,
                        z + 0.10 + t * (FLOOR_H - 0.20),
                        0.34, 0.30, 0.05, rot)


def emit_ac_units(bm, px, py, ux, uy, nx, ny, length, z0, height, R, count,
                  ground_h=None):
    rot = math.atan2(uy, ux)
    gh = GROUND_H if ground_h is None else ground_h
    for i in range(count):
        s = R.uniform(-length * 0.42, length * 0.42)
        z = z0 + R.uniform(gh + 1.0, max(gh + 1.2, height - 1.2))
        if C.is_la() and height < gh + 2.0:
            # a one-storey building has no upper wall to hang a unit on (they used
            # to float above the roof); it gets a condenser on the ground instead.
            # The draw above is kept so the random stream is unchanged.
            z = z0 + 0.45
        cx = px + ux * s + nx * 0.30
        cy = py + uy * s + ny * 0.30
        _box_bm(bm, cx, cy, z, 0.62, 0.42, 0.52, rot)
        _box_bm(bm, cx + nx * 0.24, cy + ny * 0.24, z, 0.50, 0.06, 0.40, rot)


# -----------------------------------------------------------------------------
# main building emitter
# -----------------------------------------------------------------------------
# -----------------------------------------------------------------------------
# facade rhythm (T-003)
# -----------------------------------------------------------------------------
# Per-building scale jitter already lives in emit_building. These tables and
# helpers add what that cannot: variation *within* a facade, ribbon glazing and
# style-dependent blank party walls.

# Chance a building gets continuous ribbon glazing instead of punched openings.
# Only styles where a horizontal band is plausible appear here.
RIBBON_P = {
    "concrete_panel": 0.40, "brick_modern": 0.20, "modern_la": 0.35,
    "industrial": 0.45, "warehouse": 0.50, "stucco_white": 0.06,
    "dingbat": 0.05,
}

# Chance a building has one blank party wall. Dense old stock has them often;
# a glass tower almost never does.
BLANK_FACE_P = {
    "curtain": 0.08, "stone_old": 0.70, "brick_old": 0.70,
    "brick_modern": 0.55, "plaster": 0.60, "plaster_pink": 0.60,
    "plaster_teal": 0.60, "concrete_panel": 0.45, "industrial": 0.50,
    "warehouse": 0.55, "strip_mall": 0.60,
}
BLANK_FACE_DEFAULT = 0.45

# Weighted by repetition: most buildings stay regular, a minority get a
# distinctive rhythm.
RHYTHMS = ("even", "even", "even", "even", "even",
           "paired", "paired", "varied", "varied", "stair")


def _bay_plan(length, cols, ww, rhythm, floors, R):
    """Per-bay layout for one punched facade.

    Returns a list of [centre offset, width multiplier, is_stair_window].  The
    plan is made once per facade, so every floor shares it and openings stay
    vertically aligned, while neighbouring bays can differ.
    """
    step = length / cols
    room = max(0.5, step - 0.45)            # widest opening a bay can hold
    bays = [[-length * 0.5 + step * (c + 0.5), 1.0, False]
            for c in range(cols)]
    if rhythm == "paired" and cols >= 4:
        # windows grouped in twos, with wider piers between the pairs
        shift = max(0.0, min(step * 0.22, (step - ww - 0.45) * 0.5))
        for c in range(cols - (cols % 2)):
            bays[c][0] += shift if c % 2 == 0 else -shift
    elif rhythm == "varied" and cols >= 3:
        for b in bays:
            b[1] = R.choice((0.8, 1.0, 1.0, 1.0, 1.2))
    elif rhythm == "stair" and cols >= 4 and floors >= 3:
        # one narrow stair-core window per half-landing, away from the corners
        k = R.randint(1, cols - 2)
        bays[k][1] = 0.5
        bays[k][2] = True
    for b in bays:
        if ww * b[1] > room:                # never let neighbours collide
            b[1] = room / ww
    return bays


def _ribbon_plan(length, R):
    """Segments (centre offset, width) of a continuous ribbon window run, or
    None when the facade is too short to carry one."""
    margin = 0.8
    usable = length - 2.0 * margin
    if usable < 4.0:
        return None
    n = max(1, int(round(usable / R.uniform(2.6, 3.8))))
    seg = usable / n
    pier = 0.30                              # mullion between segments
    return [(-usable * 0.5 + seg * (i + 0.5), seg - pier) for i in range(n)]


def emit_building(name, rect, height, style, collection, R, base_z=BASE_Z,
                  detail=1.0, ground_floor=True, ground_h=None, dress=None,
                  parapet=True):
    """ground_h: ground-storey height (default GROUND_H, the commercial 4.2 m; LA
    houses pass 3.1).  dress: a building_detail.Dress for muntins / shutters / a
    real front door.  parapet=False leaves the roof edge bare for a pitched roof."""
    x0, y0, x1, y1 = rect
    w = x1 - x0
    h = y1 - y0
    if w < 3.0 or h < 3.0:
        return None
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    st = STYLES[style]
    gh = GROUND_H if ground_h is None else ground_h

    bm_wall = bmesh.new()
    bm_frame = bmesh.new()
    bm_glass = bmesh.new()
    bm_sill = bmesh.new()
    bm_balcony = bmesh.new()
    bm_rail = bmesh.new()
    bm_plinth = bmesh.new()
    bm_cornice = bmesh.new()
    bm_shop_bulk = bmesh.new()
    bm_awning = bmesh.new()
    awning_sets = {}                 # T-005: one mesh per awning colour
    blind_sets = {}                  # T-021: blinds behind the glass, one mesh per colour
    bm_shutter = bmesh.new()         # T-005: closed roll-down shutters
    bm_sign = bmesh.new()
    bm_ac = bmesh.new()
    bm_fire = bmesh.new()
    bm_reveal = bmesh.new()
    bm_room = bmesh.new()

    # main mass. LA: a shell (wall panels around real window openings, built after
    # the facade loop) instead of a solid box, so reveals and rooms are visible.
    shell = C.is_la()
    face_holes = {}
    if not shell:
        _box_bm(bm_wall, cx, cy, base_z + height * 0.5, w, h, height)

    # plinth
    _box_bm(bm_plinth, cx, cy, base_z + 0.35, w + 0.16, h + 0.16, 0.70)

    # cornice + parapet
    if not parapet:
        pass                                   # pitched roof: building_detail builds the eaves
    elif C.is_la():
        # LA: hollow parapet rings so the roof deck (roofs.py) shows through
        if st["cornice"] > 0.5:
            _ring_bm(bm_cornice, cx, cy, base_z + height + 0.15,
                     w + 0.42, h + 0.42, 0.30, 0.45)
            _ring_bm(bm_cornice, cx, cy, base_z + height + 0.38,
                     w + 0.24, h + 0.24, 0.16, 0.30)
        else:
            _ring_bm(bm_cornice, cx, cy, base_z + height + 0.22,
                     w + 0.10, h + 0.10, 0.45, 0.25)
    else:
        if st["cornice"] > 0.5:
            _box_bm(bm_cornice, cx, cy, base_z + height + 0.16,
                    w + 0.42, h + 0.42, 0.34)
            _box_bm(bm_cornice, cx, cy, base_z + height + 0.34,
                    w + 0.24, h + 0.24, 0.16)
        _box_bm(bm_cornice, cx, cy, base_z + height + 0.05,
                w + 0.10, h + 0.10, 0.12)

    # floors / columns
    usable = height - (gh if ground_floor else 0.0)
    floors = max(1, int(usable // FLOOR_H))
    if floors < 1:
        floors = 1

    glass_mat = R.choice(["glass_refl", "glass_refl", "glass_refl_green", "glass_dirty"]
                         if C.is_la() and C.CONFIG.get("time") != "night"
                         else ["glass", "glass", "glass_dark", "glass_dirty"])

    # --- per-building facade rhythm --------------------------------------
    # Real elevations are not one window repeated. Each building draws its own
    # proportions once, so neighbours in the same style still differ, and a
    # few get a blank party wall or a piano-nobile band.
    jitter_w = R.uniform(0.84, 1.22)
    jitter_h = R.uniform(0.88, 1.18)
    jitter_cols = R.uniform(0.86, 1.18)
    recess = R.uniform(0.14, 0.34)
    tall_ground_band = R.random() < 0.35      # taller windows on the first floor
    top_band = R.random() < 0.30              # squatter windows on the top floor
    # T-003: style-dependent blank party wall, ribbon glazing, bay rhythm
    blank_p = BLANK_FACE_P.get(style, BLANK_FACE_DEFAULT)
    blank_wall_face = R.randint(0, 3) if R.random() < blank_p else -1
    ribbon_bldg = R.random() < RIBBON_P.get(style, 0.0)
    if dress is not None:
        blank_wall_face = -1          # a house with side yards has no party wall
        ribbon_bldg = False
    ribbon_h = st["win_h"] * jitter_h * R.uniform(0.55, 0.75)
    rhythm = R.choice(RHYTHMS)

    mural_sets = {}
    for (face_i, (px, py, ux, uy, nx, ny, length)) in enumerate(_facades(rect)):
        rot = math.atan2(uy, ux)
        if face_i == blank_wall_face and length > 7.0:
            if C.is_la():
                _emit_mural(mural_sets, name, face_i, px, py, ux, uy, nx, ny,
                            length, height, base_z)
            continue                           # blank party wall
        cols = max(1, int(length // (st["cols"] * jitter_cols)))
        win_w = st["win_w"] * jitter_w
        win_h = st["win_h"] * jitter_h
        ribbon = _ribbon_plan(length, R) if ribbon_bldg else None
        bays = (None if ribbon is not None
                else _bay_plan(length, cols, win_w, rhythm, floors, R))
        if dress is not None:
            dress.begin_facade(length / cols, face_i == 0)    # face 0 is the street side

        # ---- upper floors
        for f in range(floors):
            z = base_z + (gh if ground_floor else 0.0) + f * FLOOR_H + 1.45
            if z + win_h * 0.5 > base_z + height - 0.4:
                continue
            if ribbon is not None:
                # continuous band: short, wide segments split by piers
                for (s, rw) in ribbon:
                    if detail < 1.0 and R.random() > detail:
                        continue
                    emit_window(bm_frame, bm_glass, bm_sill, bm_balcony, bm_rail,
                                px, py, ux, uy, nx, ny, s, z, rw, ribbon_h,
                                style, R, balcony=False,
                                bm_reveal=bm_reveal, bm_room=bm_room,
                                recess=recess, interior=(f < 6), blinds=blind_sets,
                                holes=face_holes.setdefault(face_i, []) if shell else None,
                                shell=shell)
                continue
            fw, fh = win_w, win_h
            if tall_ground_band and f == 0:
                fh *= 1.26
            elif top_band and f == floors - 1:
                fh *= 0.80
            for (s, wm, stair) in bays:
                if detail < 1.0 and R.random() > detail:
                    continue
                zz = z
                if stair:
                    # stair-core window sits on the half-landing between floors
                    zz = z + FLOOR_H * 0.5
                    if f >= floors - 1 or zz + fh * 0.5 > base_z + height - 0.4:
                        continue
                elif R.random() < 0.035:
                    # occasional bricked-up or blanked opening breaks the grid
                    continue
                cw = fw * wm * R.uniform(0.95, 1.05)
                emit_window(bm_frame, bm_glass, bm_sill, bm_balcony, bm_rail,
                            px, py, ux, uy, nx, ny, s, zz, cw, fh,
                            style, R,
                            balcony=(not stair and st["balcony"] > 0.3
                                     and R.random() < st["balcony"]),
                            bm_reveal=bm_reveal, bm_room=bm_room, recess=recess,
                            interior=(f < 6), blinds=blind_sets, dress=dress,
                            holes=face_holes.setdefault(face_i, []) if shell else None,
                            shell=shell)
        # ---- ground floor
        if ground_floor:
            if st["shop"] > 0.3 and R.random() < st["shop"]:
                emit_shopfront(bm_frame, bm_glass, bm_shop_bulk, bm_awning,
                               bm_sign, px, py, ux, uy, nx, ny,
                               length - 0.5, base_z, R, style,
                               extras={"awnings": awning_sets,
                                       "shutter": bm_shutter},
                               bm_clutter=bm_room)
            elif dress is not None:
                if face_i == 0:
                    # LA house, street side: a real front door (surround, stoop,
                    # hood) and two ground-floor windows built like every other
                    # window (reveal, sill, room behind the glass), not flat cards.
                    dress.door(px, py, ux, uy, nx, ny, base_z, length)
                    if length > 5.0:
                        for sgn in (-1, 1):
                            s2 = sgn * min(length * 0.28, 3.2)
                            emit_window(bm_frame, bm_glass, bm_sill, bm_balcony,
                                        bm_rail, px, py, ux, uy, nx, ny, s2,
                                        base_z + 1.55, win_w, win_h, style, R,
                                        balcony=False, bm_reveal=bm_reveal,
                                        bm_room=bm_room, recess=recess,
                                        interior=True, blinds=blind_sets,
                                        dress=dress, dress_avail=abs(s2) - 0.72)
                elif bays is not None:
                    # side and rear walls: a ground-floor row on the same bay
                    # plan as the floor above, and no second front door
                    for (s, wm, stair) in bays:
                        if stair:
                            continue
                        emit_window(bm_frame, bm_glass, bm_sill, bm_balcony, bm_rail,
                                    px, py, ux, uy, nx, ny, s, base_z + 1.55,
                                    win_w * wm, win_h, style, R, balcony=False,
                                    bm_reveal=bm_reveal, bm_room=bm_room,
                                    recess=recess, interior=True,
                                    blinds=blind_sets, dress=dress)
            else:
                # residential entry: door + two windows
                s = 0.0
                _box_bm(bm_frame, px + nx * 0.03, py + ny * 0.03, base_z + 1.05,
                        1.25, 0.14, 2.30, rot)
                _vquad_bm(bm_glass, px, py, base_z + 1.05, ux, uy, nx, ny,
                          1.05, 2.10, out=0.09)
                for sgn in (-1, 1):
                    s2 = sgn * min(length * 0.28, 3.2)
                    _box_bm(bm_frame, px + ux * s2 + nx * 0.02,
                            py + uy * s2 + ny * 0.02, base_z + 1.55,
                            win_w + 0.16, 0.12, win_h + 0.16, rot)
                    _vquad_bm(bm_glass, px + ux * s2, py + uy * s2, base_z + 1.55,
                              ux, uy, nx, ny, win_w, win_h, out=0.08)
        # ---- fire escape on one street facade
        if st["fire"] > 0.0 and R.random() < st["fire"] and length > 6.0:
            emit_fire_escape(bm_fire, px, py, ux, uy, nx, ny, length,
                             base_z, floors, R)
            break
        # ---- AC units
        if R.random() < 0.5 and length > 5.0:
            emit_ac_units(bm_ac, px, py, ux, uy, nx, ny, length, base_z,
                          height, R, R.randint(1, 3), ground_h=gh)

    objs = []
    if shell:
        for fi, (qx, qy, qux, quy, qnx, qny, qlen) in enumerate(_facades(rect)):
            _shell_wall(bm_wall, qx, qy, qux, quy, qnx, qny, qlen,
                        base_z, base_z + height, face_holes.get(fi, []))
        vs = [bm_wall.verts.new((x, y, base_z + height))
              for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        bm_wall.faces.new(vs)                                   # roof cap, faces up
        objs.append(_mesh(name + "_Mass", bm_wall, st["wall"], collection, recalc=False))
    else:
        objs.append(_mesh(name + "_Mass", bm_wall, st["wall"], collection))
    if len(bm_plinth.faces):
        objs.append(_mesh(name + "_Plinth", bm_plinth, st["plinth"], collection))
    if len(bm_cornice.faces):
        objs.append(_mesh(name + "_Cornice", bm_cornice, st["sill"], collection))
    if len(bm_frame.faces):
        objs.append(_mesh(name + "_Frames", bm_frame, st["frame"], collection))
    if len(bm_reveal.faces):
        objs.append(_mesh(name + "_Reveals", bm_reveal, st["sill"], collection))
    if len(bm_room.faces):
        # interiors are built last and shaded dark, so they only read as depth
        objs.append(_mesh(name + "_Interiors", bm_room, "interior_dark", collection))
    if len(bm_glass.faces):
        objs.append(_mesh(name + "_Glass", bm_glass, glass_mat, collection))
    if len(bm_sill.faces):
        objs.append(_mesh(name + "_Sills", bm_sill, st["sill"], collection))
    if len(bm_balcony.faces):
        objs.append(_mesh(name + "_Balconies", bm_balcony, "concrete", collection))
    if len(bm_rail.faces):
        objs.append(_mesh(name + "_Railings", bm_rail, "metal_dark", collection))
    if len(bm_shop_bulk.faces):
        bulk_mat = st["frame"]
        if C.is_la():
            # LA stall risers are tile / brick / painted concrete, not black
            # diamond plate. Chosen from the building name (not from R).
            bulk_mat = ("stone_dark", "brick", "brick_dark", "concrete_panel",
                        "stucco_terracotta")[_name_hash(name, 7) % 5]
        objs.append(_mesh(name + "_ShopBulk", bm_shop_bulk, bulk_mat, collection))
    if len(bm_awning.faces):
        objs.append(_mesh(name + "_Awnings", bm_awning,
                          R.choice(["fabric_red", "fabric_green"]), collection))
    for mat, abm in awning_sets.items():
        if len(abm.faces):
            objs.append(_mesh(name + "_Awnings_" + mat.split("_")[-1], abm, mat, collection))
        else:
            abm.free()
    for bmat, bbm in blind_sets.items():
        if len(bbm.faces):
            objs.append(_mesh(name + "_Blinds_" + bmat.split("_")[-1], bbm, bmat, collection))
        else:
            bbm.free()
    if len(bm_shutter.faces):
        objs.append(_mesh(name + "_Shutters", bm_shutter,
                          "metal_shutter" if C.is_la() else "metal_galv", collection))
    else:
        bm_shutter.free()
    for mmat, mbm in mural_sets.items():
        if len(mbm.faces):
            objs.append(_mesh("{}_Mural_{}".format(name, mmat), mbm, mmat, collection))
        else:
            mbm.free()
    if len(bm_sign.faces):
        sign_mat = "metal_dark"
        if C.is_la():
            # LA fascia / sign bands are mostly light painted stucco; keep some
            # dark ones (1 in 5) for variety.
            sign_mat = ("stucco_white", "stucco_cream", "paint_white", "plaster",
                        "stucco_butter", "metal_dark", "stucco_sage",
                        "stucco_sky", "paint_white", "stucco_peach")[_name_hash(name, 13) % 10]
        objs.append(_mesh(name + "_SignBand", bm_sign, sign_mat, collection))
    if len(bm_ac.faces):
        objs.append(_mesh(name + "_ACUnits", bm_ac, "metal_galv", collection))
    if len(bm_fire.faces):
        objs.append(_mesh(name + "_FireEscape", bm_fire, "metal_dark", collection))
    if dress is not None:
        dobj = dress.flush(name + "_Dress", collection)
        if dobj is not None:
            objs.append(dobj)

    # "gh" lets lighting / facade_detail / damage find the real window rows
    return {"name": name, "rect": rect, "height": height, "style": style,
            "objects": objs, "floors": floors, "gh": gh}


# -----------------------------------------------------------------------------
# standalone demo: one building of each style on a row
# -----------------------------------------------------------------------------
if __name__ == "__main__":
    C.bootstrap(banner="M4 BUILDING CORE")
    C.build_all_materials()
    collection = C.col("CITY_Buildings")
    R = rng("demo_core")
    x = -60.0
    for i, style in enumerate(sorted(STYLES)):
        rect = (x, -8.0, x + 18.0, 8.0)
        emit_building("Demo_{}".format(style), rect,
                      12.0 + i * 3.0, style, collection, R)
        x += 22.0
    C.report()