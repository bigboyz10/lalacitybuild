# =============================================================================
#  CITY BUILD  --  WEATHER  (T-014)
#  standalone:  blender -b -P weather.py -- --weather wet
#
#  --weather takes dry (default) | wet | overcast, comma separated:
#
#     wet       this module: darker, glossier road and pavement materials, plus
#               damp patches on the sidewalks.  story.py adds more and larger
#               puddles (it already runs the puddle code, so the density switch
#               lives there).
#     overcast  lighting.py: flat grey sky, soft low-energy sun, exposure lift.
#     dry       nothing changes.
#
#  This module runs LAST in the pipeline. Materials are created lazily and the
#  photographic PBR upgrade (assets_pbr) rebinds them, so wetness is applied to
#  whatever shader each ground material ended up with, not to a recipe.
# =============================================================================
import bpy
import bmesh
import math
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import rng, plan_city

SW = 3.20            # sidewalk width (sidewalks.SW)
Z_WALK = 0.15        # sidewalk slab top (sidewalks.CURB_H)
Z_DAMP = Z_WALK + 0.004

# ground material -> (base colour multiplier, roughness multiplier, roughness floor)
# Asphalt darkens most; porous concrete less; paint stays fairly bright.
WET = {
    "asphalt":       (0.55, 0.42, 0.10),
    "asphalt_patch": (0.55, 0.42, 0.10),
    "paint_white":   (0.82, 0.55, 0.12),
    "paint_yellow":  (0.82, 0.55, 0.12),
    "concrete":      (0.74, 0.62, 0.14),
    "concrete_lot":  (0.74, 0.62, 0.14),
    "curb":          (0.74, 0.62, 0.14),
}


def wetten_material(mat, darken, rough_mul, rough_min):
    """Darken the base colour and lower the roughness of every Principled BSDF
    in `mat`, keeping whatever drives those inputs (textures, noise, ramps).

    A linked input gets a Multiply node spliced in after its source; an
    unlinked one is just rewritten. Idempotent via a custom property.
    """
    if mat is None or not mat.use_nodes or mat.get("wetted"):
        return False
    nt = mat.node_tree
    touched = 0
    for node in list(nt.nodes):
        if node.type != "BSDF_PRINCIPLED":
            continue
        # --- base colour: multiply by a grey < 1
        bc = node.inputs["Base Color"]
        mix = nt.nodes.new("ShaderNodeMixRGB")
        mix.blend_type = "MULTIPLY"
        mix.inputs["Fac"].default_value = 1.0
        mix.inputs["Color2"].default_value = (darken, darken, darken, 1.0)
        if bc.is_linked:
            link = bc.links[0]
            src = link.from_socket
            nt.links.remove(link)
            nt.links.new(src, mix.inputs["Color1"])
        else:
            mix.inputs["Color1"].default_value = bc.default_value
        nt.links.new(mix.outputs["Color"], bc)

        # --- roughness: scale, then keep a floor so it never goes mirror-flat
        ro = node.inputs["Roughness"]
        if ro.is_linked:
            link = ro.links[0]
            src = link.from_socket
            nt.links.remove(link)
            mul = nt.nodes.new("ShaderNodeMath")
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = rough_mul
            floor = nt.nodes.new("ShaderNodeMath")
            floor.operation = "MAXIMUM"
            floor.inputs[1].default_value = rough_min
            nt.links.new(src, mul.inputs[0])
            nt.links.new(mul.outputs["Value"], floor.inputs[0])
            nt.links.new(floor.outputs["Value"], ro)
        else:
            ro.default_value = max(rough_min, ro.default_value * rough_mul)
        touched += 1
    if touched:
        mat["wetted"] = True
    return touched > 0


def wetten_ground():
    """Apply WET to every ground material that exists. Returns the names hit."""
    hit = []
    for name, (dark, rmul, rmin) in WET.items():
        mat = C.MATS.get(name) or bpy.data.materials.get(name)
        if wetten_material(mat, dark, rmul, rmin):
            hit.append(name)
    return hit


# --- damp patches -----------------------------------------------------------

def _blob(bm, layer, cx, cy, z, rx, ry, rot, R, seg=24):
    """Soft elliptical blob as a triangle fan; puddle_edge 0 at the centre, 1 at
    the rim so the damp material fades into the dry pavement."""
    hub = bm.verts.new((cx, cy, z))
    hub[layer] = 0.0
    raw = [R.random() for _ in range(seg)]
    ring = []
    ca, sa = math.cos(rot), math.sin(rot)
    for k in range(seg):
        a = math.tau * k / seg
        sm = (raw[k - 1] + 2.0 * raw[k] + raw[(k + 1) % seg]) * 0.25
        f = 0.80 + sm * 0.40
        lx, ly = rx * f * math.cos(a), ry * f * math.sin(a)
        v = bm.verts.new((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z))
        v[layer] = 1.0
        ring.append(v)
    for k in range(seg):
        bm.faces.new((hub, ring[k], ring[(k + 1) % seg]))


def build_damp_patches(collection):
    """Dark, glossier stains on the sidewalk strips around each block."""
    # tuned so the centre is clearly darker and glossier than the pavement and
    # the rim matches the (already wetted) concrete
    # rim values equal the wetted concrete (base 0.74x, roughness 0.86 x 0.62,
    # default specular) so the stain has no visible outline
    C.make_puddle("damp", base_in="#47443f", base_rim="#73706a",
                  rough_in=0.30, rough_rim=0.53, flat_until=0.10,
                  spec_rim=0.50, bump_strength=0.05)
    R = rng("weather_damp")
    plan = plan_city()
    bm = bmesh.new()
    layer = bm.verts.layers.float.new(C.PUDDLE_ATTR)
    n = 0
    for b in plan["blocks"]:
        x0, x1, y0, y1 = b["x0"], b["x1"], b["y0"], b["y1"]
        w, h = b["w"], b["h"]
        if w < SW * 2 + 1.0 or h < SW * 2 + 1.0:
            continue
        # the four sidewalk strips exactly as sidewalks.py lays them out
        strips = (
            ("x", b["cx"], y0 + SW * 0.5, w),
            ("x", b["cx"], y1 - SW * 0.5, w),
            ("y", x0 + SW * 0.5, b["cy"], h - SW * 2),
            ("y", x1 - SW * 0.5, b["cy"], h - SW * 2),
        )
        for axis, sx, sy, length in strips:
            for _ in range(int(length / 6.5)):
                along = R.uniform(-0.5, 0.5) * (length - 2.0)
                short = R.uniform(0.30, 0.85)                  # across the strip
                lim = SW * 0.5 - short - 0.08
                across = R.uniform(-lim, lim)
                long_ = R.uniform(0.8, 2.6)                    # along the strip
                if axis == "x":
                    cx, cy, rot = sx + along, sy + across, 0.0
                    rx, ry = long_, short
                else:
                    cx, cy, rot = sx + across, sy + along, 0.0
                    rx, ry = short, long_
                _blob(bm, layer, cx, cy, Z_DAMP, rx, ry, rot, R)
                n += 1
    if not len(bm.faces):
        bm.free()
        return 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Weather_DampPatches_mesh")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("Weather_DampPatches", me)
    C.link_object(ob, collection)
    ob.data.materials.append(C.M("damp"))
    return n


def build():
    tokens = C.weather()
    if not tokens:
        print("  weather: dry (no change)")
        return None
    print("  weather: {}".format(", ".join(sorted(tokens))))
    if not C.is_wet():
        return None                                 # overcast is handled by lighting.py
    collection = C.col("CITY_Weather")
    hit = wetten_ground()
    n = build_damp_patches(collection)
    print("  wet ground materials: {}  damp patches: {}".format(", ".join(hit) or "none", n))
    return collection


if __name__ == "__main__":
    C.bootstrap(banner="WEATHER")
    C.build_all_materials()
    build()
