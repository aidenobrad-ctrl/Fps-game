"""
The armor a soldier wears over the uniform and kit: four areas of the body (head, chest,
arms, legs), each with three layers that go on one over another. Shared/Loadouts/ArmorRules.cs
says what each layer does and when it unlocks; the names there match the pieces here.

  Head   1 combat helmet      2 ear and jaw guards   3 blast visor
  Chest  1 padded vest        2 strike plates        3 heavy plates
  Arms   1 arm padding        2 shoulder plates      3 arm guards
  Legs   1 leg padding        2 shin guards          3 thigh plates

What goes on the limbs is cut from the shape of the body itself (moulded()): a patch of it,
lifted clear of what is worn below and eased, so padding lies on the limb and a plate has the
curve of the shin or the shoulder it was moulded for, and both bend with it. The first layer
is soft armor: nylon panels with bound edges and rows of webbing. The plates over it are matt
polymer with a raised middle and rounded edges, held by straps. On the head and trunk pieces
are shells, a curved sheet wrapped round a line and fitted to what is worn there, or plate
bags. The team's armband on each upper arm is never covered.

Every layer is one skinned mesh in Resources/Models/Armor.bytes, and all twelve share one UV
layout with one normal and one shade map (ArmorNormal.jpg, ArmorShade.jpg).

recoil_models.py sets Part and ZONES here before calling build().
"""
import math
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

import outfit
from human import smoothstep

Part = None
ZONES = None
AREAS = ("Head", "Chest", "Arms", "Legs")
LAYERS = 3
UP = Vector((0, 1, 0))


# ---------------------------------------------------------------------------- what is worn already

class Worn:
    """What is on the soldier so far, to fit the next piece over: surfaces to measure, area by area."""

    def __init__(self, body, bone_index):
        self.body, self.bones = body, bone_index
        self.pieces = []
        self.faces = []                     # (points of a face, the bone that moves it most, the piece's name)
        self.trees = {}

    def add(self, objects):
        self.pieces += objects
        for obj in objects:
            weights = outfit.weights_of(obj)
            co = [v.co.copy() for v in obj.data.vertices]
            name = obj.name.split(".")[0]
            for p in obj.data.polygons:
                self.faces.append(([co[i] for i in p.vertices], weights[p.vertices[0]][0], name))
        self.trees.clear()

    def tree(self, bones, without=()):
        """The surface moved by some bones ("ShinR", ...), without the pieces named."""
        key = (tuple(bones), tuple(without))
        if key not in self.trees:
            wanted = {self.bones[b] for b in bones}
            points, faces = [], []
            for co, bone, name in self.faces:
                if bone in wanted and name not in without:
                    faces.append(list(range(len(points), len(points) + len(co))))
                    points += [tuple(p) for p in co]
            self.trees[key] = BVHTree.FromPolygons(points, faces)
        return self.trees[key]


# ---------------------------------------------------------------------------- shells

class Shell:
    """
    A curved sheet round an axis, fitted over a surface.

    A place on it is (angle, along): the angle in degrees round the axis from the way it
    faces, and the distance along the axis. Its radius there is a smooth curve just outside
    everything the tree holds within the patch, so plates are clean and moulded rather than
    following every fold under them. A straight shell does not curve along its axis.
    """

    def __init__(self, tree, origin, axis, facing, angles, along, clear=0.004, far=0.3, detail=2, least=0.0, straight=False, name=""):
        self.origin = Vector(origin)
        self.axis = Vector(axis).normalized()
        facing = Vector(facing)
        self.facing = (facing - self.axis * facing.dot(self.axis)).normalized()
        self.across = self.axis.cross(self.facing)
        self.a0, self.a1 = angles
        self.s0, self.s1 = along
        self.detail, self.straight = detail, straight
        A, S, R = [], [], []
        for a in np.linspace(self.a0, self.a1, 25):
            for s in np.linspace(self.s0, self.s1, 17):
                way = self.way(a)
                foot = self.origin + self.axis * s
                hit = tree.ray_cast(foot + way * far, -way, far)[0]
                if hit is not None:
                    A.append(a)
                    S.append(s)
                    R.append(max((hit - foot).dot(way), least))
        if len(R) < 20:
            raise ValueError("nothing under the shell " + name)
        X, R = self.terms(np.array(A), np.array(S)), np.array(R)
        # An upper envelope: least squares that minds being inside far more than being outside.
        w = np.ones(len(R))
        ridge = np.eye(X.shape[1]) * 1e-4
        for _ in range(12):
            c = np.linalg.solve(X.T @ (X * w[:, None]) + ridge, X.T @ (R * w))
            w = np.where(R > X @ c, 40.0, 1.0)
        gap = R - X @ c
        self.c = c
        self.lift = max(0.0, float(gap.max())) + clear
        if self.lift > clear + 0.012:
            print("SHELL %s stands off: lift %.4f, mean gap %.4f" % (name, self.lift, float((-gap).mean())))

    def terms(self, a, s):
        """Smooth functions over the patch (both ways running -1 to 1 over it) to fit the radius with."""
        u = (a - (self.a0 + self.a1) / 2) / ((self.a1 - self.a0) / 2)
        v = (s - (self.s0 + self.s1) / 2) / ((self.s1 - self.s0) / 2)
        out = [np.ones_like(u), u, u * u, v, u * v, u * u * v]
        if self.straight:
            return np.stack(out + ([u ** 3, u ** 4] if self.detail > 2 else []), axis=-1)
        out += [v * v, u * v * v]
        if self.detail > 2:
            out += [u ** 3, u ** 4, v ** 3, u * u * v * v, u ** 3 * v, u ** 4 * v]
        if self.detail > 3:
            out += [u ** 5, u ** 6]
        return np.stack(out, axis=-1)

    def way(self, a):
        t = math.radians(a)
        return self.facing * math.cos(t) + self.across * math.sin(t)

    def radius(self, a, s):
        return float((self.terms(np.array([a]), np.array([s])) @ self.c)[0]) + self.lift

    def at(self, a, s, out=0.0):
        return self.origin + self.axis * s + self.way(a) * (self.radius(a, s) + out)

    def normal(self, a, s):
        e, d = 0.5, 0.001
        n = (self.at(a + e, s) - self.at(a - e, s)).cross(self.at(a, s + d) - self.at(a, s - d)).normalized()
        return n if n.dot(self.way(a)) > 0 else -n

    def mount(self, part, a, s, build, out=0.0, turn=0.0):
        """Builds something about the origin (its back on z = 0, facing +z) and sets it on the shell."""
        before = set(part.bm.verts)
        build(part)
        new = [v for v in part.bm.verts if v not in before]
        n = self.normal(a, s)
        m = Matrix.Translation(self.at(a, s) + n * out) @ outfit.frame(n) @ Matrix.Rotation(math.radians(turn), 4, 'Z')
        bmesh.ops.transform(part.bm, matrix=m, verts=new)

    def sheet(self, part, zone, thick, angles=None, along=None, corner=0.3, taper=(1.0, 1.0), nu=16, nv=12, chamfer=0.0025,
              out=0.0, raised=None, dome=0.0, cut=None, backed=True):
        """
        Part of the shell as a solid sheet, `thick` deep, its corners rounded (corner: the
        share of its smaller half that is round), narrowed towards its ends by taper (at the
        low end of the axis, at the high end), its edge chamfered.

        raised(u, v): extra height on the outer face, u and v running -1 to 1 across and
        along; dome: how much
        thicker the middle is than the edge; cut(u): trims the ends, as a share of the length.
        """
        a0, a1 = angles or (self.a0, self.a1)
        s0, s1 = along or (self.s0, self.s1)
        am, ah, sm, sh = (a0 + a1) / 2, (a1 - a0) / 2, (s0 + s1) / 2, (s1 - s0) / 2
        size = math.radians(ah) * max(0.03, self.radius(am, sm))
        r = corner * min(size, sh)
        bm = part.bm

        def place(u, v, inset):
            """Where (u, v) in the square falls on the sheet, `inset` metres inside its outline: (angle, along)."""
            half_s = sh - inset
            end = cut(u) if cut else 0.0
            v2 = v * (1 - end * (v if v > 0 else 0))
            y = v2 * half_s
            t = (v + 1) / 2
            half = (size - inset) * (taper[0] + (taper[1] - taper[0]) * t)
            rr = max(1e-4, r - inset)
            over = abs(v * half_s) - (half_s - rr)
            if over > 0:
                half -= rr - math.sqrt(max(0.0, rr * rr - over * over))
            return am + ah * (u * half / size), sm + y

        def lines(n):
            """Rows closer together towards the edges, where the corners turn."""
            return [math.sin(math.pi / 2 * (2 * k / n - 1)) * 0.35 + (2 * k / n - 1) * 0.65 for k in range(n + 1)]

        us, vs = lines(nu), lines(nv)
        # Straps lie on what is under them: nobody sees their backs.
        backed = backed and zone != "dark"
        behind = bm.faces.layers.int.get("behind") or bm.faces.layers.int.new("behind")
        height_of = lambda u, v: out + thick + dome * (1 - u * u) * (1 - v * v) + (raised(u, v) if raised else 0.0)

        flat = Flat(bm)
        lay = lambda u, v, inset: (lambda a, s: (math.radians(a - am) * size / math.radians(ah), s - sm))(*place(u, v, inset))
        front, back = [], []
        for v in vs:
            fr, bk = [], []
            for u in us:
                a, s = place(u, v, chamfer)
                fr.append(bm.verts.new(self.at(a, s, height_of(u, v))))
                flat.put(fr[-1], *lay(u, v, chamfer))
                a, s = place(u, v, 0.0)
                bk.append(bm.verts.new(self.at(a, s, out)))
            front.append(fr)
            back.append(bk)
        faces = []
        for j in range(nv):
            for i in range(nu):
                faces.append(bm.faces.new((front[j][i], front[j][i + 1], front[j + 1][i + 1], front[j + 1][i])))
                if backed:
                    faces.append(bm.faces.new((back[j + 1][i], back[j + 1][i + 1], back[j][i + 1], back[j][i])))
                    faces[-1][behind] = 1
        ring = [(0, i) for i in range(nu + 1)] + [(j, nu) for j in range(1, nv + 1)] + \
               [(nv, i) for i in range(nu - 1, -1, -1)] + [(j, 0) for j in range(nv - 1, 0, -1)]
        loops = [[front[j][i] for j, i in ring]]
        # The chamfer: out to the outline, a little lower. Padding is rounder there than a plate.
        steps = 3 if zone == "trim" else 1
        for k in range(1, steps + 1):
            t = k / steps * math.pi / 2
            loop = []
            for j, i in ring:
                a, s = place(us[i], vs[j], chamfer * (1 - math.sin(t)))
                loop.append(bm.verts.new(self.at(a, s, height_of(us[i], vs[j]) - chamfer * (1 - math.cos(t)))))
                flat.beyond(loop[-1], lay(us[i], vs[j], chamfer), lay(us[i], vs[j], chamfer * (1 - math.sin(t))), chamfer * (1 - math.cos(t)) * 0.5)
            loops.append(loop)
        # The foot of the edge: its own ring of vertices, laid out past the outline (the back, if there is one, is a piece of its own).
        foot = [bm.verts.new(back[j][i].co) for j, i in ring]
        for v, (j, i) in zip(foot, ring):
            flat.beyond(v, lay(us[i], vs[j], chamfer), lay(us[i], vs[j], 0.0), max(0.002, thick - chamfer * 0.5))
        loops.append(foot)
        for la, lb in zip(loops, loops[1:]):
            for k in range(len(ring)):
                n = (k + 1) % len(ring)
                faces.append(bm.faces.new((la[k], lb[k], lb[n], la[n])))
        for f in faces:
            f.material_index = ZONES[zone]
        flat.mark(faces, behind)
        if not backed:
            bmesh.ops.delete(bm, geom=[v for row in back for v in row], context='VERTS')
        return self

    def plate(self, part, thick=0.006, panel=0.6, bolts=True, **how):
        """A hard plate: the sheet, a raised panel in the middle of it and a bolt near each corner."""
        self.sheet(part, "helmet", thick, **how)
        a0, a1 = how.get("angles") or (self.a0, self.a1)
        s0, s1 = how.get("along") or (self.s0, self.s1)
        am, ah, sm, sh = (a0 + a1) / 2, (a1 - a0) / 2, (s0 + s1) / 2, (s1 - s0) / 2
        out = how.get("out", 0.0) + thick
        raised = how.get("raised")
        dome = how.get("dome", 0.0)
        if panel > 0:
            inner = dict(how)
            inner.update(angles=(am - ah * panel, am + ah * panel), along=(sm - sh * panel, sm + sh * panel), out=how.get("out", 0.0) + thick - 0.002,
                         chamfer=0.002, dome=0.0, cut=None, backed=False)
            inner["raised"] = lambda u, v: dome * (1 - (u * panel) ** 2) * (1 - (v * panel) ** 2) + (raised(u * panel, v * panel) if raised else 0.0)
            self.sheet(part, "helmet", 0.0045, **inner)
        if bolts:
            taper = how.get("taper", (1.0, 1.0))
            for v in (-0.8, 0.8):
                k = taper[0] + (taper[1] - taper[0]) * (v + 1) / 2
                for u in (-0.8 * k, 0.8 * k):
                    lift = out + dome * (1 - u * u) * (1 - v * v) + (raised(u, v) if raised else 0.0)
                    self.mount(part, am + ah * u, sm + sh * v, bolt, out=lift)
        return self


class Flat:
    """
    Marks each vertex of a sheet with its place on the sheet laid out flat, in metres ("pu",
    "pv"), and each face with the sheet's number, so textures.unwrap_armor() lays it out as
    one piece: the face of the plate with its edges folded out round it.
    """
    count = 0

    def __init__(self, bm):
        Flat.count += 1
        self.number = Flat.count
        self.pu, self.pv = (bm.verts.layers.float.get(n) or bm.verts.layers.float.new(n) for n in ("pu", "pv"))
        self.sheet = bm.faces.layers.int.get("sheet") or bm.faces.layers.int.new("sheet")

    def put(self, vert, x, y):
        vert[self.pu], vert[self.pv] = x, y
        return vert

    def beyond(self, vert, inside, outside, extra):
        """A vertex of the edge: past the outline (which is at `outside`, seen from `inside`) by this much."""
        d = Vector((outside[0] - inside[0], outside[1] - inside[1]))
        d = d.normalized() * extra if d.length > 1e-9 else d
        return self.put(vert, outside[0] + d.x, outside[1] + d.y)

    def mark(self, faces, behind):
        for f in faces:
            if not f[behind]:
                f[self.sheet] = self.number


def bolt(part):
    part.cylinder((0, 0, -0.002), (0, 0, 0.0022), 0.0052, 0.0044, "metal", segments=10)
    part.cylinder((0, 0, 0.002), (0, 0, 0.0028), 0.0024, 0.0024, "dark", segments=6)


def buckle(part):
    part.box((0, 0, 0.004), (0.026, 0.02, 0.006), "dark", bevel=0.002)
    part.box((0, 0, 0.0078), (0.014, 0.012, 0.003), "metal", bevel=0.001)


def ribbon(part, points, normals, width, thick, zone):
    """A flat strap along a path, `width` across it, lying on what is under it."""
    bm = part.bm
    rows = []
    for k, (p, n) in enumerate(zip(points, normals)):
        ahead = (points[min(k + 1, len(points) - 1)] - points[max(k - 1, 0)]).normalized()
        side = ahead.cross(n).normalized() * (width / 2)
        up = side.cross(ahead).normalized()
        if up.dot(n) < 0:
            up = -up
        rows.append([bm.verts.new(p + side), bm.verts.new(p + side * 0.9 + up * thick), bm.verts.new(p - side * 0.9 + up * thick), bm.verts.new(p - side)])
    faces = []
    for a, b in zip(rows, rows[1:]):
        for m in range(4):
            n = (m + 1) % 4
            faces.append(bm.faces.new((a[m], a[n], b[n], b[m])))
    faces.append(bm.faces.new(list(reversed(rows[0]))))
    faces.append(bm.faces.new(rows[-1]))
    for f in faces:
        f.material_index = ZONES[zone]


def loft(part, rings, zone, closed=True):
    """Quads between rings of points; closed: the last ring joins the first (a tube round a tube)."""
    bm = part.bm
    made = [[bm.verts.new(p) for p in ring] for ring in rings]
    n = len(rings[0])
    pairs = list(zip(made, made[1:])) + ([(made[-1], made[0])] if closed else [])
    faces = []
    for a, b in pairs:
        for k in range(n):
            m = (k + 1) % n
            faces.append(bm.faces.new((a[k], a[m], b[m], b[k])))
    for f in faces:
        f.material_index = ZONES[zone]
    return made


# ---------------------------------------------------------------------------- moulded to the body

class Patch:
    """
    A place on each arm or leg, as if its skin were laid out flat: how far round it from the
    way it faces, and how far along it, both in metres. field() is how far inside its outline a
    point is, for outfit.garment(); at() is the point's place, each way running -1 to 1.
    """

    def __init__(self, body, limb, facing, half, along, radius, corner=0.02, taper=1.0):
        self.body, self.limb, self.facing, self.half, self.radius, self.corner, self.taper = body, limb, facing, half, radius, corner, taper
        self.s0, self.s1 = along
        self.share = body.arm if limb in ("upper", "fore") else body.leg

    def line(self, p):
        j = self.body.of(p)
        a, b = {"upper": ("shoulder", "elbow"), "fore": ("elbow", "wrist"), "thigh": ("hip", "knee"), "shin": ("knee", "ankle")}[self.limb]
        return j[a], (j[b] - j[a]).normalized(), 1 if p.x > 0 else -1

    def place(self, p):
        origin, axis, s = self.line(p)
        along = (p - origin).dot(axis)
        q = p - origin - axis * along
        face = Vector((s * self.facing[0], self.facing[1], self.facing[2]))
        face = (face - axis * face.dot(axis)).normalized()
        across = axis.cross(face) * s
        return math.atan2(q.dot(across), q.dot(face)) * self.radius, along

    def width(self, along):
        t = max(0.0, min(1.0, (along - self.s0) / (self.s1 - self.s0)))
        return self.half * (1 + (self.taper - 1) * t)

    def at(self, p):
        x, along = self.place(p)
        return x / self.width(along), (along - (self.s0 + self.s1) / 2) / ((self.s1 - self.s0) / 2)

    def inside(self, p):
        x, along = self.place(p)
        dx, dy = abs(x) - self.width(along) + self.corner, abs(along - (self.s0 + self.s1) / 2) - (self.s1 - self.s0) / 2 + self.corner
        return self.corner - math.hypot(max(dx, 0.0), max(dy, 0.0)) - min(max(dx, dy), 0.0)

    def field(self, i, inset=0.0):
        return min(self.inside(self.body.P[i]) - inset, (self.share[i] - 0.45) * 0.3)


def halves(objects, middle):
    """The surfaces of some pieces, the left side's and the right side's apart (one leg must not lift what is on the other), each with this much of the other."""
    out = []
    for s in (-1, 1):
        points, faces = [], []
        for obj in objects:
            co = [v.co for v in obj.data.vertices]
            for f in obj.data.polygons:
                if f.center.x * s > -middle:
                    faces.append(list(range(len(points), len(points) + len(f.vertices))))
                    points += [tuple(co[i]) for i in f.vertices]
        out.append(BVHTree.FromPolygons(points, faces))
    return out


def clear_of(bm, sides, gap, reach=0.05):
    """
    Lifts a sheet along its normals until it is `gap` clear of the surfaces under it, everywhere:
    the least each point needs, and between those points a smooth slope, so nothing under it
    shows through as a step or a crease.
    """
    bm.normal_update()
    verts = list(bm.verts)
    index = {v: k for k, v in enumerate(verts)}
    need = np.zeros(len(verts))
    for k, v in enumerate(verts):
        hit = sides[1 if v.co.x > 0 else 0].ray_cast(v.co + v.normal * reach, -v.normal, reach + gap)[0]
        if hit is not None:
            need[k] = max(0.0, (hit - v.co).dot(v.normal) + gap)
    pairs = np.array([(index[e.verts[0]], index[e.verts[1]]) for e in bm.edges])
    count = np.bincount(pairs.ravel(), minlength=len(verts)).astype(float)
    lift = need.copy()
    for _ in range(60):
        total = np.bincount(pairs[:, 0], lift[pairs[:, 1]], len(verts)) + np.bincount(pairs[:, 1], lift[pairs[:, 0]], len(verts))
        lift = np.maximum(need, total / count)
    for v, normal, up in zip(verts, [v.normal.copy() for v in verts], lift):
        v.co += normal * float(up)
    bm.normal_update()


def moulded(body, name, field, lift, zone, over, gap, edge=0.006, smooth=4, raised=None, finer=1, round_=0.004, middle=0.0):
    """
    A piece shaped by the body under it: where field(i) >= 0, `lift` off the skin and at least
    `gap` clear of everything in `over`, eased `smooth` times, its edge `edge` deep and rounded
    off. raised(p): extra height at a point, for a plate's raised middle.
    """
    obj = outfit.garment(body, name, field, lambda i: lift - round_ * smoothstep(0.014, 0.0, field(i)), zone, smooth=smooth, hem=0.0, gap=0.004)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    # (Slivers, where the outline ran close by a corner of the body, face any way they like.)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.0035)
    if finer > 0:
        bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=finer, use_grid_fill=True, smooth=0.0)
        inner = [v for v in bm.verts if not v.is_boundary]
        for _ in range(3 if smooth > 0 else 1):
            bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        # The outline too, along itself.
        for _ in range(3):
            rim = {}
            for v in bm.verts:
                if v.is_boundary:
                    near = [e.other_vert(v).co for e in v.link_edges if e.is_boundary]
                    if len(near) == 2:
                        rim[v] = v.co * 0.5 + (near[0] + near[1]) * 0.25
            for v, co in rim.items():
                v.co = co
    clear_of(bm, halves(over, middle), gap)
    if raised is not None:
        for v, d in [(v, v.normal * raised(v.co)) for v in bm.verts]:
            v.co += d
        bm.normal_update()
    for layer in ("hem", "seam"):
        old = bm.verts.layers.float.get(layer)
        if old is not None:
            bm.verts.layers.float.remove(old)
    outfit.distance_from_edges(bm)
    # The edge: rounded over and turned in.
    normals = {v: v.normal.copy() for v in bm.verts if v.is_boundary}
    outline = {}
    for v in normals:
        inward = Vector()
        for f in v.link_faces:
            inward += f.calc_center_median() - v.co
        outline[v] = -(inward - normals[v] * inward.dot(normals[v])).normalized() if inward.length > 1e-9 else Vector()
    ring, material = {v: v for v in normals}, ZONES[zone]
    for out, down in ((round_ * 0.5, round_ * 0.3), (0.0, edge)):
        res = bmesh.ops.extrude_edge_only(bm, edges=[e for e in bm.edges if e.is_boundary])["geom"]
        new = {}
        for v in (g for g in res if isinstance(g, bmesh.types.BMVert)):
            before = next(e.other_vert(v) for e in v.link_edges if e.other_vert(v) in ring)
            first = ring[before]
            v.co = v.co + outline[first] * out - normals[first] * down
            new[v] = first
        for f in (g for g in res if isinstance(g, bmesh.types.BMFace)):
            f.material_index = material
        ring = new
    bpy.data.objects.remove(obj)
    return outfit.to_object(bm, name, angle=60)


def middle(patch, height, u=0.62, v=0.72, soft=0.16):
    """A plate's raised middle, for moulded(): `height` over this share of it."""
    def raised(p):
        a, b = patch.at(p)
        return height * smoothstep(u + soft, u - soft, abs(a)) * smoothstep(v + soft, v - soft, abs(b))
    return raised


def wrapped(name, lines, under, zone, width, thick, far):
    """
    Webbing or straps lying on what is worn: flat bands round a line through the body, one for
    each of `lines`: (a point on the line, its way, the way the middle of the band faces, how far
    round the band goes each way in degrees, or 180 for all the way). It moves with what is
    under it.
    """
    trees = [BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()) for o in under]
    bm = bmesh.new()
    behind_ = bm.faces.layers.int.new("behind")
    hem = bm.verts.layers.float.new("hem")
    section = [(-0.5, -0.003), (-0.5, thick * 0.6), (-0.46, thick), (-0.25, thick), (0.0, thick), (0.25, thick), (0.46, thick), (0.5, thick * 0.6), (0.5, -0.003)]
    for origin, axis, facing, reach in lines:
        axis = axis.normalized()
        facing = (facing - axis * facing.dot(axis)).normalized()
        across = axis.cross(facing)
        closed = reach >= 180
        turns = 56 if closed else max(8, int(reach / 4) * 2)
        ways = [math.radians(-reach + 2 * reach * k / turns) for k in range(turns if closed else turns + 1)]
        ways = [facing * math.cos(a) + across * math.sin(a) for a in ways]
        rings = []
        for side in (-0.5, -0.25, 0.0, 0.25, 0.5):
            foot = origin + axis * (width * side)
            need = []
            for way in ways:
                hits = [t.ray_cast(foot + way * 0.012, way, far)[0] for t in trees]
                need.append(max([(h - foot).dot(way) for h in hits if h is not None] or [0.0]))
            rings.append(need)
        need = np.max(np.array(rings), axis=0)
        # Pulled tight: it bridges hollows, and does not follow every fold.
        r = need.copy()
        for _ in range(12):
            ahead, behind = np.roll(r, -1), np.roll(r, 1)
            if not closed:
                ahead[-1], behind[0] = r[-1], r[0]
            r = np.maximum(need, (ahead + behind) / 2)
        # Laid out flat for its texture, which starts and ends at the back.
        flat, rows, faces, run = Flat(bm), [], [], 0.0
        order = list(range(len(ways))) + ([0] if closed else [])
        for n, k in enumerate(order):
            way, foot = ways[k], origin + ways[k] * float(r[k])
            if n > 0:
                run += (foot - origin - ways[order[n - 1]] * float(r[order[n - 1]])).length
            row = []
            for a, out in section:
                v = bm.verts.new(foot + axis * (width * a) + way * out)
                v[hem] = (0.5 - abs(a)) * width
                row.append(flat.put(v, run, width * a + (0.0 if out > 0 else math.copysign(0.004, a))))
            rows.append(row)
        for a, b in zip(rows, rows[1:]):
            for m in range(len(section) - 1):
                faces.append(bm.faces.new((a[m], b[m], b[m + 1], a[m + 1])))
        middle_ = faces[len(section) // 2 - 1]
        middle_.normal_update()
        if middle_.normal.dot(ways[0]) < 0:
            for f in faces:
                f.normal_flip()
        for f in faces:
            f.material_index = ZONES[zone]
        flat.mark(faces, behind_)
    # Each point is moved by the bones that move what is next to it.
    worn_ = [(v.co, w) for o in under for v, w in zip(o.data.vertices, outfit.weights_of(o))]
    tree = KDTree(len(worn_))
    for k, (co, _) in enumerate(worn_):
        tree.insert(co, k)
    tree.balance()

    def like(co):
        b0, b1, share = worn_[tree.find(co)[1]][1]
        return {b0: 1.0} if b0 == b1 else {b0: 1 - share, b1: share}
    return outfit.set_weights(outfit.to_object(bm, name, angle=50), like)


def on_limbs(patches, at, reach=180):
    """The lines for wrapped() round both arms or legs, at these distances along the limb. reach: how far round, or None for just inside the patch's edges."""
    lines = []
    for patch in patches:
        for side in (-1, 1):
            origin, axis, _ = patch.line(Vector((side, 0, 0)))
            facing = Vector((side * patch.facing[0], patch.facing[1], patch.facing[2]))
            for s in at:
                lines.append((origin + axis * s, axis, facing, reach or math.degrees((patch.width(s) - 0.014) / patch.radius)))
    return lines


# ---------------------------------------------------------------------------- the head

def helmet_shape(worn):
    """The combat helmet's dome: an egg over the skull and short hair. Returns (centre, half sizes)."""
    points = [p for co, bone, name in worn.faces if name in ("Head", "ReferenceHair") for p in co if p.y > 1.655]
    centre = Vector((0.0, 1.648, (max(p.z for p in points) + min(p.z for p in points)) / 2 - 0.002))
    half = Vector((max(abs(p.x) for p in points), max(p.y for p in points) - centre.y, max(abs(p.z - centre.z) for p in points)))
    # Just big enough for everything to be inside.
    grow = max(math.sqrt((p.x / half.x) ** 2 + ((p.y - centre.y) / half.y) ** 2 + ((p.z - centre.z) / half.z) ** 2) for p in points)
    return centre, half * grow + Vector((0.007, 0.007, 0.007))


def rim_height(turn):
    """How high the helmet's edge is, round the head (0 at the brow, pi behind): over the brows, up over the ears, down to the nape."""
    c = math.cos(turn)
    ears = math.exp(-((abs(math.sin(turn)) - 1.0) / 0.22) ** 2)
    if c > 0:
        return 1.674 + 0.004 * c - 0.004 * ears
    return 1.670 - 0.052 * smoothstep(0.05, 0.95, -c)


def combat_helmet(worn):
    part = Part("CombatHelmet")
    centre, half = helmet_shape(worn)
    turns, steps = 64, 14

    def point(turn, lift, out):
        """lift: 0 at the rim, 1 at the crown."""
        way = Vector((math.sin(turn) * half.x, 0.0, math.cos(turn) * half.z))
        low = math.asin(max(-0.95, min(0.95, (rim_height(turn) - centre.y) / half.y)))
        t = low + (math.pi / 2 - low) * lift
        # Flat on top and a little square across, as a ballistic helmet is; flared at the rim.
        flare = 0.006 * smoothstep(0.16, 0.0, lift)
        p = centre + way * (math.cos(t) ** 0.94 if math.cos(t) > 0 else 0.0) + UP * (half.y * math.sin(t))
        n = Vector((way.x / half.x ** 2, 0.0, way.z / half.z ** 2)) * max(0.0, math.cos(t)) + UP * (math.sin(t) / half.y)
        n.normalize()
        flat = Vector((n.x, 0.0, n.z))
        return p + n * out + (flat.normalized() * flare if flat.length > 1e-6 else Vector()), n

    turn_of = lambda k: 2 * math.pi * k / turns
    thick = 0.008
    lifts = [(k / steps) ** 1.15 * 0.985 for k in range(steps + 1)]
    outer = [[point(turn_of(k), l, thick)[0] for k in range(turns)] for l in lifts]
    inner = [[point(turn_of(k), l, 0.0)[0] for k in range(turns)] for l in lifts]
    # The rolled edge between them.
    edge = [[point(turn_of(k), 0.0, thick * 0.5)[0] - UP * 0.0035 for k in range(turns)]]
    rings = list(reversed(inner)) + edge + outer
    made = loft(part, rings, "helmet", closed=False)
    for ring, flip in ((made[0], True), (made[-1], False)):
        f = part.bm.faces.new(ring if not flip else list(reversed(ring)))
        f.material_index = ZONES["helmet"]

    # Raised ribs front to back, a shroud for night vision on the brow, rails over the ears,
    # and patches for a battery and a strobe behind.
    def on(turn, lift, build, out=0.0):
        p, n = point(turn, lift, thick + out)
        before = set(part.bm.verts)
        build(part)
        new = [v for v in part.bm.verts if v not in before]
        bmesh.ops.transform(part.bm, matrix=Matrix.Translation(p) @ outfit.frame(n), verts=new)

    on(0.0, 0.3, lambda p: (p.box((0, 0, 0.002), (0.046, 0.052, 0.007), "dark", bevel=0.002), p.box((0, 0.004, 0.006), (0.022, 0.026, 0.003), "metal", bevel=0.001),
                               p.box((0, -0.017, 0.006), (0.034, 0.006, 0.003), "metal", bevel=0.001)))
    on(math.pi, 0.36, lambda p: p.box((0, 0, 0.004), (0.072, 0.034, 0.012), "dark", bevel=0.003))
    for s in (1, -1):
        for k in range(5):
            turn = s * math.radians(62 + k * 14)
            on(turn, 0.17, lambda p: p.box((0, 0, 0.003), (0.027, 0.018, 0.009), "dark", bevel=0.0025))
        on(s * math.radians(90), 0.17, lambda p: p.box((0, 0, 0.008), (0.05, 0.007, 0.004), "metal", bevel=0.001))
        for turn, lift in ((32, 0.1), (140, 0.12)):
            on(s * math.radians(turn), lift, bolt)
        # The ribs, over the crown each side of the middle.
        path, normals = [], []
        for k in range(15):
            t = k / 14
            turn = 0.0 if t < 0.5 else math.pi
            lift = 0.52 + 0.46 * (t * 2 if t < 0.5 else 2 - t * 2)
            p, n = point(turn, lift, thick - 0.001)
            path.append(p + Vector((s * 0.026, -0.0015, 0)))
            normals.append(n)
        ribbon(part, path, normals, 0.013, 0.004, "helmet")
    # The chin strap: from each side of the helmet, down in front of the ear and under the chin.
    tree = worn.tree(["Head"], without=("ReferenceHair",))
    path, normals = [], []
    for k in range(33):
        t = math.radians(-112 + 224 * k / 32)
        way = Vector((math.sin(t), -math.cos(t), 0.42 * math.cos(t) - 0.1 * abs(math.sin(t)))).normalized()
        foot = Vector((0.0, 1.605, 0.042))
        hit = tree.ray_cast(foot + way * 0.13, -way, 0.13)[0]
        if hit is not None:
            path.append(hit + way * 0.0025)
            normals.append(way)
    for _ in range(4):
        path = [path[0]] + [(a + b * 2 + c) / 4 for a, b, c in zip(path, path[1:], path[2:])] + [path[-1]]
    ribbon(part, path, normals, 0.016, 0.003, "dark")
    return part, (centre, half, point)


def jaw_guards(worn, dome):
    """Padded cups over the ears, hung from the helmet, and a hard guard round the jaw."""
    part = Part("JawGuards")
    skin = worn.tree(["Head"], without=("ReferenceHair", "CombatHelmet"))
    for s in (1, -1):
        ear = max((p for co, _, name in worn.faces if name == "Head" for p in co if 1.60 < p.y < 1.66), key=lambda p: p.x * s)
        c = Vector((ear.x, 1.632, ear.z + 0.008))
        out = Vector((s, 0, 0))
        part.cylinder(c - out * 0.004, c + out * 0.014, 0.036, 0.034, "dark", segments=28, bevel=0.004)
        part.cylinder(c + out * 0.013, c + out * 0.026, 0.033, 0.026, "helmet", segments=28, bevel=0.004)
        part.cylinder(c + out * 0.025, c + out * 0.028, 0.015, 0.013, "metal", segments=20, bevel=0.001)
        part.box(c + out * 0.018 + UP * 0.034, (0.008, 0.036, 0.02), "dark", bevel=0.003)
    # The jaw guard: from cup to cup round the chin, below the nose.
    jaw = Shell(skin, (0, 1.565, 0.03), UP, (0, 0, 1), (-88, 88), (-0.032, 0.026), clear=0.011, far=0.2, detail=4, name="jaw")
    low_in_front = lambda u: 0.52 * math.exp(-(u / 0.42) ** 4)
    jaw.sheet(part, "helmet", 0.006, corner=0.5, nu=40, nv=10, cut=low_in_front, raised=lambda u, v: 0.004 * smoothstep(0.35, 0.2, abs(u)))
    for u in (-46, -34, 34, 46):
        jaw.mount(part, u, -0.004, lambda p: p.box((0, 0, 0.001), (0.006, 0.03, 0.004), "dark", bevel=0.001), out=0.006, turn=12 if u > 0 else -12)
    jaw.mount(part, 0, -0.021, lambda p: p.box((0, 0, 0.002), (0.03, 0.012, 0.004), "dark", bevel=0.001), out=0.0095)
    for u in (-74, 74):
        jaw.mount(part, u, 0.0, bolt, out=0.006)
    return part


def blast_visor(worn, dome):
    """A dark, curved face shield in a slim frame, on two arms from the helmet."""
    part = Part("BlastVisor")
    centre, half, point = dome
    tree = worn.tree(["Head"])
    visor = Shell(tree, (0, 1.63, 0.02), UP, (0, 0, 1), (-72, 72), (-0.056, 0.054), clear=0.003, far=0.25, detail=3, name="visor")
    visor.sheet(part, "visor", 0.004, angles=(-62, 62), along=(-0.054, 0.05), corner=0.55, taper=(0.86, 1.0), nu=40, nv=14, chamfer=0.0015)
    # The brow of the frame, and a thin edge along the bottom.
    visor.sheet(part, "helmet", 0.009, along=(0.040, 0.056), angles=(-66, 66), corner=0.7, nu=36, nv=4, chamfer=0.003)
    for s in (1, -1):
        # An arm back to a pivot on the helmet's rail, above the ear.
        front, n0 = visor.at(s * 62, 0.047, 0.006), visor.normal(s * 62, 0.047)
        pivot, n1 = point(s * math.radians(88), 0.17, 0.02)
        path = [front.lerp(pivot, k / 8) + n1 * 0.006 * math.sin(math.pi * k / 8) for k in range(9)]
        ribbon(part, path, [n0.lerp(n1, k / 8) for k in range(9)], 0.013, 0.0045, "helmet")
        part.cylinder(pivot - n1 * 0.008, pivot + n1 * 0.006, 0.012, 0.011, "dark", segments=20, bevel=0.0015)
    return part


# ---------------------------------------------------------------------------- the chest

def padded_vest(worn):
    """Soft armor: a nylon vest under the carrier, a panel with rows of webbing on each side, and a low collar round the neck."""
    body = worn.body
    P, S = body.P, body
    shirt = next(o for o in worn.uniform if o.name.startswith("Shirt"))

    def field(i):
        p = P[i]
        # To the point of each shoulder, open round the neck.
        neck = outfit.neck_radius(p) - 0.083 if p.y > 1.4 else 1.0
        # The armholes: straight across the top of each shoulder, and round the arm below that.
        j, s = body.of(p), 1 if p.x > 0 else -1
        seam, arm, high = -(p - j["shoulder"]).dot(Vector((s, 0.4, 0.0)).normalized()), (0.2 - S.arm[i]) * 0.2, smoothstep(1.27, 1.33, p.y)
        return min(p.y - 1.002, neck, seam * high + arm * (1 - high), 1.5 - p.y)

    vest = outfit.garment(body, "PaddedVest", field, lambda i: 0.014, "trim", smooth=5, hem=0.008, gap=0.011, over=[shirt], over_gap=0.0045)

    part = Part("VestPads")
    trunk = worn.tree(["Torso", "Pelvis"], without=("Carrier",))
    for s in (1, -1):
        side = Shell(trunk, (0, 1.17, 0.012), UP, (s, 0, 0.05), (-40, 40), (-0.088, 0.098), clear=0.022, far=0.35, name="side")
        side.sheet(part, "trim", 0.013, corner=0.22, nu=22, nv=18, chamfer=0.005, backed=False)
        for k in range(4):
            y = -0.058 + k * 0.042
            side.sheet(part, "dark" if k == 3 else "trim", 0.0155, angles=(-37, 37), along=(y - 0.0125, y + 0.0125), corner=0.1, nu=20, nv=2, chamfer=0.0012, backed=False)
        side.mount(part, -s * 30, 0.068, buckle, out=0.0155)
    collar(part, worn, 0.012, 0.040, 0.022, "trim", 0.0, 30)
    return [vest, outfit.rigid(part.to_object(), worn.bones["Torso"])]


def collar(part, worn, thick, rise_back, rise_front, zone, out, opening):
    """A collar standing round the neck from the shoulders: higher behind than in front, open at the throat."""
    tree = worn.tree(["Torso"], without=("Carrier", "VestPads"))
    turns, open_ = 56, math.radians(opening)
    ways = [open_ + (2 * math.pi - 2 * open_) * k / turns for k in range(turns + 1)]
    radius = lambda t: 0.092 + 0.012 * abs(math.sin(t)) - 0.004 * math.cos(t) + out
    stand = []
    for t in ways:
        foot = Vector((math.sin(t), 0.0, math.cos(t))) * radius(t) + Vector((0.0, 1.6, 0.012))
        hit = tree.ray_cast(foot, -UP, 0.4)[0]
        stand.append(hit.y if hit is not None else 1.42)
    # The ground it stands on, as a smooth line round the neck.
    X = np.stack([np.ones(len(ways)), np.cos(ways), np.cos(2 * np.array(ways))], axis=-1)
    low = X @ np.linalg.lstsq(X, np.maximum(stand, 1.415), rcond=None)[0]
    rings = []
    for k, t in enumerate(ways):
        way = Vector((math.sin(t), 0.0, math.cos(t)))
        behind = smoothstep(0.7, -0.8, way.z)
        foot = Vector((0.0, 0.0, 0.012)) + way * radius(t)
        y = float(low[k])
        rise = rise_front + (rise_back - rise_front) * behind
        rise *= 0.3 + 0.7 * smoothstep(0.0, 0.16, min(k, turns - k) / turns)
        # Slimmer towards the open ends.
        slim = smoothstep(0.0, 0.05, min(k, turns - k) / turns) * 0.6 + 0.4
        section = []
        for m in range(14):
            q = 2 * math.pi * m / 14
            cx, cy = math.cos(q), math.sin(q)
            across = thick / 2 * math.copysign(abs(cx) ** 0.6, cx) * slim
            up = (rise + 0.016) / 2 * math.copysign(abs(cy) ** 0.5, cy) * (0.75 + 0.25 * slim)
            lean = 0.1 * up
            section.append(foot + way * (across + lean) + UP * (y + (rise - 0.016) / 2 + up))
        rings.append(section)
    # Eased round the neck.
    for _ in range(4):
        rings = [rings[0]] + [[(a[m] + b[m] * 2 + c[m]) / 4 for m in range(14)] for a, b, c in zip(rings, rings[1:], rings[2:])] + [rings[-1]]
    made = loft(part, rings, zone, closed=False)
    for ring, flip in ((made[0], True), (made[-1], False)):
        f = part.bm.faces.new(list(reversed(ring)) if flip else ring)
        f.material_index = ZONES[zone]


def slab(part, plate, zone, chamfer=0.004, nu=18, nv=18, raised=None, backed=True):
    """A plate bag's shape (outfit.Plate) as a hard plate: flat faced, its edge chamfered."""
    bm = part.bm
    s = plate.sign
    grid = lambda inset, out: [[Vector((x, y, s * (plate.depth(x, y) + out + (raised(x, y) if raised and out >= 0 else 0.0))))
                                for x, y in [(-(plate.half(yy) - inset) + 2 * (plate.half(yy) - inset) * i / nu, yy * (1 - 2 * inset / (plate.top - plate.bottom)) + plate.mid * 2 * inset / (plate.top - plate.bottom))
                                             for i in range(nu + 1)]]
                               for yy in [plate.bottom + (plate.top - plate.bottom) * (0.5 - 0.5 * math.cos(math.pi * j / nv)) * 0.5
                                          + (plate.top - plate.bottom) * j / nv * 0.5 for j in range(nv + 1)]]
    behind = bm.faces.layers.int.get("behind") or bm.faces.layers.int.new("behind")
    flat = Flat(bm)
    front = [[flat.put(bm.verts.new(p), p.x, p.y) for p in row] for row in grid(chamfer, 0.0)]
    rim = [[p for p in row] for row in grid(0.0, -chamfer)]
    back = [[bm.verts.new(p) for p in row] for row in grid(0.0, -plate.thickness)]
    faces = []
    for j in range(nv):
        for i in range(nu):
            faces.append(bm.faces.new((front[j][i], front[j][i + 1], front[j + 1][i + 1], front[j + 1][i])))
            if backed:
                faces.append(bm.faces.new((back[j + 1][i], back[j + 1][i + 1], back[j][i + 1], back[j][i])))
                faces[-1][behind] = 1
    ring = [(0, i) for i in range(nu + 1)] + [(j, nu) for j in range(1, nv + 1)] + [(nv, i) for i in range(nu - 1, -1, -1)] + [(j, 0) for j in range(nv - 1, 0, -1)]
    edge, foot = [bm.verts.new(rim[j][i]) for j, i in ring], [bm.verts.new(back[j][i].co) for j, i in ring]
    for (j, i), e, f in zip(ring, edge, foot):
        inside, outside = front[j][i].co.xy, rim[j][i].xy
        flat.beyond(e, inside, outside, chamfer * 0.5)
        flat.beyond(f, inside, outside, plate.thickness)
    loops = [[front[j][i] for j, i in ring], edge, foot]
    for la, lb in zip(loops, loops[1:]):
        for k in range(len(ring)):
            n = (k + 1) % len(ring)
            faces.append(bm.faces.new((la[k], lb[k], lb[n], la[n])))
    for f in faces:
        f.material_index = ZONES[zone]
    flat.mark(faces, behind)
    if not backed:
        bmesh.ops.delete(bm, geom=[v for row in back for v in row], context='VERTS')


def outline(plate, x, y):
    """How far inside a plate's outline a place on it is, in metres (roughly: the nearest of its four sides)."""
    return min(plate.half(y) - abs(x), plate.top - y, y - plate.bottom)


def strike_plates(worn, keep):
    """Hard plates over the carrier: one across the upper chest, one down the whole back. Moulded polymer, their middles a step prouder than their edges."""
    body = worn.body
    part = Part("StrikePlates")
    # (Fitted to the carrier's own bags: the flat pouch on the chest ends up inside the plate.)
    front_bag = outfit.Plate(body, True, 1.112, 1.432, 0.282)
    front = outfit.Plate(body, True, 1.262, 1.450, 0.264, cut=0.066, corner=0.034, thickness=0.036, clear=0.0)
    front.tilt, front.curve = front_bag.tilt, front_bag.curve + 0.35
    front.depth0 = front_bag.depth(0.0, front.mid) + 0.038
    step = lambda plate, inset, height: (lambda x, y: height * smoothstep(inset - 0.006, inset + 0.006, outline(plate, x, y)))
    slab(part, front, "helmet", chamfer=0.007, nu=30, nv=26, raised=step(front, 0.026, 0.004))
    back_bag = outfit.Plate(body, False, 1.13, 1.455, 0.29)
    back = outfit.Plate(body, False, 1.14, 1.458, 0.276, cut=0.066, corner=0.04, thickness=0.02, clear=0.0)
    back.tilt, back.curve = back_bag.tilt, back_bag.curve + 0.3
    back.depth0 = back_bag.depth(0.0, back.mid) + 0.027
    slab(part, back, "helmet", chamfer=0.007, nu=30, nv=34, raised=step(back, 0.028, 0.004))
    # The team's colour on the chest, where the plate hides the carrier's patch; a dark name tape beside it.
    front.mount(part, 0.05, 1.352, lambda p: p.box((0, 0, 0.001), (0.062, 0.034, 0.003), "team", bevel=0.001), out=0.004)
    front.mount(part, -0.05, 1.352, lambda p: p.box((0, 0, 0.001), (0.062, 0.02, 0.0025), "dark", bevel=0.001), out=0.004)
    keep["front"], keep["back"] = front, back
    return [outfit.rigid(part.to_object(), worn.bones["Torso"])]


def heavy_plates(worn, keep):
    """The rest: a thicker plate with a soft ridge on the chest, one down the spine, a hard collar and pads on the shoulder straps; and soft armor round the waist and below the belt."""
    body = worn.body
    part = Part("HeavyPlates")
    front, back = keep["front"], keep["back"]

    second = outfit.Plate(body, True, 1.276, 1.444, 0.246, cut=0.062, corner=0.03, thickness=0.014, clear=0.0)
    second.tilt, second.curve = front.tilt, front.curve
    second.depth0 = front.depth(0.0, second.mid) + 0.017
    slab(part, second, "helmet", chamfer=0.006, nu=34, nv=24, backed=False,
         raised=lambda x, y: 0.007 * math.exp(-(x / 0.05) ** 2) + 0.003 * smoothstep(0.018, 0.03, outline(second, x, y)))
    second.mount(part, 0.064, 1.355, lambda p: p.box((0, 0, 0.001), (0.05, 0.03, 0.003), "team", bevel=0.001), out=0.005)

    # Down the spine: one long plate, stepped where it would bend.
    spine = outfit.Plate(body, False, 1.165, 1.435, 0.13, cut=0.03, corner=0.028, thickness=0.014, clear=0.0)
    spine.tilt, spine.curve = back.tilt, back.curve + 1.6
    spine.depth0 = back.depth(0.0, spine.mid) + 0.019
    lames = lambda x, y: 0.0045 * (1 - ((y - 1.165) / 0.054) % 1.0) * smoothstep(0.004, 0.016, outline(spine, x, y))
    slab(part, spine, "helmet", chamfer=0.005, nu=16, nv=50, backed=False, raised=lames)

    # A hard collar outside the padded one, open well round to the sides.
    collar(part, worn, 0.007, 0.046, 0.024, "helmet", 0.0125, 72)

    # Padding along the shoulder straps.
    tree = worn.tree(["Torso"], without=("PaddedVest", "VestPads"))
    for s in (1, -1):
        strap = Shell(tree, (s * 0.094, 1.36, -0.005), Vector((1, 0, 0)), UP, (8, 56), (-0.029, 0.029), clear=0.002, far=0.25, detail=3, name="strap")
        strap.sheet(part, "trim", 0.011, corner=0.4, nu=14, nv=8, chamfer=0.005, backed=False)

    # Soft armor round the waist, between the pouches and the belt, with rows of webbing.
    P = body.P
    under = named(worn, "PaddedVest", "Shirt")
    waist = lambda i: min(P[i].y - 1.013, 1.096 - P[i].y, 0.3 - body.arm[i])
    band_ = moulded(body, "WaistGuard", waist, 0.02, "trim", under, 0.006, edge=0.009, smooth=5, middle=0.05)
    rows = wrapped("WaistRows", [(Vector((0, y, 0.012)), UP, Vector((0, 0, 1)), 180) for y in (1.036, 1.073)], [band_], "trim", 0.025, 0.0024, 0.3)

    # And a flap below the belt, in front.
    apron = Part("GroinFlap")
    hips = worn.tree(["Pelvis", "ThighL", "ThighR"], without=("BeltKit", "LegPads", "LegStraps", "LegRows", "ThighPlates", "ThighStraps"))
    flap = Shell(hips, (0, 0.89, 0.012), UP, (0, 0, 1), (-34, 34), (-0.095, 0.066), clear=0.006, far=0.35, name="flap")
    flap.sheet(apron, "trim", 0.013, corner=0.42, taper=(0.72, 1.0), nu=20, nv=18, chamfer=0.005, backed=False)
    for k, wide in enumerate((25, 27, 29)):
        y = -0.03 + k * 0.034
        flap.sheet(apron, "trim", 0.0155, angles=(-wide, wide), along=(y - 0.0115, y + 0.0115), corner=0.1, nu=14, nv=2, chamfer=0.0012, backed=False)
    pelvis, thighs = worn.bones["Pelvis"], (worn.bones["ThighL"], worn.bones["ThighR"])

    def hung(co):
        # Its lower end is pushed out by whichever leg comes forward.
        loose = 0.55 * smoothstep(0.93, 0.80, co.y)
        right = smoothstep(-0.05, 0.05, co.x)
        return {pelvis: 1 - loose, thighs[0]: loose * (1 - right), thighs[1]: loose * right}
    flap = outfit.set_weights(apron.to_object(), hung)
    return [outfit.rigid(part.to_object(), worn.bones["Torso"]), band_, rows, flap]


# ---------------------------------------------------------------------------- arms and legs

def named(worn, *names):
    """The pieces worn so far with these names, to fit something over."""
    return [o for o in worn.pieces if o.name.split(".")[0] in names]


def shoulder(body, low, inner, reach, inset=0.0):
    """The point of each shoulder: down to a height, in to a distance from the middle, and no further than `reach` from the joint."""
    P = body.P

    def field(i):
        p = P[i]
        j = body.of(p)
        d = p - j["shoulder"] - Vector((0.018 if p.x > 0 else -0.018, 0.012, -0.002))
        # Cut away towards the armpit, in front and behind.
        return min(p.y - low, abs(p.x) - inner - 0.75 * max(0.0, low + 0.07 - p.y), reach - math.sqrt(d.x ** 2 + (d.y * 0.8) ** 2 + (d.z * 0.92) ** 2)) - inset
    return field


def arm_padding(worn):
    body, shirt = worn.body, named(worn, "Shirt", "ElbowPads", "PaddedVest")
    upper = Patch(body, "upper", (1, 0, -0.2), 0.092, (0.143, 0.212), 0.05, corner=0.016)
    fore = Patch(body, "fore", (1, 0, -0.4), 0.088, (0.066, 0.178), 0.042, corner=0.018, taper=0.9)
    top = shoulder(body, 1.354, 0.150, 0.098)
    pads = moulded(body, "ArmPads", lambda i: max(top(i), upper.field(i), fore.field(i)), 0.012, "trim", shirt, 0.006, edge=0.008, smooth=3)
    rows = wrapped("ArmRows", on_limbs([fore], (0.094, 0.122, 0.150), None), [pads], "trim", 0.019, 0.0022, 0.09)
    ties = wrapped("ArmStraps", on_limbs([upper], (0.178,)), [pads, shirt[0]], "dark", 0.018, 0.0022, 0.09)
    return [pads, rows, ties]


def shoulder_plates(worn):
    # One moulded cap on each shoulder, with a lip along its lower edge.
    body = worn.body
    cap = shoulder(body, 1.361, 0.158, 0.088)
    lip = lambda p: 0.0035 * smoothstep(1.378, 1.370, p.y) + 0.003 * smoothstep(0.066, 0.05, (p - body.of(p)["shoulder"] - Vector((0.02 if p.x > 0 else -0.02, 0.03, 0))).length)
    return [moulded(body, "ShoulderPlates", cap, 0.022, "helmet", named(worn, "ArmPads", "Shirt", "PaddedVest"), 0.004, edge=0.006, smooth=5, raised=lip)]


def arm_guards(worn):
    body, under = worn.body, named(worn, "Shirt", "ElbowPads", "ArmPads", "ArmRows")
    fore = Patch(body, "fore", (1, 0, -0.5), 0.062, (0.060, 0.182), 0.046, corner=0.022, taper=0.86)
    upper = Patch(body, "upper", (1, 0, -0.25), 0.05, (0.134, 0.198), 0.055, corner=0.018)
    ridge = middle(fore, 0.0045, 0.42, 0.78, 0.12)
    small = middle(upper, 0.003, 0.6, 0.6)
    plates = moulded(body, "ArmGuards", lambda i: max(fore.field(i), upper.field(i)), 0.024, "helmet", under, 0.004, edge=0.006, smooth=5,
                     raised=lambda p: ridge(p) if fore.inside(p) > -0.01 else small(p))

    # A cup on the point of each elbow.
    def elbow(i):
        p = body.P[i]
        j = body.of(p)
        return min(0.036 - (p - j["elbow"] - Vector((0.012 if p.x > 0 else -0.012, 0.0, -0.038))).length, (body.arm[i] - 0.45) * 0.3)
    cups = moulded(body, "ElbowCups", elbow, 0.022, "helmet", under, 0.004, edge=0.006, smooth=3)
    ties = wrapped("ArmStraps", on_limbs([fore], (0.088, 0.152)), under + [plates], "dark", 0.016, 0.0022, 0.09)
    return [plates, cups, ties]


def leg_padding(worn):
    body, cloth = worn.body, named(worn, "Trousers")
    # Down the front and outside of the thigh, clear of the pocket; round the shin to the calf.
    thigh = Patch(body, "thigh", (0.0, 0, 1), 0.078, (0.112, 0.325), 0.075, corner=0.03, taper=0.84)
    shin = Patch(body, "shin", (0, 0, 1), 0.082, (0.082, 0.285), 0.05, corner=0.022, taper=0.80)
    pads = moulded(body, "LegPads", lambda i: max(thigh.field(i), shin.field(i)), 0.012, "trim", cloth, 0.007, edge=0.009, smooth=5)
    rows = wrapped("LegRows", on_limbs([thigh], (0.182, 0.218, 0.254), None), [pads], "trim", 0.024, 0.0024, 0.13)
    lines = on_limbs([thigh], (0.143, 0.292)) + on_limbs([shin], (0.118, 0.236))
    ties = wrapped("LegStraps", lines, [pads] + named(worn, "Trousers", "PocketFlaps"), "dark", 0.022, 0.0024, 0.13)
    return [pads, rows, ties]


def shin_guards(worn):
    body, under = worn.body, named(worn, "Trousers", "KneePads", "KneeStraps", "LegPads", "LegStraps")
    shin = Patch(body, "shin", (0, 0, 1), 0.058, (0.092, 0.300), 0.052, corner=0.026, taper=0.78)

    def keel(p):
        # A soft ridge down the bone, and a step where the plate turns to the sides.
        u, v = shin.at(p)
        return (0.0045 * math.exp(-(u / 0.22) ** 2) + 0.0025 * smoothstep(0.74, 0.6, abs(u))) * smoothstep(1.0, 0.8, abs(v))
    guard = moulded(body, "ShinGuards", shin.field, 0.022, "helmet", under, 0.004, edge=0.007, smooth=6, raised=keel)

    # The knee: a deep cup over the pad, following it as it bends.
    def metric(p):
        r = p - body.of(p)["knee"] - Vector((0.0, 0.004, 0.058))
        return math.sqrt((r.x * 1.12) ** 2 + (r.y / 1.35) ** 2 + r.z ** 2)
    knee = lambda i: min(0.049 - metric(body.P[i]), (body.leg[i] - 0.45) * 0.3)
    step = lambda p: 0.005 * smoothstep(0.036, 0.024, metric(p))
    cup = moulded(body, "KneeCups", knee, 0.034, "helmet", under, 0.004, edge=0.008, smooth=3, raised=step)
    return [guard, cup]


def thigh_plates(worn):
    body, under = worn.body, named(worn, "Trousers", "LegPads", "LegRows", "LegStraps")
    thigh = Patch(body, "thigh", (0.02, 0, 1), 0.064, (0.122, 0.305), 0.08, corner=0.034, taper=0.82)
    plate = moulded(body, "ThighPlates", thigh.field, 0.024, "helmet", under, 0.004, edge=0.007, smooth=6, raised=middle(thigh, 0.004, 0.66, 0.74, 0.1))
    ties = wrapped("ThighStraps", on_limbs([thigh], (0.143, 0.292)), named(worn, "Trousers", "PocketFlaps", "LegStraps"), "dark", 0.027, 0.0026, 0.13)
    return [plate, ties]


# ---------------------------------------------------------------------------- all of it

def build(dressed, head, hair, bone_index):
    """
    Every layer of armor for a dressed soldier (outfit.dress()): {"ArmorHead1": [objects], ...},
    each object skinned. head and hair are the soldier's head and a short crop on it.
    """
    worn = Worn(dressed["body"], bone_index)
    worn.uniform = dressed["uniform"]
    worn.add(dressed["uniform"] + dressed["kit"])
    # The head, without the eyes; the hair moves with it.
    for name, obj in (("Head", head), ("ReferenceHair", hair)):
        co = [v.co.copy() for v in obj.data.vertices]
        weights = outfit.weights_of(obj) if obj.data.attributes.get("w0") else None
        for p in obj.data.polygons:
            bone = weights[p.vertices[0]][0] if weights else bone_index["Head"]
            worn.faces.append(([co[i] for i in p.vertices], bone, name))
    worn.trees.clear()

    made = {}

    def layer(area, number, objects):
        made["Armor%s%d" % (area, number)] = objects
        worn.add(objects)

    head_bone = bone_index["Head"]
    helmet, dome = combat_helmet(worn)
    layer("Head", 1, [outfit.rigid(helmet.to_object(), head_bone)])
    layer("Head", 2, [outfit.rigid(jaw_guards(worn, dome).to_object(), head_bone)])
    layer("Head", 3, [outfit.rigid(blast_visor(worn, dome).to_object(), head_bone)])
    keep = {}
    layer("Chest", 1, padded_vest(worn))
    layer("Chest", 2, strike_plates(worn, keep))
    layer("Chest", 3, heavy_plates(worn, keep))
    layer("Arms", 1, arm_padding(worn))
    layer("Arms", 2, shoulder_plates(worn))
    layer("Arms", 3, arm_guards(worn))
    layer("Legs", 1, leg_padding(worn))
    layer("Legs", 2, shin_guards(worn))
    layer("Legs", 3, thigh_plates(worn))
    return made


# The first-person sleeve, elbow to cuff: (distance down the forearm, radius), as Client/Weapons/SleeveShape.cs makes it.
SLEEVE = ((0.0, 0.046), (0.035, 0.047), (0.095, 0.045), (0.165, 0.040), (0.222, 0.036), (0.232, 0.0405), (0.256, 0.041), (0.265, 0.037))


def first_person():
    """
    The armor on the player's own forearms, fitted to the first-person sleeve: along +z from
    the elbow, its middle facing up (+y), where the player sees it. One of each does for both arms.
    """
    points, faces, turns = [], [], 48
    for z, r in SLEEVE:
        points += [(math.cos(2 * math.pi * k / turns) * r, math.sin(2 * math.pi * k / turns) * r, z) for k in range(turns)]
    for row in range(len(SLEEVE) - 1):
        for k in range(turns):
            n = (k + 1) % turns
            faces.append([row * turns + k, row * turns + n, (row + 1) * turns + n, (row + 1) * turns + k])
    sleeve = BVHTree.FromPolygons(points, faces)
    ahead = Vector((0, 0, 1))
    padding = Part("FPArmorArms1")
    pad = Shell(sleeve, (0, 0, 0), ahead, UP, (-130, 130), (0.055, 0.215), clear=0.001, far=0.1, straight=True, name="first-person pad")
    pad.sheet(padding, "trim", 0.008, corner=0.3, nu=26, nv=16, chamfer=0.004, backed=False)
    for at in (0.092, 0.126, 0.160):
        pad.sheet(padding, "trim", 0.0102, angles=(-118, 118), along=(at - 0.0115, at + 0.0115), corner=0.1, nu=26, nv=2, chamfer=0.0012, backed=False)
    padding = padding.to_object()
    plates = Part("FPArmorArms3")
    guard = Shell(sleeve, (0, 0, 0), ahead, UP, (-72, 72), (0.045, 0.212), clear=0.011, far=0.1, straight=True, name="first-person guard")
    guard.plate(plates, 0.006, panel=0.0, bolts=False, chamfer=0.004, corner=0.45, nu=20, nv=14, raised=lambda u, v: 0.005 * smoothstep(0.42, 0.24, abs(u)))
    ring = Shell(sleeve, (0, 0, 0), ahead, UP, (-178, 178), (0.05, 0.21), clear=0.0105, far=0.1, straight=True, name="first-person straps")
    for at in (0.075, 0.18):
        ring.sheet(plates, "dark", 0.003, along=(at - 0.01, at + 0.01), corner=0.1, nu=32, nv=2, chamfer=0.001)
    plates = plates.to_object()
    for obj in (padding, plates):
        obj["pivot"] = [0, 0, 0]
    return [padding, plates]
