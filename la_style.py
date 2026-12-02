# =============================================================================
#  CITY BUILD  --  LA STYLE
#  The things that make a city read as Los Angeles rather than anywhere else:
#
#    * palms      Mexican fan palms (Washingtonia) with the dead-frond skirt, and
#                 fat Canary Island date palms. Grown procedurally, instanced.
#    * backdrop   San Gabriel-style mountain wall to the north, low foothills
#                 elsewhere, and a dusty apron so the horizon is never void.
#    * strip mall one-storey shop row with a pole sign and a striped surface
#                 parking lot out front, palms along the kerb.
#
#  standalone:  blender -b -P la_style.py -- --quality preview
# =============================================================================
import bpy
import bmesh
import math
import os
import sys
from mathutils import Vector

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import CONFIG, U, rng, plan_city, add_box
from buildings_core import BASE_Z, emit_building

GOLDEN = math.radians(137.5)


# -----------------------------------------------------------------------------
# small mesh helpers
# -----------------------------------------------------------------------------
def _finish(name, bm, mat, col, smooth=False, hide=False):
    if len(bm.faces) == 0:
        bm.free()
        return None
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(me)
    bm.free()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    C.link_object(ob, col)
    ob.data.materials.append(C.M(mat))
    if hide:
        ob.hide_render = True
        ob.hide_viewport = True
    return ob


# -----------------------------------------------------------------------------
# palms
# -----------------------------------------------------------------------------
def _trunk(R, height, r_base, r_top, lean, sides=9):
    """Tapered trunk with a root flare and faint leaf-scar banding."""
    bm = bmesh.new()
    n = max(10, int(height / 0.55))
    ang = R.uniform(0, math.tau)
    lx, ly = math.cos(ang) * lean, math.sin(ang) * lean
    rings = []
    for i in range(n + 1):
        t = i / n
        r = r_top + (r_base - r_top) * (1.0 - t) ** 0.85
        if t < 0.05:
            r *= 1.0 + (0.05 - t) * 7.0          # root flare
        r *= 1.025 if i % 2 else 0.99            # leaf-scar rings
        off = t * t
        cx, cy = lx * off, ly * off
        ring = []
        for k in range(sides):
            a = k / sides * math.tau
            ring.append(bm.verts.new((cx + math.cos(a) * r,
                                      cy + math.sin(a) * r, height * t)))
        rings.append(ring)
    for i in range(n):
        a, b = rings[i], rings[i + 1]
        for k in range(sides):
            k2 = (k + 1) % sides
            bm.faces.new((a[k], a[k2], b[k2], b[k]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    return bm, Vector((lx, ly, height))


def _fan_frond(bm, o, az, el0, plen, brad, droop, nleaf=15, spread=2.5, wleaf=0.21):
    """One Washingtonia frond: arched petiole then a fan of spiky leaflets."""
    ca, sa = math.cos(az), math.sin(az)
    side = Vector((-sa, ca, 0.0))
    steps = 5
    el = el0
    p = Vector(o)
    pts = [p.copy()]
    for _ in range(steps):
        el -= droop * 0.20
        step = plen / steps
        p = p + Vector((ca * math.cos(el) * step, sa * math.cos(el) * step,
                        math.sin(el) * step))
        pts.append(p.copy())
    w = 0.04
    left = [bm.verts.new(q - side * w) for q in pts]
    right = [bm.verts.new(q + side * w) for q in pts]
    for i in range(steps):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    tip = pts[-1]
    end = (pts[-1] - pts[-2]).normalized()
    for j in range(nleaf):
        u = (j / (nleaf - 1) - 0.5) * spread
        d = end * math.cos(u) + side * math.sin(u)
        d.z -= 0.22 * abs(math.sin(u)) + 0.10 * droop
        d.normalize()
        L = brad * (1.0 - 0.16 * abs(u))
        mid = tip + d * (L * 0.5) + Vector((0, 0, -0.10 * droop))
        far = tip + d * L + Vector((0, 0, -0.34 * droop - 0.10))
        n_ = d.cross(Vector((0, 0, 1)))
        if n_.length < 1e-4:
            n_ = side.copy()
        n_.normalize()
        v = [bm.verts.new(tip + n_ * 0.02), bm.verts.new(mid + n_ * wleaf),
             bm.verts.new(far), bm.verts.new(mid - n_ * wleaf),
             bm.verts.new(tip - n_ * 0.02)]
        bm.faces.new(v)


def _feather_frond(bm, o, az, el0, length, width, droop):
    """Canary-palm frond: a long arching feather, tapered at both ends."""
    ca, sa = math.cos(az), math.sin(az)
    side = Vector((-sa, ca, 0.0))
    steps = 7
    el = el0
    p = Vector(o)
    pts = [p.copy()]
    for _ in range(steps):
        el -= droop * 0.30
        step = length / steps
        p = p + Vector((ca * math.cos(el) * step, sa * math.cos(el) * step,
                        math.sin(el) * step))
        pts.append(p.copy())
    left, right = [], []
    for i, q in enumerate(pts):
        s = i / steps
        wd = width * math.sin(math.pi * min(1.0, 0.12 + 0.88 * s)) * 0.5
        fold = 0.18 * wd                         # V-fold so it catches light
        left.append(bm.verts.new(q - side * wd - Vector((0, 0, fold))))
        right.append(bm.verts.new(q + side * wd - Vector((0, 0, fold))))
    for i in range(steps):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))


def build_palm(name, kind, R, col):
    """Return the source parts [trunk, live fronds, dead skirt] of one palm."""
    if kind == "washingtonia":
        height = R.uniform(16.0, 25.0)
        trunk_bm, top = _trunk(R, height, R.uniform(0.30, 0.38),
                               R.uniform(0.15, 0.20), R.uniform(0.2, 1.6))
        crown = bmesh.new()
        dead = bmesh.new()
        tiers = [(9, 62, 1.15, 0.95, 0.45), (12, 36, 1.65, 1.15, 0.70),
                 (10, 8, 2.05, 1.25, 1.00)]
        az0 = R.uniform(0, math.tau)
        k = 0
        for (count, el_deg, plen, brad, droop) in tiers:
            for _ in range(count):
                az = az0 + k * GOLDEN + R.uniform(-0.15, 0.15)
                _fan_frond(crown, top + Vector((0, 0, R.uniform(-0.1, 0.15))),
                           az, math.radians(el_deg + R.uniform(-7, 7)),
                           plen * R.uniform(0.9, 1.1), brad * R.uniform(0.9, 1.1),
                           droop)
                k += 1
        # the dead-frond skirt that makes a Washingtonia unmistakable
        for i in range(R.randint(26, 34)):
            az = az0 + i * GOLDEN
            z = top.z - R.uniform(0.15, 4.6)
            ox = top.x * (z / height) ** 2
            oy = top.y * (z / height) ** 2
            r = 0.2
            _fan_frond(dead, Vector((ox + math.cos(az) * r, oy + math.sin(az) * r, z)),
                       az, math.radians(R.uniform(-80, -55)), 1.6, 0.95, -0.15,
                       nleaf=9, spread=1.5, wleaf=0.13)
        parts = [(trunk_bm, "palm_bark", True), (crown, "palm_frond", False),
                 (dead, "palm_dead", False)]
    else:                                       # canary island date palm
        height = R.uniform(7.5, 11.0)
        trunk_bm, top = _trunk(R, height, R.uniform(0.62, 0.78),
                               R.uniform(0.50, 0.62), R.uniform(0.0, 0.5), sides=10)
        crown = bmesh.new()
        az0 = R.uniform(0, math.tau)
        for i in range(46):
            tier = i / 46.0
            el = math.radians(78 - 66 * tier + R.uniform(-6, 6))
            _feather_frond(crown, top + Vector((0, 0, 0.1)),
                           az0 + i * GOLDEN, el,
                           R.uniform(3.8, 5.0) * (0.8 + 0.3 * tier),
                           R.uniform(0.9, 1.3), 0.55 + 0.6 * tier)
        parts = [(trunk_bm, "palm_bark", True), (crown, "palm_frond", False)]

    out = []
    for i, (bm, mat, smooth) in enumerate(parts):
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        ob = _finish("{}_{}".format(name, i), bm, mat, col, smooth=smooth, hide=True)
        if ob:
            out.append(ob)
    return out


def _instance(parts, name, col, loc, rot, scale):
    for src in parts:
        ob = bpy.data.objects.new(name + "_" + src.name.split("_")[-1], src.data)
        ob.location = loc
        ob.rotation_euler = (0.0, 0.0, rot)
        ob.scale = (scale, scale, scale)
        C.link_object(ob, col)


def request_palm(x, y):
    """Called by other modules (houses, strip malls) before la_style.build()."""
    lst = C.get_asset("la_extra_palms", None)
    if lst is None:
        lst = []
        C.set_asset("la_extra_palms", lst)
    lst.append((x, y))


def build_palms(R, plan):
    src = C.col("CITY_LA_src")
    col = C.col("CITY_LA")
    washing = [build_palm("Palm_W{}".format(i), "washingtonia", R, src) for i in range(5)]
    canary = [build_palm("Palm_C{}".format(i), "canary", R, src) for i in range(2)]
    half = plan["half"]
    density = CONFIG.get("density", 0.85)
    n = 0

    def put(x, y, kind=None):
        nonlocal n
        if abs(x) > half or abs(y) > half:
            return
        kind = kind or ("w" if R.random() < 0.75 else "c")
        parts = R.choice(washing if kind == "w" else canary)
        if not parts:
            return
        _instance(parts, "Palm_{:04d}".format(n), col,
                  (x + R.gauss(0, 0.10), y + R.gauss(0, 0.10), BASE_Z),
                  R.uniform(0, math.tau), R.uniform(0.90, 1.22))
        n += 1

    # 1. palm-lined boulevards: take the street-tree slots trees.py handed over
    pits = C.get_asset("tree_pits", [])
    sw = U["sidewalk"]
    if pits:
        for (x, y) in pits:
            if C.la_palm_slot(x, y) and R.random() < 0.95 * density:
                put(x, y, "w" if R.random() < 0.85 else "c")
    else:
        spacing = 11.0
        for blk in plan["blocks"]:
            cx, cy, bw, bh = blk["cx"], blk["cy"], blk["w"], blk["h"]
            for (along, cross, horiz) in ((bw, bh, True), (bh, bw, False)):
                count = max(0, int(along / spacing))
                for i in range(count):
                    t = (i + 0.5) / max(1, count) - 0.5
                    for sgn in (-1, 1):
                        if horiz:
                            x, y = cx + along * t, cy + sgn * (cross * 0.5 + sw * 0.42)
                        else:
                            y, x = cy + along * t, cx + sgn * (cross * 0.5 + sw * 0.42)
                        if C.la_palm_slot(x, y) and R.random() < 0.8 * density:
                            put(x, y, "w")

    # 2. palms other modules asked for (front yards, parking lots)
    for (x, y) in C.get_asset("la_extra_palms", []) or []:
        put(x, y)

    # 3. parks: a grove of canary palms plus scattered fan palms
    for park in plan.get("parks", []):
        for _ in range(int(9 * density)):
            put(R.uniform(park["x0"] + 4, park["x1"] - 4),
                R.uniform(park["y0"] + 4, park["y1"] - 4),
                "c" if R.random() < 0.4 else "w")
    print("  palms: {} instances from {} grown variants".format(
        n, len(washing) + len(canary)))
    return n


# -----------------------------------------------------------------------------
# backdrop: mountains + apron
# -----------------------------------------------------------------------------
def _apron_material(near_r=330.0):
    """Ground for the 16 km apron. The shared la_ground material samples image
    textures in world space; over a plane this large those tile thousands of
    times and Cycles (no mip-mapping) aliases them into hard stripes toward the
    horizon. This one is purely procedural: broad dry washes (hundreds of m),
    scrub-field patches (tens of m) and a faint speckle, so it never tiles."""
    mat = bpy.data.materials.get("la_apron")
    if mat is not None:
        return mat
    mat = bpy.data.materials.new("la_apron")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 1.0
    coord = nt.nodes.new("ShaderNodeTexCoord")

    def noise(scale, detail, rough):
        n = nt.nodes.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        nt.links.new(coord.outputs["Object"], n.inputs["Vector"])
        return n

    broad = noise(0.0042, 4.0, 0.55)         # ~240 m washes
    scrub = noise(0.030, 3.0, 0.60)          # ~33 m patches
    fine = noise(0.35, 2.0, 0.50)            # ~3 m speckle
    mix1 = nt.nodes.new("ShaderNodeMixRGB")
    mix1.blend_type = "MIX"
    mix1.inputs["Fac"].default_value = 0.30
    nt.links.new(broad.outputs["Fac"], mix1.inputs["Color1"])
    nt.links.new(scrub.outputs["Fac"], mix1.inputs["Color2"])
    mix2 = nt.nodes.new("ShaderNodeMixRGB")
    mix2.blend_type = "MIX"
    mix2.inputs["Fac"].default_value = 0.12
    nt.links.new(mix1.outputs["Color"], mix2.inputs["Color1"])
    nt.links.new(fine.outputs["Fac"], mix2.inputs["Color2"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position, cr.elements[0].color = 0.30, (0.115, 0.082, 0.050, 1.0)  # dusty brown wash
    cr.elements[1].position, cr.elements[1].color = 0.68, (0.255, 0.205, 0.125, 1.0)  # dry tan
    e = cr.elements.new(0.52)
    e.color = (0.175, 0.135, 0.082, 1.0)
    nt.links.new(mix2.outputs["Color"], ramp.inputs["Fac"])
    # T-031: the apron read ~20% paler than the plate it surrounds, so the seam showed as a
    # tonal step. Match the plate tone at its edge, then ease to the full tone with distance.
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(coord.outputs["Object"], ln.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.clamp = True
    mr.inputs["From Min"].default_value = near_r
    mr.inputs["From Max"].default_value = near_r + 1800.0
    mr.inputs["To Min"].default_value = 0.78
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(ln.outputs["Value"], mr.inputs["Value"])
    tone = nt.nodes.new("ShaderNodeMixRGB")
    tone.blend_type = "MULTIPLY"
    tone.inputs["Fac"].default_value = 1.0
    nt.links.new(ramp.outputs["Color"], tone.inputs["Color1"])
    nt.links.new(mr.outputs["Result"], tone.inputs["Color2"])
    nt.links.new(tone.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def _tint_mountain(mat):
    """Height-graded colour: hazy tan foothills -> dusty brown -> cool grey summits."""
    if mat is None or not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if bsdf is None:
        return
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mapr = nt.nodes.new("ShaderNodeMapRange")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    mapr.inputs["From Min"].default_value = 0.0
    mapr.inputs["From Max"].default_value = 900.0
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.46, 0.40, 0.33, 1.0)
    el[1].position, el[1].color = 1.0, (0.34, 0.35, 0.38, 1.0)
    mid = el.new(0.35)
    mid.color = (0.42, 0.33, 0.25, 1.0)
    nt.links.new(geo.outputs["Position"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mapr.inputs["Value"])
    nt.links.new(mapr.outputs["Result"], ramp.inputs["Fac"])
    # LA smog: blend toward a pale warm haze with camera distance
    cam = nt.nodes.new("ShaderNodeCameraData")
    dist = nt.nodes.new("ShaderNodeMapRange")
    dist.inputs["From Min"].default_value = 2500.0
    dist.inputs["From Max"].default_value = 8000.0
    dist.inputs["To Min"].default_value = 0.10
    dist.inputs["To Max"].default_value = 0.55
    dist.clamp = True
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["B"].default_value = (0.62, 0.62, 0.68, 1.0)   # blue-brown smog
    nt.links.new(cam.outputs["View Distance"], dist.inputs["Value"])
    nt.links.new(dist.outputs["Result"], mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix.inputs["A"])
    for l in list(bsdf.inputs["Base Color"].links):
        nt.links.remove(l)
    nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])


def build_backdrop(R, plan):
    col = C.col("CITY_LA")
    half = plan["half"]
    r_in = half * 2.0 + 3500.0       # far enough to read as a distant range
    depth = 3500.0
    n_theta, n_r = 180, 8
    ph = [R.uniform(0, math.tau) for _ in range(8)]

    def ridge(th):
        # +Y is north: the big San Gabriel wall; low foothills east/west;
        # nothing to the south (ocean side)
        north = max(0.0, math.sin(th)) ** 1.3
        n1 = (math.sin(th * 3 + ph[0]) + 0.6 * math.sin(th * 7 + ph[1]) +
              0.35 * math.sin(th * 13 + ph[2]) + 0.2 * math.sin(th * 29 + ph[3]))
        n1 = 0.5 + 0.5 * n1 / 2.15
        sides = (abs(math.cos(th)) ** 1.5) * (0.5 + 0.5 * math.sin(th * 5 + ph[4]))
        h = 620.0 * north * (0.45 + 0.55 * n1) + 130.0 * sides * (0.4 + 0.6 * n1)
        return max(0.0, h)

    bm = bmesh.new()
    rings = []
    for j in range(n_r + 1):
        u = j / n_r
        r = r_in + u * depth
        prof = math.sin(min(1.0, u / 0.55) * math.pi * 0.5) if u < 0.55 else \
            max(0.0, 1.0 - (u - 0.55) * 0.9)
        ring = []
        for i in range(n_theta):
            th = i / n_theta * math.tau
            h = ridge(th) * prof
            h += 28.0 * prof * math.sin(th * 41 + u * 8.0 + ph[5]) * \
                math.sin(th * 17 + ph[6])
            ring.append(bm.verts.new((r * math.cos(th), r * math.sin(th),
                                      BASE_Z - 0.6 + max(0.0, h))))
        rings.append(ring)
    for j in range(n_r):
        a, b = rings[j], rings[j + 1]
        for i in range(n_theta):
            i2 = (i + 1) % n_theta
            bm.faces.new((a[i], a[i2], b[i2], b[i]))
    mt = _finish("LA_Mountains", bm, "la_mountain", col, smooth=True)
    _tint_mountain(mt.data.materials[0] if mt else None)

    # dusty apron so the horizon is ground, not void
    bm2 = bmesh.new()
    bmesh.ops.create_circle(bm2, cap_ends=True, radius=r_in + depth + 600.0,
                            segments=72)
    for v in bm2.verts:
        v.co.z = BASE_Z - 0.62
    apron = _finish("LA_Apron", bm2, "la_ground", col)
    if apron is not None:                    # T-030: see _apron_material
        apron.data.materials.clear()
        apron.data.materials.append(_apron_material(half + 170.0))
    print("  backdrop: mountain ring r={:.0f}-{:.0f} m".format(r_in, r_in + depth))


# -----------------------------------------------------------------------------
# bounded haze volume (a world volume would extinguish the sun, see lighting.py)
# -----------------------------------------------------------------------------
def build_haze(plan):
    import lighting
    T = lighting.TOD[lighting._tod()]
    # opt-in (--haze-box): A/B tested, the bounded volume costs Cycles time and
    # dims the sky/sun by ~45%, so the default LA haze is the mountains' distance
    # blend instead.
    if not CONFIG.get("haze_box") or T["lamps"] or T["haze"] <= 0:
        return
    half = plan["half"] * 1.35 + 60.0
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= half * 2.0
        v.co.y *= half * 2.0
        v.co.z = BASE_Z + (v.co.z + 0.5) * 300.0
    me = bpy.data.meshes.new("LA_Haze_mesh")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("LA_Haze", me)
    C.link_object(ob, C.col("CITY_LA"))
    mat = bpy.data.materials.new("la_haze")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.80, 0.83, 0.90, 1.0)
    vol.inputs["Density"].default_value = T["haze"]
    try:
        vol.inputs["Anisotropy"].default_value = 0.4
    except Exception:
        pass
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    ob.data.materials.append(mat)
    ob.visible_shadow = False        # keep the sun's shadows crisp
    print("  haze box: {:.0f} m across, density {}".format(half * 2, T["haze"]))


# -----------------------------------------------------------------------------
# strip mall
# -----------------------------------------------------------------------------
def strip_mall(name, rect, R, collection, detail):
    x0, y0, x1, y1 = rect
    w, h = x1 - x0, y1 - y0
    depth = max(9.0, min(h * 0.42, 15.0))
    bld = (x0, y1 - depth, x1, y1)
    res = emit_building(name, bld, 5.6, "strip_mall", collection, R,
                        detail=detail, ground_floor=True)

    # surface lot in front (south): asphalt, stall stripes, kerb planter strip
    ya, yb = y0 + 0.5, y1 - depth - 0.4
    lot_d = yb - ya
    cx = (x0 + x1) * 0.5
    if lot_d > 6.0:
        add_box(name + "_Lot", (w - 0.6, lot_d, 0.06), loc=(cx, (ya + yb) * 0.5, BASE_Z + 0.03),
                mat="asphalt", collection=collection)
        bm = bmesh.new()
        stall_w, stall_d = 2.7, 5.4
        rows = [yb - stall_d]
        if lot_d >= stall_d * 2 + 6.2:
            rows.append(ya)
        for ry in rows:
            x = x0 + 0.5
            while x <= x1 - 0.5:
                v = [bm.verts.new((x - 0.05, ry, BASE_Z + 0.07)),
                     bm.verts.new((x + 0.05, ry, BASE_Z + 0.07)),
                     bm.verts.new((x + 0.05, ry + stall_d, BASE_Z + 0.07)),
                     bm.verts.new((x - 0.05, ry + stall_d, BASE_Z + 0.07))]
                bm.faces.new(v)
                x += stall_w
        _finish(name + "_Stalls", bm, "paint_white", collection)
    _pylon_sign(name, x0 + w * R.choice([0.12, 0.88]), y0 + 1.2, R, collection)
    # palms along the kerb edge of the lot
    for k in range(R.randint(1, 3)):
        request_palm(x0 + (k + 0.5) * w / 3.0 + R.uniform(-2, 2), y0 + 0.9)
    return res


# -----------------------------------------------------------------------------
_CENTER_NAMES = ["VALLEY PLAZA", "SUNSET PLAZA", "PACIFIC CENTER", "WESTERN PLAZA",
                 "LA MESA CENTER", "GOLDEN STATE PLAZA", "CRENSHAW CENTER"]
_TENANT_FALLBACK = ["LIQUOR", "MARKET", "NAILS", "TACOS", "DONUTS", "SMOG CHECK",
                    "CHECK CASHING", "PHARMACY"]


def _pylon_sign(name, px, py, R, collection):
    """Twin-post multi-tenant pylon: centre name on top, stacked tenant panels."""
    try:
        import signage
        trades = list(getattr(signage, "LA_TRADES", _TENANT_FALLBACK))
        text_mesh = signage.text_mesh
    except Exception:
        trades, text_mesh = list(_TENANT_FALLBACK), None
    for sx in (-1.5, 1.5):
        add_box("{}_Post{}".format(name, "L" if sx < 0 else "R"), (0.40, 0.40, 11.6),
                loc=(px + sx * 1.3, py, BASE_Z + 5.8), mat="metal_dark", collection=collection)
    z = BASE_Z + 11.6
    top = R.choice(_CENTER_NAMES)
    add_box(name + "_SignTop", (5.8, 0.40, 2.1), loc=(px, py, z),
            mat="stucco_cream", collection=collection)
    if text_mesh:
        text_mesh(top, name + "_SignTopText", size=min(0.95, 5.3 / (len(top) * 0.62)),
                  extrude=0.03, mat="metal_dark", collection=collection,
                  loc=(px, py - 0.23, z), rot=(math.pi / 2, 0.0, 0.0))
    tenants = R.sample(trades, k=min(len(trades), R.randint(2, 3)))
    z -= 2.1
    for t in tenants:
        panel = R.choice(["paint_blue", "paint_red", "paint_yellow", "paint_white"])
        add_box("{}_Panel{}".format(name, t[:4]), (4.0, 0.36, 1.00), loc=(px, py, z),
                mat=panel, collection=collection)
        if text_mesh:
            text_mesh(t, "{}_PanelText{}".format(name, t[:4]),
                      size=min(0.55, 3.6 / (len(t) * 0.62)), extrude=0.025,
                      mat="metal_dark" if panel in ("paint_yellow", "paint_white") else "paint_white",
                      collection=collection, loc=(px, py - 0.20, z),
                      rot=(math.pi / 2, 0.0, 0.0))
        z -= 1.18


def _dry_parkways():
    """Reference look: parkway grass is dry tan, not green (LA drought lawns)."""
    _multiply_tint("grass", (1.0, 0.86, 0.52, 1.0), 0.85, (0.80, 0.70, 0.42, 1.0))
    # the bound palm-bark scan is pale grey; reference trunks are warm tan-brown
    _multiply_tint("palm_bark", (0.86, 0.64, 0.42, 1.0), 0.95, (0.48, 0.38, 0.28, 1.0))


def _multiply_tint(mat_name, tint, factor, fallback):
    """Multiply a material's base colour by `tint` (works for textured or procedural)."""
    mat = bpy.data.materials.get(mat_name)
    if mat is None or not mat.use_nodes:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None)
    if bsdf is None:
        return
    inp = bsdf.inputs["Base Color"]
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = factor
    mix.inputs["B"].default_value = tint
    if inp.links:
        src = inp.links[0].from_socket
        nt.links.remove(inp.links[0])
        nt.links.new(src, mix.inputs["A"])
    else:
        mix.inputs["A"].default_value = fallback
    nt.links.new(mix.outputs["Result"], inp)


def _bar(bm, cx, cy, cz, sx, sy, sz):
    """Axis-aligned box primitive added into an existing bmesh."""
    res = bmesh.ops.create_cube(bm, size=1.0)
    vs = res["verts"]
    bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=vs)
    bmesh.ops.translate(bm, vec=(cx, cy, cz), verts=vs)


def _la_fences(R, plan):
    """Reference look (reference/la_residential_day.jpg): low black wrought-iron
    front-yard fences on bungalows/duplexes, and green privacy-screen chainlink
    on some industrial/midtown lots. All C.is_la()-gated via build()."""
    col = C.col("CITY_LA")
    bm_iron = bmesh.new()
    bm_screen = bmesh.new()
    n_iron = n_screen = 0
    for b in C.get_asset("buildings", []) or []:
        if not isinstance(b, dict) or "rect" not in b:
            continue
        x0, y0, x1, y1 = b["rect"]
        lot = b.get("lot")                 # houses with a real front yard (building_detail)
        if lot:
            x0, x1 = lot[0], lot[2]        # fence the whole lot, not the house
        w = x1 - x0
        if w < 4.0:
            continue
        style = b.get("style", "")
        floors = b.get("floors", 1)
        ht = b.get("height", 9.0)
        # front-yard line, street (south) side: 1.3 m ahead of a house that fills its
        # lot, or just inside the lot line when the house sits back behind a yard
        fy = (lot[1] + 0.35) if lot else y0 - 1.3
        residential = style.startswith("stucco") and floors <= 2 and ht < 8.0
        industrial = style in ("concrete_panel", "brick_old", "brick_modern") and floors <= 2
        if residential and R.random() < 0.6:
            gate_c = (x0 + x1) * 0.5
            span = w - 0.4
            midx = (x0 + x1) * 0.5
            _bar(bm_iron, midx, fy, BASE_Z + 0.95, span, 0.05, 0.05)   # top rail
            _bar(bm_iron, midx, fy, BASE_Z + 0.12, span, 0.05, 0.05)   # bottom rail
            x = x0 + 0.2
            while x <= x1 - 0.2:
                if abs(x - gate_c) < 0.55:        # gate gap for the front path
                    x += 0.18; continue
                _bar(bm_iron, x, fy, BASE_Z + 0.50, 0.022, 0.022, 0.86)  # picket
                x += 0.18
            for px in (x0 + 0.15, x1 - 0.15, gate_c - 0.6, gate_c + 0.6):
                _bar(bm_iron, px, fy, BASE_Z + 0.52, 0.06, 0.06, 1.04)   # posts
            n_iron += 1
        elif industrial and R.random() < 0.4:
            span = w - 0.3
            midx = (x0 + x1) * 0.5
            _bar(bm_screen, midx, fy, BASE_Z + 0.95, span, 0.02, 1.7)    # green fabric
            for px in (x0 + 0.1, midx, x1 - 0.1):
                _bar(bm_screen, px, fy, BASE_Z + 0.9, 0.06, 0.06, 1.8)   # posts
            n_screen += 1
    if n_iron:
        _finish("LA_WroughtIron", bm_iron, "metal_dark", col)
    else:
        bm_iron.free()
    if n_screen:
        mat = bpy.data.materials.get("screen_green")
        if mat is None:
            mat = bpy.data.materials.new("screen_green"); mat.use_nodes = True
            bsdf = mat.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.05, 0.16, 0.08, 1.0)
                bsdf.inputs["Roughness"].default_value = 0.95
        C.MATS["screen_green"] = mat
        _finish("LA_PrivacyScreen", bm_screen, "screen_green", col)
    else:
        bm_screen.free()
    print("  LA fences: {} wrought-iron, {} privacy-screen".format(n_iron, n_screen))
    return n_iron + n_screen


def _ocean(plan):
    """Pacific to the south: a glossy water plane beyond the city edge, laid over
    the dusty apron (the backdrop already treats the south as the ocean side).
    Owner asked for seas/oceans. Flat glossy first pass; waves are a follow-up."""
    col = C.col("CITY_LA")
    half = plan["half"]
    far = half * 2.2 + 500.0 + 2400.0 + 600.0
    near = half + 30.0
    mat = bpy.data.materials.get("ocean_water")
    if mat is None:
        mat = bpy.data.materials.new("ocean_water"); mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.015, 0.07, 0.09, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.08
    C.MATS["ocean_water"] = mat
    bm = bmesh.new()
    z = BASE_Z - 0.50
    vs = [bm.verts.new(p) for p in [(-far, -near, z), (far, -near, z),
                                    (far, -far, z), (-far, -far, z)]]
    bm.faces.new(vs)
    _finish("LA_Ocean", bm, "ocean_water", col)
    print("  ocean: south water plane out to {:.0f} m".format(far))


def _railway(plan):
    """Coastal freight rail on the south strip between the city and the ocean:
    ballast bed, wood sleepers, rusty rails and a short freight train. Owner asked
    for trains/railways. Runs east-west, clear of buildings, roads and traffic."""
    col = C.col("CITY_LA")
    half = plan["half"]
    y = -(half + 15.0)
    x0, x1 = -half - 20.0, half + 20.0
    L = x1 - x0
    cx = (x0 + x1) * 0.5
    add_box("LA_RailBallast", (L, 4.2, 0.30), loc=(cx, y, BASE_Z + 0.15),
            mat="la_ground", collection=col)
    bm = bmesh.new()
    for i in range(int(L / 0.6) + 1):
        _bar(bm, x0 + i * 0.6, y, BASE_Z + 0.36, 0.24, 2.6, 0.12)
    _finish("LA_RailSleepers", bm, "wood", col)
    for sy in (-0.72, 0.72):
        add_box("LA_Rail_{:+.0f}".format(sy), (L, 0.08, 0.14),
                loc=(cx, y + sy, BASE_Z + 0.48), mat="metal_rust", collection=col)
    rail_top = BASE_Z + 0.55
    tx = -half * 0.3
    add_box("LA_Train_Loco", (16.0, 3.0, 3.6), loc=(tx, y, rail_top + 2.3),
            mat="metal_dark", collection=col)
    add_box("LA_Train_LocoCab", (5.0, 2.8, 1.4), loc=(tx + 4.5, y, rail_top + 4.8),
            mat="metal_dark", collection=col)
    car_mats = ["metal_rust", "car_paint_red", "car_paint_blue", "metal_dark"]
    for k in range(4):
        cxk = tx - 18.0 - k * 14.0
        add_box("LA_Train_Car{}".format(k), (12.5, 3.0, 3.2),
                loc=(cxk, y, rail_top + 2.1), mat=car_mats[k % 4], collection=col)
    print("  railway: {:.0f} m coastal freight line + 4 cars".format(L))


def _river(plan):
    """LA River: a sunken concrete-lined channel with a low trickle of water,
    running north-south on the east strip. The concrete channel is the iconic LA
    form. Owner asked for rivers. Clear of buildings; stops before the railway."""
    col = C.col("CITY_LA")
    half = plan["half"]
    xc = half + 15.0
    y0, y1 = -(half - 5.0), half + 20.0
    L = y1 - y0
    cy = (y0 + y1) * 0.5
    add_box("LA_RiverBed", (8.0, L, 0.4), loc=(xc, cy, BASE_Z - 0.8),
            mat="concrete_panel", collection=col)
    for sx in (-4.0, 4.0):
        add_box("LA_RiverWall_{:+.0f}".format(sx), (0.6, L, 2.6),
                loc=(xc + sx, cy, BASE_Z + 0.3), mat="concrete_panel", collection=col)
    add_box("LA_RiverWater", (2.5, L, 0.12), loc=(xc, cy, BASE_Z - 0.5),
            mat="ocean_water", collection=col)
    print("  river: {:.0f} m concrete channel".format(L))


def _plane(bm, x, y):
    """One boxy regional jet pointing north (+y), added into a shared bmesh."""
    _bar(bm, x, y, BASE_Z + 2.6, 3.0, 28.0, 3.0)          # fuselage
    _bar(bm, x, y + 1.0, BASE_Z + 2.0, 32.0, 4.5, 0.5)    # main wing
    _bar(bm, x, y - 12.5, BASE_Z + 5.0, 0.5, 3.5, 5.0)    # tail fin
    _bar(bm, x, y - 12.5, BASE_Z + 3.2, 11.0, 2.8, 0.4)   # horizontal stab
    for sx in (-8.0, 8.0):
        _bar(bm, x + sx, y + 2.0, BASE_Z + 1.4, 1.6, 3.5, 1.6)  # engines


def _airport(plan):
    """Small regional airport on the west apron: runway + markings, a hangar and
    a couple of parked jets. Owner asked for planes. Clear of the railway (which
    ends further east) and of buildings. C.is_la()-gated via build()."""
    col = C.col("CITY_LA")
    half = plan["half"]
    xc = -(half + 80.0)
    rw_len, rw_w = 600.0, 30.0
    add_box("LA_Runway", (rw_w, rw_len, 0.2), loc=(xc, 0.0, BASE_Z + 0.1),
            mat="asphalt", collection=col)
    bm = bmesh.new()
    for i in range(int(rw_len / 20.0)):
        _bar(bm, xc, -rw_len * 0.5 + 10.0 + i * 20.0, BASE_Z + 0.22, 0.9, 8.0, 0.02)
    for end in (-1, 1):
        for k in range(-3, 4):
            if k == 0:
                continue
            _bar(bm, xc + k * 3.2, end * (rw_len * 0.5 - 14.0), BASE_Z + 0.22, 1.6, 20.0, 0.02)
    _finish("LA_RunwayMarkings", bm, "paint_white", col)
    add_box("LA_Hangar", (40.0, 30.0, 12.0), loc=(xc - 45.0, -100.0, BASE_Z + 6.0),
            mat="metal_dark", collection=col)
    add_box("LA_Apron", (50.0, 120.0, 0.15), loc=(xc + 30.0, 40.0, BASE_Z + 0.08),
            mat="concrete", collection=col)
    bm = bmesh.new()
    _plane(bm, xc + 30.0, 70.0)
    _plane(bm, xc + 30.0, 20.0)
    _finish("LA_Planes", bm, "paint_white", col)
    print("  airport: {:.0f} m runway + 2 jets".format(rw_len))


def _metro(plan):
    """LA Metro / subway station entrance: canopy on posts, a METRO sign, and
    stairs descending into a pit with railings. Owner asked for subways; a true
    underground tube would not read at street level, so we surface the entrance.
    Placed at a clear street corner (checked against building rects)."""
    col = C.col("CITY_LA")
    rects = [b["rect"] for b in (C.get_asset("buildings", []) or [])
             if isinstance(b, dict) and "rect" in b]

    def inside(x, y):
        return any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in rects)

    spot = None
    for it in sorted(plan["intersections"], key=lambda i: i["x"] ** 2 + i["y"] ** 2):
        for sx in (-1, 1):
            for sy in (-1, 1):
                x = it["x"] + sx * (it["w"] * 0.5 + 5.0)
                y = it["y"] + sy * (it["h"] * 0.5 + 5.0)
                if not inside(x, y):
                    spot = (x, y); break
            if spot: break
        if spot: break
    if not spot:
        print("  metro: no clear corner found"); return
    x, y = spot
    add_box("LA_MetroCanopy", (5.5, 6.0, 0.25), loc=(x, y - 2.0, BASE_Z + 3.2),
            mat="metal_dark", collection=col)
    bm = bmesh.new()
    for px in (-2.5, 2.5):
        for py in (y + 0.8, y - 4.8):
            _bar(bm, x + px, py, BASE_Z + 1.6, 0.18, 0.18, 3.2)
    for sx in (-1.6, 1.6):
        _bar(bm, x + sx, y - 1.8, BASE_Z + 0.9, 0.06, 5.5, 0.06)
        for k in range(4):
            _bar(bm, x + sx, y - k * 1.4, BASE_Z + 0.45, 0.05, 0.05, 0.9)
    _finish("LA_MetroSteel", bm, "metal_dark", col)
    bm = bmesh.new()
    for k in range(7):
        _bar(bm, x, y + 0.5 - k * 0.7, BASE_Z - k * 0.22, 3.0, 0.7, 0.22)
    _finish("LA_MetroStairs", bm, "concrete", col)
    for sx in (-1.7, 1.7):
        add_box("LA_MetroWall_{:+.0f}".format(sx), (0.3, 6.5, 1.8),
                loc=(x + sx, y - 2.5, BASE_Z - 0.6), mat="concrete", collection=col)
    add_box("LA_MetroFloor", (3.5, 2.0, 0.2), loc=(x, y - 5.5, BASE_Z - 1.5),
            mat="concrete", collection=col)
    add_box("LA_MetroSign", (3.5, 0.25, 0.9), loc=(x, y + 1.2, BASE_Z + 3.6),
            mat="metal_dark", collection=col)
    try:
        import signage
        signage.text_mesh("METRO", "LA_MetroSignText", size=0.7, extrude=0.03,
                          mat="paint_white", collection=col,
                          loc=(x, y + 1.05, BASE_Z + 3.6), rot=(math.pi / 2, 0.0, 0.0))
    except Exception:
        pass
    print("  metro: entrance at ({:.0f},{:.0f})".format(x, y))


def _surface_lots(plan):
    """LA: blocks the building placer skipped (density roll) used to stay bare
    concrete slabs. In LA an empty block is a surface parking lot: asphalt,
    stall rows, a mix of parked (real) cars and a few light poles. Own RNG
    stream, so nothing else in the build shifts."""
    from buildings_core import _box_bm, _mesh
    import vehicles as V
    from core import add_cylinder
    R = rng("la_lots")
    blds = [b for b in C.get_asset("buildings", []) if b]
    cons = C.get_asset("construction_lots", set()) or set()
    col = C.col("CITY_LA")
    vcol = C.col("CITY_Vehicles")
    inset = U["sidewalk"] + 1.2
    stall_w, stall_d, aisle = 2.7, 5.4, 6.2
    n_lots = n_cars = 0
    # enhance.py (runs AFTER this step) puts a tower crane + dirt pile + fence on the
    # first two big midtown/downtown blocks: a vacant site under development.
    # Never turn those into parking lots. Same selection rule as enhance.build().
    crane_blocks = {i for i, bb in enumerate(plan["blocks"])
                    if bb["district"] in ("midtown", "downtown")
                    and bb["w"] > 40 and bb["h"] > 40}
    crane_blocks = set(sorted(crane_blocks)[:2])
    for bi in sorted(crane_blocks):                     # graded dirt site pad + gravel gate
        bb = plan["blocks"][bi]
        if bi in cons or bb["w"] < 20.0 or bb["h"] < 20.0:
            continue
        if any(bb["x0"] <= (r["rect"][0] + r["rect"][2]) * 0.5 <= bb["x1"] and
               bb["y0"] <= (r["rect"][1] + r["rect"][3]) * 0.5 <= bb["y1"] for r in blds):
            continue
        sx0, sy0, sx1, sy1 = bb["x0"] + inset, bb["y0"] + inset, bb["x1"] - inset, bb["y1"] - inset
        add_box("SitePad_{:03d}_Dirt".format(bi), (sx1 - sx0, sy1 - sy0, 0.06),
                loc=((sx0 + sx1) * 0.5, (sy0 + sy1) * 0.5, BASE_Z + 0.03),
                mat="dirt", collection=col)
        add_box("SitePad_{:03d}_Gate".format(bi), (10.0, 14.0, 0.07),
                loc=((sx0 + sx1) * 0.5, sy0 + 7.0, BASE_Z + 0.035),
                mat="gravel", collection=col)

    for bi, b in enumerate(plan["blocks"]):
        if b["district"] == "parkland" or bi in cons or bi in crane_blocks:
            continue
        if b["w"] < 34.0 or b["h"] < 34.0:
            continue
        x0, y0, x1, y1 = b["x0"], b["y0"], b["x1"], b["y1"]
        inb = [bb["rect"] for bb in blds
               if x0 <= (bb["rect"][0] + bb["rect"][2]) * 0.5 <= x1 and
               y0 <= (bb["rect"][1] + bb["rect"][3]) * 0.5 <= y1]
        lx0, ly0, lx1, ly1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
        if inb:
            # partly built block (never residential: those get houses + lawn):
            # use the biggest free strip beside the buildings, if it is big
            if b["district"] == "residential":
                continue
            bx0 = min(r[0] for r in inb) - 3.0
            by0 = min(r[1] for r in inb) - 3.0
            bx1 = max(r[2] for r in inb) + 3.0
            by1 = max(r[3] for r in inb) + 3.0
            cands = [(lx0, ly0, min(lx1, bx0), ly1), (max(lx0, bx1), ly0, lx1, ly1),
                     (lx0, ly0, lx1, min(ly1, by0)), (lx0, max(ly0, by1), lx1, ly1)]
            cands = [c for c in cands if c[2] - c[0] >= 24.0 and c[3] - c[1] >= 24.0]
            if not cands:
                continue
            lx0, ly0, lx1, ly1 = max(cands, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
            if (lx1 - lx0) * (ly1 - ly0) < 1500.0:
                continue
        W, H = lx1 - lx0, ly1 - ly0
        if W < 20.0 or H < 20.0:
            continue
        name = "SurfLot_{:03d}".format(bi)
        add_box(name + "_Asphalt", (W, H, 0.06),
                loc=((lx0 + lx1) * 0.5, (ly0 + ly1) * 0.5, BASE_Z + 0.03),
                mat="asphalt", collection=col)
        zt = BASE_Z + 0.06

        # rows of stalls: double-loaded bays (stall + aisle + stall)
        rows = []                                           # (y_start, facing)
        yb = ly0 + 1.0
        while yb + stall_d * 2 + aisle <= ly1 - 0.5:
            rows.append((yb, 1))                            # cars nose north
            rows.append((yb + stall_d + aisle, -1))         # cars nose south
            yb += stall_d * 2 + aisle + 0.4
        if yb + stall_d <= ly1 - 0.5:
            rows.append((yb, 1))
        stripes = bmesh.new()
        occ = R.uniform(0.25, 0.75)
        n_x = int((W - 2.0) / stall_w)
        xs0 = (lx0 + lx1) * 0.5 - n_x * stall_w * 0.5
        for (ry, facing) in rows:
            for i in range(n_x + 1):
                _box_bm(stripes, xs0 + i * stall_w, ry + stall_d * 0.5, zt + 0.012,
                        0.10, stall_d, 0.012)
            for i in range(n_x):
                if n_cars >= 380 or R.random() > occ:
                    continue
                kind, fn = V._pick(R)
                cx = xs0 + (i + 0.5) * stall_w + R.uniform(-0.12, 0.12)
                cy = ry + stall_d * 0.5 + R.uniform(-0.15, 0.15)
                rot = (math.pi * 0.5 if facing > 0 else -math.pi * 0.5) + R.uniform(-0.05, 0.05)
                V.place_instanced("LotCar_{:03d}_{:03d}".format(bi, n_cars), fn, vcol,
                                  cx, cy, rot, z=zt)
                n_cars += 1
        _mesh(name + "_Stripes", stripes, "paint_white", col)

        # light poles on the lot
        for (px, py) in ((lx0 + 3.0, ly0 + 3.0), (lx1 - 3.0, ly0 + 3.0),
                         (lx0 + 3.0, ly1 - 3.0), (lx1 - 3.0, ly1 - 3.0),
                         ((lx0 + lx1) * 0.5, (ly0 + ly1) * 0.5)):
            add_cylinder("{}_Pole_{:.0f}_{:.0f}".format(name, px, py), 0.09, 7.5,
                         loc=(px, py, zt + 3.75), mat="metal_galv", collection=col,
                         segments=8)
            add_box("{}_Lamp_{:.0f}_{:.0f}".format(name, px, py), (0.9, 0.35, 0.18),
                    loc=(px, py, zt + 7.55), mat="metal_dark", collection=col)
        n_lots += 1
    print("  surface lots: {}  parked cars: {}".format(n_lots, n_cars))
    return n_lots


def _residential_fill(plan):
    """LA residential blocks only ever got ONE row of townhouses (south edge) and
    a bare slab behind it. Mirror a second row on the north edge and lay a dry
    lawn between the rows. Own RNG stream; skipped when the block already has a
    midrise at the back or is a construction site."""
    import buildings_types as BT
    R = rng("la_resfill")
    cons = C.get_asset("construction_lots", set()) or set()
    blds = C.get_asset("buildings", None)
    col = C.col("CITY_Buildings")
    detail = 1.0 if CONFIG["quality"] == "high" else 0.62
    names = {b["name"] for b in (blds or []) if b}
    n_rows = 0
    for bi, b in enumerate(plan["blocks"]):
        if b["district"] != "residential" or bi in cons:
            continue
        if not any(n.startswith("TH_{}_".format(bi)) for n in names):
            continue                                        # block was left empty
        if "MidBack_{}".format(bi) in names:
            continue
        inner = BT._inner(b)
        iw, ih = inner[2] - inner[0], inner[3] - inner[1]
        if ih < 44.0 or iw < 16.0:
            continue
        depth = min(ih * 0.55, 15.0)
        n = max(2, int(iw / 7.5))
        for k, r in enumerate(BT._row(inner, n, depth, "N")):
            if r[2] - r[0] < 4.2:
                continue
            res = BT.townhouse("THN_{}_{}".format(bi, k), r, R, col, detail)
            if res and blds is not None:
                blds.append(res)
        # dry lawn in the middle (the grass material is already tan-dried by
        # _dry_parkways)
        ly0, ly1 = inner[1] + depth + 0.6, inner[3] - depth - 0.6
        if ly1 - ly0 > 4.0:
            add_box("ResLawn_{:03d}".format(bi), (iw, ly1 - ly0, 0.04),
                    loc=((inner[0] + inner[2]) * 0.5, (ly0 + ly1) * 0.5, BASE_Z + 0.02),
                    mat="grass", collection=C.col("CITY_LA"))
        # backyard palms (build_palms places whatever is listed in la_extra_palms)
        extra = C.get_asset("la_extra_palms", None)
        if extra is None:
            extra = []
            C.set_asset("la_extra_palms", extra)
        px = inner[0] + 4.0
        while px < inner[2] - 4.0:
            py = ly0 + 5.0
            while py < ly1 - 5.0:
                if R.random() < 0.55:
                    extra.append((px + R.uniform(-2.5, 2.5), py + R.uniform(-2.5, 2.5)))
                py += 10.0
            px += 10.0
        n_rows += 1
    print("  residential rows added: {}".format(n_rows))
    return n_rows


def build():
    if not C.is_la():
        return 0
    _dry_parkways()
    R = rng("la_style")
    plan = plan_city()
    build_backdrop(R, plan)
    _ocean(plan)
    _railway(plan)
    _river(plan)
    _airport(plan)
    _metro(plan)
    build_haze(plan)
    _la_fences(R, plan)
    try:
        _residential_fill(plan)
    except Exception as exc:                    # never break the city build
        print("  !! residential fill failed: {}".format(exc))
    try:
        _surface_lots(plan)
    except Exception as exc:                    # never break the city build
        print("  !! surface lots failed: {}".format(exc))
    return build_palms(R, plan)


if __name__ == "__main__":
    C.bootstrap(banner="LA STYLE")
    C.build_all_materials()
    build()
    C.report()
