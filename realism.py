# =============================================================================
#  CITY BUILD  --  REALISM PASS (T-034)
#
#  Runs LAST, after assets_pbr has rebuilt the photographic materials and every
#  module has made its own, so it works on whatever each material finally is:
#
#    1. weathering   rain-stain streaks, ambient-occlusion grime and bevel-node
#                    edge wear spliced into the Base Color of every wall / concrete /
#                    brick / stone / stucco material
#    2. glass        glass* gets a crisp clear-coat reflection layer and smudge
#                    variation in its roughness (no more flat dark panels)
#    3. render       Cycles light paths sized for glass + interiors, adaptive
#                    sampling, OpenImageDenoise, indirect clamp against fireflies
#    4. post         compositor: soft bloom, a hint of lens dispersion, vignette
#    5. people       person_* skin / cloth / hair shaders (subsurface, sheen, strand bump)
#       + ground_people(): snaps pedestrians onto the surface under their feet
#    6. sky          procedural cloud deck over the Nishita sky (glass reflections)
#
#  Pure post-process: nothing here adds geometry, so tri counts are unchanged.
#  Disable with --no-realism (CONFIG["realism"] = False).
# =============================================================================
import os
import sys

import bpy

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import CONFIG

# name prefixes that get the full wall treatment (streaks + AO + edge wear)
WALL_PREFIX = ("stucco", "plaster", "concrete", "brick", "stone", "curb", "trim_white",
               "wall", "render", "facade", "cladding")
# only AO + edge wear (no vertical rain staining: roofs, ground-level surfaces)
AO_ONLY_PREFIX = ("roof", "sidewalk", "pavement", "asphalt", "metal", "rust")
SKIP_PREFIX = ("glass", "water", "puddle", "neon", "lamp", "window", "traffic", "screen",
               "mural", "paint", "grass", "foliage", "palm", "bark", "la_apron", "la_mountain",
               "la_ground", "dirt", "interior")


def _principled(mat):
    return next((n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)


def _kind(name):
    n = name.lower()
    if n.startswith(SKIP_PREFIX):
        return None
    if n.startswith(WALL_PREFIX):
        return "wall"
    if n.startswith(AO_ONLY_PREFIX):
        return "ao"
    return None


def _mix(nt, blend, fac, a, b, loc):
    m = nt.nodes.new("ShaderNodeMixRGB")
    m.blend_type = blend
    m.location = loc
    if isinstance(fac, (int, float)):
        m.inputs["Fac"].default_value = fac
    else:
        nt.links.new(fac, m.inputs["Fac"])
    for idx, src in ((1, a), (2, b)):
        sock = m.inputs[idx]
        if isinstance(src, (tuple, list)):
            sock.default_value = src
        else:
            nt.links.new(src, sock)
    return m


def weather(mat, kind):
    """Splice weathering into mat's Base Color. Idempotent (tags the node tree)."""
    if mat is None or not mat.use_nodes or mat.get("realism_weathered"):
        return False
    nt = mat.node_tree
    bsdf = _principled(mat)
    if bsdf is None:
        return False
    base_in = bsdf.inputs["Base Color"]
    if base_in.links:
        src = base_in.links[0].from_socket
    else:
        rgb = nt.nodes.new("ShaderNodeRGB")
        rgb.outputs[0].default_value = base_in.default_value
        src = rgb.outputs[0]
    x0, y0 = bsdf.location.x - 900, bsdf.location.y - 700

    # --- ambient occlusion grime: crevices, reveals and wall bases go darker -------
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (x0, y0)
    ao.samples = 6 if CONFIG.get("quality") == "high" else 3
    ao.inputs["Distance"].default_value = 0.8
    aoc = nt.nodes.new("ShaderNodeMapRange"); aoc.location = (x0 + 200, y0)
    aoc.inputs["To Min"].default_value = 0.42
    aoc.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], aoc.inputs["Value"])
    col = _mix(nt, "MULTIPLY", 1.0, src, aoc.outputs["Result"], (x0 + 420, y0))

    # --- rain-stain streaks: noise stretched along Z, thresholded -------------------
    if kind == "wall":
        tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (x0 - 400, y0 - 300)
        mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (x0 - 200, y0 - 300)
        mp.inputs["Scale"].default_value = (1.7, 1.7, 0.14)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.location = (x0, y0 - 300)
        nz.inputs["Scale"].default_value = 4.5
        nz.inputs["Detail"].default_value = 7.0
        nz.inputs["Roughness"].default_value = 0.62
        nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        rp = nt.nodes.new("ShaderNodeValToRGB"); rp.location = (x0 + 200, y0 - 300)
        rp.color_ramp.elements[0].position = 0.54
        rp.color_ramp.elements[1].position = 0.80
        nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
        st = nt.nodes.new("ShaderNodeMath"); st.location = (x0 + 420, y0 - 300)
        st.operation = "MULTIPLY"
        st.inputs[1].default_value = 0.42
        nt.links.new(rp.outputs["Color"], st.inputs[0])
        col = _mix(nt, "MULTIPLY", st.outputs["Value"], col.outputs["Color"], (0.50, 0.47, 0.43, 1.0),
                   (x0 + 640, y0 - 150))

    # --- edge wear: bevel normal vs true normal, chipped / dusty highlights ---------
    bv = nt.nodes.new("ShaderNodeBevel"); bv.location = (x0, y0 - 620)
    bv.samples = 4 if CONFIG.get("quality") == "high" else 2
    bv.inputs["Radius"].default_value = 0.035
    gm = nt.nodes.new("ShaderNodeNewGeometry"); gm.location = (x0, y0 - 800)
    dt = nt.nodes.new("ShaderNodeVectorMath"); dt.location = (x0 + 200, y0 - 700)
    dt.operation = "DOT_PRODUCT"
    nt.links.new(bv.outputs["Normal"], dt.inputs[0])
    nt.links.new(gm.outputs["Normal"], dt.inputs[1])
    ed = nt.nodes.new("ShaderNodeMapRange"); ed.location = (x0 + 420, y0 - 700)
    ed.inputs["From Min"].default_value = 0.93
    ed.inputs["From Max"].default_value = 1.0
    ed.inputs["To Min"].default_value = 0.30       # edge: dust / chipped lighter
    ed.inputs["To Max"].default_value = 0.0
    nt.links.new(dt.outputs["Value"], ed.inputs["Value"])
    col = _mix(nt, "MIX", ed.outputs["Result"], col.outputs["Color"], (0.80, 0.77, 0.72, 1.0),
               (x0 + 860, y0 - 300))

    nt.links.new(col.outputs["Color"], base_in)
    mat["realism_weathered"] = True
    return True


def upgrade_glass(mat):
    """Clear-coat reflection layer + smudge variation on the roughness."""
    if mat is None or not mat.use_nodes or mat.get("realism_glass"):
        return False
    nt = mat.node_tree
    bsdf = _principled(mat)
    if bsdf is None:
        return False
    for name, val in (("Coat Weight", 0.45), ("Coat Roughness", 0.02), ("Coat IOR", 1.5),
                      ("Specular IOR Level", 0.85)):
        if name in bsdf.inputs:
            try:
                bsdf.inputs[name].default_value = val
            except Exception:
                pass
    # smudges + run-off streaks widen the roughness in patches
    x0, y0 = bsdf.location.x - 760, bsdf.location.y - 520
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (x0 - 400, y0)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (x0 - 200, y0)
    mp.inputs["Scale"].default_value = (2.2, 2.2, 0.35)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.location = (x0, y0)
    nz.inputs["Scale"].default_value = 3.2
    nz.inputs["Detail"].default_value = 6.0
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB"); rp.location = (x0 + 200, y0)
    rp.color_ramp.elements[0].position = 0.50
    rp.color_ramp.elements[1].position = 0.85
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
    sc_ = nt.nodes.new("ShaderNodeMath"); sc_.location = (x0 + 420, y0)
    sc_.operation = "MULTIPLY"
    sc_.inputs[1].default_value = 0.30
    nt.links.new(rp.outputs["Color"], sc_.inputs[0])
    add = nt.nodes.new("ShaderNodeMath"); add.location = (x0 + 620, y0)
    add.operation = "ADD"
    add.use_clamp = True
    r_in = bsdf.inputs["Roughness"]
    if r_in.links:
        nt.links.new(r_in.links[0].from_socket, add.inputs[0])
    else:
        add.inputs[0].default_value = r_in.default_value
    nt.links.new(sc_.outputs["Value"], add.inputs[1])
    nt.links.new(add.outputs["Value"], r_in)
    mat["realism_glass"] = True
    return True


def _set(node, name, value):
    if name in node.inputs:
        try:
            node.inputs[name].default_value = value
        except Exception:
            pass


def _chain_bump(nt, bsdf, height, strength, distance, loc):
    """Add a Bump node on top of whatever already drives the BSDF normal."""
    prev = bsdf.inputs["Normal"].links[0].from_socket if bsdf.inputs["Normal"].links else None
    bn = nt.nodes.new("ShaderNodeBump"); bn.location = loc
    bn.inputs["Strength"].default_value = strength
    bn.inputs["Distance"].default_value = distance
    nt.links.new(height, bn.inputs["Height"])
    if prev is not None:
        nt.links.new(prev, bn.inputs["Normal"])
    nt.links.new(bn.outputs["Normal"], bsdf.inputs["Normal"])
    return bn


def upgrade_person(mat, kind):
    """Skin gets subsurface + pores + flushing; cloth gets sheen + weave + fold shading; hair gets
    a coat and strand bump. Materials are per-colour (person_<kind>_<hex>), so this is a handful."""
    if mat is None or not mat.use_nodes or mat.get("realism_person"):
        return False
    nt = mat.node_tree
    bsdf = _principled(mat)
    if bsdf is None:
        return False
    x0, y0 = bsdf.location.x - 900, bsdf.location.y - 600
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (x0 - 400, y0)
    base_in = bsdf.inputs["Base Color"]
    src = base_in.links[0].from_socket if base_in.links else None

    def noise(scale, detail, mapping_scale=(1.0, 1.0, 1.0), loc=(0, 0)):
        mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (x0 - 200 + loc[0], y0 + loc[1])
        mp.inputs["Scale"].default_value = mapping_scale
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nz = nt.nodes.new("ShaderNodeTexNoise"); nz.location = (x0 + loc[0], y0 + loc[1])
        nz.inputs["Scale"].default_value = scale
        nz.inputs["Detail"].default_value = detail
        nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
        return nz

    if kind in ("skin", "lip"):
        _set(bsdf, "Subsurface Weight", 0.40)
        _set(bsdf, "Subsurface Radius", (1.0, 0.35, 0.22))
        _set(bsdf, "Subsurface Scale", 0.035)
        _set(bsdf, "Specular IOR Level", 0.50)
        _set(bsdf, "Roughness", 0.48 if kind == "skin" else 0.34)
        pores = noise(650.0, 3.0, loc=(0, -300))
        _chain_bump(nt, bsdf, pores.outputs["Fac"], 0.10, 0.002, (x0 + 400, y0 - 300))
        if src is not None and kind == "skin":                  # blotchy flushing, cheeks / nose
            fl = noise(7.0, 4.0, loc=(0, -600))
            st = nt.nodes.new("ShaderNodeMath"); st.location = (x0 + 220, y0 - 600)
            st.operation = "MULTIPLY"; st.inputs[1].default_value = 0.30
            nt.links.new(fl.outputs["Fac"], st.inputs[0])
            col = _mix(nt, "MULTIPLY", st.outputs["Value"], src, (1.0, 0.80, 0.74, 1.0), (x0 + 420, y0 - 450))
            nt.links.new(col.outputs["Color"], base_in)
    elif kind in ("top", "bottom"):
        _set(bsdf, "Sheen Weight", 0.50)
        _set(bsdf, "Sheen Roughness", 0.40)
        _set(bsdf, "Roughness", 0.86)
        wv = nt.nodes.new("ShaderNodeTexBrick"); wv.location = (x0, y0 - 300)
        wv.inputs["Scale"].default_value = 380.0
        wv.inputs["Mortar Size"].default_value = 0.12
        wv.inputs["Mortar Smooth"].default_value = 0.1
        nt.links.new(tc.outputs["Object"], wv.inputs["Vector"])
        _chain_bump(nt, bsdf, wv.outputs["Fac"], 0.22, 0.0015, (x0 + 400, y0 - 300))
        if src is not None:                                     # fold / crease shading
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion"); ao.location = (x0, y0 - 560)
            ao.samples = 3
            ao.inputs["Distance"].default_value = 0.07
            mr = nt.nodes.new("ShaderNodeMapRange"); mr.location = (x0 + 200, y0 - 560)
            mr.inputs["To Min"].default_value = 0.55
            nt.links.new(ao.outputs["AO"], mr.inputs["Value"])
            col = _mix(nt, "MULTIPLY", 1.0, src, mr.outputs["Result"], (x0 + 420, y0 - 560))
            nt.links.new(col.outputs["Color"], base_in)
    elif kind == "hair":
        _set(bsdf, "Coat Weight", 0.35)
        _set(bsdf, "Coat Roughness", 0.30)
        _set(bsdf, "Roughness", 0.42)
        strands = noise(220.0, 2.0, mapping_scale=(1.0, 1.0, 0.06), loc=(0, -300))
        _chain_bump(nt, bsdf, strands.outputs["Fac"], 0.45, 0.003, (x0 + 400, y0 - 300))
        if src is not None:
            sv = noise(60.0, 3.0, mapping_scale=(1.0, 1.0, 0.1), loc=(0, -600))
            col = _mix(nt, "MULTIPLY", 0.55, src, (0.55, 0.52, 0.50, 1.0), (x0 + 420, y0 - 500))
            nt.links.new(sv.outputs["Fac"], col.inputs["Fac"])
            nt.links.new(col.outputs["Color"], base_in)
    elif kind == "shoe":
        _set(bsdf, "Coat Weight", 0.25)
        _set(bsdf, "Coat Roughness", 0.25)
    else:
        return False
    mat["realism_person"] = True
    return True


def ground_people():
    """Snap every pedestrian onto the real surface under its feet. people.py places them all at
    BASE_Z (sidewalk height, 0.15 m) but many stand on crosswalks / lots a few cm above zero, so
    the whole crowd hovered ~13 cm. Runs last so every surface already exists."""
    from mathutils import Vector
    sc = bpy.context.scene
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    moved, deltas = 0, []
    for ob in bpy.data.objects:
        if not ob.name.startswith("Person_") or "src" in ob.name or ob.type != "MESH":
            continue
        mw = ob.matrix_world
        zmin = min((mw @ v.co).z for v in ob.data.vertices)
        origin = Vector((mw.translation.x, mw.translation.y, zmin - 0.003))   # below the soles: no self-hits
        ground = None
        for _ in range(4):                          # skip any other figure standing right there
            hit, pt, _n, _i, hob, _m = sc.ray_cast(dg, origin, Vector((0.0, 0.0, -1.0)), distance=3.0)
            if not hit:
                break
            if hob is not None and hob.name.startswith("Person_"):
                origin = Vector((pt.x, pt.y, pt.z - 0.002))
                continue
            ground = pt.z
            break
        if ground is None:
            continue
        delta = ground - zmin
        if abs(delta) < 0.001 or abs(delta) > 0.6:
            continue
        ob.location.z += delta
        moved += 1
        deltas.append(delta)
    if moved:
        deltas.sort()
        print("  realism: grounded {} pedestrians (median shift {:+.3f} m)".format(
            moved, deltas[len(deltas) // 2]))
    return moved


def render_settings():
    sc = bpy.context.scene
    hi = CONFIG.get("quality") == "high"
    c = sc.cycles
    for attr, val in (
        ("max_bounces", 12 if hi else 8),
        ("transmission_bounces", 12 if hi else 8),     # glass over interiors needs depth
        ("glossy_bounces", 6 if hi else 4),
        ("diffuse_bounces", 4 if hi else 3),
        ("volume_bounces", 1),
        ("use_adaptive_sampling", True),
        ("adaptive_threshold", 0.01 if hi else 0.02),
        ("sample_clamp_indirect", 8.0),                # kills fireflies from bright glass reflections
        ("filter_width", 1.2),
        ("use_denoising", True),
        ("denoiser", "OPENIMAGEDENOISE"),
    ):
        try:
            setattr(c, attr, val)
        except Exception:
            pass


def post_stack():
    """Compositor: bloom + lens dispersion + vignette. Quietly skipped if a node API differs."""
    sc = bpy.context.scene
    try:
        sc.use_nodes = True
        nt = sc.node_tree
        nt.nodes.clear()
        rl = nt.nodes.new("CompositorNodeRLayers"); rl.location = (-800, 0)
        gl = nt.nodes.new("CompositorNodeGlare"); gl.location = (-560, 0)
        gl.glare_type = "FOG_GLOW"
        gl.quality = "MEDIUM"
        gl.threshold = 1.1
        gl.size = 7
        gl.mix = -0.55                                  # subtle: mostly the original image
        ld = nt.nodes.new("CompositorNodeLensdist"); ld.location = (-320, 0)
        if "Dispersion" in ld.inputs:
            ld.inputs["Dispersion"].default_value = 0.012
        if "Distort" in ld.inputs:
            ld.inputs["Distort"].default_value = 0.0
        elif hasattr(ld, "use_fit"):
            pass
        # vignette: darker copy of the frame, blended back toward the original by a soft ellipse
        dark = nt.nodes.new("CompositorNodeMixRGB"); dark.location = (-80, -200)
        dark.blend_type = "MULTIPLY"
        dark.inputs[0].default_value = 1.0
        dark.inputs[2].default_value = (0.58, 0.58, 0.58, 1.0)
        el = nt.nodes.new("CompositorNodeEllipseMask"); el.location = (-320, -420)
        el.width, el.height = 0.96, 0.96
        bl = nt.nodes.new("CompositorNodeBlur"); bl.location = (-80, -420)
        bl.filter_type = "GAUSS"
        bl.use_relative = True
        bl.factor_x = bl.factor_y = 22.0
        fin = nt.nodes.new("CompositorNodeMixRGB"); fin.location = (160, 0)
        fin.blend_type = "MIX"
        co = nt.nodes.new("CompositorNodeComposite"); co.location = (420, 0)
        first = rl.outputs["Image"]
        tod = "golden"
        try:
            import lighting
            tod = lighting._tod()
        except Exception:
            pass
        if C.is_la() and tod != "night":                 # the LA reference grade (was render_export._grade)
            cb = nt.nodes.new("CompositorNodeColorBalance"); cb.location = (-700, 0)
            cb.correction_method = "LIFT_GAMMA_GAIN"
            warm = 1.0 if tod == "golden" else 0.5
            cb.gain = (1.0 + 0.05 * warm, 1.0, 1.0 - 0.07 * warm)
            cb.gamma = (1.0 + 0.02 * warm, 1.0, 1.0 - 0.03 * warm)
            nt.links.new(first, cb.inputs["Image"])
            first = cb.outputs["Image"]
        nt.links.new(first, gl.inputs["Image"])
        nt.links.new(gl.outputs["Image"], ld.inputs["Image"])
        nt.links.new(ld.outputs["Image"], dark.inputs[1])
        nt.links.new(el.outputs["Mask"], bl.inputs["Image"])
        nt.links.new(bl.outputs["Image"], fin.inputs[0])
        nt.links.new(dark.outputs["Image"], fin.inputs[1])
        nt.links.new(ld.outputs["Image"], fin.inputs[2])
        nt.links.new(fin.outputs["Image"], co.inputs["Image"])
        sc["realism_post"] = True            # render_export._grade defers to this stack
        return True
    except Exception as exc:
        print("  !! post stack skipped: {}".format(exc))
        return False


def sky_clouds():
    """Procedural cloud deck over the Nishita sky, so glass reflections and the open sky have
    structure instead of a bare gradient. The sun is a separate Sun lamp, so the clouds change
    sky colour and ambient light but never move the shadows. Daylight Nishita sky only."""
    world = bpy.context.scene.world
    if world is None or not world.use_nodes or world.get("realism_clouds"):
        return False
    nt = world.node_tree
    sky = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeTexSky"), None)
    bg = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBackground"), None)
    if sky is None or bg is None:
        return False
    tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1100, -500)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); sep.location = (-900, -500)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    zc = nt.nodes.new("ShaderNodeMath"); zc.location = (-700, -620)
    zc.operation = "MAXIMUM"
    zc.inputs[1].default_value = 0.10
    nt.links.new(sep.outputs["Z"], zc.inputs[0])
    ux = nt.nodes.new("ShaderNodeMath"); ux.location = (-520, -460)
    ux.operation = "DIVIDE"
    nt.links.new(sep.outputs["X"], ux.inputs[0]); nt.links.new(zc.outputs["Value"], ux.inputs[1])
    uy = nt.nodes.new("ShaderNodeMath"); uy.location = (-520, -600)
    uy.operation = "DIVIDE"
    nt.links.new(sep.outputs["Y"], uy.inputs[0]); nt.links.new(zc.outputs["Value"], uy.inputs[1])
    cb = nt.nodes.new("ShaderNodeCombineXYZ"); cb.location = (-340, -520)
    nt.links.new(ux.outputs["Value"], cb.inputs["X"]); nt.links.new(uy.outputs["Value"], cb.inputs["Y"])
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.location = (-140, -520)
    nz.inputs["Scale"].default_value = 1.7
    nz.inputs["Detail"].default_value = 9.0
    nz.inputs["Roughness"].default_value = 0.58
    if "Distortion" in nz.inputs:
        nz.inputs["Distortion"].default_value = 0.35
    nt.links.new(cb.outputs["Vector"], nz.inputs["Vector"])
    rp = nt.nodes.new("ShaderNodeValToRGB"); rp.location = (60, -520)
    rp.color_ramp.elements[0].position = 0.50
    rp.color_ramp.elements[1].position = 0.80
    nt.links.new(nz.outputs["Fac"], rp.inputs["Fac"])
    hz = nt.nodes.new("ShaderNodeMapRange"); hz.location = (60, -760)    # fade into the haze at the horizon
    hz.inputs["From Min"].default_value = 0.03
    hz.inputs["From Max"].default_value = 0.30
    nt.links.new(sep.outputs["Z"], hz.inputs["Value"])
    mk = nt.nodes.new("ShaderNodeMath"); mk.location = (280, -600)
    mk.operation = "MULTIPLY"
    nt.links.new(rp.outputs["Color"], mk.inputs[0]); nt.links.new(hz.outputs["Result"], mk.inputs[1])
    mk2 = nt.nodes.new("ShaderNodeMath"); mk2.location = (460, -600)
    mk2.operation = "MULTIPLY"
    mk2.inputs[1].default_value = 0.88
    nt.links.new(mk.outputs["Value"], mk2.inputs[0])
    hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.location = (280, -300)   # bright, desaturated cloud body
    hs.inputs["Saturation"].default_value = 0.30
    hs.inputs["Value"].default_value = 1.45
    nt.links.new(sky.outputs[0], hs.inputs["Color"])
    mixn = _mix(nt, "MIX", mk2.outputs["Value"], sky.outputs[0], hs.outputs["Color"], (680, -80))
    nt.links.new(mixn.outputs["Color"], bg.inputs["Color"])
    world["realism_clouds"] = True
    return True


def build():
    if not CONFIG.get("realism", True):
        print("  realism: skipped (--no-realism)")
        return 0
    n_w = n_g = n_p = 0
    for mat in list(bpy.data.materials):
        if mat is None or not mat.use_nodes:
            continue
        name = mat.name
        if name.lower().startswith("person_"):
            n_p += int(upgrade_person(mat, name.split("_")[1]))
            continue
        if name.lower().startswith("glass"):
            n_g += int(upgrade_glass(mat))
            continue
        kind = _kind(name)
        if kind:
            n_w += int(weather(mat, kind))
    ground_people()
    render_settings()
    post = post_stack()
    clouds = sky_clouds()
    print("  realism: {} materials weathered, {} glass, {} person shaders, post stack {}, clouds {}".format(
        n_w, n_g, n_p, "on" if post else "off", "on" if clouds else "off"))
    return n_w + n_g
