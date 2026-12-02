# =============================================================================
#  CITY BUILD  --  M15 : CAMERAS, TEST RENDERS, GLB EXPORT, REPORT
#  standalone:  blender -b -P render_export.py -- --render --export
# =============================================================================
import bpy
import math
import os
import sys
from mathutils import Vector

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import CONFIG, plan_city

BASE_Z = 0.15


def _camera(name, loc, look_at, lens=35.0, fstop=8.0):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36.0
    cd.clip_start = 0.1
    cd.clip_end = 20000.0      # LA backdrop mountains sit several km out
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    direction = Vector(look_at) - Vector(loc)
    ob.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    cd.dof.use_dof = True
    cd.dof.focus_distance = max(1.0, direction.length)
    cd.dof.aperture_fstop = fstop
    C.link_object(ob, C.col("CITY_Cameras"))
    return ob


# -----------------------------------------------------------------------------
# camera clearance (LA)
# -----------------------------------------------------------------------------
# The street cameras are placed from the intersection layout alone, so a queued
# car, a pedestrian or a bin can end up on top of the lens (Cam_Street_B sat
# 0.4 m from a queued truck). After everything else exists we look for
# movable things standing in each camera's view corridor and, if there are any,
# slide the camera (orientation untouched) to the nearest clear spot.

_MOVABLE_COLLECTIONS = ("CITY_Traffic", "CITY_People", "CITY_Animals",
                        "CITY_Props", "CITY_Story")
# A camera is only moved when something stands in the NEAR corridor (right in
# front of the lens). The WIDE corridor is used to choose where to move it to.
_NEAR_LEN, _NEAR_HALF_W = 4.0, 1.0
_WIDE_LEN, _WIDE_HALF_W = 10.0, 1.4
_MAX_THING = 15.0          # larger boxes are merged ground meshes, not things


def _movable_boxes():
    """World-space (xmin, ymin, zmin, xmax, ymax, zmax) of single movable objects."""
    boxes = []
    for cname in _MOVABLE_COLLECTIONS:
        c = bpy.data.collections.get(cname)
        if c is None:
            continue
        for ob in c.all_objects:
            if ob.type != "MESH" or ob.hide_render:
                continue
            mw = ob.matrix_world
            pts = [mw @ Vector(corner) for corner in ob.bound_box]
            lo = [min(p[i] for p in pts) for i in range(3)]
            hi = [max(p[i] for p in pts) for i in range(3)]
            if hi[0] - lo[0] > _MAX_THING or hi[1] - lo[1] > _MAX_THING:
                continue
            boxes.append((lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]))
    return boxes


def _blocked(boxes, pos, fwd, rects, length, half_w):
    """True if a movable box intersects the corridor (length x 2*half_w) in
    front of `pos`, or `pos` is inside a building footprint."""
    px, py, pz = pos
    if any(r[0] <= px <= r[2] and r[1] <= py <= r[3] for r in rects):
        return True
    fx, fy = fwd
    rx, ry = fy, -fx
    for (x0, y0, z0, x1, y1, z1) in boxes:
        if z1 < pz - 0.4 or z0 > pz + 0.4:
            continue                      # entirely below or above the lens
        along = []
        across = []
        for cx in (x0, x1):
            for cy in (y0, y1):
                dx, dy = cx - px, cy - py
                along.append(dx * fx + dy * fy)
                across.append(dx * rx + dy * ry)
        if max(along) < -0.3 or min(along) > length:
            continue
        if max(across) < -half_w or min(across) > half_w:
            continue
        return True
    return False


def _clear_cameras(cams, half):
    """Move any street camera whose view corridor is blocked. LA only."""
    boxes = _movable_boxes()
    rects = [b["rect"] for b in (C.get_asset("buildings", []) or [])
             if isinstance(b, dict) and "rect" in b]
    steps_a = (0.0, 2.0, -2.0, 4.0, -4.0, 6.0, -6.0, 8.0, -8.0, 10.0, -10.0)
    steps_c = (0.0, 1.5, -1.5, 3.0, -3.0)
    cands = sorted(((a, c) for a in steps_a for c in steps_c),
                   key=lambda t: t[0] * t[0] + t[1] * t[1])
    for cam in cams:
        if not cam.name.startswith("Cam_Street"):
            continue
        q = cam.rotation_euler.to_quaternion()      # no parent; matrix_world is not evaluated yet
        f3 = q @ Vector((0.0, 0.0, -1.0))
        fl = math.hypot(f3.x, f3.y) or 1.0
        fwd = (f3.x / fl, f3.y / fl)
        right = (fwd[1], -fwd[0])
        x0, y0, z0 = cam.location
        if not _blocked(boxes, (x0, y0, z0), fwd, [], _NEAR_LEN, _NEAR_HALF_W):
            continue                      # nothing at the lens: leave the shot alone
        best = None                       # (a, c, pos) first spot clear at lens range
        chosen = None
        for a, c in cands:
            pos = (x0 + fwd[0] * a + right[0] * c,
                   y0 + fwd[1] * a + right[1] * c, z0)
            if abs(pos[0]) > half or abs(pos[1]) > half:
                continue
            if _blocked(boxes, pos, fwd, rects, _NEAR_LEN, _NEAR_HALF_W):
                continue
            if best is None:
                best = (a, c, pos)
            if not _blocked(boxes, pos, fwd, [], _WIDE_LEN, _WIDE_HALF_W):
                chosen = (a, c, pos)      # also clear further out: preferred
                break
        chosen = chosen or best
        if chosen is None:
            print("  camera clearance: {} is blocked and no clear spot is nearby, left in place".format(cam.name))
            continue
        a, c, pos = chosen
        cam.location = pos
        print("  camera clearance: {} moved {:+.1f} m along, {:+.1f} m across".format(cam.name, a, c))


def build_cameras():
    plan = plan_city()
    half = plan["half"]
    col = C.col("CITY_Cameras")

    # nearest intersection to the centre
    its = sorted(plan["intersections"],
                 key=lambda i: i["x"] ** 2 + i["y"] ** 2)
    it = its[0]
    it2 = its[min(3, len(its) - 1)]

    cams = []
    cams.append(_camera(
        "Cam_Street_A",
        (it["x"] + it["w"] * 0.5 + 1.2, it["y"] - 13.0, BASE_Z + 1.70),
        (it["x"] + it["w"] * 0.5 + 1.2, it["y"] + 45.0, BASE_Z + 2.40),
        lens=32.0, fstop=5.6))

    cams.append(_camera(
        "Cam_Street_B",
        (it2["x"] - it2["w"] * 0.5 - 1.4, it2["y"] + 6.0, BASE_Z + 1.70),
        (it2["x"] - it2["w"] * 0.5 - 1.4, it2["y"] - 40.0, BASE_Z + 2.10),
        lens=50.0, fstop=4.0))

    c_pos = (-half * 0.30, -half + 7.0, BASE_Z + 1.70)
    c_tgt = (-half * 0.10, -half - 40.0, BASE_Z + 1.20)
    if C.is_la():
        # The NYC placement lands inside a block in the LA layout (bigger blocks,
        # wider roads) and renders pure black. Stand on the sidewalk of the
        # southernmost intersection that is not inside any building instead.
        rects = [b["rect"] for b in (C.get_asset("buildings", []) or [])
                 if isinstance(b, dict) and "rect" in b]

        def _inside(x, y):
            return any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in rects)

        for cand in sorted(plan["intersections"], key=lambda i: (i["y"], abs(i["x"]))):
            cx = cand["x"] - cand["w"] * 0.5 - 1.4
            cy = cand["y"] + 8.0
            if not _inside(cx, cy):
                c_pos = (cx, cy, BASE_Z + 1.70)
                c_tgt = (cx + 0.05 * half, cand["y"] - 50.0, BASE_Z + 1.60)
                break
    cams.append(_camera("Cam_Street_C", c_pos, c_tgt, lens=24.0, fstop=5.6))

    cams.append(_camera(
        "Cam_Aerial",
        (half * 0.62, -half * 0.86, half * 0.92),
        (0.0, 0.0, 0.0),
        lens=52.0, fstop=11.0))

    if C.is_la():
        _clear_cameras(cams, half)

    C.set_asset("cameras", cams)
    return cams


def _grade(sc):
    """LA reference grade (reference/REFERENCE.md target 1): a little warmth in
    the gain and, at golden hour only, a faint fog-glow around bright sky."""
    if not C.is_la():
        return
    if sc.get("realism_post"):                 # T-034: realism.post_stack already carries this grade
        return
    try:
        import lighting
        tod = lighting._tod()
        if tod == "night":
            return
        sc.use_nodes = True
        nt = sc.node_tree
        for n in list(nt.nodes):
            nt.nodes.remove(n)
        rl = nt.nodes.new("CompositorNodeRLayers")
        cb = nt.nodes.new("CompositorNodeColorBalance")
        cb.correction_method = "LIFT_GAMMA_GAIN"
        warm = 1.0 if tod == "golden" else 0.5
        cb.gain = (1.0 + 0.05 * warm, 1.0, 1.0 - 0.07 * warm)
        cb.gamma = (1.0 + 0.02 * warm, 1.0, 1.0 - 0.03 * warm)
        comp = nt.nodes.new("CompositorNodeComposite")
        last = cb.outputs["Image"]
        nt.links.new(rl.outputs["Image"], cb.inputs["Image"])
        if tod == "golden":
            gl = nt.nodes.new("CompositorNodeGlare")
            gl.glare_type = "FOG_GLOW"
            gl.quality = "MEDIUM"
            gl.threshold = 1.0
            gl.mix = -0.75
            nt.links.new(last, gl.inputs["Image"])
            last = gl.outputs["Image"]
        nt.links.new(last, comp.inputs["Image"])
    except Exception as e:                     # never let grading break a render
        print("  (grade skipped: {})".format(e))


def render_all():
    sc = bpy.context.scene
    cams = C.get_asset("cameras", [])
    if not cams:
        build_cameras()
        cams = C.get_asset("cameras", [])
    w, h = CONFIG["render_res"]
    sc.render.resolution_x = w
    sc.render.resolution_y = h
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    _grade(sc)
    out = CONFIG["out_dir"]
    paths = []
    for cam in cams:
        sc.camera = cam
        path = os.path.join(out, "render_{}.png".format(cam.name))
        sc.render.filepath = path
        print("  rendering {} ...".format(cam.name))
        bpy.ops.render.render(write_still=True)
        paths.append(path)
    return paths


def export_glb():
    path = os.path.join(CONFIG["out_dir"], "city.glb")
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format='GLB',
        use_selection=False,
        export_apply=True,
        export_cameras=False,
        export_lights=False,
        export_yup=True)
    print("  exported {}".format(path))
    return path


def build():
    cams = build_cameras()
    paths = []
    if CONFIG["render"]:
        paths = render_all()
    if CONFIG["export"]:
        export_glb()
    return cams, paths


if __name__ == "__main__":
    C.bootstrap(banner="M15 RENDER / EXPORT")
    C.build_all_materials()
    import terrain, roads, sidewalks, buildings_types
    terrain.build()
    roads.build()
    sidewalks.build()
    buildings_types.build()
    build()
    C.report()