"""
The gloved hands the first-person view (and every soldier holding a weapon) closes round a gun.

One real hand, cut from the soldier's own MakeHuman body (human.py) at the forearm, put in a
tactical glove and given a joint for every bone that bends: a wrist, a forearm stub that follows
the sleeve, and three joints to each finger and the thumb. grips.py closes it round each weapon
joint by joint; the game plays those poses back (Client/Weapons/HandRig.cs, GunHandling.cs).

The hand's own frame, for a right hand laid palm down with its fingers pointing ahead: the
origin at the wrist's joint, +z along the hand to the middle knuckle, +y out of the back of the
hand, +x towards the little finger. A left hand is the same thing in a mirror, so its thumb is
on +x. Every bone rests unturned: a pose is one rotation for each joint, in this frame's axes.

  blender -b --python glove.py                writes HandR.bytes, HandL.bytes, HandsNormal.jpg and HandsShade.jpg
  blender -b --python glove.py -- --no-bake   the two models only
"""
import math, os, sys
import bmesh, bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import human

SCALE = 0.955
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
# Wrist first; the forearm stub turns the other way from the rest of the hand.
BONES = ["Wrist", "Forearm"] + [f + str(k) for f in FINGERS for k in (1, 2, 3)]
PARENT = {"Wrist": None, "Forearm": "Wrist"}
for _f in FINGERS:
    PARENT[_f + "1"] = "Wrist"
    PARENT[_f + "2"] = _f + "1"
    PARENT[_f + "3"] = _f + "2"
INDEX = {b: i for i, b in enumerate(BONES)}
# How far up the forearm the glove goes, under the sleeve.
CUFF = 0.062


def smooth(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


class Shape:
    """The bare right hand in its own frame: vertices, faces, weights, joints and the axes they bend about."""

    def __init__(self):
        h = human.Human(gender=1.0, age=0.5, muscle=0.75, weight=0.58, height=0.6, proportions=0.8)
        o = h.head_of("wrist.R")
        z = (h.head_of("finger3-1.R") - o).normalized()
        t = h.head_of("finger5-1.R") - h.head_of("finger2-1.R")
        x = (t - z * t.dot(z)).normalized()
        y = z.cross(x)
        turn = Matrix((x, y, z))
        self.local = lambda p: (turn @ (p - o)) * SCALE
        self.joint = {"Wrist": Vector((0, 0, 0)), "Forearm": Vector((0, 0, 0))}
        self.tip = {}
        self.axis, self.along, self.back = {}, {}, {}
        for n, f in enumerate(FINGERS, 1):
            pts = [self.local(h.head_of("finger%d-%d.R" % (n, k))) for k in (1, 2, 3)] + [self.local(h.tail_of("finger%d-3.R" % n))]
            dirs = [(pts[i + 1] - pts[i]).normalized() for i in range(3)]
            bend = dirs[0].cross(dirs[2]).normalized()
            for k in range(3):
                b = f + str(k + 1)
                self.joint[b] = pts[k]
                d = dirs[k]
                if f == "Thumb":
                    a = bend
                else:
                    # Mostly the hand's own hinge line; a little of the finger's natural curve.
                    a = (Vector((0, 1, 0)).cross(d).normalized() * 0.65 + bend * 0.35)
                a = (a - d * a.dot(d)).normalized()
                self.axis[b], self.along[b] = a, d
                self.back[b] = d.cross(a).normalized()
            self.tip[f] = pts[3]
        elbow = self.local(h.head_of("lowerarm01.R"))
        self.fore = elbow.normalized()             # from the wrist up the forearm

        # The part of the body's surface that the glove covers.
        weights = h.vertex_weights()
        co = [self.local(c) for c in h.co]
        keep = set()
        for i, w in enumerate(weights):
            hand = sum(v for b, v in w.items() if b.endswith(".R") and (b.startswith(("wrist", "metacarpal", "finger"))))
            fore = sum(v for b, v in w.items() if b.startswith("lowerarm") and b.endswith(".R"))
            if hand + fore > 0.5 and co[i].dot(self.fore) < CUFF:
                keep.add(i)
        faces = [list(vi) for vi, _ in h.body_faces() if all(i in keep for i in vi)]
        used = sorted({i for f in faces for i in f})
        index = {i: k for k, i in enumerate(used)}
        self.co = [co[i] for i in used]
        self.faces = [[index[i] for i in f] for f in faces]     # wound for this frame below
        self.mass = []
        for i in used:
            m = {}
            for b, v in weights[i].items():
                if not b.endswith(".R"):
                    continue
                name = b[:-2]
                if name.startswith("finger"):
                    g = FINGERS[int(name[6]) - 1] + name[8]
                elif name.startswith("lowerarm"):
                    g = "Forearm"
                else:
                    g = "Wrist"
                m[g] = m.get(g, 0.0) + v
            total = sum(m.values()) or 1.0
            self.mass.append({b: v / total for b, v in m.items()})


_shape = None


def shape():
    global _shape
    if _shape is None:
        _shape = Shape()
    return _shape


def _finger_of(mass):
    best = max(mass.items(), key=lambda kv: kv[1])[0]
    return best


def cut_along(bm, layer):
    """Cuts the surface where a value on its corners passes through nought, so that the line is smooth whatever the faces are."""
    for e in bm.edges:
        a, b = e.verts[0][layer], e.verts[1][layer]
        if a * b < 0:
            t = a / (a - b)
            if t < 0.14:
                e.verts[0][layer] = 0.0
            elif t > 0.86:
                e.verts[1][layer] = 0.0
    for e in list(bm.edges):
        v0, v1 = e.verts
        a, b = v0[layer], v1[layer]
        if a * b < 0:
            _, v = bmesh.utils.edge_split(e, v0, a / (a - b))
            v[layer] = 0.0
    for f in list(bm.faces):
        ring = list(f.verts)
        n = len(ring)
        on = [k for k in range(n) if ring[k][layer] == 0.0]
        for i in on:
            done = False
            for j in on:
                if j <= i + 1 or (i == 0 and j == n - 1):
                    continue
                one, other = [ring[k][layer] for k in range(i + 1, j)], [ring[k % n][layer] for k in range(j + 1, n + i)]
                if one and other and sum(one) * sum(other) < 0:
                    bmesh.utils.face_split(f, ring[i], ring[j])
                    done = True
                    break
            if done:
                break


def panels(bm, s, deform, pads, ZONES):
    """
    What each part of the glove is made of, sewn together: a woven back in the gear's colour;
    leather for the palm, the insides of the fingers, their tips and the thumb's web; moulded
    knuckles; a strap round the wrist. Leaves "hem", how far each point is from a seam.
    """
    float_layer = bm.verts.layers.float
    back, strap, knuckle, hem = (float_layer.new(n) for n in ("back", "strap", "knuckle", "hem"))
    ups = {}
    for b in BONES:
        up = s.back.get(b, Vector((0, 1, 0)))
        ups[INDEX[b]] = -up if b.startswith("Thumb") and up.y < 0 else up
    lean = {}
    for v in bm.verts:
        weights = v[deform].items()
        up = sum((ups[b] * w for b, w in weights), Vector()).normalized()
        lean[v] = v.normal.dot(up) - 0.10
    # (Evened out, so the seam runs in long curves instead of round every wrinkle.)
    for _ in range(14):
        lean = {v: 0.5 * lean[v] + 0.5 * sum(lean[e.other_vert(v)] for e in v.link_edges) / len(v.link_edges) for v in bm.verts}
    for v in bm.verts:
        weights = dict(v[deform].items())
        value = lean[v] * 0.014
        for f in FINGERS:
            b = f + "3"
            w = weights.get(INDEX[b], 0.0)
            if w > 0.4:
                value = min(value, (0.0125 if f != "Thumb" else 0.016) - (v.co - s.joint[b]).dot(s.along[b]))
        along = v.co.dot(s.fore)
        v[back] = min(value, -0.006 - along)
        v[strap] = min(along - 0.0050, 0.0262 - along)
        v[knuckle] = max((r * 0.92 - (v.co - p).length for p, r, h in pads)) if v.normal.y > 0.1 else -0.004
    for layer in (back, strap, knuckle):
        cut_along(bm, layer)
    for f in bm.faces:
        mean = lambda layer: sum(v[layer] for v in f.verts)
        f.material_index = ZONES["helmet"] if mean(knuckle) > 0 else ZONES["trim"] if mean(strap) > 0 or mean(back) > 0 else ZONES["dark"]
    # How far every point is from the nearest seam.
    import heapq
    best = {}
    heap = []
    bm.verts.index_update()
    for e in bm.edges:
        if len({f.material_index for f in e.link_faces}) > 1 or e.is_boundary:
            for v in e.verts:
                if v not in best:
                    best[v] = 0.0
                    heapq.heappush(heap, (0.0, v.index, v))
    while heap:
        d, _, v = heapq.heappop(heap)
        if d > best[v] or d > 0.012:
            continue
        for e in v.link_edges:
            w = e.other_vert(v)
            nd = d + e.calc_length()
            if nd < best.get(w, 1.0):
                best[w] = nd
                heapq.heappush(heap, (nd, w.index, w))
    for v in bm.verts:
        v[hem] = min(best.get(v, 0.012), 0.012)
    for name in ("back", "strap", "knuckle"):
        float_layer.remove(float_layer.get(name))


def build(ZONES, faces_budget=0):
    """
    The right glove as a Blender object, with a vertex group for each bone and a "hem"
    attribute for the bake. faces_budget: thin it to this many triangles; 0 for all of them.
    """
    s = shape()
    bm = bmesh.new()
    deform = bm.verts.layers.deform.verify()
    verts = []
    for p, m in zip(s.co, s.mass):
        v = bm.verts.new(p)
        for b, w in m.items():
            if w > 0.004:
                v[deform][INDEX[b]] = w
        verts.append(v)
    for f in s.faces:
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    # Outwards: away from the middle of the hand.
    out = sum((f.normal.dot(f.calc_center_median() - Vector((0, 0, 0.05))) for f in bm.faces if f.calc_center_median().z < 0.09), 0.0)
    if out < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()

    # Leather bridges the creases of the skin and lies a little off it. Fingertips keep their shape.
    before = {v: v.co.copy() for v in bm.verts}
    rim = {v for e in bm.edges if e.is_boundary for v in e.verts}
    bmesh.ops.smooth_vert(bm, verts=[v for v in bm.verts if v not in rim], factor=0.45, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    for v in bm.verts:
        v.co = before[v].lerp(v.co, 0.75)
    bm.normal_update()
    def thickness(v):
        m = {BONES[b]: w for b, w in v[deform].items()}
        finger = sum(w for b, w in m.items() if b not in ("Wrist", "Forearm"))
        return 0.0021 * (1 - finger) + 0.0013 * finger + 0.0008 * m.get("Forearm", 0.0)
    for v, t in [(v, thickness(v)) for v in bm.verts]:
        v.co += v.normal * t
    bm.normal_update()

    # A finer surface, with moulded pads over the knuckles and a strap round the wrist.
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True, smooth=1.0)
    bm.normal_update()
    pads = [(s.joint[f + "1"] + Vector((0, 0.012, 0.002)), 0.0115, 0.0036) for f in FINGERS[1:]]
    pads += [(s.joint[f + "2"] + s.back[f + "2"] * 0.009, 0.0082, 0.0017) for f in FINGERS[1:]]
    moves = []
    for v in bm.verts:
        lift = 0.0
        for c, r, h in pads:
            d = (v.co - c).length
            if v.normal.y > 0.1 and d < r * 1.35:
                lift = max(lift, h * (1 - smooth(r * 0.72, r * 1.2, d)))
        along = v.co.dot(s.fore)
        strap = smooth(0.004, 0.0065, along) * (1 - smooth(0.0245, 0.027, along))
        lift = max(lift, 0.0022 * strap)
        moves.append((v, v.normal * lift))
    for v, d in moves:
        v.co += d
    bm.normal_update()
    panels(bm, s, deform, pads[:4], ZONES)

    # Closed at the cuff, so nothing shows through it.
    edges = [e for e in bm.edges if e.is_boundary]
    res = bmesh.ops.extrude_edge_only(bm, edges=edges)
    ring = [e for e in res["geom"] if isinstance(e, bmesh.types.BMVert)]
    middle = sum((v.co for v in ring), Vector()) / len(ring)
    for v in ring:
        v.co = middle + (v.co - middle) * 0.72
    bmesh.ops.contextual_create(bm, geom=[e for e in res["geom"] if isinstance(e, bmesh.types.BMEdge)])
    for v in bm.verts:
        if not v[deform]:
            v[deform][INDEX["Forearm"]] = 1.0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("HandR")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("HandR", mesh)
    bpy.context.scene.collection.objects.link(obj)
    for b in BONES:
        obj.vertex_groups.new(name=b)
    # (Zones as materials, or thinning would forget them.)
    for z in range(len(ZONES)):
        mesh.materials.append(bpy.data.materials.get("zone%d" % z) or bpy.data.materials.new("zone%d" % z))
    triangles = sum(len(p.vertices) - 2 for p in mesh.polygons)
    if faces_budget and triangles > faces_budget:
        thin = obj.modifiers.new("thin", 'DECIMATE')
        thin.ratio = faces_budget / triangles
        thinned = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        obj.modifiers.clear()
        obj.data = thinned
        bpy.data.meshes.remove(mesh)
        mesh = thinned
        mesh.name = "HandR"
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.use_auto_smooth = True
    mesh.auto_smooth_angle = math.radians(62)
    obj["pivot"] = [0, 0, 0]
    return obj


def weights_of(obj):
    """Per vertex: (bone, second bone, the second's share)."""
    out = []
    for v in obj.data.vertices:
        ranked = sorted(((g.weight, g.group) for g in v.groups), reverse=True)
        if not ranked:
            out.append((0, 0, 0.0))
            continue
        w0, b0 = ranked[0]
        if len(ranked) > 1 and ranked[1][0] > 1e-3:
            w1, b1 = ranked[1]
            out.append((b0, b1, w1 / (w0 + w1)))
        else:
            out.append((b0, b0, 0.0))
    return out


def finish(obj, zones, out_dir, bake=True):
    """Lays out the glove's texture coordinates, and bakes HandsNormal.jpg and HandsShade.jpg into out_dir."""
    import textures
    textures.unwrap_together([obj], margin=0.006)
    if bake:
        # The shade between fingers would stay when they part: only the glove's own folds are baked.
        textures.bake_maps([obj], zones, "Hands", out_dir, size=2048)
    return obj


def thinned(obj, triangles):
    """A copy of the finished glove with about this many triangles, for hands seen from a few steps away. Its texture coordinates and weights come along."""
    far = bpy.data.objects.new(obj.name + " far", obj.data.copy())
    for group in obj.vertex_groups:
        far.vertex_groups.new(name=group.name)
    bpy.context.scene.collection.objects.link(far)
    m = far.modifiers.new("thin", "DECIMATE")
    m.ratio = triangles / sum(len(p.vertices) - 2 for p in obj.data.polygons)
    mesh = bpy.data.meshes.new_from_object(far.evaluated_get(bpy.context.evaluated_depsgraph_get()), preserve_all_data_layers=True, depsgraph=bpy.context.evaluated_depsgraph_get())
    far.modifiers.clear()
    far.data = mesh
    return far


def export(hands, path, left=False):
    """
    The hand as a skinned model file (RCM2, see recoil_models.export_skinned) on its own
    seventeen bones. hands: {name of the mesh: object}. left: its mirror image.
    """
    import struct
    s = shape()
    flip = -1.0 if left else 1.0
    out = bytearray(b"RCM2")
    out += struct.pack("<B", len(BONES))
    for b in BONES:
        name = b.encode("utf-8")
        out += struct.pack("<B", len(name)) + name + struct.pack("<b", INDEX[PARENT[b]] if PARENT[b] else -1)
        p = s.joint[b]
        out += struct.pack("<3f", p.x * flip, p.y, p.z)
    out += struct.pack("<H", len(hands))
    for title, obj in hands.items():
        mesh = obj.data
        weights = weights_of(obj)
        mesh.calc_normals_split()
        mesh.calc_loop_triangles()
        uvs = mesh.uv_layers.active.data
        vertices, lookup, by_zone = [], {}, {}
        for tri in mesh.loop_triangles:
            corner = []
            for loop_index in tri.loops:
                loop = mesh.loops[loop_index]
                i, n, uv = loop.vertex_index, loop.normal, uvs[loop_index].uv
                key = (i, round(n.x, 3), round(n.y, 3), round(n.z, 3), round(uv[0], 5), round(uv[1], 5))
                if key not in lookup:
                    lookup[key] = len(vertices)
                    co = mesh.vertices[i].co
                    vertices.append(struct.pack("<8f", co.x * flip, co.y, co.z, n.x * flip, n.y, n.z, uv[0], uv[1]) + struct.pack("<BBf", *weights[i]))
                corner.append(lookup[key])
            # Wound as the other model files are; a mirror turns every face over.
            a, b, c = corner
            by_zone.setdefault(tri.material_index, []).extend((a, b, c) if left else (a, c, b))
        assert len(vertices) < 65536
        name = title.encode("utf-8")
        out += struct.pack("<B", len(name)) + name + struct.pack("<3f", 0, 0, 0) + struct.pack("<B", 1) + struct.pack("<H", len(vertices))
        for v in vertices:
            out += v
        out += struct.pack("<B", len(by_zone))
        for zone in sorted(by_zone):
            out += struct.pack("<BI", zone, len(by_zone[zone])) + struct.pack("<%dH" % len(by_zone[zone]), *by_zone[zone])
        print("  %s: %d vertices, %d triangles" % (title, len(vertices), len(mesh.loop_triangles)))
    with open(path, "wb") as f:
        f.write(out)
    print("wrote %s: %d KB" % (path, len(out) // 1024))


# ---------------------------------------------------------------------------- posing

class Rig:
    """The glove as arrays, for posing it quickly: bones' joints and parents, vertices and weights."""

    def __init__(self, obj):
        s = shape()
        self.s = s
        mesh = obj.data
        self.verts = np.array([v.co[:] for v in mesh.vertices], dtype=np.float64)
        w = weights_of(obj)
        self.b0 = np.array([a for a, _, _ in w])
        self.b1 = np.array([b for _, b, _ in w])
        self.w1 = np.array([c for _, _, c in w], dtype=np.float64)
        self.tris = []
        mesh.calc_loop_triangles()
        self.tris = np.array([t.vertices[:] for t in mesh.loop_triangles])
        self.pivot = {b: np.array(s.joint[b][:]) for b in BONES}
        self.parent = [INDEX[PARENT[b]] if PARENT[b] else -1 for b in BONES]

    def bones(self, joints):
        """Each bone's 4x4 in the hand's frame. joints: {bone: 3x3 rotation}, absent for unturned."""
        out = [None] * len(BONES)
        for i, b in enumerate(BONES):
            p = self.parent[i]
            m = np.eye(4)
            if p >= 0:
                m[:3, 3] = self.pivot[b] - self.pivot[BONES[p]]
            r = joints.get(b)
            if r is not None:
                m[:3, :3] = r
            out[i] = m if p < 0 else out[p] @ m
        return np.array(out)

    def skin(self, bones, which=None):
        """Vertices posed, in the hand's frame."""
        sel = slice(None) if which is None else which
        v, b0, b1, w1 = self.verts[sel], self.b0[sel], self.b1[sel], self.w1[sel]
        rest = np.array([self.pivot[b] for b in BONES])
        def by(b):
            return np.einsum("nij,nj->ni", bones[b][:, :3, :3], v - rest[b]) + bones[b][:, :3, 3]
        a = by(b0)
        return a * (1 - w1)[:, None] + by(b1) * w1[:, None]


def rotation(axis, degrees):
    """A 3x3 rotation about an axis."""
    a = np.array(axis[:], dtype=np.float64)
    a /= np.linalg.norm(a)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + s * k + (1 - c) * (k @ k)


def joints(angles):
    """
    Joint rotations from a hand's angles, in degrees: {"Index": (spread, knuckle, middle, tip)},
    each finger's curl positive towards the palm and its spread positive towards the little
    finger; the thumb's are (across the palm, away from it, middle, tip).
    """
    s = shape()
    out = {}
    for f in FINGERS:
        a = angles.get(f)
        if a is None:
            continue
        b1, b2, b3 = f + "1", f + "2", f + "3"
        if f == "Thumb":
            # The base joint swings the thumb round the edge of the palm (about the hand's length) and out from its side.
            out[b1] = rotation((0.12, 0.15, 1.0), a[0]) @ rotation((0.1, 1.0, 0.0), a[1])
        else:
            out[b1] = rotation((0, 1, 0), a[0]) @ rotation(s.axis[b1], a[1])
        out[b2] = rotation(s.axis[b2], a[2])
        out[b3] = rotation(s.axis[b3], a[3])
    return out


if __name__ == "__main__":
    import recoil_models as R
    OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../game/Assets/_Project/Resources/Models"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    hand = finish(build(R.ZONES), R.ZONES, OUT, bake="--no-bake" not in sys.argv)
    pair = {"Hand": hand, "HandFar": thinned(hand, 3600)}
    export(pair, OUT + "/HandR.bytes")
    export(pair, OUT + "/HandL.bytes", left=True)
    print("forearm along %.3f %.3f %.3f" % shape().fore[:])
