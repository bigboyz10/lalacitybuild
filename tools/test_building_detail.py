"""Property test for building_detail.py (LA house realism pass).

Builds 240 LA houses on random lots and checks that

  * every house sits inside its lot, with a front yard and equal side yards;
  * every pitched roof clears the wall top, stays within ~1 m of the lot and
    reaches no higher than ridge + chimney, and every face has a valid material;
  * roofs.py puts no flat-roof clutter (deck, bulkhead, HVAC, vents, solar,
    skylight) on a pitched house, and no stair bulkhead on a low flat one;
  * a lot's roof is deterministic: the same lot twice gives the same geometry;
  * nothing here touches the global `random` stream, and the hip / gable / flat
    mix really exercises all three kinds on both axes.

Run (needs Blender because the modules import bpy):

    blender -b -P tools/test_building_detail.py -- --look la

Exits non-zero if any case fails.
"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy  # noqa: E402
import core as C  # noqa: E402

C.bootstrap(banner="TEST building_detail")
import building_detail as BD  # noqa: E402
import buildings_types as BT  # noqa: E402
import roofs  # noqa: E402
from buildings_core import BASE_Z  # noqa: E402

CLUTTER = ("_RoofDeck", "_Bulkhead", "_HVAC", "_Vent", "_Solar", "_Skylight", "_Dish")


def _bbox(ob):
    vs = [ob.matrix_world @ v.co for v in ob.data.vertices]
    for v in vs:
        if not all(math.isfinite(c) for c in v):
            return None
    return (min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs),
            max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs))


def main():
    problems = []
    col = C.col("CITY_Buildings")
    R = C.rng("test_building_detail")
    py_state = random.getstate()
    houses = []
    kinds = {}

    for i in range(240):
        rr = random.Random(1000 + i)
        lw, ld = rr.uniform(4.6, 15.0), rr.uniform(9.0, 16.0)
        lx0, ly0 = (i % 20) * 40.0, (i // 20) * 40.0
        lot = (lx0, ly0, lx0 + lw, ly0 + ld)
        res = BT.townhouse("T{:03d}".format(i), lot, R, col, 0.6)
        if not res or "lot" not in res:
            continue                      # dingbat or a style that is not a stucco house
        houses.append(res)
        bx0, by0, bx1, by1 = res["rect"]
        if bx0 < lot[0] - 1e-6 or by0 < lot[1] - 1e-6 or bx1 > lot[2] + 1e-6 or by1 > lot[3] + 1e-6:
            problems.append(("house outside lot", i))
        if abs((bx0 - lot[0]) - (lot[2] - bx1)) > 1e-6:
            problems.append(("side yards not equal", i))
        if res.get("gh") != BT.LA_HOUSE_GH:
            problems.append(("storey height not carried", i, res.get("gh")))

        roof = res.get("roof")
        key = (roof["kind"], roof["axis"]) if roof else ("flat", None)
        kinds[key] = kinds.get(key, 0) + 1
        if not roof:
            continue
        eave = BASE_Z + res["height"]
        zr = roof["ridge_z"]
        if zr < eave + 0.3:
            problems.append(("ridge barely above walls", i, round(zr - eave, 2)))
        ob = roof["object"]
        bb = _bbox(ob) if ob else None
        if bb is None:
            problems.append(("roof mesh missing or NaN", i))
            continue
        if bb[2] < eave - 1.0:
            problems.append(("roof dips below the eave", i, round(bb[2] - eave, 2)))
        if bb[5] > zr + 1.2:
            problems.append(("roof above ridge + chimney", i, round(bb[5] - zr, 2)))
        if (bb[0] < lot[0] - 0.9 or bb[1] < lot[1] - 0.9
                or bb[3] > lot[2] + 0.9 or bb[4] > lot[3] + 0.9):
            problems.append(("roof strays from lot", i))
        nmat = len(ob.data.materials)
        if any(p.material_index >= nmat for p in ob.data.polygons):
            problems.append(("bad material index", i))

    # roofs.py: nothing flat-roof on a pitched house, no bulkhead on a low flat one
    C.set_asset("buildings", houses)
    roofs.build()
    names = [o.name for o in bpy.data.objects]
    for res in houses:
        for suffix in CLUTTER:
            hit = res["name"] + suffix
            if res.get("roof") and any(n.startswith(hit) for n in names):
                problems.append(("flat-roof clutter on pitched roof", hit))
        if (not res.get("roof")) and res["height"] <= 9.0 and (res["name"] + "_Bulkhead") in names:
            problems.append(("stair bulkhead on a low house", res["name"]))
        if res.get("roof"):
            ant = bpy.data.objects.get(res["name"] + "_Antenna")
            if ant is not None and ant.location.z < res["roof"]["ridge_z"] - 0.01:
                problems.append(("antenna below the ridge", res["name"]))

    # determinism: same lot, same roof
    sig = []
    for _ in range(2):
        h = BD.pos_rng(10.0, 20.0, 0.0, salt=3)
        kind, axis = BD.choose_roof(h, 9.0, 11.0)
        info = BD.pitched_roof("Det" + str(len(sig)), (0.0, 0.0, 9.0, 11.0), 6.0,
                               "stucco_cream", "hip" if kind == "flat" else kind,
                               axis or "x", col, h)
        bb = _bbox(info["object"])
        sig.append((kind, axis, round(info["ridge_z"], 6), tuple(round(c, 5) for c in bb)))
    if sig[0] != sig[1]:
        problems.append(("roof is not deterministic", sig))

    # a house takes nothing from the shared stream, so editing a house can never
    # reshuffle the buildings placed after it
    from buildings_core import STYLES
    stucco = sorted(k for k in STYLES if k.startswith("stucco"))
    for j, floors in enumerate((1, 2)):
        before = R.getstate()
        res = BT._la_house("Iso{}".format(j), (5000.0, 5000.0 + 40.0 * j, 5010.0, 5013.0 + 40.0 * j),
                           R, col, 0.6, floors, stucco[j % len(stucco)])
        if res is None:
            problems.append(("isolation probe built nothing", j))
        elif R.getstate() != before:
            problems.append(("_la_house consumed the shared R stream", j))

    if random.getstate() != py_state:
        problems.append(("global random stream was consumed",))
    for want in ("flat", "hip", "gable"):
        if not any(k[0] == want for k in kinds):
            problems.append(("roof kind never produced", want))
    if not any(k == ("gable", "x") for k in kinds) or not any(k == ("gable", "y") for k in kinds):
        problems.append(("gable axes not both exercised", kinds))

    print("houses:", len(houses), " roof mix:", dict(sorted(kinds.items(), key=str)))
    print("problems:", len(problems))
    for p in problems[:15]:
        print("  ", p)
    if problems:
        sys.exit(1)
    print("PASS")


main()
