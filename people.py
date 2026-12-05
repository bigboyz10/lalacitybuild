# =============================================================================
#  CITY BUILD  --  M16 : PEOPLE
#  Closes critique item 8: "No people. A AAA street scene at eye level needs
#  figures, even as low-detail impostors, or it reads as a model village."
#
#  Anatomically proportioned low-poly figures (8 heads tall, real limb ratios)
#  posed standing / walking / sitting / leaning, scattered on sidewalks, at
#  crossings, bus stops, benches and plazas.  Each silhouette is built once and
#  linked-duplicated, so a thousand pedestrians cost one mesh each.
#
#  standalone:  blender -b -P people.py -- --seed 7
# =============================================================================
import bpy
import bmesh
import math
import os
import sys
from mathutils import Matrix, Vector

_HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import core as C
from core import CONFIG, U, rng, plan_city

BASE_Z = 0.15

# real human proportions, metres
HEIGHTS = (1.58, 1.92)          # adult range
HEAD_RATIO = 1.0 / 7.6          # head height as fraction of total

# Children are not scaled-down adults: the head is a far larger fraction of
# height and the legs a smaller one. These are the standard artistic ratios.
#   age        height (m)      heads tall
AGES = {
    "adult":   ((1.58, 1.92), 7.6, 0.52),   # (height range, heads, hip/height)
    "teen":    ((1.42, 1.62), 7.0, 0.50),
    "child":   ((1.05, 1.32), 6.0, 0.47),
    "toddler": ((0.80, 0.96), 4.6, 0.44),
}

SKIN = ["#f0d4bb", "#e8c39e", "#d9a878", "#b57f54", "#8d5a3b", "#6b4430", "#4a2f22"]
HAIR = ["#1b1410", "#2e2018", "#4a3425", "#6b4a2d", "#8a6a3f", "#2b2b2b", "#7d7d7d"]
TOPS = ["#2b3a52", "#5a1f1f", "#1f4036", "#6b5a2a", "#3b2b4a", "#8a8a8a", "#d9d9d9",
        "#1a1a1a", "#36566e", "#7a3b2a", "#2f5d3a", "#b05a2a", "#404a58", "#6a2f4a"]
BOTTOMS = ["#232a33", "#2f2f38", "#4a4336", "#1d2733", "#3a3a3a", "#55504a", "#2a3a2a"]


class Figure:
    """bmesh builder for one human silhouette."""

    def __init__(self):
        self.bm = bmesh.new()
        self.layers = []           # (face_indices, material_name)

    # ---- primitives ------------------------------------------------------
    def _tag(self, faces_before, mat, smooth=False):
        self.layers.append((faces_before, len(self.bm.faces), mat, smooth))

    def box(self, c, s, rot=0.0, mat=None, taper=1.0):
        before = len(self.bm.faces)
        ca, sa = math.cos(rot), math.sin(rot)
        hx, hy, hz = s[0] * 0.5, s[1] * 0.5, s[2] * 0.5
        corners = [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]
        bot, top = [], []
        for (px, py) in corners:
            wx = c[0] + px * ca - py * sa
            wy = c[1] + px * sa + py * ca
            bot.append(self.bm.verts.new((wx, wy, c[2] - hz)))
        for (px, py) in corners:
            px, py = px * taper, py * taper
            wx = c[0] + px * ca - py * sa
            wy = c[1] + px * sa + py * ca
            top.append(self.bm.verts.new((wx, wy, c[2] + hz)))
        self.bm.faces.new(list(reversed(bot)))
        self.bm.faces.new(top)
        for i in range(4):
            j = (i + 1) % 4
            self.bm.faces.new((bot[i], bot[j], top[j], top[i]))
        self._tag(before, mat)

    def loft(self, rings, seg=12, mat=None):
        """Smooth elliptical body section through (z, rx, ry, cy) rings."""
        before = len(self.bm.faces)
        rows = []
        for (z, rx, ry, cy) in rings:
            rows.append([self.bm.verts.new((rx * math.cos(2.0 * math.pi * i / seg),
                                            cy + ry * math.sin(2.0 * math.pi * i / seg), z))
                         for i in range(seg)])
        for r in range(len(rows) - 1):
            for i in range(seg):
                j = (i + 1) % seg
                self.bm.faces.new((rows[r][i], rows[r][j], rows[r + 1][j], rows[r + 1][i]))
        self.bm.faces.new(list(reversed(rows[0])))
        self.bm.faces.new(rows[-1])
        self._tag(before, mat, smooth=True)

    def limb(self, a, b, r0, r1=None, seg=6, mat=None, bulge=0.0, rings=5):
        """Tapered capsule between two points - arms, legs, neck. `bulge` swells the middle
        (calf / bicep / forearm) by that fraction so limbs stop reading as straight tubes."""
        before = len(self.bm.faces)
        seg = max(seg, 10)
        rings = max(2, rings if bulge else 2)
        r1 = r0 if r1 is None else r1
        va, vb = Vector(a), Vector(b)
        axis = vb - va
        length = axis.length
        if length < 1e-5:
            return
        quat = axis.to_track_quat('Z', 'Y')
        mat_rot = quat.to_matrix().to_4x4()
        rows = []
        for k in range(rings):
            t = k / (rings - 1)
            rad = (r0 + (r1 - r0) * t) * (1.0 + bulge * math.sin(math.pi * t))
            row = []
            for i in range(seg):
                ang = 2.0 * math.pi * i / seg
                row.append(self.bm.verts.new(
                    va + (mat_rot @ Vector((rad * math.cos(ang), rad * math.sin(ang), length * t)))))
            rows.append(row)
        for k in range(rings - 1):
            for i in range(seg):
                j = (i + 1) % seg
                self.bm.faces.new((rows[k][i], rows[k][j], rows[k + 1][j], rows[k + 1][i]))
        self.bm.faces.new(list(reversed(rows[0])))
        self.bm.faces.new(rows[-1])
        self._tag(before, mat, smooth=True)

    def sphere(self, c, r, seg=8, rings=5, squash=1.0, mat=None):
        before = len(self.bm.faces)
        verts = []
        for ri in range(rings + 1):
            phi = math.pi * ri / rings
            row = []
            for si in range(seg):
                th = 2.0 * math.pi * si / seg
                row.append(self.bm.verts.new((
                    c[0] + r * math.sin(phi) * math.cos(th),
                    c[1] + r * math.sin(phi) * math.sin(th),
                    c[2] + r * math.cos(phi) * squash)))
            verts.append(row)
        for ri in range(rings):
            for si in range(seg):
                sj = (si + 1) % seg
                try:
                    self.bm.faces.new((verts[ri][si], verts[ri][sj],
                                       verts[ri + 1][sj], verts[ri + 1][si]))
                except ValueError:
                    pass
        self._tag(before, mat, smooth=True)

    def finish(self, name, collection, mats):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        me = bpy.data.meshes.new(name + "_mesh")
        self.bm.to_mesh(me)
        self.bm.free()
        # assign material slots per tagged region
        slot_index = {}
        for mat_name in mats:
            if mat_name not in slot_index:
                slot_index[mat_name] = len(me.materials)
                me.materials.append(C.M(mat_name))
        for (f0, f1, mat_name, smooth) in self.layers:
            for fi in range(f0, min(f1, len(me.polygons))):
                if smooth:
                    me.polygons[fi].use_smooth = True
                if mat_name is not None:
                    me.polygons[fi].material_index = slot_index.get(mat_name, 0)
        ob = bpy.data.objects.new(name, me)
        C.link_object(ob, collection)
        return ob


def _prop_materials():
    """Materials for carried items and vehicles.

    Registered here rather than in core.PALETTE because core.py is shared with
    other agents; keeping them local avoids a merge conflict over a table.
    """
    for nm, hexv, rough, metal in (
            ("fabric_dark", "#2a2a30", 0.88, 0.0),
            ("plastic_white", "#e8e6e0", 0.45, 0.0),
    ):
        if nm not in C.MATS:
            C.make_pbr(nm, base=hexv, roughness=rough, metallic=metal,
                       bump=0.05, grime=0.18, var_noise=1.2)


def _materials(R):
    """Register a palette of per-person materials and return chosen names."""
    skin = R.choice(SKIN)
    hair = R.choice(HAIR)
    top = R.choice(TOPS)
    bottom = R.choice(BOTTOMS)
    names = {}
    sk = skin.lstrip("#")
    lip = "#{:02x}{:02x}{:02x}".format(*[int(int(sk[i:i + 2], 16) * 0.62 + c * 0.38)
                                         for i, c in ((0, 0x9a), (2, 0x4a), (4, 0x4c))])
    for label, hexv, rough in (("skin", skin, 0.55), ("lip", lip, 0.50), ("hair", hair, 0.80),
                               ("top", top, 0.78), ("bottom", bottom, 0.72),
                               ("shoe", "#1a1a1a", 0.55)):
        nm = "person_{}_{}".format(label, hexv.lstrip("#"))
        if nm not in C.MATS:
            C.make_pbr(nm, base=hexv, roughness=rough, bump=0.06,
                       grime=0.12, var_noise=1.5)
        names[label] = nm
    return names


def build_figure(name, R, collection, pose="stand", age="adult", prop=None,
                 phase=None):
    """One proportioned human.

    pose  : stand | walk | sit | lean | phone | push | wheelchair | cycle
    age   : adult | teen | child | toddler  (real head-to-height ratios)
    prop  : None | bag | backpack | briefcase | umbrella | cup | stroller
    phase : 0..1 gait phase; None picks one at random so a crowd is not
            frozen in a single identical stride
    """
    (lo, hi), heads, hip_ratio = AGES.get(age, AGES["adult"])
    h = R.uniform(lo, hi)
    _prop_materials()
    M = _materials(R)
    f = Figure()

    head_ratio = 1.0 / heads
    head_h = h * head_ratio
    head_r = head_h * 0.42
    eye_z = h - head_h * 0.55
    shoulder_z = h - head_h * 1.55
    hip_z = h * hip_ratio
    knee_z = h * 0.28
    ankle_z = h * 0.045
    shoulder_w = h * 0.115
    hip_w = h * 0.085
    depth = h * 0.085

    # A crowd where every walker is mid-stride at exactly the same angle reads
    # as a shop-window display. Sample a gait phase so legs and arms spread
    # across the whole cycle, including near-passing feet.
    if phase is None:
        phase = R.random()
    swing = math.sin(phase * math.tau)

    base_stride = {"stand": 0.0, "walk": h * 0.15, "sit": 0.0,
                   "lean": h * 0.04, "phone": h * 0.02, "push": h * 0.11,
                   "wheelchair": 0.0, "cycle": 0.0}.get(pose, 0.0)
    stride = base_stride * swing
    arm_swing = {"stand": 0.015, "walk": h * 0.11, "sit": 0.02,
                 "lean": 0.03, "phone": 0.0, "push": 0.0,
                 "wheelchair": 0.0, "cycle": 0.0}.get(pose, 0.02) * swing

    if pose in ("sit", "wheelchair"):
        hip_z = h * 0.30
        knee_z = h * 0.30
        shoulder_z = hip_z + h * 0.30
        eye_z = shoulder_z + head_h * 1.0
    elif pose == "cycle":
        hip_z = h * 0.62
        knee_z = h * 0.42
        shoulder_z = hip_z + h * 0.26
        eye_z = shoulder_z + head_h * 1.05

    # torso: smooth elliptical sections (pelvis, waist, chest, shoulders)
    span = shoulder_z - hip_z
    f.loft([(hip_z - h * 0.075, hip_w * 1.00, depth * 0.78, 0.0),
            (hip_z + h * 0.020, hip_w * 1.06, depth * 0.80, 0.0)], seg=12, mat=M["bottom"])
    f.loft([(hip_z + h * 0.012, hip_w * 1.075, depth * 0.815, 0.0),
            (hip_z + h * 0.030, hip_w * 1.075, depth * 0.815, 0.0)], seg=12, mat=M["shoe"])   # belt
    f.loft([(hip_z + h * 0.010, hip_w * 1.06, depth * 0.80, 0.0),
            (hip_z + span * 0.34, shoulder_w * 0.80, depth * 0.72, 0.0),
            (hip_z + span * 0.72, shoulder_w * 0.99, depth * 0.84, depth * 0.04),
            (shoulder_z - h * 0.012, shoulder_w * 0.90, depth * 0.68, 0.0),
            (shoulder_z + h * 0.008, head_r * 0.75, head_r * 0.62, 0.0)], seg=12, mat=M["top"])

    # neck + head (nose, ears, eyes, hair)
    # the neck must run up INTO the skull: it used to stop ~0.17 head-heights short, leaving a
    # visible gap so the head floated above the shoulders at close range
    f.limb((0, -head_r * 0.04, shoulder_z - h * 0.005), (0, -head_r * 0.02, eye_z - head_r * 0.85),
           head_r * 0.46, head_r * 0.40, seg=12, mat=M["skin"], bulge=-0.06, rings=4)
    f.sphere((0, head_r * 0.04, eye_z), head_r, seg=16, rings=10, squash=1.16, mat=M["skin"])
    f.sphere((0, head_r * 0.92, eye_z - head_r * 0.14), head_r * 0.17, seg=8, rings=5,
             squash=1.1, mat=M["skin"])                                   # nose
    for sx_e in (-1, 1):
        f.sphere((sx_e * head_r * 0.97, head_r * 0.05, eye_z - head_r * 0.05), head_r * 0.17,
                 seg=8, rings=5, squash=1.3, mat=M["skin"])               # ears
        f.sphere((sx_e * head_r * 0.36, head_r * 0.84, eye_z + head_r * 0.12), head_r * 0.105,
                 seg=8, rings=5, squash=0.8, mat="plastic_white")         # eye whites
        f.sphere((sx_e * head_r * 0.36, head_r * 0.93, eye_z + head_r * 0.12), head_r * 0.058,
                 seg=6, rings=4, mat="rubber")                            # iris / pupil
        f.limb((sx_e * head_r * 0.16, head_r * 0.90, eye_z + head_r * 0.36),
               (sx_e * head_r * 0.58, head_r * 0.82, eye_z + head_r * 0.34),
               head_r * 0.036, head_r * 0.030, seg=6, mat=M["hair"])      # brow
    f.sphere((0, head_r * 0.90, eye_z - head_r * 0.50), head_r * 0.15, seg=10, rings=5,
             squash=0.42, mat=M["lip"])                                   # mouth
    f.sphere((0, -head_r * 0.05, eye_z + head_r * 0.62), head_r * 1.06,
             seg=16, rings=8, squash=0.60, mat=M["hair"])                 # hair cap (crown + hairline)
    f.sphere((0, -head_r * 0.18, eye_z + head_r * 0.42), head_r * 1.03,
             seg=16, rings=9, squash=0.82, mat=M["hair"])                 # back-of-head volume
    if age in ("adult", "teen") and R.random() < 0.40:                    # long hair
        f.limb((0, -head_r * 0.62, eye_z + head_r * 0.15),
               (0, -head_r * 0.78, shoulder_z - h * 0.07), head_r * 0.80, head_r * 0.62,
               seg=12, mat=M["hair"])

    # legs: capsules with round knees, ankles, proper shoes
    for side, sgn in (("l", -1), ("r", 1)):
        fwd = stride if sgn > 0 else -stride
        hx = sgn * hip_w * 0.55
        if pose in ("sit", "wheelchair"):
            knee = (hx, depth * 2.2, knee_z)
            ankle = (hx, depth * 3.0, ankle_z)
        elif pose == "cycle":
            # one leg down on the pedal, one up, offset by half a revolution
            crank = phase + (0.0 if sgn > 0 else 0.5)
            px = math.cos(crank * math.tau) * h * 0.09
            pz = math.sin(crank * math.tau) * h * 0.09
            knee = (hx, depth * 1.6, knee_z + h * 0.06)
            ankle = (hx, depth * 1.9 + px, h * 0.20 + pz)
        else:
            knee = (hx, fwd * 0.55, knee_z)
            ankle = (hx, fwd, ankle_z)
        f.limb((hx, 0, hip_z), knee, h * 0.056, h * 0.041, seg=10, mat=M["bottom"], bulge=0.07)
        f.limb(knee, ankle, h * 0.041, h * 0.030, seg=10, mat=M["bottom"], bulge=0.11)
        f.sphere(knee, h * 0.041, seg=10, rings=6, mat=M["bottom"])
        # shoe: rounded capsule heel-to-toe with a toe cap
        heel = (ankle[0], ankle[1] - h * 0.018, ankle_z * 0.85)
        toe = (ankle[0], ankle[1] + h * 0.090, ankle_z * 0.55)
        f.limb(heel, toe, h * 0.027, h * 0.024, seg=10, mat=M["shoe"])
        f.sphere(toe, h * 0.024, seg=8, rings=5, squash=0.85, mat=M["shoe"])
        f.sphere(heel, h * 0.027, seg=8, rings=5, mat=M["shoe"])

    # arms: sleeves, round shoulders / elbows, hands
    for side, sgn in (("l", -1), ("r", 1)):
        fwd = -arm_swing if sgn > 0 else arm_swing
        sx = sgn * shoulder_w * 0.98
        elbow = (sx * 1.04, fwd * 0.5, shoulder_z - h * 0.155)
        carry_side = (sgn > 0)
        if pose == "phone" and sgn > 0:
            hand = (sx * 0.55, depth * 1.9, shoulder_z - h * 0.13)
        elif pose in ("sit", "wheelchair"):
            hand = (sx * 1.0, depth * 1.6, hip_z + h * 0.02)
        elif pose == "push":
            hand = (sx * 0.85, depth * 4.2, hip_z + h * 0.16)
        elif pose == "cycle":
            hand = (sx * 0.80, depth * 4.0, shoulder_z - h * 0.02)
        elif prop in ("bag", "briefcase") and carry_side:
            hand = (sx * 1.06, 0.0, hip_z + h * 0.06)
        elif prop == "umbrella" and carry_side:
            hand = (sx * 0.70, depth * 1.2, shoulder_z - h * 0.02)
        elif prop == "cup" and carry_side:
            hand = (sx * 0.62, depth * 1.7, shoulder_z - h * 0.16)
        else:
            hand = (sx * 1.02, fwd, shoulder_z - h * 0.30)
        f.sphere((sx * 0.97, 0, shoulder_z - h * 0.014), h * 0.039, seg=10, rings=6, mat=M["top"])
        f.limb((sx, 0, shoulder_z), elbow, h * 0.043, h * 0.035, seg=10, mat=M["top"], bulge=0.08)
        f.sphere(elbow, h * 0.035, seg=8, rings=5, mat=M["top"])
        f.limb(elbow, hand, h * 0.034, h * 0.025, seg=10, mat=M["skin"], bulge=0.10)
        f.sphere(hand, h * 0.031, seg=8, rings=5, squash=1.2, mat=M["skin"])

    _add_prop(f, R, M, h, hip_z, shoulder_z, shoulder_w, depth, prop, pose, head_r)

    mats = list(set(M.values())) + ["fabric_dark", "metal_dark", "rubber", "plastic_white"]
    return f.finish(name, collection, mats)


def _add_prop(f, R, M, h, hip_z, shoulder_z, shoulder_w, depth, prop, pose,
              head_r):
    """Carried objects and the wheelchair / bicycle a figure sits on."""
    sx = shoulder_w * 1.10

    if prop == "bag":
        f.box((sx * 1.05, 0.0, hip_z - h * 0.06),
              (h * 0.11, h * 0.055, h * 0.16), mat="fabric_dark")
        f.limb((sx * 1.05, 0, hip_z + h * 0.02),
               (sx * 1.05, 0, hip_z + h * 0.08), h * 0.004, h * 0.004,
               seg=4, mat="fabric_dark")
    elif prop == "briefcase":
        f.box((sx * 1.05, 0.0, hip_z - h * 0.09),
              (h * 0.06, h * 0.17, h * 0.13), mat="fabric_dark")
    elif prop == "backpack":
        f.box((0.0, -depth * 1.9, (shoulder_z + hip_z) * 0.5),
              (shoulder_w * 1.5, depth * 1.1, h * 0.22), mat="fabric_dark")
    elif prop == "cup":
        f.limb((sx * 0.62, depth * 1.7, shoulder_z - h * 0.155),
               (sx * 0.62, depth * 1.7, shoulder_z - h * 0.115),
               h * 0.018, h * 0.015, seg=6, mat="plastic_white")
    elif prop == "umbrella":
        top = shoulder_z + h * 0.30
        f.limb((sx * 0.70, depth * 1.2, shoulder_z - h * 0.02),
               (sx * 0.70, depth * 1.2, top), h * 0.006, h * 0.006,
               seg=5, mat="metal_dark")
        # canopy: shallow cone
        f.limb((sx * 0.70, depth * 1.2, top - h * 0.05),
               (sx * 0.70, depth * 1.2, top + h * 0.02),
               h * 0.33, h * 0.02, seg=8, mat="fabric_dark")

    if pose == "push":
        # pram: body, hood, handle, four small wheels
        y = depth * 4.4
        f.box((0.0, y, hip_z + h * 0.02), (h * 0.20, h * 0.34, h * 0.20),
              mat="fabric_dark")
        f.box((0.0, y - h * 0.10, hip_z + h * 0.16),
              (h * 0.19, h * 0.14, h * 0.14), mat="fabric_dark")
        f.limb((0.0, y - h * 0.18, hip_z + h * 0.16),
               (0.0, depth * 3.4, hip_z + h * 0.18),
               h * 0.008, h * 0.008, seg=5, mat="metal_dark")
        for dx in (-1, 1):
            for dy in (-1, 1):
                cx = dx * h * 0.085
                cy = y + dy * h * 0.13
                f.limb((cx - h * 0.012, cy, h * 0.055),
                       (cx + h * 0.012, cy, h * 0.055),
                       h * 0.048, h * 0.048, seg=7, mat="rubber")
    elif pose == "wheelchair":
        for dx in (-1, 1):
            cx = dx * (shoulder_w * 1.15)
            f.limb((cx - h * 0.018, depth * 1.2, h * 0.30),
                   (cx + h * 0.018, depth * 1.2, h * 0.30),
                   h * 0.29, h * 0.29, seg=12, mat="rubber")
            f.limb((cx - h * 0.012, depth * 3.4, h * 0.10),
                   (cx + h * 0.012, depth * 3.4, h * 0.10),
                   h * 0.09, h * 0.09, seg=8, mat="rubber")
        f.box((0.0, depth * 2.0, h * 0.285), (shoulder_w * 2.0, h * 0.30,
              h * 0.03), mat="metal_dark")
        f.box((0.0, depth * 0.2, h * 0.42), (shoulder_w * 2.0, h * 0.03,
              h * 0.28), mat="fabric_dark")
    elif pose == "cycle":
        # frame, wheels, bars - a bike read at street distance
        for dy, rad in ((depth * 5.2, h * 0.34), (-depth * 3.2, h * 0.34)):
            f.limb((-h * 0.012, dy, rad),
                   ( h * 0.012, dy, rad), rad, rad, seg=14, mat="rubber")
        f.limb((0.0, -depth * 3.2, h * 0.34), (0.0, depth * 1.4, h * 0.52),
               h * 0.012, h * 0.012, seg=5, mat="metal_dark")
        f.limb((0.0, depth * 1.4, h * 0.52), (0.0, depth * 5.2, h * 0.34),
               h * 0.012, h * 0.012, seg=5, mat="metal_dark")
        f.limb((0.0, depth * 1.4, h * 0.52), (0.0, depth * 1.4, h * 0.62),
               h * 0.010, h * 0.010, seg=5, mat="metal_dark")
        f.limb((-shoulder_w * 0.95, depth * 4.3, h * 0.66),
               ( shoulder_w * 0.95, depth * 4.3, h * 0.66),
               h * 0.010, h * 0.010, seg=5, mat="metal_dark")


# -----------------------------------------------------------------------------
def _variants(R, collection, n=30):
    """Build a palette of base figures to linked-duplicate from.

    Wider than the original 14: every (pose, age, prop) combination is a
    distinct silhouette, which is what stops a crowd reading as clones.
    """
    _prop_materials()
    specs = [
        # (pose, age, prop, weight)
        ("walk", "adult", None, 10),
        ("walk", "adult", "bag", 6),
        ("walk", "adult", "backpack", 5),
        ("walk", "adult", "briefcase", 3),
        ("walk", "adult", "cup", 3),
        ("walk", "teen", "backpack", 4),
        ("walk", "child", None, 3),
        ("walk", "child", "backpack", 2),
        ("stand", "adult", None, 5),
        ("stand", "adult", "bag", 3),
        ("stand", "adult", "umbrella", 2),
        ("stand", "child", None, 2),
        ("stand", "toddler", None, 2),
        ("phone", "adult", None, 5),
        ("phone", "teen", "backpack", 2),
        ("lean", "adult", None, 3),
        ("lean", "teen", None, 2),
        ("sit", "adult", None, 4),
        ("sit", "adult", "bag", 2),
        ("sit", "child", None, 2),
        ("push", "adult", None, 3),
        ("wheelchair", "adult", None, 2),
        ("cycle", "adult", None, 3),
        ("cycle", "teen", "backpack", 2),
    ]
    out = []
    i = 0
    for (pose, age, prop, weight) in specs:
        copies = max(1, round(weight * n / 80.0))
        for _ in range(copies):
            ob = build_figure("Person_src_{:03d}".format(i), R, collection,
                              pose=pose, age=age, prop=prop)
            ob.hide_render = True
            ob.hide_viewport = True
            out.append({"ob": ob, "pose": pose, "age": age,
                        "prop": prop, "weight": weight})
            i += 1
    return out


def _pick(R, variants, poses=None, ages=None):
    pool = [v for v in variants
            if (poses is None or v["pose"] in poses)
            and (ages is None or v["age"] in ages)]
    if not pool:
        pool = variants
    total = sum(v["weight"] for v in pool)
    t = R.uniform(0.0, total)
    acc = 0.0
    for v in pool:
        acc += v["weight"]
        if t <= acc:
            return v
    return pool[-1]


def _dup(src, name, collection, loc, rot, scale=1.0):
    ob = bpy.data.objects.new(name, src.data)
    ob.location = loc
    ob.rotation_euler = (0.0, 0.0, rot)
    ob.scale = (scale, scale, scale)
    C.link_object(ob, collection)
    return ob


# -----------------------------------------------------------------------------
# Realistic pedestrians: real clothed, textured human models (assets/lib/people,
# fetched by tools/fetch_people.py). Static, one mid-stride / standing pose each;
# variety comes from recolouring clothes / skin / hair and mirroring the stride.
# Children, seated, cycling and wheelchair figures stay procedural.
# -----------------------------------------------------------------------------
_PEOPLE_DIR = os.path.join(_HERE, "assets", "lib", "people")
_REAL_HEIGHT = {"male02": 1.78, "female02": 1.66}
# clothes: (target colour or None, value boost)   skin: (saturation, value)   hair: same
_REAL_CLOTH = [(None, 1.0), ((0.10, 0.16, 0.34), 1.7), ((0.46, 0.10, 0.12), 1.6),
               ((0.62, 0.55, 0.42), 3.3), ((0.86, 0.86, 0.82), 4.2), ((0.20, 0.36, 0.22), 1.9),
               ((0.15, 0.45, 0.60), 2.3), ((0.72, 0.20, 0.20), 2.7), ((0.90, 0.74, 0.20), 3.1),
               ((0.35, 0.30, 0.28), 1.8)]
_REAL_SKIN = [(0.72, 1.22), (0.85, 1.08), (1.0, 0.95), (1.0, 0.62), (0.9, 0.40)]
_REAL_HAIR = [(1.0, 1.0), (1.0, 0.45), (0.7, 2.4), (0.05, 2.0), (1.0, 0.28)]


def _real_class(mat):
    """skin / hair / cloth, from the texture file name (same split in both models)."""
    name = ""
    if mat is not None and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image:
                name = os.path.basename(n.image.filepath or n.image.name).lower()
    if "orig_02" in name or name.startswith("02_-_"):
        return "skin"
    if name.startswith("01_-_"):
        return "hair"
    return "cloth"


def _real_tinted(mat, cls, params, skin=None):
    """Recoloured copy of a material.

    cloth: the cloth texture also holds the hands / neck, so the tint is masked to
    LOW-saturation (fabric) pixels and the chosen skin tone is applied to the rest.
    """
    m = mat.copy()
    if not m.use_nodes:
        return m
    nt = m.node_tree
    tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE"), None)
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if tex is None or bsdf is None:
        return m
    for lk in list(nt.links):
        if lk.to_node == bsdf and lk.to_socket.name == "Base Color":
            nt.links.remove(lk)

    def hsv_node(sat, val):
        h = nt.nodes.new("ShaderNodeHueSaturation")
        h.inputs["Hue"].default_value = 0.5
        h.inputs["Saturation"].default_value = sat
        h.inputs["Value"].default_value = val
        nt.links.new(tex.outputs["Color"], h.inputs["Color"])
        return h

    if cls == "cloth":
        target, val = params
        tinted = hsv_node(1.0, val)
        last = tinted
        if target is not None:
            mix = nt.nodes.new("ShaderNodeMixRGB")
            mix.blend_type = "COLOR"
            mix.inputs["Fac"].default_value = 0.85
            mix.inputs["Color2"].default_value = (target[0], target[1], target[2], 1.0)
            nt.links.new(tinted.outputs["Color"], mix.inputs["Color1"])
            last = mix
        sk = hsv_node(skin[0], skin[1])                    # skin-coloured pixels
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.mode = "HSV"
        nt.links.new(tex.outputs["Color"], sep.inputs["Color"])
        rng_n = nt.nodes.new("ShaderNodeMapRange")
        rng_n.clamp = True
        rng_n.inputs["From Min"].default_value = 0.10
        rng_n.inputs["From Max"].default_value = 0.30
        rng_n.inputs["To Min"].default_value = 1.0          # fabric -> tinted
        rng_n.inputs["To Max"].default_value = 0.0          # skin   -> skin tone
        nt.links.new(sep.outputs["Green"], rng_n.inputs["Value"])
        fin = nt.nodes.new("ShaderNodeMixRGB")
        nt.links.new(rng_n.outputs["Result"], fin.inputs["Fac"])
        nt.links.new(sk.outputs["Color"], fin.inputs["Color1"])
        nt.links.new(last.outputs["Color"], fin.inputs["Color2"])
        last = fin
    else:
        sat, val = params
        last = hsv_node(sat, val)
    nt.links.new(last.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.78
    for key in ("Specular IOR Level", "Specular"):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = 0.15
    return m


def _real_base(name):
    """One OBJ figure as a single mesh: metres, feet on z=0, centred, front +y."""
    path = os.path.join(_PEOPLE_DIR, name, name + ".obj")
    if not os.path.exists(path):
        return None
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=path, forward_axis="NEGATIVE_Z", up_axis="Y")
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not new:
        return None
    with bpy.context.temp_override(active_object=new[0], object=new[0],
                                   selected_objects=new, selected_editable_objects=new):
        bpy.ops.object.join()
    ob = new[0]
    me = ob.data
    me.transform(ob.matrix_world)
    ob.matrix_world = Matrix.Identity(4)
    zs = [v.co.z for v in me.vertices]
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    zmin, zmax = min(zs), max(zs)
    sc = _REAL_HEIGHT[name] / (zmax - zmin)
    cx, cy = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5
    me.transform(Matrix.Scale(sc, 4) @ Matrix.Rotation(math.pi, 4, "Z")
                 @ Matrix.Translation((-cx, -cy, -zmin)))
    me.update()
    return ob


def _real_variants(R, collection, n=24):
    """Recoloured / mirrored copies of the real figures, as people.py variants."""
    try:
        bases = [b for b in (_real_base("male02"), _real_base("female02")) if b is not None]
    except Exception as exc:                                  # never break the build
        print("  !! real people failed to load: {}".format(exc))
        return []
    if not bases:
        print("  real people: not downloaded (python3 tools/fetch_people.py); "
              "using procedural figures")
        return []
    cache = {}
    out = []
    for i in range(n):
        base = bases[i % len(bases)]
        cloth = R.choice(_REAL_CLOTH)
        skin = R.choice(_REAL_SKIN)
        hair = R.choice(_REAL_HAIR)
        me = base.data.copy()
        for si, slot in enumerate(base.material_slots):
            src = slot.material
            cls = _real_class(src)
            params = {"cloth": cloth, "skin": skin, "hair": hair}[cls]
            key = (src.name, cls, repr(params), repr(skin))
            if key not in cache:
                cache[key] = _real_tinted(src, cls, params, skin)
            me.materials[si] = cache[key]
        # body-shape variation: height and build, so the crowd has different silhouettes
        w_, h_ = R.uniform(0.90, 1.12), R.uniform(0.94, 1.07)
        me.transform(Matrix.Diagonal((w_, w_, h_, 1.0)))
        if R.random() < 0.5:                                  # mirror the stride
            me.transform(Matrix.Scale(-1.0, 4, (1.0, 0.0, 0.0)))
            me.flip_normals()
        ob = bpy.data.objects.new("Person_src_real_{:02d}".format(i), me)
        C.link_object(ob, collection)
        ob.hide_render = True
        ob.hide_viewport = True
        out.append({"ob": ob, "pose": "walk", "age": "adult", "prop": None,
                    "weight": 60.0 / n})
        out.append({"ob": ob, "pose": "stand", "age": "adult", "prop": None,
                    "weight": 30.0 / n})
    for ob in bases:
        bpy.data.objects.remove(ob, do_unlink=True)
    for img in bpy.data.images:                               # keep city.blend portable
        if img.source == "FILE" and not img.packed_file:
            try:
                img.pack()
            except Exception:
                pass
    print("  real people: {} recoloured figures from {} models".format(n, len(bases)))
    return out


def build():
    R = rng("people")
    plan = plan_city()
    col = C.col("CITY_People")
    src_col = C.col("CITY_People_src")

    variants = _variants(R, src_col)
    variants += _real_variants(R, src_col)
    half = plan["half"]
    sw = U["sidewalk"]
    density = CONFIG.get("density", 0.8)
    n = 0

    def put(v, x, y, rot, z=BASE_Z, scale=1.0):
        nonlocal n
        if abs(x) > half or abs(y) > half:
            return False
        _dup(v["ob"], "Person_{:04d}".format(n), col, (x, y, z), rot,
             scale=scale * R.uniform(0.97, 1.03))
        n += 1
        return True

    # --- pedestrians along sidewalk edges --------------------------------
    for blk in plan["blocks"]:
        cx, cy = blk["cx"], blk["cy"]
        bw, bh = blk["w"], blk["h"]
        district = blk.get("district", "midtown")
        base = {"downtown": 32, "midtown": 22, "waterfront": 12,
                "residential": 10, "industrial": 4}.get(district, 8)
        count = int(base * density * R.uniform(0.55, 1.45))

        for _ in range(count):
            edge = R.randint(0, 3)
            inset = R.uniform(0.9, sw - 0.7)
            # The sidewalk lies INSIDE the block rectangle (edge .. edge + sidewalk
            # width, then the building setback). It used to be placed outside,
            # which is the parking / traffic lane: most pedestrians stood in the road.
            if edge == 0:
                x = cx + R.uniform(-bw * 0.5, bw * 0.5); y = cy - bh * 0.5 + inset
                rot = R.gauss(math.pi * 0.5, 0.5)
            elif edge == 1:
                x = cx + R.uniform(-bw * 0.5, bw * 0.5); y = cy + bh * 0.5 - inset
                rot = R.gauss(-math.pi * 0.5, 0.5)
            elif edge == 2:
                x = cx - bw * 0.5 + inset; y = cy + R.uniform(-bh * 0.5, bh * 0.5)
                rot = R.gauss(0.0, 0.5)
            else:
                x = cx + bw * 0.5 - inset; y = cy + R.uniform(-bh * 0.5, bh * 0.5)
                rot = R.gauss(math.pi, 0.5)

            if R.random() < 0.5:
                rot += math.pi            # walkers go both ways along a sidewalk
            v = _pick(R, variants, poses=("walk", "stand", "phone", "push"))
            if not put(v, x, y, rot):
                continue

            # an adult with a child walks beside them, not on top of them
            if v["age"] == "adult" and v["pose"] == "walk" and R.random() < 0.14:
                child = _pick(R, variants, poses=("walk",),
                              ages=("child", "toddler"))
                off = 0.55 + R.uniform(0.0, 0.25)
                put(child, x + math.cos(rot + math.pi * 0.5) * off,
                    y + math.sin(rot + math.pi * 0.5) * off,
                    rot + R.gauss(0.0, 0.18))

    # --- conversation groups: people actually facing each other ----------
    groups = int(10 * density)
    for _ in range(groups):
        size = R.choice([2, 2, 3, 3, 4])
        radius = 0.45 + 0.17 * size
        # on a sidewalk (they used to be dropped anywhere: roads, inside buildings)
        gb = R.choice(plan["blocks"])
        ge = R.randint(0, 3)
        mid = sw * 0.5
        if ge == 0:
            gx = gb["cx"] + R.uniform(-gb["w"] * 0.45, gb["w"] * 0.45); gy = gb["cy"] - gb["h"] * 0.5 + mid
        elif ge == 1:
            gx = gb["cx"] + R.uniform(-gb["w"] * 0.45, gb["w"] * 0.45); gy = gb["cy"] + gb["h"] * 0.5 - mid
        elif ge == 2:
            gx = gb["cx"] - gb["w"] * 0.5 + mid; gy = gb["cy"] + R.uniform(-gb["h"] * 0.45, gb["h"] * 0.45)
        else:
            gx = gb["cx"] + gb["w"] * 0.5 - mid; gy = gb["cy"] + R.uniform(-gb["h"] * 0.45, gb["h"] * 0.45)
        start = R.uniform(0.0, math.tau)
        for k in range(size):
            ang = start + math.tau * k / size + R.gauss(0.0, 0.10)
            px = gx + math.cos(ang) * radius
            py = gy + math.sin(ang) * radius
            # face the centre of the circle
            facing = math.atan2(gy - py, gx - px)
            v = _pick(R, variants, poses=("stand", "phone"))
            put(v, px, py, facing)

    # --- clusters waiting at crossings -----------------------------------
    for it in plan["intersections"]:
        if R.random() > 0.55:
            continue
        hw, hh = it["w"] * 0.5, it.get("h", it["w"]) * 0.5
        for _ in range(R.randint(2, 6)):
            # one of the four corner sidewalks (beyond both roads' half-widths)
            px = it["x"] + R.choice((-1, 1)) * (hw + R.uniform(0.7, sw - 0.6))
            py = it["y"] + R.choice((-1, 1)) * (hh + R.uniform(0.7, sw - 0.6))
            # people waiting to cross face the road, not random directions
            facing = math.atan2(it["y"] - py, it["x"] - px) + R.gauss(0.0, 0.35)
            v = _pick(R, variants, poses=("stand", "phone", "push", "wheelchair"))
            put(v, px, py, facing)

    # --- seated figures on benches and in shelters ------------------------
    bench_like = [o for o in bpy.data.objects
                  if o.name.startswith(("Bench", "PicnicTable", "BusShelter"))]
    for ob in bench_like:
        if R.random() > 0.45:
            continue
        for _ in range(R.randint(1, 2)):
            v = _pick(R, variants, poses=("sit",))
            put(v, ob.location.x + R.uniform(-0.6, 0.6),
                ob.location.y + R.uniform(-0.25, 0.25),
                ob.rotation_euler.z + R.uniform(-0.3, 0.3))

    # --- cyclists travel in the road, aligned to it -----------------------
    for road in plan.get("roads_x", [])[:] + plan.get("roads_y", [])[:]:
        if R.random() > 0.35:
            continue
        axis = road.get("axis", "x")
        c = road.get("c", 0.0)
        for _ in range(R.randint(1, 3)):
            t = R.uniform(-half * 0.9, half * 0.9)
            lane = R.choice([-1, 1]) * (road.get("w", 10.0) * 0.5 - 1.2)
            v = _pick(R, variants, poses=("cycle",))
            if axis == "x":
                put(v, t, c + lane, 0.0 if lane < 0 else math.pi)
            else:
                put(v, c + lane, t, math.pi * 0.5 if lane < 0 else -math.pi * 0.5)

    # --- leaners against walls --------------------------------------------
    for _ in range(int(14 * density)):
        v = _pick(R, variants, poses=("lean",))
        put(v, R.uniform(-half, half), R.uniform(-half, half),
            R.uniform(0, math.tau))

    kinds = {}
    for v in variants:
        key = "{}/{}".format(v["pose"], v["age"])
        kinds[key] = kinds.get(key, 0) + 1
    print("  people: {} figures from {} silhouettes "
          "({} poses x 4 ages, {} prop types)".format(
              n, len(variants),
              len({v["pose"] for v in variants}),
              len({v["prop"] for v in variants if v["prop"]})))
    return n


if __name__ == "__main__":
    C.bootstrap(banner="M16 PEOPLE")
    C.build_all_materials()
    build()
    C.report()
