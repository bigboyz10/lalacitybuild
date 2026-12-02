# =============================================================================
#  CITY BUILD  --  M7 : ROOFS & ROOFTOP EQUIPMENT
#  standalone:  blender -b -P roofs.py -- --quality preview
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
from core import CONFIG, U, rng, add_box, add_cylinder, add_plane, add_rock
from buildings_core import BASE_Z, STYLES, _box_bm, _mesh


def _roof_z(b):
    return BASE_Z + b["height"]


def _la_roof_equipment(b, deck_mat, z, x0, y0, x1, y1, collection):
    """LA flat roofs: equipment scaled with roof AREA (a 60 x 40 m warehouse roof
    used to get the same 1-3 units as a corner shop). Rooftop units in rows,
    skylight runs, hatches, vents and membrane seams, merged into a few meshes
    per building. Own random generator seeded from the name, so the shared
    stream R (and every existing layout) is untouched."""
    w, h = x1 - x0, y1 - y0
    area = w * h
    if area < 260.0 or w < 9.0 or h < 9.0:
        return
    g = random.Random(sum(ord(ch) * (i + 5) for i, ch in enumerate(b["name"])))
    sets = {}

    def bm_for(mat):
        bm = sets.get(mat)
        if bm is None:
            bm = sets[mat] = bmesh.new()
        return bm

    def free(x, y, pad=1.2):
        # keep clear of the bulkhead corner and the roof edge
        if x < x0 + 2.2 or x > x1 - 2.2 or y < y0 + 2.2 or y > y1 - 2.2:
            return False
        return not (x < x0 + 7.0 and y < y0 + 6.5)

    long_x = w >= h
    L0, L1 = (x0, x1) if long_x else (y0, y1)
    S0, S1 = (y0, y1) if long_x else (x0, x1)
    short = S1 - S0

    # --- membrane / metal-deck seams across the short axis -------------------
    seam_mat = "trim_white" if deck_mat in ("gravel", "asphalt_patch") else "asphalt_patch"
    seam = bm_for(seam_mat)
    pitch = 3.4
    k = 1
    while L0 + k * pitch < L1 - 1.2 and k < 60:
        a = L0 + k * pitch
        if long_x:
            _box_bm(seam, a, (y0 + y1) * 0.5, z + 0.03, 0.05, short - 1.2, 0.012)
        else:
            _box_bm(seam, (x0 + x1) * 0.5, a, z + 0.03, short - 1.2, 0.05, 0.012)
        k += 1

    # --- rooftop units in rows ----------------------------------------------
    n_rows = max(1, min(3, int(short / 14.0)))
    n_budget = min(30, int(area / 190.0))
    placed = 0
    for r in range(n_rows):
        s_pos = S0 + short * (r + 1) / (n_rows + 1) + g.uniform(-1.0, 1.0)
        a = L0 + g.uniform(3.5, 6.5)
        while a < L1 - 3.5 and placed < n_budget:
            ux, uy = (a, s_pos) if long_x else (s_pos, a)
            uw, ud, uh = g.uniform(2.2, 3.6), g.uniform(1.5, 2.2), g.uniform(0.95, 1.4)
            if free(ux, uy) and g.random() < 0.85:
                rot = 0.0 if long_x else math.pi * 0.5
                _box_bm(bm_for("metal_shutter"), ux, uy, z + 0.15 + uh * 0.5, uw, ud, uh, rot)
                _box_bm(bm_for("metal_dark"), ux, uy, z + 0.08, uw + 0.1, ud + 0.1, 0.16, rot)
                _box_bm(bm_for("metal_dark"), ux + (0.0 if long_x else 0.0), uy,
                        z + 0.15 + uh + 0.04, 0.95, 0.95, 0.08, rot)
                placed += 1
            a += g.uniform(5.5, 9.0)

    # --- skylight runs -------------------------------------------------------
    n_sky = min(18, int(area / 240.0))
    if n_sky:
        s_pos = S0 + short * g.uniform(0.3, 0.7)
        a = L0 + g.uniform(6.0, 10.0)
        for i in range(n_sky):
            sx, sy = (a, s_pos) if long_x else (s_pos, a)
            if free(sx, sy):
                _box_bm(bm_for("metal_galv"), sx, sy, z + 0.2, 2.0, 2.0, 0.36)
                _box_bm(bm_for("glass_dirty"), sx, sy, z + 0.40, 1.75, 1.75, 0.04)
            a += g.uniform(3.2, 4.6)
            if a > L1 - 3.0:
                a = L0 + g.uniform(6.0, 10.0)
                s_pos = S0 + short * g.uniform(0.2, 0.8)

    # --- roof hatches + extra vents -----------------------------------------
    for i in range(g.randint(1, 2)):
        hx, hy = g.uniform(x0 + 3, x1 - 3), g.uniform(y0 + 3, y1 - 3)
        if free(hx, hy):
            _box_bm(bm_for("metal_shutter"), hx, hy, z + 0.22, 1.0, 1.0, 0.45)
            _box_bm(bm_for("metal_dark"), hx, hy, z + 0.46, 1.1, 1.1, 0.04)
    for i in range(3 + min(7, int(area / 400.0))):
        vx, vy = g.uniform(x0 + 2.5, x1 - 2.5), g.uniform(y0 + 2.5, y1 - 2.5)
        if free(vx, vy):
            vh = g.uniform(0.7, 1.5)
            _box_bm(bm_for("metal_galv"), vx, vy, z + vh * 0.5, 0.28, 0.28, vh)
            _box_bm(bm_for("metal_dark"), vx, vy, z + vh + 0.04, 0.4, 0.4, 0.07)

    for mat, bm in sets.items():
        if len(bm.faces):
            _mesh("{}_RoofX_{}".format(b["name"], mat), bm, mat, collection)
        else:
            bm.free()


def build():
    collection = C.col("CITY_Roofs")
    R = rng("roofs")
    buildings = [b for b in C.get_asset("buildings", []) if b]
    detail = 1.0 if CONFIG["quality"] == "high" else 0.6

    n_hvac = n_tank = n_ant = n_solar = n_hatch = 0

    for b in buildings:
        x0, y0, x1, y1 = b["rect"]
        w, h = x1 - x0, y1 - y0
        if w < 5.0 or h < 5.0:
            continue
        z = _roof_z(b)
        style = b["style"]
        st = STYLES.get(style, STYLES["plaster"])
        cx, cy = (x0 + x1) * 0.5, (y0 + y1) * 0.5

        pitched = b.get("roof")
        if pitched:
            # LA house with a pitched tile roof (building_detail.pitched_roof).
            # A flat deck, stair bulkhead, HVAC pad, vent stacks and solar array
            # do not exist on a slope, and used to poke straight through the tile.
            # The only thing left to add is a TV antenna on the ridge.
            if R.random() < 0.3:
                ah = R.uniform(2.2, 3.6)
                span = pitched["ridge_half"] * 0.6
                a = R.uniform(-span, span) if span > 0.2 else 0.0
                ax, ay = ((pitched["cx"] + a, pitched["cy"]) if pitched["axis"] == "x"
                          else (pitched["cx"], pitched["cy"] + a))
                zr = pitched["ridge_z"]
                add_cylinder("{}_Antenna".format(b["name"]), 0.04, ah,
                             loc=(ax, ay, zr + ah * 0.5), mat="metal_galv",
                             collection=collection, segments=6)
                for k in range(3):
                    add_box("{}_AntennaBar{}".format(b["name"], k), (1.2, 0.04, 0.04),
                            loc=(ax, ay, zr + ah * (0.45 + k * 0.18)),
                            mat="metal_galv", collection=collection)
                n_ant += 1
            continue

        # roof deck
        deck_mat = "gravel" if R.random() < 0.5 else "asphalt_patch"
        if C.is_la():
            # LA roofs are not all one colour: white cool-roof membrane, pale
            # concrete, grey gravel, dark tar. Picked from the building name
            # (not from R) so the random stream for the rest of this module
            # is unchanged.
            hv = sum(ord(ch) * (i + 1) for i, ch in enumerate(b["name"])) % 100
            deck_mat = ("trim_white" if hv < 22 else
                        "concrete_panel" if hv < 40 else
                        "gravel" if hv < 75 else "asphalt_patch")
        add_plane("{}_RoofDeck".format(b["name"]), (w - 0.5, h - 0.5),
                  loc=(cx, cy, z + 0.02), mat=deck_mat,
                  collection=collection)

        # stair / lift bulkhead
        # (LA: a stair penthouse on a 3-6 m house is not a thing, only above ~9 m;
        # NYC keeps the original rule)
        if (R.random() < 0.7 and w > 7.0 and h > 7.0
                and (b["height"] > 9.0 or not C.is_la())):
            bw = min(4.0, w * 0.3)
            bh = min(3.6, h * 0.3)
            add_box("{}_Bulkhead".format(b["name"]), (bw, bh, 2.6),
                    loc=(x0 + bw * 0.5 + 1.2, y0 + bh * 0.5 + 1.2, z + 1.3),
                    mat=st["wall"], collection=collection, bevel=0.03)
            add_box("{}_BulkheadDoor".format(b["name"]), (1.0, 0.12, 2.1),
                    loc=(x0 + bw * 0.5 + 1.2, y0 + 1.2 - 0.02, z + 1.05),
                    mat="metal_dark", collection=collection)
            n_hatch += 1

        # HVAC packaged units
        n = R.randint(1, 3) if w * h > 120 else 1
        for i in range(n):
            if R.random() > detail:
                continue
            ux = R.uniform(x0 + 2.0, x1 - 2.0)
            uy = R.uniform(y0 + 2.0, y1 - 2.0)
            add_box("{}_HVAC{}".format(b["name"], i), (2.4, 1.6, 1.1),
                    loc=(ux, uy, z + 0.55), mat="metal_galv",
                    collection=collection, bevel=0.03)
            add_cylinder("{}_HVACFan{}".format(b["name"], i), 0.52, 0.10,
                         loc=(ux, uy, z + 1.12), mat="metal_dark",
                         collection=collection, segments=14)
            n_hvac += 1

        # vents / exhaust stacks
        for i in range(R.randint(1, 4)):
            vx = R.uniform(x0 + 1.5, x1 - 1.5)
            vy = R.uniform(y0 + 1.5, y1 - 1.5)
            add_cylinder("{}_Vent{}".format(b["name"], i), 0.16, 1.2,
                         loc=(vx, vy, z + 0.6), mat="metal_galv",
                         collection=collection, segments=8)
            add_cylinder("{}_VentCap{}".format(b["name"], i), 0.26, 0.10,
                         loc=(vx, vy, z + 1.22), mat="metal_dark",
                         collection=collection, segments=8)

        # brick chimney on masonry buildings
        if style in ("brick_old", "stone_old", "brick_modern") and R.random() < 0.55:
            chx = R.uniform(x0 + 1.5, x1 - 1.5)
            chy = R.uniform(y0 + 1.5, y1 - 1.5)
            add_box("{}_Chimney".format(b["name"]), (1.1, 1.1, 2.8),
                    loc=(chx, chy, z + 1.4), mat="brick_dark",
                    collection=collection, bevel=0.02)
            add_box("{}_ChimneyCap".format(b["name"]), (1.35, 1.35, 0.16),
                    loc=(chx, chy, z + 2.86), mat="stone_dark",
                    collection=collection)

        # wooden water tank on steel legs
        if (style in ("brick_old", "stone_old", "plaster", "plaster_pink")
                and w > 9.0 and h > 9.0 and R.random() < 0.35):
            tx = R.uniform(x0 + 3.0, x1 - 3.0)
            ty = R.uniform(y0 + 3.0, y1 - 3.0)
            leg_h = 2.4
            for sx in (-1, 1):
                for sy in (-1, 1):
                    add_box("{}_TankLeg{}{}".format(b["name"], sx, sy),
                            (0.16, 0.16, leg_h),
                            loc=(tx + sx * 1.1, ty + sy * 1.1, z + leg_h * 0.5),
                            mat="metal_dark", collection=collection)
            add_cylinder("{}_Tank".format(b["name"]), 1.55, 2.6,
                         loc=(tx, ty, z + leg_h + 1.3), mat="wood",
                         collection=collection, segments=18)
            add_cylinder("{}_TankTop".format(b["name"]), 1.55, 0.9,
                         loc=(tx, ty, z + leg_h + 3.05), mat="wood_pale",
                         collection=collection, segments=18, radius_top=0.12)
            for k in range(2):
                add_cylinder("{}_TankHoop{}".format(b["name"], k), 1.60, 0.07,
                             loc=(tx, ty, z + leg_h + 0.7 + k * 1.2),
                             mat="rust", collection=collection, segments=18)
            n_tank += 1

        # antennas
        if R.random() < 0.45:
            ax = R.uniform(x0 + 1.5, x1 - 1.5)
            ay = R.uniform(y0 + 1.5, y1 - 1.5)
            ah = R.uniform(3.0, 7.0)
            add_cylinder("{}_Antenna".format(b["name"]), 0.05, ah,
                         loc=(ax, ay, z + ah * 0.5), mat="metal_galv",
                         collection=collection, segments=6)
            for k in range(3):
                add_box("{}_AntennaBar{}".format(b["name"], k), (1.4, 0.04, 0.04),
                        loc=(ax, ay, z + ah * (0.45 + k * 0.18)),
                        mat="metal_galv", collection=collection)
            n_ant += 1

        # satellite dish
        if R.random() < 0.3:
            dx = R.uniform(x0 + 1.5, x1 - 1.5)
            dy = R.uniform(y0 + 1.5, y1 - 1.5)
            add_cylinder("{}_Dish".format(b["name"]), 0.55, 0.10,
                         loc=(dx, dy, z + 1.2),
                         rot=(math.radians(55), 0.0, R.uniform(0, math.tau)),
                         mat="metal_galv", collection=collection, segments=14)
            add_box("{}_DishArm".format(b["name"]), (0.08, 0.08, 1.2),
                    loc=(dx, dy, z + 0.6), mat="metal_dark", collection=collection)

        # skylights
        if R.random() < 0.35 and w > 8.0 and h > 8.0:
            sx = R.uniform(x0 + 2.5, x1 - 2.5)
            sy = R.uniform(y0 + 2.5, y1 - 2.5)
            add_box("{}_SkylightFrame".format(b["name"]), (2.2, 1.4, 0.28),
                    loc=(sx, sy, z + 0.16), mat="metal_dark",
                    collection=collection, bevel=0.02)
            add_plane("{}_SkylightGlass".format(b["name"]), (2.0, 1.2),
                      loc=(sx, sy, z + 0.31), mat="glass_dirty",
                      collection=collection)

        # solar panels
        if R.random() < 0.22 and w > 9.0 and h > 9.0:
            for i in range(R.randint(2, 5)):
                px = R.uniform(x0 + 2.0, x1 - 2.0)
                py = R.uniform(y0 + 2.0, y1 - 2.0)
                add_box("{}_Solar{}".format(b["name"], i), (2.4, 1.2, 0.06),
                        loc=(px, py, z + 0.55),
                        rot=(math.radians(-26), 0.0, R.uniform(-0.3, 0.3)),
                        mat="glass_dark", collection=collection)
                n_solar += 1

        # helipad on the tall towers
        if b["height"] > 55.0 and w > 16.0 and h > 16.0:
            add_cylinder("{}_Helipad".format(b["name"]), min(w, h) * 0.32, 0.06,
                         loc=(cx, cy, z + 0.06), mat="asphalt",
                         collection=collection, segments=28)
            for k, (ox, oy, sx, sy) in enumerate([(-1.6, 0, 0.5, 4.4),
                                                  (1.6, 0, 0.5, 4.4),
                                                  (0, 0, 3.0, 0.5)]):
                add_plane("{}_HelipadMark{}".format(b["name"], k), (sx, sy),
                          loc=(cx + ox, cy + oy, z + 0.10),
                          mat="paint_white", collection=collection)

        if C.is_la():
            _la_roof_equipment(b, deck_mat, z, x0, y0, x1, y1, collection)

    print("  roofs: {}  hvac: {}  tanks: {}  antennas: {}  solar: {}  hatches: {}".format(
        len(buildings), n_hvac, n_tank, n_ant, n_solar, n_hatch))
    return collection


if __name__ == "__main__":
    C.bootstrap(banner="M7 ROOFS")
    C.build_all_materials()
    import buildings_types
    buildings_types.build()
    build()
    C.report()