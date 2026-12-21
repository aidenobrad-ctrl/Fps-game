"""
The armor a soldier wears over the uniform and kit: four areas of the body (head, chest,
arms, legs), each with three layers that go on one over another. Shared/Loadouts/ArmorRules.cs
says what each layer does and when it unlocks; the names there match the pieces here.

  Head   1 combat helmet      2 ear and jaw guards   3 blast visor
  Chest  1 padded vest        2 strike plates        3 heavy plates
  Arms   1 arm padding        2 shoulder plates      3 arm guards
  Legs   1 leg padding        2 shin guards          3 thigh plates

Most pieces are shells: a patch of a curved sheet wrapped round a line through a limb, fitted
to whatever is already worn there (uniform, kit and the layers below), so each layer sits
clear of the last. Padding is quilted; plates are hard, with a chamfered edge, raised panels
and bolts. The team's armband on each upper arm is never covered.

Every layer is one skinned mesh in Resources/Models/Armor.bytes, and all twelve share one UV
layout with one normal and one shade map (ArmorNormal.jpg, ArmorShade.jpg).

recoil_models.py sets Part and ZONES here before calling build().
"""
import math
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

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
        self.faces = []                     # (points of a face, the bone that moves it most, the piece's name)
        self.trees = {}

    def add(self, objects):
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
              out=0.0, raised=None, quilt=0.0, dome=0.0, cut=None, backed=True):
        """
        Part of the shell as a solid sheet, `thick` deep, its corners rounded (corner: the
        share of its smaller half that is round), narrowed towards its ends by taper (at the
        low end of the axis, at the high end), its edge chamfered.

        raised(u, v): extra height on the outer face, u and v running -1 to 1 across and
        along; quilt: puffed squares about this wide with sunk seams between; dome: how much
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
        # Padding and straps lie on what is under them: nobody sees their backs.
        backed = backed and quilt <= 0 and zone != "dark"
        behind = bm.faces.layers.int.get("behind") or bm.faces.layers.int.new("behind")
        height_of = lambda u, v: out + thick + dome * (1 - u * u) * (1 - v * v) + (raised(u, v) if raised else 0.0)

        def puff(u, v):
            if quilt <= 0:
                return 0.0
            # Squares set on their corners, sewn along the lines between them.
            x, y = u * size, v * sh
            p, q = (x + y) / quilt, (x - y) / quilt
            deep = lambda t: abs(math.sin(math.pi * t)) ** 0.8
            return 0.007 * (deep(p) * deep(q) - 1.0) * smoothstep(1.0, 0.9, max(abs(u), abs(v)))

        qa = bm.verts.layers.float.get("qa") or bm.verts.layers.float.new("qa")
        qb = bm.verts.layers.float.get("qb") or bm.verts.layers.float.new("qb")
        flat = Flat(bm)
        lay = lambda u, v, inset: (lambda a, s: (math.radians(a - am) * size / math.radians(ah), s - sm))(*place(u, v, inset))
        front, back = [], []
        for v in vs:
            fr, bk = [], []
            for u in us:
                a, s = place(u, v, chamfer)
                fr.append(bm.verts.new(self.at(a, s, height_of(u, v) + puff(u, v))))
                fr[-1][qa], fr[-1][qb] = ((u * size + v * sh) / quilt, (u * size - v * sh) / quilt) if quilt > 0 else (0.5, 0.5)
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
        steps = 3 if quilt > 0 else 1
        for k in range(1, steps + 1):
            t = k / steps * math.pi / 2
            loop = []
            for j, i in ring:
                a, s = place(us[i], vs[j], chamfer * (1 - math.sin(t)))
                loop.append(bm.verts.new(self.at(a, s, height_of(us[i], vs[j]) + puff(us[i], vs[j]) - chamfer * (1 - math.cos(t)))))
                loop[-1][qa], loop[-1][qb] = front[j][i][qa], front[j][i][qb]
                flat.beyond(loop[-1], lay(us[i], vs[j], chamfer), lay(us[i], vs[j], chamfer * (1 - math.sin(t))), chamfer * (1 - math.cos(t)) * 0.5)
            loops.append(loop)
        # The foot of the edge: its own ring of vertices, laid out past the outline (the back, if there is one, is a piece of its own).
        foot = [bm.verts.new(back[j][i].co) for j, i in ring]
        for v, (j, i) in zip(foot, ring):
            v[qa], v[qb] = front[j][i][qa], front[j][i][qb]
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


def band(body, name, start, end, low, high, off, over, keep):
    """A dark strap round a limb: between two distances along the line from one joint to another."""
    P = body.P

    def field(i):
        p = P[i]
        j = body.of(p)
        way = (j[end] - j[start]).normalized()
        s = (p - j[start]).dot(way)
        return min(s - low, high - s, keep(i))

    return outfit.garment(body, name, field, lambda i: off, "dark", smooth=2, hem=0.004, gap=off * 0.8, over=over, over_gap=0.0022)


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
    marks = [bm.verts.layers.float.get(name) or bm.verts.layers.float.new(name) for name in ("qa", "qb")]
    made = [[bm.verts.new(p) for p in ring] for ring in rings]
    for ring in made:
        for v in ring:
            v[marks[0]] = v[marks[1]] = 0.5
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
    """A dark, curved face shield in a frame, hinged on the sides of the helmet, and a plate over the brow."""
    part = Part("BlastVisor")
    centre, half, point = dome
    tree = worn.tree(["Head"])
    visor = Shell(tree, (0, 1.63, 0.02), UP, (0, 0, 1), (-88, 88), (-0.05, 0.058), clear=0.003, far=0.25, detail=3, straight=True, name="visor")
    visor.sheet(part, "visor", 0.004, angles=(-78, 78), corner=0.35, nu=40, nv=10, chamfer=0.0015)
    # Its frame: a bar along the top and up each side.
    visor.sheet(part, "helmet", 0.009, along=(0.046, 0.064), angles=(-82, 82), corner=0.4, nu=36, nv=4)
    for s in (1, -1):
        a = (62, 84) if s > 0 else (-84, -62)
        visor.sheet(part, "helmet", 0.009, along=(-0.04, 0.064), angles=a, corner=0.35, nu=6, nv=10)
        visor.mount(part, s * 73, 0.034, lambda p: (p.cylinder((0, 0, 0), (0, 0, 0.006), 0.015, 0.013, "metal", segments=20, bevel=0.001),
                                                   p.box((0, 0, 0.007), (0.018, 0.004, 0.003), "dark")), out=0.009)
    # The brow plate, on the front of the dome above the visor.
    brow = Shell(tree, (0, 1.70, centre.z), Vector((1, 0, 0)), (0, 0.35, 1), (-26, 20), (-0.066, 0.066), clear=0.003, far=0.3, name="brow")
    brow.plate(part, 0.004, panel=0.0, corner=0.45, nu=12, nv=16)
    return part


# ---------------------------------------------------------------------------- the chest

def padded_vest(worn):
    """Quilted padding: a vest under the carrier, thick wraps round both sides over it, and a collar standing round the neck."""
    body = worn.body
    P, S = body.P, body
    shirt = next(o for o in worn.uniform if o.name.startswith("Shirt"))

    def field(i):
        p = P[i]
        # To the point of each shoulder, open round the neck.
        neck = outfit.neck_radius(p) - 0.083 if p.y > 1.4 else 1.0
        # The armholes: straight across the top of each shoulder, and round the arm below that.
        j, s = body.of(p), 1 if p.x > 0 else -1
        seam = -(p - j["shoulder"]).dot(Vector((s, 0.4, 0.0)).normalized()) + 2.0 * smoothstep(1.34, 1.29, p.y)
        arm = 0.3 - S.arm[i] + 2.0 * smoothstep(1.27, 1.33, p.y)
        return min(p.y - 1.002, neck, seam, arm, 1.5 - p.y)

    vest = outfit.garment(body, "PaddedVest", field, lambda i: 0.0165, "trim", smooth=5, hem=0.008, gap=0.0135, over=[shirt], over_gap=0.0045)

    around = lambda co: math.atan2(co.x, co.z) * 0.16
    quilted(vest, lambda co: (around(co) / 0.0714 + co.y / 0.0714, around(co) / 0.0714 - co.y / 0.0714))

    part = Part("VestPads")
    trunk = worn.tree(["Torso", "Pelvis"], without=("Carrier",))
    for s in (1, -1):
        side = Shell(trunk, (0, 1.17, 0.012), UP, (s, 0, 0.05), (-47, 47), (-0.105, 0.115), clear=0.026, far=0.35, name="side")
        side.sheet(part, "trim", 0.013, corner=0.3, nu=22, nv=20, quilt=0.07, chamfer=0.005)
        # Two straps that hold it, buckled at the front.
        for y in (-0.066, 0.078):
            side.sheet(part, "dark", 0.0165, angles=(-49, 49), along=(y - 0.011, y + 0.011), corner=0.2, nu=20, nv=2, chamfer=0.0015)
            side.mount(part, -s * 38, y, buckle, out=0.016)
    collar(part, worn, 0.013, 0.05, 0.030, "trim", 0.0, 24)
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


def quilted(obj, place):
    """Marks where the quilting's seams run on a garment: place(point) gives two numbers, with a seam wherever either is whole."""
    mesh = obj.data
    for name in ("qa", "qb"):
        mesh.attributes.new(name, 'FLOAT', 'POINT')
    for v in mesh.vertices:
        a, b = place(v.co)
        mesh.attributes["qa"].data[v.index].value = a
        mesh.attributes["qb"].data[v.index].value = b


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


def strike_plates(worn, keep):
    """Hard plates over the carrier: one across the upper chest, one down the whole back."""
    body = worn.body
    part = Part("StrikePlates")
    # (Fitted to the carrier's own bags: the flat pouch on the chest ends up inside the plate.)
    front_bag = outfit.Plate(body, True, 1.112, 1.432, 0.282)
    front = outfit.Plate(body, True, 1.262, 1.452, 0.272, cut=0.062, corner=0.03, thickness=0.036, clear=0.0)
    front.tilt, front.curve = front_bag.tilt, front_bag.curve
    front.depth0 = front_bag.depth(0.0, front.mid) + 0.036
    slab(part, front, "helmet")
    back_bag = outfit.Plate(body, False, 1.13, 1.455, 0.29)
    back = outfit.Plate(body, False, 1.14, 1.462, 0.284, cut=0.06, corner=0.034, thickness=0.02, clear=0.0)
    back.tilt, back.curve = back_bag.tilt, back_bag.curve
    back.depth0 = back_bag.depth(0.0, back.mid) + 0.026
    slab(part, back, "helmet")

    def panel(plate, y0, y1, width, height, cut=0.03):
        inner = outfit.Plate(body, plate.sign > 0, y0, y1, width, cut=cut, corner=0.018, thickness=0.006, clear=0.0)
        inner.tilt, inner.curve = plate.tilt, plate.curve
        inner.depth0 = plate.depth(0.0, inner.mid) + height
        slab(part, inner, "helmet", chamfer=0.0025, nu=14, nv=10, backed=False)
        return inner

    panel(front, 1.29, 1.425, 0.19, 0.004)
    panel(back, 1.32, 1.44, 0.2, 0.004)
    panel(back, 1.165, 1.3, 0.22, 0.004, cut=0.016)
    for plate, spots in ((front, ((-0.112, 1.285), (0.112, 1.285), (-0.078, 1.434), (0.078, 1.434))),
                         (back, ((-0.12, 1.17), (0.12, 1.17), (-0.082, 1.447), (0.082, 1.447), (-0.12, 1.31), (0.12, 1.31)))):
        for x, y in spots:
            plate.mount(part, x, y, bolt, out=-0.004)
    # The team's colour on the chest, where the plate hides the carrier's patch; a dark name plate beside it.
    front.mount(part, 0.05, 1.385, lambda p: p.box((0, 0, 0.003), (0.062, 0.034, 0.004), "team", bevel=0.0012), out=0.0)
    front.mount(part, -0.05, 1.385, lambda p: p.box((0, 0, 0.003), (0.062, 0.022, 0.003), "dark", bevel=0.001), out=0.0)
    keep["front"], keep["back"] = front, back
    return [outfit.rigid(part.to_object(), worn.bones["Torso"])]


def heavy_plates(worn, keep):
    """The rest of the shell: a second plate on the chest, a ridge down the spine, a hard collar, plates on the straps and round the waist."""
    body = worn.body
    part = Part("HeavyPlates")
    front, back = keep["front"], keep["back"]

    # Two angled plates over the chest, meeting in the middle.
    second = outfit.Plate(body, True, 1.272, 1.446, 0.262, cut=0.06, corner=0.03, thickness=0.013, clear=0.0)
    second.tilt, second.curve = front.tilt, front.curve
    second.depth0 = front.depth(0.0, second.mid) + 0.015
    slab(part, second, "helmet", nu=24, nv=14, backed=False, raised=lambda x, y: 0.013 * max(0.0, 1.0 - abs(x) / 0.12) - 0.006 * smoothstep(0.005, 0.0, abs(x)))
    for x, y in ((-0.106, 1.298), (0.106, 1.298), (-0.072, 1.43), (0.072, 1.43)):
        second.mount(part, x, y, bolt, out=0.0)
    second.mount(part, 0.066, 1.375, lambda p: p.box((0, 0, 0.004), (0.05, 0.03, 0.005), "team", bevel=0.0012), out=0.004)

    # The spine: plates one over another down the back.
    for k in range(5):
        y = 1.19 + k * 0.05
        spine = outfit.Plate(body, False, y - 0.03, y + 0.03, 0.105 - 0.006 * abs(k - 2), cut=0.016, corner=0.012, thickness=0.014, clear=0.0)
        spine.tilt, spine.curve = back.tilt, 3.2
        spine.depth0 = back.depth(0.0, spine.mid) + 0.0185
        slab(part, spine, "helmet", nu=10, nv=6, backed=False, raised=lambda x, yy, y=y: 0.006 * (yy - y + 0.03) / 0.06)
        spine.mount(part, 0.0, y - 0.006, bolt, out=0.0)

    # A hard collar outside the padded one.
    collar(part, worn, 0.007, 0.060, 0.034, "helmet", 0.0135, 66)

    # Curved plates along the shoulder straps.
    tree = worn.tree(["Torso"], without=("PaddedVest", "VestPads"))
    for s in (1, -1):
        strap = Shell(tree, (s * 0.094, 1.36, -0.005), Vector((1, 0, 0)), UP, (12, 52), (-0.031, 0.031), clear=0.003, far=0.25, detail=3, name="strap")
        strap.plate(part, 0.006, panel=0.0, bolts=True, corner=0.35, nu=10, nv=8, dome=0.003)

    # Plates round the waist, below the pouches: front, sides and back.
    trunk = worn.tree(["Torso", "Pelvis"], without=("BeltKit",))
    base = Vector((0, 1.052, 0.012))
    for facing, spread, tall in (((0, 0, 1), 38, 0.047), ((1, 0, 0.1), 40, 0.042), ((-1, 0, 0.1), 40, 0.042), ((0, 0, -1), 40, 0.047)):
        lame = Shell(trunk, base, UP, facing, (-spread, spread), (-tall, tall), clear=0.004, far=0.35, name="waist")
        lame.plate(part, 0.007, panel=0.62, corner=0.4, nu=20, nv=8, dome=0.004)
    return [outfit.rigid(part.to_object(), worn.bones["Torso"])]


# ---------------------------------------------------------------------------- arms and legs

def limbs(worn, build, name, bones):
    """A piece for each side: build(part, side letter, its joints, +1 for right) per bone, each rigid with its bone."""
    out = []
    for bone in bones:
        for side, s in (("L", -1), ("R", 1)):
            part = Part(name + bone + side)
            build(part, bone, side, worn.body.side[side], s)
            out.append(outfit.rigid(part.to_object(), worn.bones[bone + side]))
    return joined(out, name)


def joined(objects, name):
    """Several objects as one, weights and all."""
    if len(objects) == 1:
        objects[0].name = name
        return objects[0]
    bm = bmesh.new()
    for obj in objects:
        bm.from_mesh(obj.data)
        bpy.data.objects.remove(obj)
    return outfit.to_object(bm, name, angle=38)


def outward(j, axis, s, back=0.0):
    """The way a limb's outside faces: away from the body, turned towards the back by this much."""
    out = Vector((s, 0, -back))
    return (out - axis * out.dot(axis)).normalized()


def over_shoulder(tree, j, s, angles, along, clear, name, detail=2):
    """A shell curved over the point of a shoulder: its angles run from the neck side (less) down the arm (more), its length from back to front."""
    centre = j["shoulder"] + Vector((s * -0.012, -0.012, -0.004))
    way, facing = Vector((0, 0, 1)), Vector((s * 1.0, 0.62, 0))
    if way.cross(facing).dot(UP) > 0:
        angles = (-angles[1], -angles[0])
    return Shell(tree, centre, way, facing, angles, along, clear=clear, far=0.16, detail=detail, name=name)


def arm_padding(worn):
    def build(part, bone, side, j, s):
        tree = worn.tree(["UpperArm" + side, "Forearm" + side, "Torso"] if bone == "UpperArm" else ["Forearm" + side, "UpperArm" + side], without=("Carrier", "VestPads", "Armbands"))
        if bone == "UpperArm":
            # Over the point of the shoulder, and round the arm below the armband.
            top = over_shoulder(tree, j, s, (-50, 58), (-0.076, 0.072), 0.002, "shoulder pad", detail=3)
            top.sheet(part, "trim", 0.013, corner=0.45, nu=20, nv=18, quilt=0.07, chamfer=0.005)
            low = Shell(tree, j["shoulder"], j["upper"], outward(j, j["upper"], s, 0.2), (-125, 125), (0.118, 0.208), clear=0.002, far=0.1, detail=3, name="upper arm pad")
            low.sheet(part, "trim", 0.012, corner=0.3, nu=26, nv=10, quilt=0.07, chamfer=0.005)
        else:
            fore = Shell(tree, j["elbow"], j["fore"], outward(j, j["fore"], s, 0.4), (-125, 125), (0.062, 0.176), clear=0.002, far=0.1, detail=3, name="forearm pad")
            fore.sheet(part, "trim", 0.011, corner=0.3, taper=(1.0, 0.94), nu=24, nv=14, quilt=0.07, chamfer=0.005)
    pads = limbs(worn, build, "ArmPads", ("UpperArm", "Forearm"))
    return [pads]


def shoulder_plates(worn):
    def build(part, bone, side, j, s):
        tree = worn.tree(["UpperArm" + side], without=("Armbands",))
        # A big plate on top, and a smaller one below it that slides under.
        cap = over_shoulder(tree, j, s, (-46, 34), (-0.07, 0.066), 0.003, "shoulder plate")
        cap.plate(part, 0.007, panel=0.62, corner=0.5, nu=16, nv=16, dome=0.005)
        lame = over_shoulder(tree, j, s, (26, 60), (-0.06, 0.052), 0.0015, "shoulder lame")
        lame.plate(part, 0.006, panel=0.0, corner=0.5, nu=8, nv=14)
    return [limbs(worn, build, "ShoulderPlates", ("UpperArm",))]


def arm_guards(worn):
    def build(part, bone, side, j, s):
        if bone == "UpperArm":
            tree = worn.tree(["UpperArm" + side], without=("Armbands", "ShoulderPlates"))
            plate = Shell(tree, j["shoulder"], j["upper"], outward(j, j["upper"], s, 0.25), (-62, 62), (0.122, 0.2), clear=0.002, far=0.12, name="upper arm plate")
            plate.plate(part, 0.006, panel=0.6, corner=0.4, nu=16, nv=10, dome=0.003)
            return
        tree = worn.tree(["Forearm" + side, "UpperArm" + side], without=("ShoulderPlates", "Armbands"))
        # The bracer on the outside of the forearm, with a ridge down it, strapped twice; and a cup over the elbow.
        guard = Shell(tree, j["elbow"], j["fore"], outward(j, j["fore"], s, 0.5), (-74, 74), (0.056, 0.182), clear=0.002, far=0.12, name="bracer")
        guard.plate(part, 0.006, panel=0.0, corner=0.35, taper=(1.0, 0.9), nu=20, nv=14, raised=lambda u, v: 0.0065 * smoothstep(0.42, 0.24, abs(u)))
        ring = Shell(tree, j["elbow"], j["fore"], outward(j, j["fore"], s, 0.5), (-178, 178), (0.07, 0.168), clear=0.0015, far=0.1, detail=4, name="bracer straps")
        for at in (0.084, 0.154):
            ring.sheet(part, "dark", 0.003, along=(at - 0.009, at + 0.009), corner=0.1, nu=32, nv=2, chamfer=0.001)
        cup = Shell(tree, j["elbow"], Vector((1, 0, 0)), Vector((s * 0.25, -0.12, -1)), (-52, 46), (-0.036, 0.036), clear=0.003, far=0.12, name="elbow cup")
        cup.plate(part, 0.006, panel=0.0, bolts=False, corner=0.7, nu=14, nv=12, dome=0.007)
        cup.mount(part, -3, 0.0, bolt, out=0.0125)
    return [limbs(worn, build, "ArmGuards", ("UpperArm", "Forearm"))]


def leg_axis(j, bone):
    return (j["hip"], (j["knee"] - j["hip"]).normalized()) if bone == "Thigh" else (j["knee"], (j["ankle"] - j["knee"]).normalized())


def leg_padding(worn):
    def build(part, bone, side, j, s):
        origin, axis = leg_axis(j, bone)
        tree = worn.tree([bone + side, ("Shin" if bone == "Thigh" else "Foot") + side], without=("KneePads",))
        if bone == "Thigh":
            # Down the front of the thigh, clear of the pocket on its side.
            pad = Shell(tree, origin, axis, Vector((-s * 0.12, 0, 1)), (-66, 66), (0.095, 0.335), clear=0.002, far=0.18, detail=3, name="thigh pad")
            pad.sheet(part, "trim", 0.014, corner=0.35, taper=(1.0, 0.88), nu=20, nv=26, quilt=0.07, chamfer=0.006)
            for at in (0.13, 0.3):
                pad.sheet(part, "dark", 0.0165, angles=(-68, 68), along=(at - 0.011, at + 0.011), corner=0.2, nu=18, nv=2, chamfer=0.0015)
        else:
            pad = Shell(tree, origin, axis, Vector((0, 0, 1)), (-105, 105), (0.085, 0.272), clear=0.002, far=0.15, detail=3, name="shin pad")
            pad.sheet(part, "trim", 0.013, corner=0.35, taper=(1.0, 0.92), nu=26, nv=22, quilt=0.07, chamfer=0.006)
    return [limbs(worn, build, "LegPads", ("Thigh", "Shin"))]


def shin_guards(worn):
    def build(part, bone, side, j, s):
        origin, axis = leg_axis(j, bone)
        tree = worn.tree(["Shin" + side, "Foot" + side])
        guard = Shell(tree, origin, axis, Vector((0, 0, 1)), (-72, 72), (0.078, 0.3), clear=0.003, far=0.17, name="shin guard")
        # A keel down the front, and a stepped panel each side of it.
        keel = lambda u, v: 0.011 * max(0.0, 1.0 - abs(u) / 0.55)
        guard.plate(part, 0.007, panel=0.0, corner=0.3, taper=(1.0, 0.86), nu=22, nv=20, raised=keel)
        ring = Shell(tree, origin, axis, Vector((0, 0, 1)), (-178, 178), (0.1, 0.26), clear=0.0015, far=0.15, detail=4, name="shin straps")
        for at in (0.122, 0.236):
            ring.sheet(part, "dark", 0.003, along=(at - 0.012, at + 0.012), corner=0.1, nu=34, nv=2, chamfer=0.001)

    def cups(part, bone, side, j, s):
        # The knee: a deep cup over the pad.
        knee = worn.tree(["Shin" + side, "Thigh" + side], without=("LegPads",))
        cup = Shell(knee, j["knee"] + Vector((0, 0.004, 0)), Vector((1, 0, 0)), Vector((0, 0, 1)), (-42, 42), (-0.052, 0.052), clear=0.003, far=0.2, name="knee cup")
        cup.plate(part, 0.008, panel=0.6, corner=0.6, nu=16, nv=14, dome=0.008)
    cup = limbs(worn, cups, "KneeCups", ("Shin",))
    # Each cup turns half with the thigh and half with the shin, so it stays over a bent knee.
    def shared(co):
        side = "L" if co.x < 0 else "R"
        up = smoothstep(0.485, 0.565, co.y)
        return {worn.bones["Thigh" + side]: up, worn.bones["Shin" + side]: 1.0 - up}
    return [limbs(worn, build, "ShinGuards", ("Shin",)), outfit.set_weights(cup, shared)]


def thigh_plates(worn):
    def build(part, bone, side, j, s):
        origin, axis = leg_axis(j, bone)
        tree = worn.tree(["Thigh" + side], without=("KneePads", "KneeStraps"))
        plate = Shell(tree, origin, axis, Vector((s * 0.04, 0, 1)), (-60, 60), (0.09, 0.318), clear=0.003, far=0.2, name="thigh plate")
        plate.plate(part, 0.007, panel=0.62, corner=0.3, taper=(1.0, 0.84), nu=20, nv=18, dome=0.006)
        # A plate hung from the belt over the outside of the hip, above the pocket.
        hip = Shell(tree, Vector((j["hip"].x, 0.86, 0.0)), UP, Vector((s, 0, 0.0)), (-56, 50), (-0.075, 0.052), clear=0.004, far=0.2, name="hip plate")
        hip.plate(part, 0.007, panel=0.6, corner=0.4, taper=(0.8, 1.0), nu=16, nv=14, dome=0.004)
        for at in (-28, 28):
            hip.mount(part, at, 0.052, lambda p: p.box((0, 0.012, 0), (0.024, 0.05, 0.004), "dark", bevel=0.001), out=0.001)
    return [limbs(worn, build, "ThighPlates", ("Thigh",))]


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
    pad.sheet(padding, "trim", 0.009, corner=0.3, nu=26, nv=16, quilt=0.07, chamfer=0.004)
    padding = padding.to_object()
    plates = Part("FPArmorArms3")
    guard = Shell(sleeve, (0, 0, 0), ahead, UP, (-72, 72), (0.045, 0.212), clear=0.011, far=0.1, straight=True, name="first-person guard")
    guard.plate(plates, 0.006, panel=0.0, corner=0.35, nu=20, nv=14, raised=lambda u, v: 0.005 * smoothstep(0.42, 0.24, abs(u)))
    ring = Shell(sleeve, (0, 0, 0), ahead, UP, (-178, 178), (0.05, 0.21), clear=0.0105, far=0.1, straight=True, name="first-person straps")
    for at in (0.075, 0.18):
        ring.sheet(plates, "dark", 0.003, along=(at - 0.01, at + 0.01), corner=0.1, nu=32, nv=2, chamfer=0.001)
    plates = plates.to_object()
    for obj in (padding, plates):
        obj["pivot"] = [0, 0, 0]
    return [padding, plates]
