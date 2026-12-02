# =============================================================================
#  CITY BUILD  --  BUILDING DETAIL  (LA low-rise realism pass, T-029)
#
#  What this adds to the LA look's houses, all driven from buildings_types /
#  buildings_core through three small hooks:
#
#    pitched_roof()  hip and gable roofs with eave / rake overhang, a thick wood
#                    fascia, ridge cap, wall-coloured gable ends, gable vents and
#                    a chimney.  Replaces the old bare prism (one ridge direction,
#                    no overhang, tile-coloured gable ends).
#    yard()          a dry lawn over the lot, a front walk, foundation shrubs.
#    Dress           per-house window and door dressing: muntins, louvred
#                    shutters, a panelled door with surround, stoop and hood.
#
#  Design rules, because nine agents share this repo:
#    * Nothing here touches another module's random stream.  Every choice is
#      drawn from pos_rng(), a hash of the lot position, so adding or tuning a
#      detail never reshuffles any other building in the city.
#    * Meshes are multi-material (one object per house per concern) so the
#      object count grows by ~3 per house, not ~15.
#    * Muntins are flat strips (2 triangles) rather than boxes; they read the
#      same from a street and cost a twelfth as much.
#
#  Standalone self-test:  blender -b -P tools/test_building_detail.py
# =============================================================================
import math
import random

import bpy
import bmesh

import core as C

# new materials; C.M() builds any PALETTE entry lazily, so import order does not
# matter even though master builds the library before importing building modules.
for _name, _spec in {
    "shutter_green": dict(base="#2f4a3a", roughness=0.62, bump=0.12, grime=0.2, var_noise=3),
    "shutter_brown": dict(base="#4a3526", roughness=0.66, bump=0.12, grime=0.2, var_noise=3),
    "shutter_navy":  dict(base="#2d3b52", roughness=0.62, bump=0.12, grime=0.2, var_noise=3),
    "shutter_black": dict(base="#202124", roughness=0.58, bump=0.10, grime=0.2, var_noise=3),
    "door_oxblood":  dict(base="#5b2a24", roughness=0.55, bump=0.14, grime=0.2, var_noise=3),
    "door_teal":     dict(base="#2f5560", roughness=0.55, bump=0.14, grime=0.2, var_noise=3),
    "door_wood":     dict(base="#5a3a22", roughness=0.62, bump=0.30, grime=0.3, var_noise=6),
    "door_green":    dict(base="#2f4a3a", roughness=0.55, bump=0.14, grime=0.2, var_noise=3),
    "brass":         dict(base="#b08d3c", roughness=0.35, metallic=0.9, bump=0.05, grime=0.2, var_noise=2),
}.items():
    C.PALETTE.setdefault(_name, _spec)

SHUTTER_MATS = ["shutter_green", "shutter_green", "shutter_brown", "shutter_navy", "shutter_black"]
DOOR_MATS = ["door_wood", "door_wood", "door_oxblood", "door_teal", "door_green"]

LAWN_Z = 0.025          # lawn sits just over the lot slab (0.006)
SIDEWALK_Z = 0.15       # front walk is flush with the sidewalk


def pos_rng(x, y, z=0.0, salt=0):
    """Deterministic RNG from a position.  The same trick T-021 uses for blinds:
    independent of every module's stream, stable across runs and seeds."""
    h = ((int(round(x * 50.0)) * 73856093)
         ^ (int(round(y * 50.0)) * 19349663)
         ^ (int(round((z + 100.0) * 50.0)) * 83492791)
         ^ (salt * 2654435761))
    return random.Random(h & 0xFFFFFFFFFFFF)


# -----------------------------------------------------------------------------
# multi-material mesh helper
# -----------------------------------------------------------------------------
class MM:
    """One bmesh with several material slots.  Faces get their slot from the
    material active when they were made."""

    def __init__(self):
        self.bm = bmesh.new()
        self.mats = []

    def _slot(self, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        return self.mats.index(mat)

    def mark(self):
        return len(self.bm.faces)

    def assign(self, n0, mat):
        idx = self._slot(mat)
        self.bm.faces.ensure_lookup_table()
        for f in self.bm.faces[n0:]:
            f.material_index = idx

    def empty(self):
        return len(self.bm.faces) == 0

    def box(self, mat, cx, cy, cz, sx, sy, sz, rot=0.0):
        n0 = self.mark()
        ca, sa = math.cos(rot), math.sin(rot)
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        bot, top = [], []
        for (px, py) in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)):
            wx = cx + px * ca - py * sa
            wy = cy + px * sa + py * ca
            bot.append(self.bm.verts.new((wx, wy, cz - hz)))
            top.append(self.bm.verts.new((wx, wy, cz + hz)))
        self.bm.faces.new(list(reversed(bot)))
        self.bm.faces.new(top)
        for i in range(4):
            j = (i + 1) % 4
            self.bm.faces.new((bot[i], bot[j], top[j], top[i]))
        self.assign(n0, mat)

    def poly(self, mat, pts):
        n0 = self.mark()
        self.bm.faces.new([self.bm.verts.new(p) for p in pts])
        self.assign(n0, mat)

    def slab(self, top_mat, under_mat, pts, t, skirt):
        """A thin plate whose upper surface is the polygon `pts`.  `skirt` says
        which edges get a vertical edge band (the fascia).  Shared ridge / hip
        edges get none, and weld() closes the shell afterwards."""
        n = len(pts)
        top = [self.bm.verts.new(p) for p in pts]
        bot = [self.bm.verts.new((p[0], p[1], p[2] - t)) for p in pts]
        n0 = self.mark()
        self.bm.faces.new(top)
        self.assign(n0, top_mat)
        n0 = self.mark()
        self.bm.faces.new(list(reversed(bot)))
        self.assign(n0, under_mat)
        for i in range(n):
            if skirt[i]:
                j = (i + 1) % n
                n0 = self.mark()
                self.bm.faces.new((top[j], top[i], bot[i], bot[j]))
                self.assign(n0, under_mat)

    def blob(self, mat, cx, cy, cz, sx, sy, sz, R):
        """A rough shrub: a jittered icosphere."""
        n0 = self.mark()
        res = bmesh.ops.create_icosphere(self.bm, subdivisions=1, radius=1.0)
        verts = [v for v in res["verts"]]
        for v in verts:
            v.co.x = v.co.x * sx * R.uniform(0.85, 1.15) + cx
            v.co.y = v.co.y * sy * R.uniform(0.85, 1.15) + cy
            v.co.z = max(0.0, v.co.z) * sz * R.uniform(0.85, 1.15) + cz
        for f in {f for v in verts for f in v.link_faces}:
            f.smooth = True                     # soft foliage, not a faceted rock
        self.assign(n0, mat)

    def emit(self, name, collection, weld=False, smooth=False):
        if self.empty():
            self.bm.free()
            return None
        if weld:
            bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-4)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name + "_mesh")
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(C.M(m))
        if smooth:
            for p in me.polygons:
                p.use_smooth = True
        ob = bpy.data.objects.new(name, me)
        C.link_object(ob, collection)
        return ob


# -----------------------------------------------------------------------------
# pitched roofs
# -----------------------------------------------------------------------------
def choose_roof(h, w, d):
    """(kind, axis) for a house footprint; kind is flat | hip | gable.

    Flat stucco boxes stay a minority, as in the reference photos.  Hip roofs
    ridge along the long side; side gables have eaves to the street; front
    gables put the gable end on the street.  Axis 'x' runs E-W, 'y' N-S, and the
    street is the south (y0) side.
    """
    r = h.random()
    if r < 0.16:
        return "flat", None
    if r < 0.16 + 0.46:
        return "hip", ("x" if w >= d else "y")
    if r < 0.16 + 0.46 + 0.20:
        return "gable", "x"            # side gable: eaves face the street
    return "gable", "y"                # front gable


def pitched_roof(name, rect, eave_z, wall_mat, kind, axis, collection, h):
    """Build a hip or gable roof on a rectangular house.

    eave_z is the top of the walls.  Returns a dict describing the roof so that
    roofs.py can keep flat-roof clutter off it, or None for kind == 'flat'.
    """
    if kind == "flat":
        return None
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5
    w, d = x1 - x0, y1 - y0
    A, Bh = (w * 0.5, d * 0.5) if axis == "x" else (d * 0.5, w * 0.5)

    def W(a, b, z):
        return (cx + a, cy + b, z) if axis == "x" else (cx + b, cy + a, z)

    ov = h.uniform(0.45, 0.75)                   # eave overhang
    rk = h.uniform(0.25, 0.40)                   # gable rake overhang
    t = 0.13                                     # slab thickness
    tn = h.uniform(0.38, 0.50)                   # tan(pitch): ~21-27 degrees
    tn = min(tn, 2.5 / max(Bh, 1.0))             # never a steeple on a deep house
    fascia = h.choice(["wood", "wood", "trim_white"])

    z_top0 = eave_z + 0.04                       # roof surface where it meets the wall
    z_e = z_top0 - ov * tn                       # roof surface at the eave edge
    zr = z_top0 + Bh * tn                        # ridge

    mm = MM()
    ridge_half = 0.0

    if kind == "gable":
        ridge_half = A + rk
        for s in (1, -1):
            mm.slab("roof_tile", fascia,
                    [W(-A - rk, s * (Bh + ov), z_e), W(A + rk, s * (Bh + ov), z_e),
                     W(A + rk, 0.0, zr), W(-A - rk, 0.0, zr)],
                    t, [True, True, False, True])
        for e in (1, -1):                        # gable ends, in the wall's own material
            mm.poly(wall_mat, [W(e * A, -Bh, eave_z), W(e * A, Bh, eave_z),
                               W(e * A, 0.0, zr - 0.06)])
            if Bh * tn > 1.1:                    # louvred vent near the apex
                vz = zr - 0.06 - 0.55
                mm.poly("interior_dark",
                        [W(e * (A + 0.012), -0.24, vz - 0.17), W(e * (A + 0.012), 0.24, vz - 0.17),
                         W(e * (A + 0.012), 0.24, vz + 0.17), W(e * (A + 0.012), -0.24, vz + 0.17)])
        mm.box("roof_tile", cx, cy, zr + 0.06,
               *( (2 * (A + rk) + 0.1, 0.26, 0.14) if axis == "x"
                  else (0.26, 2 * (A + rk) + 0.1, 0.14) ), rot=0.0)
    else:                                        # hip
        AE, BE = A + ov, Bh + ov
        L = A - Bh                               # half-length of the ridge
        ridge_half = max(0.0, L)
        if L < 0.05:                             # square plan: a pyramid
            apex = W(0.0, 0.0, zr)
            corners = [W(-AE, -BE, z_e), W(AE, -BE, z_e), W(AE, BE, z_e), W(-AE, BE, z_e)]
            for i in range(4):
                mm.slab("roof_tile", fascia, [corners[i], corners[(i + 1) % 4], apex],
                        t, [True, False, False])
        else:
            for s in (1, -1):
                mm.slab("roof_tile", fascia,
                        [W(-AE, s * BE, z_e), W(AE, s * BE, z_e), W(L, 0.0, zr), W(-L, 0.0, zr)],
                        t, [True, False, False, False])
            for e in (1, -1):
                mm.slab("roof_tile", fascia,
                        [W(e * AE, -BE, z_e), W(e * AE, BE, z_e), W(e * L, 0.0, zr)],
                        t, [True, False, False])
            mm.box("roof_tile", cx, cy, zr + 0.06,
                   *( (2 * L + 0.3, 0.26, 0.14) if axis == "x" else (0.26, 2 * L + 0.3, 0.14) ),
                   rot=0.0)

    # chimney: stucco stack through the slope, concrete cap
    has_chimney = h.random() < 0.55 and (kind == "gable" or ridge_half >= 1.6)
    if has_chimney:
        span = (A * 0.55) if kind == "gable" else (ridge_half * 0.7)
        a_c = h.uniform(-span, span)
        b_c = h.choice([-1, 1]) * h.uniform(0.3, max(0.4, min(1.3, Bh * 0.55)))
        cw = 0.78
        z_low = zr - (abs(b_c) + cw * 0.5) * tn - 0.12
        z_top = zr + 0.95
        px, py, _ = W(a_c, b_c, 0.0)
        mm.box(wall_mat, px, py, (z_low + z_top) * 0.5, cw, cw, z_top - z_low)
        mm.box("concrete", px, py, z_top + 0.06, cw + 0.22, cw + 0.22, 0.12)

    ob = mm.emit(name + "_Roof", collection, weld=True)
    return {"kind": kind, "axis": axis, "ridge_z": zr, "ridge_half": ridge_half,
            "cx": cx, "cy": cy, "chimney": has_chimney, "object": ob}


# -----------------------------------------------------------------------------
# yard: lawn, front walk, foundation shrubs
# -----------------------------------------------------------------------------
def yard(name, lot, bldg, collection, h):
    """Dry lawn over the whole lot, a concrete walk flush with the sidewalk, and
    a few shrubs against the front wall (reference: la_residential_day.jpg)."""
    lx0, ly0, lx1, ly1 = lot
    bx0, by0, bx1, by1 = bldg
    cx = (bx0 + bx1) * 0.5
    mm = MM()
    mm.poly("grass_dry", [(lx0, ly0, LAWN_Z), (lx1, ly0, LAWN_Z),
                          (lx1, ly1, LAWN_Z), (lx0, ly1, LAWN_Z)])
    front = by0 - ly0
    if front > 0.6:
        zc = (LAWN_Z + SIDEWALK_Z) * 0.5
        mm.box("concrete", cx, ly0 + front * 0.5, zc, 1.15, front + 0.1, SIDEWALK_Z - LAWN_Z)
    n = h.choice([2, 3, 3, 4])
    for _ in range(n):
        side = h.choice([-1, 1])
        sx = h.uniform(0.95, max(1.0, (bx1 - bx0) * 0.5 - 0.5))
        x = cx + side * sx
        y = by0 - h.uniform(0.45, 0.8)
        if y < ly0 + 0.5:
            continue
        r = h.uniform(0.35, 0.6)
        mm.blob("foliage_dark" if h.random() < 0.5 else "foliage", x, y, LAWN_Z,
                r, r, h.uniform(0.45, 0.8), h)
    return mm.emit(name + "_Yard", collection)


# -----------------------------------------------------------------------------
# window and door dressing
# -----------------------------------------------------------------------------
class Dress:
    """Per-house dressing.  Created by buildings_types, handed to emit_building,
    which calls begin_facade() / window() / door() and finally flush()."""

    def __init__(self, bx, by, muntin_mat="trim_white", shutters_ok=True):
        h = pos_rng(bx, by, 0.0, salt=11)
        self.h = h
        self.mm = MM()
        self.muntin_mat = muntin_mat
        self.pattern = h.choice(["sash", "grid", "grid", "none"])
        self.shutter_mat = h.choice(SHUTTER_MATS) if (shutters_ok and h.random() < 0.46) else None
        self.door_mat = h.choice(DOOR_MATS)
        self.hood = h.random() < 0.6
        self.step = 3.0
        self.front = False
        self.n_shutters = self.n_muntins = 0

    def begin_facade(self, step, front):
        self.step = step
        self.front = front

    # one window ---------------------------------------------------------------
    def window(self, cx, cy, ux, uy, nx, ny, z, ww, wh, rot, avail=None, glass_out=None):
        mm = self.mm
        gout = 0.034 if glass_out is None else glass_out     # shell walls: muntins sit on the recessed glass
        if ww >= 0.7 and wh >= 0.9 and self.pattern != "none":
            mat = self.muntin_mat
            bar = 0.032
            nv = 2 if ww > 1.0 else 1
            for k in range(nv):
                t = -ww * 0.5 + ww * (k + 1) / (nv + 1)
                self._flat(mat, cx + ux * t, cy + uy * t, z, ux, uy, nx, ny, bar, wh, gout)
            if self.pattern == "sash":
                self._flat(mat, cx, cy, z, ux, uy, nx, ny, ww, 0.055, gout + 0.002)     # meeting rail
                for dz in (-wh * 0.25, wh * 0.25):
                    self._flat(mat, cx, cy, z + dz, ux, uy, nx, ny, ww, bar, gout)
            else:
                nh = max(1, int(round(wh / 0.5)) - 1)
                for k in range(nh):
                    dz = -wh * 0.5 + wh * (k + 1) / (nh + 1)
                    self._flat(mat, cx, cy, z + dz, ux, uy, nx, ny, ww, bar, gout)
            self.n_muntins += 1
        # louvred shutters, street side only, and only where the bay has room
        if self.shutter_mat is not None and self.front:
            # `avail` is the clearance from the window's centre to the nearest
            # obstacle (a neighbouring bay or the door surround); default half a bay
            half = (self.step * 0.5) if avail is None else avail
            sw = max(0.32, ww * 0.4)
            if half >= ww * 0.5 + 0.11 + sw + 0.10:
                for sgn in (-1, 1):
                    off = sgn * (ww * 0.5 + 0.08 + 0.03 + sw * 0.5)
                    sx_, sy_ = cx + ux * off + nx * 0.05, cy + uy * off + ny * 0.05
                    sh = wh + 0.16
                    mm.box(self.shutter_mat, sx_, sy_, z, sw, 0.05, sh, rot)
                    for k in range(4):                     # louvre ribs
                        zz = z - sh * 0.5 + sh * (k + 0.8) / 4.6
                        mm.box(self.shutter_mat, sx_ + nx * 0.032, sy_ + ny * 0.032, zz,
                               sw - 0.08, 0.022, 0.03, rot)
                self.n_shutters += 2

    def _flat(self, mat, cx, cy, cz, ux, uy, nx, ny, w, h, out):
        hw, hh = w * 0.5, h * 0.5
        ox, oy = nx * out, ny * out
        self.mm.poly(mat, [(cx + ux * a + ox, cy + uy * a + oy, cz + b)
                           for (a, b) in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))])

    # front door, stoop and hood ------------------------------------------------
    def door(self, px, py, ux, uy, nx, ny, base_z, length):
        mm = self.mm
        rot = math.atan2(uy, ux)
        fz = base_z + 0.70                      # floor level, level with the plinth top

        def P(s, t, z):
            return (px + ux * s + nx * t, py + uy * s + ny * t, z)

        # stoop: a landing and one step down to the walk
        c = P(0.0, 0.55, fz * 0.5)
        mm.box("concrete", c[0], c[1], c[2], 1.9, 1.1, fz, rot)
        c = P(0.0, 1.30, (base_z + 0.35) * 0.5)
        mm.box("concrete", c[0], c[1], c[2], 1.9, 0.4, base_z + 0.35, rot)
        # surround: two jambs and a lintel proud of the wall
        for sgn in (-1, 1):
            c = P(sgn * 0.57, 0.06, fz + 1.125)
            mm.box("trim_white", c[0], c[1], c[2], 0.14, 0.12, 2.25, rot)
        c = P(0.0, 0.06, fz + 2.32)
        mm.box("trim_white", c[0], c[1], c[2], 1.34, 0.12, 0.16, rot)
        # the door, set back behind the surround, with four raised panels
        dm = self.door_mat
        c = P(0.0, 0.02, fz + 1.05)
        mm.box(dm, c[0], c[1], c[2], 1.0, 0.06, 2.1, rot)
        for sgn in (-1, 1):
            for (zz, ph) in ((fz + 1.5, 0.72), (fz + 0.55, 0.55)):
                c = P(sgn * 0.21, 0.058, zz)
                mm.box(dm, c[0], c[1], c[2], 0.34, 0.025, ph, rot)
        c = P(0.36, 0.075, fz + 1.0)
        mm.box("brass", c[0], c[1], c[2], 0.05, 0.05, 0.13, rot)
        if self.hood:                           # tiled hood on two posts
            z = fz + 2.78
            mm.slab("roof_tile", "wood",
                    [P(-1.0, 0.0, z + 0.22), P(1.0, 0.0, z + 0.22),
                     P(1.0, 1.15, z - 0.04), P(-1.0, 1.15, z - 0.04)],
                    0.09, [False, True, True, True])
            for sgn in (-1, 1):
                c = P(sgn * 0.88, 1.02, fz + 1.28)
                mm.box("wood", c[0], c[1], c[2], 0.10, 0.10, 2.56, rot)

    def flush(self, name, collection):
        return self.mm.emit(name, collection)
