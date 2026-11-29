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
#               ("-y" default, "+y", "-x", "+x")
#
#  Off switches: CONFIG["real_cars"]=False, or no .glb files present.
#  Gated by C.is_la() in vehicles._pick, so --look nyc is untouched.
# =============================================================================
import bpy
import json
import math
import os
from mathutils import Matrix, Vector

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
CAR_DIR = os.path.join(_HERE, "assets", "lib", "cars")
FACE_BUDGET = 35000          # per model, after decimation
_FRONT_ROT = {"-y": -90.0, "+y": 90.0, "-x": 0.0, "+x": 180.0}   # -> nose at -X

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
    for fn in sorted(os.listdir(CAR_DIR)):
        if not fn.lower().endswith(".glb"):
            continue
        opts = manifest.get(fn, {})
        _MODELS.append(RealCar({
            "name": os.path.splitext(fn)[0],
            "path": os.path.join(CAR_DIR, fn),
            "weight": float(opts.get("weight", 1.0)),
            "length": opts.get("length"),
            "front": opts.get("front", "-y"),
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


def prototype_meshes(entry):
    """Import + decimate + join + normalise one model. Returns [mesh]."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=entry["path"])
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == 'MESH' and len(o.data.polygons)]
    if not meshes:
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        raise RuntimeError("no mesh in " + entry["path"])

    total = sum(len(o.data.polygons) for o in meshes)
    ratio = min(1.0, FACE_BUDGET / float(total))
    dg = bpy.context.evaluated_depsgraph_get()
    # capture every world matrix BEFORE touching parents: re-reading one after
    # its parent was reset gives a stale/wrong value and explodes the model
    world = {o.name: o.matrix_world.copy() for o in meshes}
    for o in meshes:
        mw = world[o.name]
        if ratio < 1.0:
            mod = o.modifiers.new("lod", 'DECIMATE')
            mod.ratio = max(ratio, 0.03)
            dg.update()
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            o.modifiers.remove(mod)
            o.data = me
        o.parent = None
        o.data.transform(mw)
        o.matrix_world = Matrix.Identity(4)

    new_names = [o.name for o in new]      # join() deletes the merged objects
    act = meshes[0]
    with bpy.context.temp_override(active_object=act, object=act,
                                   selected_objects=meshes,
                                   selected_editable_objects=meshes):
        bpy.ops.object.join()
    me = act.data

    # ---- normalise: nose to -X, real scale, centred, wheels on z=0
    rot = math.radians(_FRONT_ROT.get(entry["front"], -90.0))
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
    return [me]
