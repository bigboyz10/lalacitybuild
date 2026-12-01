# =============================================================================
#  CITY BUILD  --  MASTER
#  blender -b -P master.py -- [--seed N] [--size M] [--density D]
#                              [--quality preview|high] [--render] [--export]
#                              [--only module1,module2] [--no-lod]
#
#  Builds the entire city in dependency order, then renders the four test
#  frames and/or exports city.glb, and prints the per-collection report.
# =============================================================================
import bpy
import os
import sys
import time
import importlib

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C

# (config key, module name, builder attribute)
PIPELINE = [
    ("terrain",    "terrain",          "build"),
    ("roads",      "roads",            "build"),
    ("sidewalks",  "sidewalks",        "build"),
    ("construction", "construction",   "build"),
    ("buildings",  "buildings_types",  "build"),
    ("facade",     "facade_detail",    "build"),
    ("roofs",      "roofs",            "build"),
    ("damage",     "damage",           "build"),
    ("props",      "props",            "build"),
    ("utilities",  "utilities",        "build"),
    ("vehicles",   "vehicles",         "build"),
    ("traffic",    "traffic",          "build"),
    ("vegetation", "vegetation",       "build"),
    ("trees",      "trees",            "build"),
    ("sprawl",     "sprawl",           "build"),
    ("la",         "la_style",         "build"),
    ("story",      "story",            "build"),
    ("signage",    "signage",          "build"),
    ("models",     "assets_models",    "build"),
    ("people",     "people",           "build"),
    ("animals",    "animals",          "build"),
    ("lighting",   "lighting",         "build"),
    ("enhance",    "enhance",          "build"),
    ("weather",    "weather",          "build"),   # --weather wet|overcast (T-014)
]

CRITIQUE = """
==============================================================================
 SELF-CRITIQUE  --  what is missing / what still looks fake
==============================================================================
 CLOSED in later passes:
   x Facade rhythm   -- per-building window jitter, floor bands, blank party
                        walls and skipped openings (buildings_core).
   x Interior depth  -- glass is recessed into a lined reveal with a dark room
                        volume and furniture slabs behind it.
   x Ground floor    -- frontages split into separate tenancies with their own
                        bay module, sill height, awning depth and fascia.
   x Signage         -- extruded readable type on blades, billboards, street
                        plates and door numbers (signage).
   x Vegetation      -- grown branching trees, 17 variants (trees), plus CC0
                        photoscanned grass, weeds and ferns (assets_models).
   x People          -- proportioned figures in five poses (people).
   x Animals         -- birds, dogs, pigeons and rats (animals).

 STILL OPEN  (refreshed from fresh Cycles stills, T-020):
 1. Street cars are low-poly procedural boxes with a noisy texture. The real
    car pack is not in the repo (assets/lib/cars has cars.json but no .glb;
    tools/fetch_cars.py needs a published release), so every clone falls back.
 2. Windows are glass over a dark backing, but the wall mass is a solid box, so
    the recessed room volumes (T-004/T-013 parallax) stay buried: windows have
    no real depth, and street-level shopfront glass is still a black void (a
    lit backdrop between wall and glass was tried and only reached 3 bays,
    because most storefronts are not built by emit_shopfront). Fixing both
    properly needs the ground floor modelled as a shell with real openings.
 3. sprawl.py now fills the strip between the LA River and the airport with
    houses, but that strip is small (~37 houses at size 320). Past it the plate
    is still bare dusty ground: no scrub, lots, fences or distant suburbs, and
    the terrain edge shows as a hard line in high aerials.
 4. Highway: ramps are single-lane, gantry legends are text only (no route
    shields) and the deck stops dead at both ends with no continuation.
 5. Traffic is one frozen instant. Cars queue at reds and keep lanes, but
    nothing is animated and ramp merges have no gap acceptance.
==============================================================================
"""



def run():
    t0 = time.time()
    C.bootstrap(banner="CITY BUILD  MASTER")
    C.build_all_materials()

    # photographic PBR upgrade (no-op when nothing has been downloaded)
    if C.CONFIG.get("textures", True):
        try:
            import assets_pbr
            assets_pbr.build()
        except Exception as exc:
            print("  !! texture upgrade failed: {}".format(exc))

    only = C.CONFIG["only"]
    for key, mod_name, fn_name in PIPELINE:
        if only and key not in only:
            continue
        if key == "damage" and C.is_la() and not C.CONFIG.get("damage") and not only:
            print("  -- skipping damage pass (LA look; use --damage to force it)")
            continue
        if key == "la" and not C.is_la():
            continue
        try:
            mod = importlib.import_module(mod_name)
        except Exception as exc:
            print("  !! import failed for {}: {}".format(mod_name, exc))
            continue
        fn = getattr(mod, fn_name, None)
        if fn is None:
            print("  !! {} has no {}()".format(mod_name, fn_name))
            continue
        t = time.time()
        print("  -> {}".format(key))
        try:
            fn()
        except Exception as exc:
            import traceback
            print("  !! {} failed: {}".format(key, exc))
            traceback.print_exc()
        print("     {:.1f}s".format(time.time() - t))

    # cameras / render / export
    if not only or "render" in only:
        try:
            import render_export
            render_export.build()
        except Exception as exc:
            print("  !! render/export failed: {}".format(exc))

    # CC BY attribution has to travel inside the .blend, not just the repo (T-019)
    try:
        import real_cars
        real_cars.embed_credits()
    except Exception:
        pass

    if C.CONFIG.get("save_blend", True):
        try:
            C.save_blend()
        except Exception as exc:
            print("  !! saving .blend failed: {}".format(exc))

    print(CRITIQUE)
    data = C.report()
    print("  total build time: {:.1f}s".format(time.time() - t0))
    print("  objects: {}   triangles: {:,}".format(
        data["objects"], data["triangles"]))
    return data


if __name__ == "__main__":
    run()