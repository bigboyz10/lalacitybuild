# =============================================================================
#  CITY BUILD  --  REAL CARS : drop-in photoreal car models for vehicles.py
#
#  Any .glb dropped into assets/lib/cars/ is picked up automatically.  Each one
#  is imported once, decimated to a face budget, joined into a single mesh,
#  and normalised to the same frame as the procedural cars (length along X,
#  FRONT AT -X, wheels on z=0).  vehicles.place_instanced() then links
#  duplicates of that mesh, so 200 parked Ferraris cost one mesh in memory.
#
#  Optional assets/lib/cars/cars.json overrides per file, e.g.
#    {"bugatti_chiron.glb": {"weight": 2, "length": 4.54, "front": "-y"}}
#      weight : relative pick chance among the real models (default 1)
#      length : real length in metres; model is scaled to it (default: native
#               size if it is a plausible car size, else 4.6 m)
#      front  : which Blender axis the nose points to after glTF import
#               ("auto" default = lower end of the long axis, or "-y"/"+y"/"-x"/"+x")
#
#  Off switches: CONFIG["real_cars"]=False, or no .glb files present.
#  Gated by C.is_la() in vehicles._pick, so --look nyc is untouched.
# =============================================================================
import bpy
import bmesh
import json
import math
import os
from mathutils import Matrix, Vector

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
CAR_DIR = os.path.join(_HERE, "assets", "lib", "cars")
FACE_BUDGET = 40000          # per model import cap, in faces (the pack is pre-slimmed)
# T-019: distance LOD.  A real car averaged 34,926 triangles in the first build
# (city_report.json: CITY_Traffic 66 objects / 2,305,120 tris).  With every LA
# vehicle real that is ~15.9M tris at --size 200 against a 1.45M baseline, which
# fails tools/regress.py and makes the 900 m default unrenderable on CPU.  Cars
# are small on screen: only the ones near the cameras need the full model.
# (radius in metres from the city origin, triangle budget) - first match wins.
LOD_TIERS = ((28.0, 20000), (110.0, 10000), (float("inf"), 8000))   # below ~8k these meshes tear apart (interiors eat the budget)
_LOD_CACHE = {}
_BASE = {}
_FRONT_ROT = {"-y": -90.0, "+y": 90.0, "-x": 0.0, "+x": 180.0}   # rotation putting the nose at -X

_MODELS = None


class RealCar:
    """Factory stand-in: vehicles._prototype() recognises .real_entry."""

    def __init__(self, entry):
        self.real_entry = entry

    def __call__(self):
        raise RuntimeError("RealCar is built via real_cars.prototype_meshes()")


def models():
    global _MODELS
    if _MODELS is not None:
        return _MODELS
    _MODELS = []
    if not os.path.isdir(CAR_DIR):
        return _MODELS
    manifest = {}
    mp = os.path.join(CAR_DIR, "cars.json")
    if os.path.isfile(mp):
        try:
            manifest = json.load(open(mp))
        except Exception as e:
            print("[real_cars] bad cars.json:", e)
    names = [fn for fn in sorted(os.listdir(CAR_DIR)) if fn.lower().endswith(".glb")]
    if manifest and not names:
        # Silent fallback is how a 106-model fleet ships with zero models in the
        # repo: .gitignore ignores *.glb below assets/lib/, so the binaries never
        # got committed.  Say so loudly instead of quietly building plastic cars.
        print("[real_cars] WARNING: cars.json lists {} models but {} has no .glb "
              "files - LA is falling back to procedural cars. Run "
              "python3 tools/fetch_cars.py".format(len(manifest), CAR_DIR))
    for fn in names:
        opts = manifest.get(fn, {})
        _MODELS.append(RealCar({
            "name": os.path.splitext(fn)[0],
            "path": os.path.join(CAR_DIR, fn),
            "weight": float(opts.get("weight", 1.0)),
            "length": opts.get("length"),
            "front": opts.get("front", "auto"),
            "min_tris": int(opts.get("min_tris", 0)),   # floor for fragile models at far LOD
        }))
    return _MODELS


def maybe_pick(R, share=0.3):
    """Return a RealCar with probability `share`, else None.  Draws from R only
    when real models exist, so a repo with no .glb files keeps old RNG order."""
    ms = models()
    if not ms:
        return None
    if R.random() >= share:
        return None
    total = sum(m.real_entry["weight"] for m in ms)
    t = R.uniform(0, total)
    acc = 0.0
    for m in ms:
        acc += m.real_entry["weight"]
        if t <= acc:
            return m
    return ms[-1]


def _strip_strays(me):
    """Delete junk far from the car (stands, ground planes, stray parts) that
    would inflate the bounding box and shrink the model: anything beyond the
    1-99 percentile box padded by 25% is removed."""
    import numpy as np
    n = len(me.vertices)
    a = np.empty(n * 3)
    me.vertices.foreach_get('co', a)
    a = a.reshape(-1, 3)
    lo, hi = np.percentile(a, 1, axis=0), np.percentile(a, 99, axis=0)
    pad = (hi - lo) * 0.25
    bad = np.nonzero(np.any((a < lo - pad) | (a > hi + pad), axis=1))[0]
    if not len(bad):
        return
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in bad], context='VERTS')
    bm.to_mesh(me)
    bm.free()
    me.update()


def _detect_front(me):
    """Nose = the lower end of the long axis (hood sits lower than the tail
    deck/roofline on almost every car). Returns "-x", "+x", "-y" or "+y"."""
    co = [v.co for v in me.vertices]
    xs = [c.x for c in co]
    ys = [c.y for c in co]
    ax = 0 if (max(xs) - min(xs)) >= (max(ys) - min(ys)) else 1
    vals = [c[ax] for c in co]
    lo, hi = min(vals), max(vals)
    span = hi - lo
    zmin = min(c.z for c in co)

    def end_h(sel):
        z = sorted(c.z - zmin for c in co if sel(c[ax]))
        return z[int(len(z) * 0.9)] if z else 0.0

    h_lo = end_h(lambda a: a < lo + 0.15 * span)
    h_hi = end_h(lambda a: a > hi - 0.15 * span)
    return ("-" if h_lo <= h_hi else "+") + ("x" if ax == 0 else "y")


def _weld(me):
    """glTF import splits vertices at every UV/normal seam, so a decimator sees
    a pile of loose pieces and tears the car into shards (hard at the LOD
    tiers).  Merge coincident vertices first -- UVs live on loops and survive --
    then re-smooth by angle."""
    bm = bmesh.new()
    bm.from_mesh(me)
    diag = max(max(v.co[i] for v in bm.verts) - min(v.co[i] for v in bm.verts) for i in range(3))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=diag * 1e-5)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(40))
    me.update()


def _build_base(entry):
    """Import + decimate + join + normalise one model. Returns the mesh."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=entry["path"])
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == 'MESH' and len(o.data.polygons)]
    if not meshes:
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        raise RuntimeError("no mesh in " + entry["path"])

    total = sum(len(o.data.polygons) for o in meshes)
    # capture every world matrix BEFORE touching parents: re-reading one after
    # its parent was reset gives a stale/wrong value and explodes the model
    world = {o.name: o.matrix_world.copy() for o in meshes}
    for o in meshes:
        o.parent = None
        o.data.transform(world[o.name])
        o.matrix_world = Matrix.Identity(4)

    new_names = [o.name for o in new]      # join() deletes the merged objects
    act = meshes[0]
    with bpy.context.temp_override(active_object=act, object=act,
                                   selected_objects=meshes,
                                   selected_editable_objects=meshes):
        bpy.ops.object.join()
    me = act.data
    _strip_strays(me)
    _weld(me)
    if _tris(me) > FACE_BUDGET:              # decimate the welded whole, never parts
        me = _decimate(me, FACE_BUDGET, "VehProto_real_{}_base".format(entry["name"]))

    # ---- normalise: nose to -X, real scale, centred, wheels on z=0
    front = entry["front"] if entry["front"] in _FRONT_ROT else _detect_front(me)
    rot = math.radians(_FRONT_ROT[front])
    me.transform(Matrix.Rotation(rot, 4, 'Z'))
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zs = [v.co.z for v in me.vertices]
    length = max(xs) - min(xs)
    want = entry.get("length")
    if want:
        s = float(want) / length
    elif 3.0 <= length <= 7.0:
        s = 1.0
    else:
        s = 4.6 / length
        print("[real_cars] {} native length {:.2f} m, scaling to 4.6 m".format(entry["name"], length))
    cx, cy = (max(xs) + min(xs)) * 0.5, (max(ys) + min(ys)) * 0.5
    me.transform(Matrix.Scale(s, 4) @ Matrix.Translation((-cx, -cy, -min(zs))))
    me.name = "VehProto_real_" + entry["name"]
    me.update()

    # drop the importer's leftover objects (mesh data survives; we hold it)
    for nm in new_names:
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            bpy.data.objects.remove(ob, do_unlink=True)
    print("[real_cars] {}: {} -> {} faces, {:.2f} m long".format(
        entry["name"], total, len(me.polygons), length * s))
    return me


def _tris(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def lod_tier(x, y):
    """Which LOD tier a car at (x, y) belongs to.  Same origin-relative rule as
    the scanned-library LOD from T-010, so --no-lod disables both."""
    d = math.hypot(x, y)
    for i, (radius, _budget) in enumerate(LOD_TIERS):
        if d <= radius:
            return i
    return len(LOD_TIERS) - 1


def _decimate(me, tri_budget, name):
    """One decimated copy of `me`, materials preserved.  Never touches the base."""
    n = _tris(me)
    if n <= tri_budget:
        return me
    ob = bpy.data.objects.new("TmpCarLOD", me)
    bpy.context.scene.collection.objects.link(ob)
    mod = ob.modifiers.new("lod", 'DECIMATE')
    mod.ratio = max(tri_budget / float(n), 0.01)
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    out = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    bpy.data.objects.remove(ob, do_unlink=True)
    out.name = name
    out.update()
    return out


def prototype_meshes(entry, tier=0):
    """Meshes for one model at one LOD tier.  The import happens once per model;
    tiers are decimated from that cached base, never re-imported."""
    name = entry["name"]
    base = _BASE.get(name)
    if base is None:
        base = _build_base(entry)
        _BASE[name] = base
    tier = max(0, min(tier, len(LOD_TIERS) - 1))
    key = (name, tier)
    me = _LOD_CACHE.get(key)
    if me is None:
        me = _decimate(base, max(LOD_TIERS[tier][1], int(entry.get("min_tris", 0))),
                       "VehProto_real_{}_lod{}".format(name, tier))
        _LOD_CACHE[key] = me
    return [me]


def embed_credits():
    """Put CREDITS.md inside the .blend as a text datablock.  CC BY 4.0 requires
    attribution to travel with the redistributed models, and what people download
    from the release is the .blend, not the repo."""
    p = os.path.join(CAR_DIR, "CREDITS.md")
    if not os.path.isfile(p):
        return False
    try:
        txt = bpy.data.texts.get("CREDITS_cars.md") or bpy.data.texts.new("CREDITS_cars.md")
        txt.clear()
        txt.write(open(p, encoding="utf-8").read())
        return True
    except Exception as e:
        print("[real_cars] could not embed credits:", e)
        return False
