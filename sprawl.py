# =============================================================================
#  CITY BUILD  --  M19 : SPRAWL  (board task T-029)
#  The core used to sit on an empty dusty plate: aerial views and the far end of
#  every east-west street showed bare ground. LA does not stop at a downtown
#  edge, so this fills the open ground east and west of the core with a
#  low-rise grid neighbourhood:
#
#    * the city's own east-west roads continue out as boulevards
#    * a lattice of local streets (asphalt + sidewalks) follows the terrain
#    * ranch / two-storey stucco houses with hip roofs, garages, driveways,
#      front lawns, fences, parked cars, round trees and palms
#
#  Everything is merged into a handful of meshes per material (one object per
#  material, not per house) so the object count stays flat as the band grows.
#  Own rng stream ("sprawl"), so no other module's layout moves.
#
#  standalone:  blender -b -P sprawl.py -- --size 320
# =============================================================================
import math
import os
import sys

import bpy
import bmesh

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import CONFIG, rng, plan_city, fbm
from terrain import ground_z, MARGIN

ROAD_W = 8.0            # local street carriageway
SIDEWALK = 1.6
S_Y = 52.0              # spacing of east-west local streets
S_X = 62.0              # spacing of north-south local streets
LOT_W = 14.5
WALLS = ["stucco_cream", "stucco_white", "stucco_peach", "stucco_sage",
         "stucco_butter", "stucco_sky", "stucco_terracotta", "plaster"]
ROOFS = ["roof_tile", "roof_tile", "asphalt_patch"]


class _Meshes:
    """Accumulates geometry per material, emits one object per material."""

    def __init__(self):
        self.bms = {}

    def bm(self, mat):
        b = self.bms.get(mat)
        if b is None:
            b = self.bms[mat] = bmesh.new()
        return b

    def emit(self, prefix, collection):
        n = 0
        for mat, b in self.bms.items():
            if not b.faces:
                b.free()
                continue
            bmesh.ops.recalc_face_normals(b, faces=b.faces)
            mesh = bpy.data.meshes.new("{}_{}_mesh".format(prefix, mat))
            b.to_mesh(mesh)
            b.free()
            obj = C.new_mesh_obj("{}_{}".format(prefix, mat), mesh)
            C._finish(obj, mat, collection)
            n += 1
        self.bms = {}
        return n


def _box(bm, cx, cy, z0, z1, sx, sy):
    hx, hy = sx * 0.5, sy * 0.5
    v = [bm.verts.new((cx + px, cy + py, z))
         for z in (z0, z1) for (px, py) in ((-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy))]
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        bm.faces.new([v[i] for i in f])


def _quad(bm, p0, p1, p2, p3):
    bm.faces.new([bm.verts.new(p) for p in (p0, p1, p2, p3)])


def _hip_roof(bm, cx, cy, zt, hw, hd, overhang=0.55, pitch=0.36):
    a, b = hw * 0.5 + overhang, hd * 0.5 + overhang
    vc = [bm.verts.new(p) for p in ((cx - a, cy - b, zt), (cx + a, cy - b, zt),
                                    (cx + a, cy + b, zt), (cx - a, cy + b, zt))]
    if a >= b:                                   # ridge runs along x
        rh = b * pitch
        v0 = bm.verts.new((cx - (a - b), cy, zt + rh))
        v1 = bm.verts.new((cx + (a - b), cy, zt + rh))
        bm.faces.new((vc[0], vc[1], v1, v0))
        bm.faces.new((vc[2], vc[3], v0, v1))
        bm.faces.new((vc[1], vc[2], v1))
        bm.faces.new((vc[3], vc[0], v0))
    else:                                        # ridge runs along y
        rh = a * pitch
        v0 = bm.verts.new((cx, cy - (b - a), zt + rh))
        v1 = bm.verts.new((cx, cy + (b - a), zt + rh))
        bm.faces.new((vc[0], vc[1], v0))
        bm.faces.new((vc[2], vc[3], v1))
        bm.faces.new((vc[1], vc[2], v1, v0))
        bm.faces.new((vc[3], vc[0], v0, v1))
    bm.faces.new((vc[3], vc[2], vc[1], vc[0]))   # underside of the eaves


def _ribbon(bm, axis, fixed, a, b, width, half, off, step=3.0):
    """Strip running along `axis` ('x' or 'y') at the other coordinate `fixed`,
    every vertex draped on the terrain + off."""
    n = max(1, int(abs(b - a) / step))
    rows = []
    for i in range(n + 1):
        t = a + (b - a) * i / n
        pair = []
        for s in (-0.5, 0.5):
            x, y = (t, fixed + s * width) if axis == "x" else (fixed + s * width, t)
            pair.append(bm.verts.new((x, y, ground_z(x, y, half) + off)))
        rows.append(pair)
    for i in range(n):
        bm.faces.new((rows[i][0], rows[i][1], rows[i + 1][1], rows[i + 1][0]))


def _lawn(bm, x0, x1, y0, y1, half, off=0.03, n=4):
    pts = [[bm.verts.new((x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n,
                          ground_z(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * j / n, half) + off))
            for j in range(n + 1)] for i in range(n + 1)]
    for i in range(n):
        for j in range(n):
            bm.faces.new((pts[i][j], pts[i + 1][j], pts[i + 1][j + 1], pts[i][j + 1]))


def _round_tree(M, R, x, y, g):
    r = R.uniform(2.1, 3.3)
    h = R.uniform(2.6, 3.6)
    _box(M.bm("bark"), x, y, g - 0.2, g + h, 0.34, 0.34)
    bm = M.bm(R.choice(("foliage", "foliage", "foliage_dark")))
    ico = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=r)
    zc = g + h + r * 0.55
    for v in ico["verts"]:
        v.co.x = v.co.x * 1.0 + x
        v.co.y = v.co.y * 1.0 + y
        v.co.z = v.co.z * 0.85 + zc


def _palm(M, R, x, y, g):
    h = R.uniform(8.5, 13.0)
    t = M.bm("palm_bark")
    n = 6
    rb, rt = 0.26, 0.15
    ring0 = [t.verts.new((x + rb * math.cos(k * math.tau / n), y + rb * math.sin(k * math.tau / n), g - 0.2))
             for k in range(n)]
    ring1 = [t.verts.new((x + rt * math.cos(k * math.tau / n), y + rt * math.sin(k * math.tau / n), g + h))
             for k in range(n)]
    for k in range(n):
        j = (k + 1) % n
        t.faces.new((ring0[k], ring0[j], ring1[j], ring1[k]))
    fr = M.bm("palm_frond")
    for k in range(9):
        ang = k * math.tau / 9.0 + R.uniform(-0.12, 0.12)
        ln = R.uniform(2.6, 3.4)
        ca, sa = math.cos(ang), math.sin(ang)
        base = (x, y, g + h)
        tip = (x + ca * ln, y + sa * ln, g + h - R.uniform(0.5, 1.3))
        mid = (x + ca * ln * 0.5, y + sa * ln * 0.5, g + h + R.uniform(0.15, 0.5))
        wx, wy = -sa * 0.34, ca * 0.34
        _quad(fr, (base[0] - wx * 0.3, base[1] - wy * 0.3, base[2]),
              (mid[0] - wx, mid[1] - wy, mid[2]), (tip[0], tip[1], tip[2]),
              (mid[0] + wx, mid[1] + wy, mid[2]))


def _house(M, R, x, lot_y, front_dir, lot_w, g, front_gap, half):
    """One lot. front_dir = +1 when the street is on the +y side of the lot
    (house faces +y), -1 when it faces -y. lot_y is the street-side property
    line. Returns driveway (x, y) for a parked car, or None."""
    hw = R.uniform(7.0, 9.0)
    hd = R.uniform(7.6, 9.6)
    two = R.random() < 0.20
    wall_h = 5.6 if two else 2.9
    wall = R.choice(WALLS)
    roof = R.choice(ROOFS)
    cx = x + R.uniform(-1.0, 1.0)
    # y of house centre: back from the street-side line by setback + half depth
    cy = lot_y - front_dir * (front_gap + hd * 0.5)
    gz = g
    _box(M.bm("concrete"), cx, cy, gz - 1.3, gz + 0.28, hw + 0.2, hd + 0.2)
    _box(M.bm(wall), cx, cy, gz + 0.2, gz + wall_h, hw, hd)
    _hip_roof(M.bm(roof), cx, cy, gz + wall_h, hw, hd)
    # garage on one side, set slightly forward
    side = R.choice((-1, 1))
    gw = 5.0
    gx = cx + side * (hw * 0.5 + gw * 0.5 - 0.3)
    gd = hd - 1.0
    gy = cy + front_dir * 0.5
    _box(M.bm("concrete"), gx, gy, gz - 1.3, gz + 0.28, gw + 0.2, gd + 0.2)
    _box(M.bm(wall), gx, gy, gz + 0.2, gz + 2.7, gw, gd)
    _box(M.bm(roof), gx, gy, gz + 2.7, gz + 2.95, gw + 0.7, gd + 0.7)
    # garage door + front door + windows on the street face
    fy = gy + front_dir * (gd * 0.5 + 0.02)
    _quad(M.bm("paint_white"), (gx - 2.3, fy, gz + 0.25), (gx + 2.3, fy, gz + 0.25),
          (gx + 2.3, fy, gz + 2.3), (gx - 2.3, fy, gz + 2.3))
    face_y = cy + front_dir * (hd * 0.5 + 0.02)
    dx = cx - side * (hw * 0.5 - 1.4)                      # front door, far end from the garage
    _quad(M.bm("wood"), (dx - 0.5, face_y, gz + 0.25), (dx + 0.5, face_y, gz + 0.25),
          (dx + 0.5, face_y, gz + 2.35), (dx - 0.5, face_y, gz + 2.35))
    wins = [cx + side * (hw * 0.5 - 1.7), cx + side * (hw * 0.5 - 4.2)]
    for wx in wins:
        _quad(M.bm("glass_dark"), (wx - 0.8, face_y, gz + 1.0), (wx + 0.8, face_y, gz + 1.0),
              (wx + 0.8, face_y, gz + 2.1), (wx - 0.8, face_y, gz + 2.1))
        _box(M.bm("trim_white"), wx, face_y, gz + 0.9, gz + 1.0, 1.8, 0.14)
    if two:
        for wx in wins + [dx]:
            _quad(M.bm("glass_dark"), (wx - 0.8, face_y, gz + 3.6), (wx + 0.8, face_y, gz + 3.6),
                  (wx + 0.8, face_y, gz + 4.8), (wx - 0.8, face_y, gz + 4.8))
    # driveway out to the street line
    dr_y0 = fy
    dr_y1 = lot_y
    _box(M.bm("concrete"), gx, (dr_y0 + dr_y1) * 0.5, gz - 0.05,
         gz + 0.03, 3.4, abs(dr_y1 - dr_y0))
    return (gx, (dr_y0 + dr_y1) * 0.5)


def _street_ribbons(M, plan, half, sgn, x_in, x_out, blvd_from):
    """Local lattice + continuation of the city's own east-west roads.
    x_in / x_out / blvd_from are distances from the city centre; sgn picks the side."""
    arterials = [(r["c"], r["w"]) for r in plan.get("roads_y", [])]

    def depth(w):                                   # street centre -> back fence of its lots
        return w * 0.5 + SIDEWALK + 0.4 + 20.0

    # pack local streets into the gaps the boulevards leave: greedy, each row keeps
    # its lots clear of every other row's lots
    streets_y = []
    taken = [(c, depth(w)) for (c, w) in arterials]
    y = -half + 34.0
    while y <= half - 34.0:
        if all(abs(y - c) >= depth(ROAD_W) + d - 0.5 for (c, d) in taken):
            streets_y.append(y)
            taken.append((y, depth(ROAD_W)))
            y += 2.0 * depth(ROAD_W) - 1.0
        else:
            y += 2.0
    nb = max(1, int(round((x_out - x_in) / S_X)))
    xs = [x_in + (x_out - x_in) * i / nb for i in range(nb + 1)]
    lo, hi = sorted((x_in * sgn, x_out * sgn))
    bl, bh = sorted((blvd_from * sgn, x_out * sgn))
    asph = M.bm("asphalt")
    walk = M.bm("concrete_lot")
    for y in streets_y:
        _ribbon(asph, "x", y, lo, hi, ROAD_W, half, 0.05)
        for s in (-1, 1):
            _ribbon(walk, "x", y + s * (ROAD_W * 0.5 + SIDEWALK * 0.5), lo, hi, SIDEWALK, half, 0.14)
    for (c, w) in arterials:                       # the core's roads carry on, wider
        _ribbon(asph, "x", c, bl, bh, w, half, 0.05)
        _ribbon(M.bm("paint_yellow"), "x", c, bl, bh, 0.18, half, 0.07)
        for s in (-1, 1):
            _ribbon(walk, "x", c + s * (w * 0.5 + SIDEWALK * 0.5), bl, bh, SIDEWALK, half, 0.14)
    ya, yb = -half + 34.0, half - 34.0
    for xv in xs:
        x = xv * sgn
        _ribbon(asph, "y", x, ya, yb, ROAD_W, half, 0.05)
        for s in (-1, 1):
            _ribbon(walk, "y", x + s * (ROAD_W * 0.5 + SIDEWALK * 0.5), ya, yb, SIDEWALK, half, 0.14)
    return streets_y, [x * sgn for x in xs], arterials


SUB_FAR = 520.0          # distant suburbs reach this far past the plate edge
CELL_X, CELL_Y = 62.0, 52.0
SUB_MAX_CELLS = 1800


def _free(x, y, half, reach, hy):
    """True where nothing else is built: clear of the core, the highway and its ramps,
    the two sprawl strips + river, the west airport, and the ocean side."""
    if y < -half - 20.0:
        return False
    ax = abs(x)
    if ax <= half + 14.0 and y <= hy + 70.0:                 # core + highway corridor
        return False
    if abs(y - hy) < 70.0 and ax < half + 160.0:             # highway deck and ramps
        return False
    if abs(y - hy) < 24.0:                                   # highway run-out / at-grade continuation
        return False
    if x > 0 and x < half + reach + 28.0 and y <= hy + 70.0:  # east sprawl + LA River
        return False
    if x < 0 and ax < half + 152.0 and abs(y) < max(320.0, hy + 70.0):   # west sprawl + airport
        return False
    return True


def _scrub(M, R, x, y, g):
    """A low dry shrub: squashed 20-face icosphere."""
    r = R.uniform(0.8, 1.7)
    bm = M.bm(R.choice(("grass_dry", "grass_dry", "foliage_dark")))
    ico = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r)
    zc = g + r * 0.35
    for v in ico["verts"]:
        v.co.x += x
        v.co.y += y
        v.co.z = v.co.z * 0.55 + zc


def _far_suburbs(M, plan, half, reach):
    """T-031: past the two sprawl strips the plate was bare dust and the high aerials
    showed a hard terrain edge. Tile every free cell out to SUB_FAR past the plate with a
    thinning lattice of cheap low-rise lots (streets + hip-roof houses + the odd tree),
    and let the cells that miss the roll go to scrub. Density falls off with distance,
    so it reads as a suburb dissolving into the haze rather than a cut-off block."""
    hy = plan["highway_y"]
    R = rng("sprawl_far")
    ext = half + 170.0                       # terrain.MARGIN
    reach_out = ext + SUB_FAR
    detail = 1.0 if CONFIG["quality"] == "high" else 0.7
    i0, i1 = int(-reach_out // CELL_X) - 1, int(reach_out // CELL_X) + 1
    j0, j1 = int((-half - 20.0) // CELL_Y) - 1, int((half + 170.0 + SUB_FAR) // CELL_Y) + 1
    cells = []
    for j in range(j0, j1 + 1):
        for i in range(i0, i1 + 1):
            x0, y0 = i * CELL_X, j * CELL_Y
            pts = ((x0, y0), (x0 + CELL_X, y0), (x0, y0 + CELL_Y), (x0 + CELL_X, y0 + CELL_Y),
                   (x0 + CELL_X * 0.5, y0 + CELL_Y * 0.5))
            if not all(_free(px, py, half, reach, hy) for px, py in pts):
                continue
            cx, cy = x0 + CELL_X * 0.5, y0 + CELL_Y * 0.5
            e = max(abs(cx) - half, cy - half)
            if e < 20.0 or e > reach_out - half + 40.0:
                continue
            cells.append((e, x0, y0))
    cells.sort()                              # nearest first, so the cap trims the far fringe
    cells = cells[:SUB_MAX_CELLS]
    houses = trees = shrubs = n_cells = 0
    for (e, x0, y0) in cells:
        fall = max(0.0, 1.0 - max(0.0, e - 110.0) / (SUB_FAR + 170.0 - 110.0))
        cx, cy = x0 + CELL_X * 0.5, y0 + CELL_Y * 0.5
        # neighbourhood patches (~220 m) thinned by distance, with a finer noise for gaps,
        # so the suburb forms contiguous districts instead of scattered single cells
        n_big = fbm(cx * 0.0045 + 3.0, cy * 0.0045, 3, 41)
        n_small = fbm(cx * 0.02, cy * 0.02, 2, 77)
        score = 1.15 * (fall ** 0.8) + (n_big - 0.5) * 0.9
        if score <= (0.45 + 0.35 * n_small) / detail ** 0.5:   # an empty lot / field: scrub instead
            for _ in range(R.randint(3, 7)):
                sx, sy = R.uniform(x0 + 4, x0 + CELL_X - 4), R.uniform(y0 + 4, y0 + CELL_Y - 4)
                _scrub(M, R, sx, sy, ground_z(sx, sy, half))
                shrubs += 1
            continue
        n_cells += 1
        gz = ground_z(cx, cy, half)
        asp = M.bm("asphalt")                 # one E-W and one N-S street per cell
        _quad(asp, (x0, y0 - 4.0, gz + 0.04), (x0 + CELL_X, y0 - 4.0, gz + 0.04),
              (x0 + CELL_X, y0 + 4.0, gz + 0.04), (x0, y0 + 4.0, gz + 0.04))
        _quad(asp, (x0 - 4.0, y0, gz + 0.04), (x0 + 4.0, y0, gz + 0.04),
              (x0 + 4.0, y0 + CELL_Y, gz + 0.04), (x0 - 4.0, y0 + CELL_Y, gz + 0.04))
        lot_w = (CELL_X - 8.0 - 3.2) / 3.0
        for row in (0, 1):
            ly = y0 + 4.0 + 1.6 + 10.0 + row * (CELL_Y - 8.0 - 3.2 - 20.0)
            for k in range(3):
                if R.random() > 0.9:
                    continue
                lx = x0 + 4.0 + 1.6 + (k + 0.5) * lot_w
                hw, hd = R.uniform(9.5, 11.5), R.uniform(7.5, 9.0)
                hz = R.uniform(3.0, 3.6)
                g = ground_z(lx, ly, half)
                _box(M.bm(R.choice(WALLS)), lx, ly, g - 0.1, g + hz, hw, hd)
                _hip_roof(M.bm(R.choice(ROOFS)), lx, ly, g + hz, hw, hd)
                houses += 1
                if R.random() < 0.30 * detail:
                    _round_tree(M, R, lx + R.uniform(-4, 4), ly + (-1 if row == 0 else 1) * 8.0, g)
                    trees += 1
    print("  far suburbs: {} cells, {} houses, {} trees, {} scrub clumps".format(
        n_cells, houses, trees, shrubs))
    return houses


def build():
    if not C.is_la():
        print("  sprawl: skipped (LA look only)")
        return 0
    plan = plan_city()
    half = plan["half"]
    R = rng("sprawl")
    Rc = rng("sprawl_cars")
    detail = 1.0 if CONFIG["quality"] == "high" else 0.85
    collection = C.col("CITY_Sprawl")
    # la_style owns the east strip (LA River channel, x = half+11..19) and the west
    # apron (runway from x = -(half+95) to -(half+65)); the neighbourhoods take the
    # ground in between. Distances are from the city centre.
    reach = min(130.0, MARGIN - 40.0)
    bands = {1: (half + 32.0, half + reach, half + 22.0),      # (street in, street out, boulevards resume)
             -1: (half + 16.0, half + 58.0, half)}
    M = _Meshes()
    houses = trees = palms = cars = 0
    car_slots = []

    try:
        import vehicles as V
    except Exception:
        V = None

    for sgn in (-1, 1):
        x_in, x_out, blvd_from = bands[sgn]
        streets_y, xs, arterials = _street_ribbons(M, plan, half, sgn, x_in, x_out, blvd_from)
        # lots along each local east-west street, between consecutive N-S streets
        # boulevards first so they win contested ground, then the local streets
        rows = list(arterials) + [(y, ROAD_W) for y in streets_y]
        placed = []                                  # lot rectangles already used on this side

        def clear(x0, x1, y0, y1, own):
            for (yy, ww) in rows:                    # keep off every other street's corridor
                if (yy, ww) == own:
                    continue
                m = ww * 0.5 + SIDEWALK + 0.4
                if y0 < yy + m and y1 > yy - m:
                    return False
            for (a0, a1, b0, b1) in placed:          # and off lots that are already there
                if x0 < a1 and x1 > a0 and y0 < b1 and y1 > b0:
                    return False
            return True

        for (y, sw) in rows:
            for k in range(len(xs) - 1):
                xa, xb = sorted((xs[k], xs[k + 1]))
                x_lo = xa + ROAD_W * 0.5 + SIDEWALK + 2.0
                x_hi = xb - ROAD_W * 0.5 - SIDEWALK - 2.0
                n_lots = max(1, int((x_hi - x_lo) // LOT_W))
                lot_w = (x_hi - x_lo) / n_lots
                for side in (-1, 1):                 # lots on the +y / -y side of the street
                    line = y + side * (sw * 0.5 + SIDEWALK + 0.4)   # street-side property line
                    front_dir = -side                # house faces the street
                    for i in range(n_lots):
                        lx = x_lo + (i + 0.5) * lot_w
                        back_ = line + side * 20.0
                        if not clear(lx - lot_w * 0.5, lx + lot_w * 0.5,
                                     min(line, back_), max(line, back_), (y, sw)):
                            continue
                        placed.append((lx - lot_w * 0.5, lx + lot_w * 0.5,
                                       min(line, back_), max(line, back_)))
                        if R.random() > 0.93:
                            continue
                        cy_mid = line + side * 10.0
                        g = ground_z(lx, cy_mid, half)
                        gap = R.uniform(6.0, 8.5)
                        drv = _house(M, R, lx, line, front_dir, lot_w, g, gap, half)
                        houses += 1
                        # lawn between the house setback and the sidewalk
                        lw = M.bm(R.choice(("grass", "grass", "grass_dry")))
                        _lawn(lw, lx - lot_w * 0.5 + 0.4, lx + lot_w * 0.5 - 0.4,
                              line + side * 0.1, line + side * (gap - 0.2), half)
                        # fences: back line + one side
                        back = line + side * 20.0
                        _box(M.bm("wood_pale"), lx, back, g - 0.1, g + 1.7, lot_w, 0.09)
                        _box(M.bm("wood_pale"), lx + lot_w * 0.5, (line + back) * 0.5 + side * 0.0,
                             g - 0.1, g + 1.7, 0.09, abs(back - line) - 6.0)
                        # tree in the front yard
                        tx = lx + R.choice((-1, 1)) * lot_w * 0.3
                        ty = line + side * (gap * 0.55)
                        gz = ground_z(tx, ty, half)
                        roll = R.random()
                        if roll < 0.40 * detail:
                            _round_tree(M, R, tx, ty, gz)
                            trees += 1
                        elif roll < 0.62 * detail:
                            _palm(M, R, tx, ty, gz)
                            palms += 1
                        if V is not None and drv is not None and Rc.random() < 0.55 * detail:
                            car_slots.append((drv[0], drv[1], front_dir, g))

    _far_suburbs(M, plan, half, reach)

    objs = M.emit("Sprawl", collection)

    if V is not None:
        for n, (cx, cy, fdir, g) in enumerate(car_slots):
            kindv, fn = V._pick(Rc)
            rot = (math.pi * 0.5) if fdir > 0 else (-math.pi * 0.5)
            V.place_instanced("SprawlCar_{:03d}".format(n), fn, collection, cx, cy, rot,
                              z=g + 0.05)
            cars += 1

    print("  sprawl: {} houses, {} trees, {} palms, {} parked cars, {} merged meshes".format(
        houses, trees, palms, cars, objs))
    return houses


if __name__ == "__main__":
    C.bootstrap(banner="M19 SPRAWL")
    C.build_all_materials()
    build()
    C.report()
