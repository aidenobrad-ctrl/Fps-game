"""
The tools the guns are made with (firearms.py): solid pieces cut out of each other, the way the real
ones are milled, stamped and carved.

  c = Carve("anod")                       a piece, in a finish (see gun_finish.py)
  c.add(side([...], 0.0125))              solids joined on: side, top and front take an outline
  c.keep(front([...], -0.1, 0.1))         only what is inside this as well
  c.cut(box(...), tube(...))              cut away
  c.into(shape, bevel=0.0008)             its edges broken and put into a gun

Outlines are lists of points, (z, y) from the side, (z, x) from above and (x, y) from in front; a
third number rounds that corner to a radius. loft() is for what is shaped by hand rather than
machined: stocks, grips, fore-ends.

Metres, +z out of the muzzle, +y up, +x to the gun's right, the origin on the bore above the trigger.
"""
import math
import random

import bmesh
import bpy
from mathutils import Matrix, Vector

FINISHES = {}       # name -> material index while a gun is being made; filled by gun_finish.py


def index(finish):
    return FINISHES[finish]


# ---------------------------------------------------------------------------- outlines

def fillet(points, steps=5):
    """An outline with its corners rounded: (a, b) stays sharp, (a, b, r) becomes an arc of radius r."""
    out, n = [], len(points)
    for i, p in enumerate(points):
        r = p[2] if len(p) > 2 else 0.0
        here = Vector(p[:2])
        if r <= 0:
            out.append(here)
            continue
        before, after = Vector(points[i - 1][:2]) - here, Vector(points[(i + 1) % n][:2]) - here
        la, lb = before.length, after.length
        if la < 1e-7 or lb < 1e-7:
            continue
        before /= la
        after /= lb
        angle = math.acos(max(-1.0, min(1.0, before.dot(after))))
        if angle > math.radians(176):
            out.append(here)
            continue
        reach = min(r / math.tan(angle / 2), la * 0.499, lb * 0.499)
        r = reach * math.tan(angle / 2)
        middle = here + (before + after).normalized() * (r / math.sin(angle / 2))
        a, b = here + before * reach - middle, here + after * reach - middle
        turn = math.atan2(a.x * b.y - a.y * b.x, a.dot(b))
        count = max(2, int(math.ceil(abs(turn) / math.radians(90) * steps)))
        for k in range(count + 1):
            t = turn * k / count
            out.append(middle + Vector((a.x * math.cos(t) - a.y * math.sin(t), a.x * math.sin(t) + a.y * math.cos(t))))
    clean = []
    for p in out:
        if not clean or (p - clean[-1]).length > 2e-5:
            clean.append(p)
    while len(clean) > 2 and (clean[0] - clean[-1]).length <= 2e-5:
        clean.pop()
    return clean


def circle(a, b, r, steps=24, start=0.0):
    return [(a + math.cos(start + 2 * math.pi * i / steps) * r, b + math.sin(start + 2 * math.pi * i / steps) * r) for i in range(steps)]


def capsule(a0, a1, b, r):
    """A slot's outline: a line from a0 to a1 at height b, r thick to each side."""
    return [(a0 - r, b - r, r), (a1 + r, b - r, r), (a1 + r, b + r, r), (a0 - r, b + r, r)]


def shifted(outline, da=0.0, db=0.0):
    return [(p[0] + da, p[1] + db) + tuple(p[2:]) for p in outline]


# ---------------------------------------------------------------------------- solids

def _extrude(outline, place, t0, t1, zone):
    pts = fillet(outline)
    bm = bmesh.new()
    first = [bm.verts.new(place(p, t0)) for p in pts]
    last = [bm.verts.new(place(p, t1)) for p in pts]
    n = len(pts)
    bm.faces.new(first)
    bm.faces.new(list(reversed(last)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((first[j], first[i], last[i], last[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm, zone


def side(outline, x0, x1=None, zone=None):
    """Extruded across the gun: an outline seen from the side, (z, y)."""
    if x1 is None:
        x0, x1 = -abs(x0), abs(x0)
    return _extrude(outline, lambda p, t: (t, p[1], p[0]), x0, x1, zone)


def top(outline, y0, y1, zone=None):
    """Extruded up: an outline seen from above, (z, x)."""
    return _extrude(outline, lambda p, t: (p[1], t, p[0]), y0, y1, zone)


def front(outline, z0, z1, zone=None):
    """Extruded along the gun: an outline seen from in front, (x, y)."""
    return _extrude(outline, lambda p, t: (p[0], p[1], t), z0, z1, zone)


def block(x0, x1, y0, y1, r=0.0):
    """The outline of a rectangle, its corners rounded."""
    return [(x0, y0, r), (x1, y0, r), (x1, y1, r), (x0, y1, r)]


def box(x0, x1, y0, y1, z0, z1, zone=None, rot=(0, 0, 0), about=None):
    """A box, turned (degrees) about its middle or a given point."""
    bm = bmesh.new()
    c = Vector(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation(c) @ Matrix.Diagonal((abs(x1 - x0), abs(y1 - y0), abs(z1 - z0), 1)))
    if any(rot):
        turned((bm, zone), rot, about if about is not None else c)
    return bm, zone


def turned(solid, rot, about=(0, 0, 0)):
    from mathutils import Euler
    a = Vector(about)
    m = Matrix.Translation(a) @ Euler([math.radians(d) for d in rot]).to_matrix().to_4x4() @ Matrix.Translation(-a)
    bmesh.ops.transform(solid[0], matrix=m, verts=solid[0].verts)
    return solid


def moved(solid, by):
    bmesh.ops.translate(solid[0], vec=Vector(by), verts=solid[0].verts)
    return solid


def rod(a, b, r, r2=None, segs=24, zone=None):
    """A cylinder, or a cone, between two points."""
    a, b = Vector(a), Vector(b)
    bm = bmesh.new()
    m = Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r if r2 is None else r2, depth=(b - a).length, matrix=m)
    return bm, zone


def tube(z0, z1, r, r2=None, x=0.0, y=0.0, segs=24, zone=None):
    """A cylinder along the bore."""
    return rod((x, y, z0), (x, y, z1), r, r2, segs, zone)


def pin(x0, x1, y, z, r, segs=20, zone=None):
    """A cylinder across the gun."""
    return rod((x0, y, z), (x1, y, z), r, None, segs, zone)


def turned_part(profile, x=0.0, y=0.0, segs=32, zone=None):
    """Turned on a lathe along the bore: (z, radius) from back to front."""
    bm = bmesh.new()
    rings = []
    for z, r in profile:
        if r <= 1e-6:
            rings.append([bm.verts.new((x, y, z))])
        else:
            rings.append([bm.verts.new((x + math.cos(2 * math.pi * i / segs) * r, y + math.sin(2 * math.pi * i / segs) * r, z)) for i in range(segs)])
    for a, b in zip(rings, rings[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            if len(a) == 1 and len(b) == 1:
                break
            if len(a) == 1:
                bm.faces.new((a[0], b[j], b[i]))
            elif len(b) == 1:
                bm.faces.new((a[i], a[j], b[0]))
            else:
                bm.faces.new((a[i], a[j], b[j], b[i]))
    if len(rings[0]) > 1:
        bm.faces.new(list(reversed(rings[0])))
    if len(rings[-1]) > 1:
        bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm, zone


def ball(c, r, scale=(1, 1, 1), u=20, v=12, zone=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=r, matrix=Matrix.Translation(c) @ Matrix.Diagonal((*scale, 1)))
    return bm, zone


def _spline(values, t):
    """Catmull-Rom through evenly numbered values (numbers or tuples)."""
    n = len(values)
    i = min(int(t), n - 2)
    f = t - i
    p = [Vector(values[max(0, min(n - 1, k))]) for k in (i - 1, i, i + 1, i + 2)]
    if i == 0:
        p[0] = 2 * p[1] - p[2]
    if i == n - 2:
        p[3] = 2 * p[2] - p[1]
    return 0.5 * ((2 * p[1]) + (p[2] - p[0]) * f + (2 * p[0] - 5 * p[1] + 4 * p[2] - p[3]) * f * f + (3 * p[1] - p[0] - 3 * p[2] + p[3]) * f ** 3)


def loft(rings, segs=32, steps=5, ends=(0.0, 0.0), zone=None):
    """
    A smooth body through a row of rounded cross-sections. Each ring is
        (y, z, tilt, half width, up, down, squareness[, x])
    centred at (y, z) and standing across a path: tilt (degrees) turns its "up" from the gun's up
    (0) towards the muzzle (90), so a stock's rings have tilt 0 and a grip's about 90. Squareness 2 is an
    ellipse, 4 a rounded box. ends: how far each end is rounded over, in metres.
    """
    rows = [tuple(r) + (0.0,) * (8 - len(r)) for r in rings]
    count = (len(rows) - 1) * steps
    made = []
    for k in range(count + 1):
        t = k / steps
        made.append(list(_spline([r[:4] for r in rows], t)) + list(_spline([r[4:] for r in rows], t)))
    extra = []
    for which, reach in ((0, ends[0]), (-1, ends[1])):
        if reach <= 0:
            continue
        end, inner = made[which], made[1 if which == 0 else -2]
        out = Vector((end[0] - inner[0], end[1] - inner[1])).normalized()
        cap = []
        for s in (0.38, 0.71, 0.92, 1.0):
            a = s * math.pi / 2
            shrink = reach * (1 - math.cos(a))
            ring = list(end)
            ring[0] += out.x * reach * math.sin(a)
            ring[1] += out.y * reach * math.sin(a)
            ring[3], ring[4], ring[5] = end[3] - shrink, end[4] - shrink, end[5] - shrink
            cap.append(ring)
        extra.append((which, cap))
    for which, cap in extra:
        made = list(reversed(cap)) + made if which == 0 else made + cap
    bm = bmesh.new()
    loops = []
    for y, z, tilt, hw, up, down, sq, x in made:
        a = math.radians(tilt)
        uy, uz = math.cos(a), math.sin(a)
        e = 2.0 / max(sq, 1.2)
        loop = []
        for i in range(segs):
            t = 2 * math.pi * (i + 0.5) / segs
            c, s = math.cos(t), math.sin(t)
            w = (up if s > 0 else down) * math.copysign(abs(s) ** e, s)
            loop.append(bm.verts.new((x + hw * math.copysign(abs(c) ** e, c), y + w * uy, z + w * uz)))
        loops.append(loop)
    for a, b in zip(loops, loops[1:]):
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((a[i], a[j], b[j], b[i]))
    bm.faces.new(list(reversed(loops[0])))
    bm.faces.new(loops[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm, zone


# ---------------------------------------------------------------------------- cutting

def _object(solid, zone):
    bm, own = solid
    i = index(own or zone)
    for f in bm.faces:
        f.material_index = i
    mesh = bpy.data.meshes.new("solid")
    bm.to_mesh(mesh)
    bm.free()
    for _ in range(len(FINISHES)):
        mesh.materials.append(None)
    obj = bpy.data.objects.new("solid", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


FAULTS = []         # pieces that could not be made soundly, for whoever is making the gun to look at


def _measured(obj):
    """The mesh an object's modifiers make, in triangles where faces have many corners; its volume; its open edges."""
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    if len(mesh.polygons) == 0:
        bpy.data.meshes.remove(mesh)
        return None
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4], quad_method='BEAUTY', ngon_method='BEAUTY')
    bm.to_mesh(mesh)
    volume, holes = bm.calc_volume(signed=True), sum(1 for e in bm.edges if len(e.link_faces) != 2)
    bm.free()
    return mesh, volume, holes


def _folded(mesh):
    """How much of a mesh lies folded back against its neighbours, in square metres."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    bad = 0.0
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = e.link_faces
            if a.normal.dot(b.normal) < -0.985:
                bad += min(a.calc_area(), b.calc_area())
    bm.free()
    return bad


class Carve:
    """One piece of a gun, built from solids added, cut and kept."""

    def __init__(self, zone, *solids):
        self.zone = zone
        self.steps = []
        self.add(*solids)

    def _do(self, how, solids):
        for s in solids:
            self.steps.append((how, s))
        return self

    def add(self, *solids):
        return self._do("UNION", solids)

    def cut(self, *solids):
        return self._do("DIFFERENCE", solids)

    def keep(self, *solids):
        return self._do("INTERSECT", solids)

    def into(self, shape, bevel=0.0007, segs=None, angle=32):
        """Makes the piece, breaks its edges and puts it into a Shape. Small edges are one facet: the relief rounds them."""
        if segs is None:
            segs = 1 if bevel < 0.0009 else 2
        base = _object(self.steps[0][1], self.zone)
        others = []
        for how, solid in self.steps[1:]:
            tool = _object(solid, self.zone)
            tool.hide_render = True
            others.append(tool)
            m = base.modifiers.new("cut", 'BOOLEAN')
            m.operation, m.object, m.solver = how, tool, 'EXACT'
            m.material_mode = 'INDEX'
        w = base.modifiers.new("weld", 'WELD')
        w.merge_threshold = 0.00004
        whole = _measured(base)
        # Faces lying exactly in each other can leave a cut open: then the parts are nudged by a few thousandths of a millimetre.
        shake, still = random.Random(7), None
        for attempt in range(1, 13):
            if whole is not None and whole[1] > 0 and whole[2] == 0:
                break
            w.merge_threshold = (0.00004, 0.00001, 0.000003)[attempt % 3]
            for tool in others:
                tool.location = [shake.uniform(-1, 1) * 2.5e-6 * attempt for _ in range(3)]
                tool.scale = [1 + shake.uniform(-1, 1) * 2e-5 * attempt for _ in range(3)]
            again = _measured(base)
            if again is not None and again[1] > 0 and (whole is None or whole[1] <= 0 or again[2] < whole[2]):
                if whole is not None:
                    bpy.data.meshes.remove(whole[0])
                whole = again
                still = [(tuple(t.location), tuple(t.scale)) for t in others], w.merge_threshold
            elif again is not None:
                bpy.data.meshes.remove(again[0])
        if whole is not None and whole[1] > 0 and still:
            for tool, (place, size) in zip(others, still[0]):
                tool.location, tool.scale = place, size
        if whole is None or whole[1] <= 0:
            raise ValueError("%s: a piece in %s came out empty" % (shape.name, self.zone))
        mesh, volume, holes = whole
        if bevel > 0:
            flat = base.modifiers.new("flat", 'DECIMATE')
            flat.decimate_type, flat.angle_limit, flat.delimit = 'DISSOLVE', math.radians(0.4), {'MATERIAL'}
            b = base.modifiers.new("edges", 'BEVEL')
            b.segments, b.limit_method, b.angle_limit = segs, 'ANGLE', math.radians(angle)
            b.miter_outer = 'MITER_ARC'
            # One sliver of an edge can shrink every bevel to nothing, and two edges that meet closely can
            # fold over each other: other ways are tried until one is sound.
            best = (0.5, None)
            for clamp, sliver, width in ((True, 0.00004, 1.0), (True, 0.0002, 1.0), (False, 0.0002, 1.0), (False, 0.00004, 1.0), (False, 0.0002, 0.75), (False, 0.0004, 1.0),
                                         (False, 0.0002, 0.5), (False, 0.00004, 0.6), (False, 0.0004, 0.6), (False, 0.0002, 0.3)):
                b.use_clamp_overlap, b.width, w.merge_threshold = clamp, bevel * width, sliver
                got = _measured(base)
                if got is None:
                    continue
                cut = abs(got[1] - volume)
                bad = _folded(got[0]) if got[2] <= holes and 1e-13 < cut < 0.15 * volume else 1.0
                if bad < best[0]:
                    if best[1] is not None:
                        bpy.data.meshes.remove(best[1])
                    best = (bad, got[0])
                else:
                    bpy.data.meshes.remove(got[0])
                if bad < 2e-8:
                    break
            # Where none is, the edges stay sharp, and only the relief rounds them.
            if best[1] is not None and best[0] <= 3e-7:
                bpy.data.meshes.remove(mesh)
                mesh = best[1]
        if holes:
            FAULTS.append((shape.name, self.zone, "%d open edges" % holes))
        shape.bm.from_mesh(mesh)
        bpy.data.meshes.remove(mesh)
        for obj in [base] + others:
            data = obj.data
            bpy.data.objects.remove(obj)
            bpy.data.meshes.remove(data)
        return shape


# ---------------------------------------------------------------------------- repeated details

def row(z0, z1, pitch):
    """Where to put things evenly spaced from z0 to z1."""
    n = max(1, int(round((z1 - z0) / pitch)))
    return [z0 + (z1 - z0) * (i + 0.5) / n for i in range(n)]


RAIL = [(-0.0106, 0.0), (-0.0106, 0.0012), (-0.0078, 0.0040), (-0.0078, 0.0050), (-0.0106, 0.0078), (-0.0092, 0.0095),
        (0.0092, 0.0095), (0.0106, 0.0078), (0.0078, 0.0050), (0.0078, 0.0040), (0.0106, 0.0012), (0.0106, 0.0)]


def rail(shape, z0, z1, base, zone, face="top", x=0.0, y=0.0, scale=1.0, bevel=0.00035):
    """
    A Picatinny rail: the real cross-section, slotted every 10 mm. base is how far from the middle
    line (x, y) it stands on; face says which way it looks.
    """
    turn = {"top": 0, "left": 90, "bottom": 180, "right": 270}[face]
    c = Carve(zone, front([(px * scale, py * scale) for px, py in RAIL], z0, z1))
    zs = z0 + 0.004
    while zs + 0.0054 < z1 - 0.002:
        c.cut(box(-0.02, 0.02, 0.0054 * scale, 0.012, zs, zs + 0.0053))
        zs += 0.01
    for i, (how, s) in enumerate(c.steps):
        moved(s, (0, base, 0))
        turned(s, (0, 0, turn))
        moved(s, (x, y, 0))
    c.into(shape, bevel=bevel, segs=1)


def screw(shape, at, r, out=1, zone="steel", depth=0.0012, kind="hex", side_axis="x"):
    """A screw head standing proud on a side (out: 1 right, -1 left) or, with side_axis "y", on top (1) or below (-1)."""
    x, y, z = at
    head = depth * out
    if side_axis == "x":
        c = Carve(zone, rod((x - head, y, z), (x + head, y, z), r, segs=20))
        if kind == "hex":
            c.cut(rod((x + head * 0.1, y, z), (x + head * 2, y, z), r * 0.55, segs=6, zone="blued"))
        elif kind == "slot":
            c.cut(box(min(x + head * 0.2, x + head * 2), max(x + head * 0.2, x + head * 2), y - r * 0.16, y + r * 0.16, z - r * 1.2, z + r * 1.2, zone="blued", rot=(23, 0, 0)))
    else:
        c = Carve(zone, rod((x, y - head, z), (x, y + head, z), r, segs=20))
        if kind == "hex":
            c.cut(rod((x, y + head * 0.1, z), (x, y + head * 2, z), r * 0.55, segs=6, zone="blued"))
        elif kind == "slot":
            c.cut(box(x - r * 1.2, x + r * 1.2, min(y + head * 0.2, y + head * 2), max(y + head * 0.2, y + head * 2), z - r * 0.16, z + r * 0.16, zone="blued", rot=(0, 31, 0)))
    c.into(shape, bevel=min(0.0004, r * 0.15), segs=2)


def spring(shape, a, b, r, wire, turns, zone="steel", segs=6, around=14):
    """A coil spring between two points along the bore (same x and y)."""
    a, b = Vector(a), Vector(b)
    bm = shape.bm
    n = int(turns * around)
    loops = []
    for i in range(n + 1):
        t = i / n
        ang = 2 * math.pi * turns * t
        c = a.lerp(b, t) + Vector((math.cos(ang) * r, math.sin(ang) * r, 0))
        out = Vector((math.cos(ang), math.sin(ang), 0))
        loops.append([bm.verts.new(c + out * math.cos(2 * math.pi * k / segs) * wire + Vector((0, 0, math.sin(2 * math.pi * k / segs) * wire))) for k in range(segs)])
    made = []
    for p, q in zip(loops, loops[1:]):
        for k in range(segs):
            j = (k + 1) % segs
            made.append(bm.faces.new((p[k], p[j], q[j], q[k])))
    made.append(bm.faces.new(list(reversed(loops[0]))))
    made.append(bm.faces.new(loops[-1]))
    for f in made:
        f.material_index = index(zone)
        f.smooth = True
