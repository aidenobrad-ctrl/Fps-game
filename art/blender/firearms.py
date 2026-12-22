"""
Every gun in the game, whole and at its real size, made with gunsmith.py in the finishes of
gun_finish.py: four of them here, the rest in firearms_more.py and sidearms.py. (The blades:
blades.py.) make_guns.py turns them into the game's files.

Each is modelled in its own frame, in metres: +z out of the muzzle, +y up, +x to the right, with the
origin on the bore straight above the trigger. A gun is one mesh named by its id in the game
(ar_m4a1, smg_mp5...), with more that the game can swap, hide or move:

  <id>.Mag    the magazine (or belt box, or loaded rocket), lengthened for an extended magazine,
              hidden for a drum, dropped during a reload;
  <id>.Stock  a stock that can be swapped for a lighter or heavier one, or taken off;
  <id>.Irons  the iron sights, carry handle or built-in scope, put away when an optic is fitted;
  <id>.Mount  a side or claw mount, shown only under an optic;

and one for each part that moves (Slide, Bolt, Charge, Pump, Crane, Cylinder, Barrels, Cover, Lever)
or is handled by itself (Belt, Round, Loaded1 to Loaded6). Firearm.moving() says how each moves; the
game works them as the gun fires (Client/Weapons/GunPart.cs).

Named points tell the game how to hold and fit the gun. Each is a position and a direction:

  Muzzle    where shots leave and barrel attachments go; along the bore.
  Eye       where the eye goes to aim over the sights (or through the built-in ones).
  Rail      where an optic sits; along the bore.
  Under     the bottom of the handguard, for a foregrip; along the bore.
  Side      the right side of the handguard, for a laser; along the bore.
  Grip      where the right hand holds: its direction is up the grip.
  Trigger   the face of the trigger, where the finger lies.
  Support   where the left hand holds, under a handguard or a pump (or Foregrip, round a handle):
            its direction is the hand's up.
  Mag       the mouth of the magazine well: the way a magazine goes in.
  Butt      the back of the stock, against the shoulder.

What the game relies on, and so has to stay put when a gun is reshaped: where the hands close (Grip,
Support, Foregrip), the eye line over the sights (Eye), the muzzle, the well (Mag) and the rail.
"""
import math

import bmesh
import bpy
from mathutils import Vector

import gun_finish
from gunsmith import (Carve, ball, block, box, capsule, circle, front, index, loft, moved, pin, rail, rod, row, screw, shifted,
                      side, spring, top, tube, turned, turned_part)


# ---------------------------------------------------------------------------- a gun

class Piece:
    """One mesh of a gun."""

    def __init__(self, name):
        self.name = name
        self.bm = bmesh.new()
        self.data = {}

    def put(self, zone, *solids, bevel=0.0007, segs=None, angle=32):
        """Solids that need no cutting, each with its edges broken."""
        for s in solids:
            Carve(zone, s).into(self, bevel=bevel, segs=segs, angle=angle)
        return self

    def to_object(self):
        mesh = bpy.data.meshes.new(self.name)
        bmesh.ops.triangulate(self.bm, faces=[f for f in self.bm.faces if len(f.verts) > 4], quad_method='BEAUTY', ngon_method='BEAUTY')
        bmesh.ops.dissolve_degenerate(self.bm, dist=1e-6, edges=self.bm.edges)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for poly in mesh.polygons:
            poly.use_smooth = True
        mesh.use_auto_smooth = True
        mesh.auto_smooth_angle = math.radians(42)
        obj = bpy.data.objects.new(self.name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        # Flat faces stay flat right up to their rounded edges.
        w = obj.modifiers.new("flat", 'WEIGHTED_NORMAL')
        w.keep_sharp, w.weight = True, 100
        shaded = bpy.data.meshes.new_from_object(obj.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        obj.modifiers.clear()
        obj.data = shaded
        bpy.data.meshes.remove(mesh)
        shaded.name = self.name
        obj["pivot"] = [0.0, 0.0, 0.0]
        obj["points"] = {k: list(p) + list(d) for k, (p, d) in self.data.items()}
        return obj


class Firearm:
    """A gun being made: its body, its separate and moving parts, its named points and its markings."""

    def __init__(self, gid):
        self.id = gid
        self.body = Piece(gid)
        self.extra = {}
        self.moves = {}
        self.points = {}
        self.marks = gun_finish.Marks()
        self.made = None

    def part(self, suffix):
        if suffix not in self.extra:
            self.extra[suffix] = Piece(self.id + "." + suffix)
        return self.extra[suffix]

    def moving(self, suffix, travel=(0, 0, 0), pivot=(0, 0, 0), axis=(0, 0, 1), degrees=0.0, parent=None):
        """
        How a separate part moves, all the way: turned by `degrees` about a line, then carried by
        `travel` (metres). With a parent, it rides on that part. The game reads it from the part's points.
        """
        axis = tuple(Vector(axis).normalized())
        self.moves[suffix] = dict(travel=tuple(travel), pivot=tuple(pivot), axis=axis, degrees=float(degrees), parent=parent)
        p = self.part(suffix)
        p.data["Travel"] = (tuple(travel), axis)
        p.data["Pivot"] = (tuple(pivot), (float(degrees), 0.0, 0.0))
        if parent:
            p.data["On " + parent] = ((0, 0, 0), (0, 0, 0))
        return p

    @property
    def mag(self):
        return self.part("Mag")

    @property
    def stock(self):
        return self.part("Stock")

    @property
    def irons(self):
        return self.part("Irons")

    def point(self, name, position, direction=(0, 0, 1)):
        self.points[name] = (tuple(position), tuple(Vector(direction).normalized()))

    def objects(self):
        """The meshes, the body first; made once."""
        if self.made is None:
            self.body.data.update(self.points)
            self.made = [p.to_object() for p in [self.body] + list(self.extra.values())]
        return self.made

    @property
    def loose(self):
        """The parts that come away from the gun or move over it."""
        fixed = ("Stock", "Irons", "Mount")
        return [self.id + "." + s for s in self.extra if s not in fixed]


# ---------------------------------------------------------------------------- shared parts

def pistol_grip(piece, top_front, depth, length, rake, zone, half_width=0.0145, square=2.9, swell=0.0035, waist=0.0015,
                groove=0.0, base=0.006, top_up=0.012, flare=0.0, top_width=None, cut=()):
    """
    A grip, shaped to a hand: from the front of its top, raked back by `rake` degrees; narrower under
    the web of the thumb, fuller in the palm. `top_width` is half its width where it goes up into the
    gun, when that is the narrower. Returns the Grip point: where the hand holds it, and up.
    """
    a = math.radians(rake)
    down = Vector((-math.sin(a), -math.cos(a)))      # (z, y)
    fwd = Vector((math.cos(a), -math.sin(a)))
    tf = Vector(top_front)
    rings = []
    for t in (-top_up / length, 0.0, 0.14, 0.3, 0.46, 0.62, 0.78, 0.9, 1.0):
        bulge = math.sin(math.pi * min(max(t, 0), 1))
        back = depth + swell * bulge - waist * math.exp(-((t - 0.1) / 0.12) ** 2)
        fore = 0.0
        if groove and 0.1 < t < 0.95:
            fore = groove * math.sin(math.pi * 3 * t) ** 2
        c = tf + down * (length * t)
        mid = c - fwd * (back * 0.5)
        hw = half_width * (0.90 + 0.12 * bulge + (0.06 * t if t > 0 else 0)) + flare * max(0, t - 0.75) * 4
        if top_width is not None and t <= 0:
            hw = min(hw, top_width)
        rings.append((mid.y, mid.x, 90 + rake, hw, back * 0.5 + fore, back * 0.5, square))
    Carve(zone, loft(rings, segs=36, steps=4, ends=(0.0, base))).cut(*cut).into(piece, bevel=0.0009 if cut else 0.0, angle=50)
    centre = tf - fwd * (depth * 0.5 + 0.002) + down * (length * 0.4)
    return (0.0, centre.y, centre.x), (0.0, math.cos(a), math.sin(a))


def guard(piece, z_back, z_front, y_top, y_bottom, zone="blued", half_width=0.0042, thick=0.0026, r=0.010, r_back=None, slope=0.0):
    """The bow round the trigger."""
    rb = r if r_back is None else r_back
    outer = [(z_back, y_top + 0.004), (z_back - slope, y_bottom, rb), (z_front, y_bottom, r), (z_front, y_top + 0.004)]
    inner = [(z_back + thick, y_top + 0.02), (z_back + thick - slope, y_bottom + thick, max(rb - thick, 0.001)),
             (z_front - thick, y_bottom + thick, max(r - thick, 0.001)), (z_front - thick, y_top + 0.02)]
    Carve(zone, side(outer, half_width)).cut(side(inner, half_width * 2)).into(piece, bevel=0.0006)


def trigger(gun, z, y_top, length=0.019, zone="blued", half_width=0.0036, straight=False, piece=None):
    """The trigger, and the point where the finger lies on it."""
    piece = piece or gun.body
    L = length
    if straight:
        outline = [(z - 0.002, y_top + 0.004), (z - 0.0035, y_top - L, 0.002), (z + 0.0015, y_top - L, 0.002), (z + 0.002, y_top + 0.004)]
    else:
        fore = [(z + 0.0055, y_top + 0.004), (z + 0.0025, y_top - L * 0.22), (z + 0.0002, y_top - L * 0.48), (z - 0.0002, y_top - L * 0.70), (z + 0.0022, y_top - L * 0.93)]
        aft = [(z + 0.0008, y_top - L, 0.0008), (z - 0.0030, y_top - L * 0.72), (z - 0.0030, y_top - L * 0.45), (z - 0.0015, y_top - L * 0.18), (z - 0.0005, y_top + 0.004)]
        outline = fore + aft
    piece.put(zone, side(outline, half_width), bevel=0.0011, segs=3)
    if "Trigger" not in gun.points:
        gun.point("Trigger", (0.0, y_top - L * 0.6, z - 0.0002))


def bore_hole(carve, z, r, deep=0.03, y=0.0, x=0.0):
    """The open end of a barrel."""
    return carve.cut(tube(z - deep, z + 0.01, r, x=x, y=y, segs=20, zone="bore"))


def cartridge(piece, at, r, case, length, neck=0.72, bullet=0.65, tip="copper", segs=16):
    """A round along the bore, its head at `at`: rim and groove, case, shoulder, bullet."""
    x, y, z = at
    b = case * z * 0 + r * bullet
    profile = [(z, 0), (z, r * 0.93), (z + 0.0003, r), (z + 0.0011, r), (z + 0.0015, r * 0.84), (z + 0.0024, r * 0.84), (z + 0.0032, r),
               (z + case * 0.77, r * 0.965), (z + case * 0.87, r * neck), (z + case, r * neck), (z + case, 0)]
    piece.put("brass", turned_part(profile, x=x, y=y, segs=segs), bevel=0)
    L = length - case
    piece.put(tip, turned_part([(z + case - 0.0008, 0), (z + case - 0.0008, b), (z + case + L * 0.35, b), (z + case + L * 0.62, b * 0.80), (z + case + L * 0.85, b * 0.44), (z + length, b * 0.08), (z + length, 0)],
                               x=x, y=y, segs=segs), bevel=0)


def shell12(piece, y, z, x=0.0, segs=20):
    """A 12-gauge shell, its brass head at z: 70 mm long."""
    piece.put("brass", turned_part([(z, 0), (z, 0.0110), (z + 0.0014, 0.0112), (z + 0.0016, 0.0103), (z + 0.0165, 0.0103), (z + 0.0168, 0)], x=x, y=y, segs=segs), bevel=0)
    piece.put("copper", tube(z - 0.0002, z + 0.001, 0.0031, x=x, y=y, segs=12), bevel=0)
    piece.put("hull", turned_part([(z + 0.016, 0), (z + 0.016, 0.0101), (z + 0.066, 0.0101), (z + 0.069, 0.0086), (z + 0.0685, 0.0062), (z + 0.0655, 0.0052), (z + 0.0655, 0)], x=x, y=y, segs=segs), bevel=0)


def arc_points(cz, cy, r, a0, a1, n=12):
    """Points on a circle in (z, y), degrees from the muzzle upwards."""
    return [(cz + math.cos(math.radians(a0 + (a1 - a0) * i / n)) * r, cy + math.sin(math.radians(a0 + (a1 - a0) * i / n)) * r) for i in range(n + 1)]


class BananaMag:
    """
    A magazine curving forward as it goes down: the front edge an arc of `radius` about a centre
    ahead of it, from the top of the well. at(k, s) is a point k of the way from its front to its
    back and s of the way down it.
    """

    def __init__(self, z_front, z_back, y_top, length, radius):
        self.d = z_front - z_back
        self.r = radius
        self.cz, self.cy = z_front + radius, y_top
        self.sweep = length / (radius + self.d / 2)

    def at(self, k, s):
        r, a = self.r + self.d * k, self.sweep * s
        return (self.cz - r * math.cos(a), self.cy - r * math.sin(a))

    def strip(self, k0, k1, s0, s1, n=14):
        return [self.at(k0, s0 + (s1 - s0) * i / n) for i in range(n + 1)] + [self.at(k1, s1 + (s0 - s1) * i / n) for i in range(n + 1)]

    def floor(self, over=0.002, thick=0.004, up=0.002):
        """The floor plate's outline, square to the magazine's end."""
        a, b = Vector(self.at(0, 1)), Vector(self.at(1, 1))
        along = (a - b).normalized()
        down = Vector((-along.y, along.x))
        if down.y > 0:
            down = -down
        a, b = a + along * over, b - along * over
        return [tuple(a - down * up), tuple(b - down * up), (*(b + down * thick), 0.0012), (*(a + down * thick), 0.0012)]


def pistol_mag(gun, top_front, depth, rake, half_width, length, inset=(0.0085, 0.0100), start=0.012, plate=0.0055, over=0.004, zone="blued",
               round_=(0.0049, 0.0191, 0.0296, 0.97, 0.90), window=(0.34, 0.92)):
    """
    A pistol's magazine, lying in its grip: the grip's top front, depth and rake are the same numbers
    pistol_grip is given; `length` is down the grip to the floor plate. Returns the well to cut for it.
    """
    a = math.radians(rake)
    down, fwd = Vector((-math.sin(a), -math.cos(a))), Vector((math.cos(a), -math.sin(a)))
    tf = Vector(top_front)

    def at(s, d):
        return tuple(tf + down * s - fwd * d)

    d0, d1 = inset[0], depth - inset[1]
    m = gun.mag
    c = Carve(zone, side([at(start, d0), at(length, d0), at(length, d1), at(start, d1)], half_width))
    c.cut(side([at(start - 0.02, d0 + 0.006), at(start + 0.006, d0 + 0.004), at(start + 0.006, d1 - 0.0012), at(start - 0.02, d1 - 0.0012)], half_width - 0.0012, zone="bore"))
    for i in range(5):
        z, y = at(start + (length - start) * (window[0] + (window[1] - window[0]) * i / 4), d1 - 0.0065)
        c.cut(pin(-0.03, 0.03, y, z, 0.0017, segs=12, zone="brass"))
    c.into(m, bevel=0.0008)
    m.put("poly", side([at(length - 0.0004, d0 - over), at(length + plate, d0 - over * 0.8), at(length + plate, d1 + over * 0.8), at(length - 0.0004, d1 + over)], half_width + 0.0026), bevel=0.0014)
    r, case, whole, neck, bullet = round_
    z, y = at(start, d1)
    two_rounds(m, z + 0.0012, y + 0.0015, half_width - 0.0004, r, case, whole, neck, bullet)
    return side([at(0.004, d0 - 0.0009), at(length + 0.03, d0 - 0.0009), at(length + 0.03, d1 + 0.0009), at(0.004, d1 + 0.0009)], half_width + 0.0009, zone="bore")


def slide(gun, section, outline, port, barrel, front_z, zone, travel, bottom=-0.0040, breech=0.0, guide=-0.0085, back=(), fore=(), slant=0.0, muzzle="steel"):
    """
    A pistol's slide, open to the barrel at its port and its front, and the barrel and the spring's
    guide that stay with the frame. section is its (x, y) outline from the front, outline its (z, y)
    outline from the side; back and fore are its grooves: (first z, last z, pitch, low, high).
    """
    zs = [p[0] for p in outline]
    half = max(p[0] for p in section)
    top_y = max(p[1] for p in section)
    s = gun.moving("Slide", travel=(0, 0, -travel))
    c = Carve(zone, front(section, min(zs) - 0.001, max(zs) + 0.001))
    c.keep(side(outline, 0.05))
    c.cut(tube(breech, front_z + 0.02, barrel + 0.0004, segs=28, zone="bore"))
    c.cut(box(-0.0085, 0.0085, -0.05, bottom, breech + 0.004, max(zs) - 0.0070, zone="bore"))
    if port:
        z0, z1, y0 = port
        c.cut(side(block(z0, z1, y0, top_y + 0.02, 0.0016), -0.0065, 0.05, zone="bore"))
    for z0, z1, pitch, y0, y1 in [q for q in (back, fore) if q]:
        for z in row(z0, z1, pitch):
            for sx in (1, -1):
                c.cut(side([(z, y0), (z + pitch * 0.48, y0), (z + pitch * 0.48 + slant, y1), (z + slant, y1)], min(sx * (half - 0.0006), sx * 0.05), max(sx * (half - 0.0006), sx * 0.05)))
    c.into(s, bevel=0.0009)
    b = gun.body
    c = Carve(muzzle, tube(breech - 0.0010, front_z, barrel, segs=32))
    if port:
        c.add(box(-0.0062, half - 0.0020, port[2] + 0.0004, top_y - 0.0007, port[0] + 0.0006, port[1] - 0.0008))
    bore_hole(c, front_z, barrel * 0.68)
    c.into(b, bevel=0.0005)
    b.put("steel", tube(breech + 0.01, max(zs) - 0.0040, 0.0032, y=guide, segs=14), bevel=0.0005)
    return s


def two_rounds(piece, z_back, y, half_width, r, case, length, neck=0.72, bullet=0.65):
    """The rounds showing at the top of a magazine, one to each side."""
    x = max(half_width - r - 0.0012, 0.0)
    cartridge(piece, (x * 0.55, y, z_back), r, case, length, neck, bullet)
    cartridge(piece, (-x * 0.55, y - r * 1.55, z_back), r, case, length, neck, bullet)


def post_sight(piece, z, y0, y1, zone="blued", ears=None, base=None, dot=True):
    """A front post, with wings round it: ears = (half gap, top, thickness, half length)."""
    piece.put(zone, rod((0, y0, z), (0, y1, z), 0.0013, 0.0009, segs=10), bevel=0.0002)
    if dot:
        piece.put("glow", box(-0.0008, 0.0008, y1 - 0.0022, y1 - 0.0004, z - 0.0016, z - 0.0009), bevel=0)
    if ears:
        gap, high, thick, long_ = ears
        for s in (-1, 1):
            piece.put(zone, side([(z - long_, y0 - 0.002), (z - long_ * 0.55, high, 0.0012), (z + long_ * 0.55, high, 0.0012), (z + long_, y0 - 0.002)],
                                 min(s * gap, s * (gap + thick)), max(s * gap, s * (gap + thick))), bevel=0.0005)


def notch_sight(piece, z, y_top, zone="blued", width=0.019, height=0.008, notch=0.0036, thick=0.0045, dots=False):
    """A rear sight's notch."""
    w = width / 2
    c = Carve(zone, front([(-w, y_top - height), (w, y_top - height), (w, y_top, 0.0012), (-w, y_top, 0.0012)], z - thick / 2, z + thick / 2))
    c.cut(front([(-notch / 2, y_top - height * 0.42, notch * 0.3), (notch / 2, y_top - height * 0.42, notch * 0.3), (notch / 2, y_top + 0.01), (-notch / 2, y_top + 0.01)], z - 0.02, z + 0.02))
    c.into(piece, bevel=0.0003)
    if dots:
        for s in (-1, 1):
            piece.put("glow", rod((s * (notch / 2 + 0.0025), y_top - height * 0.35, z - thick / 2 - 0.0002), (s * (notch / 2 + 0.0025), y_top - height * 0.35, z), 0.0009, segs=10), bevel=0)


def telescope(piece, z0, z1, y, tube_r=0.0127, objective=0.024, eye=0.0195, rings=(), rail_y=None, zone="anod_dark", hood=0.0):
    """A riflescope: eyepiece, magnification ring, tube, turrets, bell and coated lenses."""
    L = z1 - z0
    prof = [(z0, 0), (z0, eye - 0.0012), (z0 + 0.0012, eye), (z0 + L * 0.115, eye), (z0 + L * 0.125, eye - 0.001), (z0 + L * 0.13, eye - 0.001),
            (z0 + L * 0.135, eye * 0.985), (z0 + L * 0.185, eye * 0.93), (z0 + L * 0.225, tube_r), (z0 + L * 0.66, tube_r), (z0 + L * 0.79, objective * 0.96),
            (z0 + L * 0.81, objective), (z1 - 0.0012, objective), (z1, objective - 0.0012), (z1, 0)]
    c = Carve(zone, turned_part(prof, y=y, segs=40))
    c.cut(tube(z1 - 0.010 - hood, z1 + 0.01, objective - 0.0026, y=y, segs=40, zone="poly"), tube(z0 - 0.01, z0 + 0.006, eye - 0.0028, y=y, segs=40, zone="poly"))
    c.into(piece, bevel=0.0005, segs=2, angle=40)
    piece.put("glass", turned_part([(z1 - 0.0115 - hood, 0), (z1 - 0.0115 - hood, objective - 0.0027), (z1 - 0.0090 - hood, objective - 0.0027), (z1 - 0.0068 - hood, objective * 0.5), (z1 - 0.0062 - hood, 0)], y=y, segs=36), bevel=0)
    piece.put("glass", turned_part([(z0 + 0.0072, 0), (z0 + 0.0072, eye - 0.003), (z0 + 0.0048, eye - 0.003), (z0 + 0.0036, eye * 0.5), (z0 + 0.0032, 0)], y=y, segs=36), bevel=0)
    # The magnification ring, ribbed.
    zr = z0 + L * 0.155
    c = Carve(zone, tube(zr - 0.008, zr + 0.008, eye * 0.985 + 0.0012, y=y, segs=36))
    for k in range(18):
        a = 2 * math.pi * k / 18
        q = eye * 0.985 + 0.0016
        c.cut(tube(zr - 0.02, zr + 0.02, 0.0009, x=math.cos(a) * q, y=y + math.sin(a) * q, segs=6))
    c.into(piece, bevel=0.0003, segs=1)
    # The turrets.
    zc = z0 + L * 0.45
    piece.put(zone, box(-tube_r * 0.96, tube_r * 0.96, y - tube_r * 0.96, y + tube_r * 0.96, zc - 0.0165, zc + 0.0165), bevel=0.0035, segs=3)
    for a, b, high in (((0, 1), 0.0105, 0.013), ((1, 0), 0.0105, 0.012), ((-1, 0), 0.0095, 0.008)):
        dx, dy = a
        p0 = Vector((dx * tube_r * 0.8, y + dy * tube_r * 0.8, zc))
        p1 = p0 + Vector((dx, dy, 0)) * (tube_r * 0.2 + 0.0025)
        p2 = p1 + Vector((dx, dy, 0)) * high
        piece.put(zone, rod(p0, p1, b * 0.8, segs=24), bevel=0.0004)
        c = Carve(zone, rod(p1, p2, b, segs=32))
        for k in range(16):
            t = 2 * math.pi * k / 16
            off = Vector((dy * math.cos(t), dx * math.cos(t), math.sin(t))) * (b + 0.0004)
            c.cut(rod(p1 + off + (p2 - p1) * 0.12, p2 + off + (p2 - p1), 0.0008, segs=6))
        c.into(piece, bevel=0.0005, segs=2)
    if rail_y is not None:
        for zr in rings:
            c = Carve(zone, tube(zr - 0.009, zr + 0.009, tube_r + 0.0042, y=y, segs=36), box(-0.0125, 0.0125, rail_y + 0.001, y - tube_r * 0.4, zr - 0.009, zr + 0.009),
                      box(-0.0135, 0.0135, rail_y - 0.004, rail_y + 0.0055, zr - 0.010, zr + 0.010), box(-tube_r - 0.0085, tube_r + 0.0085, y - 0.0032, y + 0.0032, zr - 0.009, zr + 0.009))
            c.cut(box(-0.03, 0.03, y - 0.0004, y + 0.0004, zr - 0.02, zr + 0.02), tube(zr - 0.02, zr + 0.02, tube_r - 0.0002, y=y, segs=36))
            c.into(piece, bevel=0.0006)
            for s in (-1, 1):
                for dz in (-0.0045, 0.0045):
                    screw(piece, (s * (tube_r + 0.0058), y + 0.0032, zr + dz), 0.0021, out=1, side_axis="y", zone="blued")
            piece.put("blued", rod((-0.016, rail_y + 0.0008, zr), (0.0175, rail_y + 0.0008, zr), 0.0036, segs=6), bevel=0.0005)


def side_marks(gun, side_, z, y, maker, model, calibre=None, serial=None, h=0.0030, ink="cut"):
    """The maker's lines on a receiver."""
    lines = [t for t in (maker, model, calibre, serial) if t]
    for i, words in enumerate(lines):
        gun.marks.text(side_, z, y - i * h * 1.55, h if i < 2 else h * 0.8, words, ink)


# ---------------------------------------------------------------------------- the M4A1

def m4a1():
    g = Firearm("ar_m4a1")
    b, k = g.body, g.marks
    # Upper receiver: round about the bore, flat on top, with the ejection port cut through to the bolt carrier.
    up = [(-0.0070, -0.0160, 0.002), (0.0070, -0.0160, 0.002), (0.0136, -0.0090, 0.007), (0.0136, 0.0085, 0.006), (0.0090, 0.0176, 0.002),
          (-0.0090, 0.0176, 0.002), (-0.0136, 0.0085, 0.006), (-0.0136, -0.0090, 0.007)]
    c = Carve("anod", front(up, -0.1055, 0.0745), tube(0.0600, 0.0745, 0.0158))
    # The raised fence behind the port that throws the brass forward, and the forward assist's housing.
    c.add(side([(-0.0700, 0.0100, 0.002), (-0.0600, 0.0110, 0.003), (-0.0475, 0.0060, 0.002), (-0.0475, -0.0040, 0.002), (-0.0640, -0.0045, 0.002)], 0.008, 0.0200))
    c.add(rod((0.0070, -0.0010, -0.0560), (0.0205, -0.0030, -0.0850), 0.0068, segs=24))
    c.cut(side(block(-0.0455, 0.0215, -0.0052, 0.0085, 0.0025), 0.0085, 0.03, zone="bore"))
    c.cut(tube(0.0600, 0.09, 0.0112, segs=28, zone="blued"))
    c.into(b, bevel=0.0008)
    b.put("steel", tube(-0.060, 0.024, 0.0102, y=0.0012, segs=28), bevel=0.0005)
    b.put("blued", box(0.0075, 0.0106, -0.0010, 0.0040, -0.030, -0.004), bevel=0.0004)
    # The port's cover, hanging open under it on its rod.
    b.put("blued", rod((0.0148, -0.0072, -0.0465), (0.0148, -0.0072, 0.0225), 0.0011, segs=8), bevel=0)
    c = Carve("stamped", box(0.0142, 0.0153, -0.0212, -0.0078, -0.0440, 0.0200, rot=(0, 0, -7)))
    c.add(box(0.0147, 0.0163, -0.0165, -0.0120, -0.0360, 0.0120, rot=(0, 0, -7)))
    c.into(b, bevel=0.0004)
    # Forward assist.
    c = Carve("blued", rod((0.0190, -0.0028, -0.0815), (0.0226, -0.0033, -0.0895), 0.0056, segs=28))
    for t in range(14):
        a = 2 * math.pi * t / 14
        q = Vector((math.cos(a) * 0.9, math.sin(a), 0.42 * math.cos(a))) * 0.0058
        c.cut(rod(Vector((0.0180, -0.0027, -0.0790)) + q, Vector((0.0236, -0.0035, -0.0918)) + q, 0.0006, segs=6))
    c.into(b, bevel=0.0004)
    rail(b, -0.1040, 0.0735, 0.0170, "anod")
    # The charging handle.
    ch = g.moving("Charge", travel=(0, 0, -0.062))
    c = Carve("anod_dark", top([(-0.1105, -0.0195, 0.002), (-0.1045, -0.0215, 0.002), (-0.1025, -0.0150, 0.001), (-0.1040, -0.0055, 0.002), (-0.0500, -0.0050), (-0.0500, 0.0050),
                                (-0.1040, 0.0055, 0.002), (-0.1025, 0.0150, 0.001), (-0.1045, 0.0215, 0.002), (-0.1105, 0.0195, 0.002), (-0.1155, 0.0080, 0.004), (-0.1155, -0.0080, 0.004)], 0.0085, 0.0162))
    for zz in (-0.1088, -0.1068):
        c.cut(box(-0.03, -0.0095, 0.0153, 0.02, zz, zz + 0.0008), box(0.0095, 0.03, 0.0153, 0.02, zz, zz + 0.0008))
    c.into(ch, bevel=0.0007)
    ch.put("blued", box(-0.0235, -0.0125, 0.0092, 0.0155, -0.1062, -0.1010), bevel=0.0009)

    # Lower receiver: the magazine well with its flared mouth, the fences, the pins.
    lower = [(0.0975, -0.0150), (0.0985, -0.0300, 0.004), (0.0935, -0.0360, 0.004), (0.0985, -0.0690, 0.002), (0.0955, -0.0722, 0.002), (0.0290, -0.0722, 0.002), (0.0285, -0.0660, 0.002),
             (0.0305, -0.0540, 0.004), (0.0300, -0.0515, 0.002), (-0.0300, -0.0505), (-0.0560, -0.0505, 0.004), (-0.0820, -0.0405, 0.010), (-0.1075, -0.0365, 0.003), (-0.1075, -0.0150)]
    c = Carve("anod", side(lower, 0.0108), side([(0.0980, -0.0360, 0.003), (0.0985, -0.0722, 0.002), (0.0290, -0.0722, 0.002), (0.0290, -0.0300, 0.004), (0.0900, -0.0300, 0.004)], 0.0132))
    c.add(tube(-0.1090, -0.0880, 0.0172, y=-0.0025, segs=36))
    c.add(side([(0.0230, -0.0225, 0.004), (0.0420, -0.0225, 0.004), (0.0420, -0.0400, 0.004), (0.0230, -0.0400, 0.004)], 0.010, 0.0140))       # round the magazine catch
    c.add(side([(0.0700, -0.0160, 0.002), (0.0975, -0.0160, 0.002), (0.0975, -0.0290, 0.005), (0.0800, -0.0290, 0.005)], 0.0128))                # the pivot pin's boss
    c.cut(box(-0.0096, 0.0096, -0.09, -0.0300, 0.0335, 0.0935, zone="bore"))
    c.cut(pin(0.0126, 0.03, -0.0312, 0.0325, 0.0052, segs=24))
    c.cut(tube(-0.13, -0.0870, 0.0149, y=-0.0025, segs=36))
    c.into(b, bevel=0.0009)
    c = Carve("blued", pin(0.0110, 0.0144, -0.0312, 0.0325, 0.0045, segs=24))
    for dy in (-0.0024, -0.0008, 0.0008, 0.0024):
        c.cut(box(0.0139, 0.02, -0.0312 + dy - 0.0003, -0.0312 + dy + 0.0003, 0.02, 0.045))
    c.into(b, bevel=0.0003)
    # On the left: the bolt catch, the selector.
    c = Carve("blued", side([(0.0160, -0.0080, 0.003), (0.0250, -0.0080, 0.003), (0.0245, -0.0200, 0.002), (0.0225, -0.0370, 0.003), (0.0165, -0.0370, 0.003), (0.0170, -0.0200, 0.002)], -0.0168, -0.0120))
    for zz in (-0.012, -0.0145, -0.017):
        c.cut(box(-0.02, -0.0163, zz - 0.0004, zz + 0.0004, 0.01, 0.03))
    c.into(b, bevel=0.0008)
    for s in (1, -1):
        b.put("blued", pin(0.0100 * s, 0.0122 * s, -0.0275, -0.0400, 0.0050, segs=24), bevel=0.0005)
    b.put("blued", side([(-0.0400, -0.0238, 0.003), (-0.0225, -0.0250, 0.002), (-0.0215, -0.0290, 0.002), (-0.0400, -0.0315, 0.004), (-0.0445, -0.0275, 0.003)], -0.0168, -0.0118), bevel=0.0009)
    for z, y, r in ((0.0880, -0.0222, 0.0034), (-0.0960, -0.0235, 0.0034), (-0.0080, -0.0345, 0.0021), (0.0125, -0.0285, 0.0021)):
        w = 0.0133 if z > 0.08 else 0.0113
        b.put("blued", pin(-w, w, y, z, r, segs=20), bevel=0.0004)
    guard(b, -0.0285, 0.0320, -0.0490, -0.0725, "anod", half_width=0.0050, thick=0.0030, r=0.007, r_back=0.007)
    trigger(g, 0.0005, -0.0500, 0.0205)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0500), 0.044, 0.095, 22, "stipple", half_width=0.0140, groove=0.0012, square=2.7, top_width=0.0108))

    # Behind: the receiver extension, its castle nut, and the sliding stock.
    b.put("anod_dark", tube(-0.2880, -0.1080, 0.0146, y=-0.0025, segs=32), bevel=0.0008)
    c = Carve("blued", tube(-0.1165, -0.1095, 0.0180, y=-0.0025, segs=36))
    for t in range(6):
        a = math.pi * t / 3 + 0.3
        c.cut(tube(-0.13, -0.1125, 0.0024, x=math.cos(a) * 0.0186, y=-0.0025 + math.sin(a) * 0.0186, segs=12))
    c.into(b, bevel=0.0005)
    s = g.stock
    B = -0.3450
    c = Carve("poly", side([(-0.2010, 0.0170, 0.003), (-0.2150, 0.0205, 0.012), (B + 0.004, 0.0225, 0.004), (B, 0.0205, 0.003), (B, -0.0980, 0.005), (B + 0.0120, -0.1010, 0.008), (B + 0.0330, -0.0800, 0.014),
                            (-0.2600, -0.0370, 0.016), (-0.2360, -0.0265, 0.006), (-0.2010, -0.0225, 0.004)], 0.0220))
    c.keep(front([(-0.0200, 0.0100, 0.012), (-0.0110, 0.0240, 0.006), (0.0110, 0.0240, 0.006), (0.0200, 0.0100, 0.012), (0.0200, -0.0180, 0.010), (0.0128, -0.0330, 0.012), (0.0112, -0.1050), (-0.0112, -0.1050),
                  (-0.0128, -0.0330, 0.012), (-0.0200, -0.0180, 0.010)], -0.40, -0.10))
    c.cut(tube(-0.32, -0.10, 0.0149, y=-0.0025, segs=36, zone="bore"))
    c.cut(side([(-0.3360, -0.0330, 0.004), (-0.3360, -0.0760, 0.006), (-0.3230, -0.0700, 0.008), (-0.2800, -0.0370, 0.005), (-0.2850, -0.0330, 0.004)], 0.03))
    for z in row(-0.3260, -0.2280, 0.0065):
        for s_ in (1, -1):
            c.cut(box(min(s_ * 0.0193, s_ * 0.03), max(s_ * 0.0193, s_ * 0.03), -0.0110, 0.0070, z - 0.0012, z + 0.0012))
    c.into(s, bevel=0.0012, segs=2)
    c = Carve("rubber", side([(B + 0.0010, 0.0215, 0.002), (B - 0.0080, 0.0205, 0.004), (B - 0.0105, -0.0350, 0.05), (B - 0.0060, -0.0980, 0.004), (B + 0.0010, -0.0990, 0.002)], 0.0165))
    for y in row(-0.092, 0.016, 0.0068):
        c.cut(box(-0.03, 0.03, y - 0.0012, y + 0.0012, B - 0.02, B - 0.0050))
    c.into(s, bevel=0.0012)
    s.put("poly", side([(-0.2480, -0.0240), (-0.2520, -0.0365, 0.003), (-0.2130, -0.0330, 0.003), (-0.2080, -0.0240)], 0.0062), bevel=0.0012)
    s.put("steel", pin(-0.0075, 0.0075, -0.0288, -0.2200, 0.0018), bevel=0.0003)

    # The rail system round the barrel: four rails, and between them the vents.
    c = Carve("anod", front([(-0.0095, -0.0262, 0.001), (0.0095, -0.0262, 0.001), (0.0262, -0.0095, 0.001), (0.0262, 0.0095, 0.001), (0.0095, 0.0262, 0.001), (-0.0095, 0.0262, 0.001), (-0.0262, 0.0095, 0.001), (-0.0262, -0.0095, 0.001)], 0.0850, 0.2530))
    c.cut(tube(0.05, 0.30, 0.0188, segs=32, zone="bore"))
    for z in row(0.0900, 0.2480, 0.0225):
        for a in (45, 135, 225, 315):
            t = math.radians(a)
            d = Vector((math.cos(t), math.sin(t), 0))
            slot = box(0.012, 0.035, -0.0042, 0.0042, z - 0.0065, z + 0.0065)
            c.cut(turned(slot, (0, 0, a)))
    c.into(b, bevel=0.0007, segs=1)
    for face in ("top", "bottom", "left", "right"):
        rail(b, 0.0860, 0.2520, 0.0260, "anod", face=face)
    b.put("anod_dark", turned_part([(0.0725, 0), (0.0725, 0.0205), (0.0745, 0.0290), (0.0800, 0.0300), (0.0845, 0.0285), (0.0850, 0)], segs=44), bevel=0.0006)
    b.put("steel", tube(0.0745, 0.2700, 0.0092, segs=24), bevel=0.0)
    b.put("steel", tube(0.2300, 0.2760, 0.0024, y=0.0165, segs=10), bevel=0)

    # The front sight tower, over the gas block.
    f = 0.2580
    c = Carve("blued", side([(f - 0.0010, -0.0135, 0.002), (f + 0.0340, -0.0135, 0.002), (f + 0.0340, 0.0125, 0.002), (f + 0.0245, 0.0530, 0.003), (f + 0.0210, 0.0690, 0.0015), (f + 0.0105, 0.0690, 0.0015), (f + 0.0075, 0.0530, 0.003), (f - 0.0010, 0.0150, 0.002)], 0.0068))
    c.add(tube(f - 0.0010, f + 0.0100, 0.0138, segs=32), tube(f + 0.0240, f + 0.0340, 0.0138, segs=32))
    c.add(box(-0.0038, 0.0038, -0.0265, -0.0120, f + 0.0130, f + 0.0310))
    c.cut(side([(f + 0.0060, 0.0190, 0.002), (f + 0.0270, 0.0190, 0.002), (f + 0.0195, 0.0440, 0.003), (f + 0.0125, 0.0440, 0.003)], 0.02))
    c.cut(box(-0.0038, 0.0038, 0.0535, 0.09, f - 0.01, f + 0.04), pin(-0.02, 0.02, -0.0200, f + 0.0270, 0.0018))
    c.cut(side([(f + 0.0110, -0.0125), (f + 0.0230, -0.0125), (f + 0.0230, 0.0125), (f + 0.0110, 0.0125)], 0.0125, 0.03), side([(f + 0.0110, -0.0125), (f + 0.0230, -0.0125), (f + 0.0230, 0.0125), (f + 0.0110, 0.0125)], -0.03, -0.0125))
    c.into(b, bevel=0.0007)
    post_sight(b, f + 0.0158, 0.0500, 0.0660)
    for z in (f + 0.0045, f + 0.0290):
        b.put("steel", pin(-0.0072, 0.0072, -0.0112, z, 0.0015), bevel=0.0002)
    c = Carve("blued", side(block(f - 0.0005, f + 0.0100, -0.0250, -0.0120, 0.003), 0.0022)).cut(pin(-0.01, 0.01, -0.0195, f + 0.0048, 0.0022))
    c.into(b, bevel=0.0004)
    # The barrel ahead of it, with the step cut for a launcher, and the birdcage.
    b.put("barrel", turned_part([(f + 0.0340, 0), (f + 0.0340, 0.0096), (0.3200, 0.0096), (0.3230, 0.0078), (0.3600, 0.0078), (0.3630, 0.0096), (0.4080, 0.0094), (0.4080, 0)], segs=32), bevel=0.0003)
    b.put("steel", tube(0.4080, 0.4115, 0.0102, segs=28), bevel=0.0004)
    c = Carve("blued", turned_part([(0.4115, 0), (0.4115, 0.0098), (0.4140, 0.0112), (0.4585, 0.0112), (0.4600, 0.0100), (0.4600, 0)], segs=36))
    c.cut(tube(0.4160, 0.47, 0.0068, segs=24, zone="bore"))
    for a in (30, 90, 150, 210, 330):
        c.cut(turned(box(0.0040, 0.02, -0.0016, 0.0016, 0.4240, 0.4480), (0, 0, a)))
    c.cut(box(0.0094, 0.02, -0.009, 0.009, 0.4150, 0.4205), box(-0.02, -0.0094, -0.009, 0.009, 0.4150, 0.4205))
    c.into(b, bevel=0.0004)

    # The folding rear sight.
    i = g.irons
    c = Carve("anod_dark", side([(-0.1000, 0.0261, 0.001), (-0.0720, 0.0261, 0.001), (-0.0720, 0.0320, 0.002), (-0.0800, 0.0365, 0.003), (-0.1000, 0.0365, 0.002)], 0.0135))
    c.cut(box(-0.0078, 0.0078, 0.0325, 0.05, -0.0960, -0.06))
    c.into(i, bevel=0.0007)
    # (A thin ghost ring on a slim leaf: the target shows through it, and to both sides of it.)
    c = Carve("anod_dark", front([(-0.0074, 0.0300, 0.001), (0.0074, 0.0300, 0.001), (0.0074, 0.0400, 0.003), (0.0030, 0.0470, 0.004), (0.0030, 0.0620), (-0.0030, 0.0620), (-0.0030, 0.0470, 0.004), (-0.0074, 0.0400, 0.003)], -0.0910, -0.0865), tube(-0.0910, -0.0865, 0.0074, y=0.0660, segs=40))
    c.cut(tube(-0.11, -0.07, 0.0058, y=0.0660, segs=36))
    c.into(i, bevel=0.0006)
    i.put("blued", pin(-0.0150, 0.0165, 0.0325, -0.0885, 0.0024), pin(0.0135, 0.0195, 0.0325, -0.0885, 0.0052, segs=24), bevel=0.0005)

    # Thirty rounds in an aluminium magazine.
    m = g.mag
    M = BananaMag(0.0920, 0.0350, -0.0330, 0.1850, 0.60)
    c = Carve("anod", side(M.strip(0, 1, 0, 1), 0.0113))
    for s_ in (1, -1):
        for k0, k1 in ((0.10, 0.30), (0.40, 0.60), (0.70, 0.90)):
            c.cut(side(M.strip(k0, k1, 0.30, 0.94), min(s_ * 0.0106, s_ * 0.02), max(s_ * 0.0106, s_ * 0.02)))
    c.cut(box(-0.0095, 0.0095, -0.040, -0.02, 0.0365, 0.0905, zone="bore"))
    c.into(m, bevel=0.0009)
    m.put("anod_dark", side(M.floor(0.0022, 0.0045), 0.0128), bevel=0.0009)
    two_rounds(m, 0.0372, -0.0300, 0.0100, 0.0048, 0.0445, 0.0530, 0.67, 0.60)

    side_marks(g, "L", 0.0640, -0.0420, "NXTBIT ARMS", "RECOIL M4A1", "CAL. 5.56 MM", "NB 004127", 0.0030)
    k.text("R", 0.0640, -0.0520, 0.0024, "PROPERTY OF RECOIL")
    k.text("L", -0.0400, -0.0205, 0.0022, "SAFE", "white")
    k.text("L", -0.0520, -0.0275, 0.0022, "SEMI", "white")
    k.text("L", -0.0400, -0.0365, 0.0022, "AUTO", "red")
    g.point("Muzzle", (0, 0, 0.4600))
    g.point("Eye", (0, 0.0660, -0.1700))
    g.point("Rail", (0, 0.0265, -0.0350))
    g.point("Under", (0, -0.0355, 0.1885))
    g.point("Side", (0.0355, 0, 0.1685))
    g.point("Support", (0, -0.0355, 0.1735), (0, 1, 0))
    g.point("Mag", (0, -0.0700, 0.0630), (0, 1, 0))
    g.point("Butt", (0, -0.0200, -0.3550))
    return g


# ---------------------------------------------------------------------------- the AK-47

def ak47():
    g = Firearm("ar_ak47")
    b, k = g.body, g.marks
    # The stamped receiver, its ejection port open to the bolt carrier.
    c = Carve("stamped", side([(-0.1330, -0.0370, 0.003), (0.1180, -0.0370, 0.002), (0.1180, 0.0125), (-0.1330, 0.0125)], 0.0158))
    c.cut(box(0.0060, 0.03, 0.0010, 0.02, -0.0260, 0.0700, zone="bore"), box(-0.0125, 0.0125, -0.05, -0.02, 0.0350, 0.1010, zone="bore"))
    for s_ in (1, -1):       # the dimples over the magazine
        c.cut(side(block(0.0480, 0.0860, -0.0310, -0.0220, 0.003), min(s_ * 0.0151, s_ * 0.02), max(s_ * 0.0151, s_ * 0.02)))
    c.into(b, bevel=0.0009)
    # Its cover, ribbed across, cut away on the right.
    arch = [(-0.0150, 0.0090), (-0.0150, 0.0205, 0.009), (-0.0085, 0.0310, 0.008), (0.0085, 0.0310, 0.008), (0.0150, 0.0205, 0.009), (0.0150, 0.0090)]
    c = Carve("stamped", front(arch, -0.1310, 0.0860))
    for z in (-0.1000, -0.0560, -0.0120, 0.0320):
        c.add(front([(x * 1.045, y + (0.0008 if y > 0.015 else 0)) + tuple(r) for x, y, *r in arch], z - 0.0030, z + 0.0030))
    c.cut(side([(-0.0270, 0.0000), (0.0720, 0.0000), (0.0720, 0.0180, 0.004), (-0.0200, 0.0180, 0.006), (-0.0270, 0.0120, 0.003)], 0.0040, 0.03, zone="bore"))
    c.into(b, bevel=0.0009)
    b.put("stamped", side([(-0.1330, 0.0080), (-0.1330, 0.0225, 0.004), (-0.1385, 0.0200, 0.002), (-0.1385, 0.0080)], 0.0050), bevel=0.0009)
    bolt = g.moving("Bolt", travel=(0, 0, -0.0780))
    bolt.put("steel", side([(-0.0280, 0.0015), (0.0740, 0.0015), (0.0740, 0.0165, 0.003), (-0.0180, 0.0165, 0.004), (-0.0280, 0.0110)], 0.0030, 0.0118), bevel=0.0007)
    c = Carve("steel", rod((0.0080, 0.0085, 0.0600), (0.0330, 0.0085, 0.0600), 0.0037, segs=20), loft([(0.0085, 0.0600, 0, 0.0052, 0.0046, 0.0046, 2.4, 0.0300), (0.0085, 0.0655, 0, 0.0048, 0.0042, 0.0042, 2.4, 0.0300)], segs=16, ends=(0.003, 0.003)))
    c.into(bolt, bevel=0.0004)
    # The long selector lever, with its finger tab.
    c = Carve("stamped", side([(-0.1010, -0.0030, 0.006), (-0.0840, -0.0010, 0.004), (0.0220, 0.0000, 0.003), (0.0270, -0.0040, 0.003), (0.0250, -0.0100, 0.003), (-0.0100, -0.0075, 0.006), (-0.0820, -0.0150, 0.006), (-0.1000, -0.0145, 0.006)], 0.0160, 0.0173))
    c.add(box(0.0165, 0.0205, -0.0100, -0.0080, 0.0050, 0.0230), pin(0.0155, 0.0188, -0.0085, -0.0920, 0.0050))
    c.into(b, bevel=0.0005)
    # The sight block, its ramp and leaf.
    c = Carve("blued", side([(0.0850, -0.0050), (0.0850, 0.0330, 0.003), (0.0930, 0.0350, 0.002), (0.1450, 0.0345, 0.003), (0.1520, 0.0290, 0.003), (0.1520, 0.0060, 0.003), (0.1260, -0.0120, 0.003)], 0.0128))
    c.cut(box(-0.0068, 0.0068, 0.0330, 0.05, 0.0900, 0.1480))
    c.into(b, bevel=0.0011)
    c = Carve("blued", side([(0.0925, 0.0365), (0.1400, 0.0343), (0.1405, 0.0322), (0.1460, 0.0322), (0.1460, 0.0365), (0.0980, 0.0398), (0.0965, 0.0455, 0.001), (0.0925, 0.0455, 0.001)], 0.0062), box(-0.0095, 0.0095, 0.0355, 0.0405, 0.1080, 0.1170))
    c.cut(front([(-0.0019, 0.0418, 0.0005), (0.0019, 0.0418, 0.0005), (0.0019, 0.06), (-0.0019, 0.06)], 0.08, 0.10))
    c.into(b, bevel=0.0004)
    # The gas tube over the barrel, in its wooden upper guard, and the gas block.
    b.put("blued", tube(0.1500, 0.3330, 0.0098, y=0.0215, segs=28), bevel=0.0004)
    c = Carve("wood", loft([(0.0225, 0.1545, 0, 0.0150, 0.0130, 0.0120, 2.3), (0.0225, 0.1900, 0, 0.0158, 0.0138, 0.0120, 2.3), (0.0225, 0.2500, 0, 0.0158, 0.0138, 0.0120, 2.3), (0.0220, 0.2860, 0, 0.0148, 0.0128, 0.0120, 2.3)], segs=32, ends=(0.0012, 0.0012)))
    c.cut(box(-0.03, 0.03, -0.02, 0.0128, 0.1, 0.35))
    for z in (0.2100, 0.2360):
        c.cut(side(capsule(z, z + 0.0130, 0.0262, 0.0024), 0.03, zone="bore"))
    c.into(b, bevel=0.0006)
    for z in (0.1535, 0.2880):
        b.put("stamped", tube(z - 0.0025, z + 0.0025, 0.0152, y=0.0220, segs=32), bevel=0.0006)
    c = Carve("blued", side([(0.3240, 0.0110, 0.002), (0.3240, 0.0320, 0.003), (0.3420, 0.0320, 0.004), (0.3560, 0.0120, 0.004), (0.3640, 0.0110, 0.002), (0.3640, -0.0125, 0.002), (0.3400, -0.0125, 0.002), (0.3400, 0.0050, 0.003)], 0.0100), tube(0.3400, 0.3640, 0.0136, segs=28), tube(0.3240, 0.3420, 0.0122, y=0.0215, segs=28))
    c.cut(pin(-0.03, 0.03, -0.0075, 0.3580, 0.0016))
    c.into(b, bevel=0.0009)
    b.put("steel", pin(-0.0108, 0.0108, 0.0125, 0.3500, 0.0020), bevel=0.0003)
    # The wooden handguard, swelling to the palm, in its steel caps.
    c = Carve("wood", loft([(-0.0120, 0.1290, 0, 0.0180, 0.0235, 0.0215, 2.8), (-0.0120, 0.1600, 0, 0.0208, 0.0240, 0.0235, 2.8), (-0.0120, 0.2150, 0, 0.0222, 0.0240, 0.0240, 2.8), (-0.0120, 0.2700, 0, 0.0208, 0.0235, 0.0225, 2.8), (-0.0120, 0.3030, 0, 0.0178, 0.0220, 0.0195, 2.8)], segs=36, ends=(0.0010, 0.0015)))
    c.cut(tube(0.10, 0.35, 0.0098, segs=28, zone="bore"))
    for s_ in (1, -1):
        c.cut(loft([(-0.0080, z, 0, 0.0055, 0.0032, 0.0032, 2.0, s_ * 0.0262) for z in (0.1650, 0.2000, 0.2400, 0.2720)], segs=16, ends=(0.003, 0.003)))
    c.into(b, bevel=0.0005)
    c = Carve("blued", front([(-0.0168, -0.0315, 0.009), (0.0168, -0.0315, 0.009), (0.0168, 0.0020, 0.006), (-0.0168, 0.0020, 0.006)], 0.3020, 0.3140))
    c.add(tube(0.3020, 0.3180, 0.0130, segs=28))
    c.into(b, bevel=0.0011)
    b.put("stamped", front([(-0.0190, -0.0340, 0.009), (0.0190, -0.0340, 0.009), (0.0190, 0.0040, 0.006), (-0.0190, 0.0040, 0.006)], 0.1175, 0.1300), bevel=0.0011)
    # The barrel, cleaning rod, front sight and slanted brake.
    b.put("barrel", tube(0.1300, 0.4900, 0.0083, segs=28), bevel=0.0)
    b.put("steel", rod((0, -0.0158, 0.3120), (0, -0.0158, 0.4760), 0.0026, segs=12), tube(0.4760, 0.4840, 0.0036, y=-0.0158, segs=14), bevel=0.0004)
    f = 0.4430
    c = Carve("blued", tube(f, f + 0.0400, 0.0118, segs=32), side([(f + 0.0020, 0.0050), (f + 0.0060, 0.0280, 0.004), (f + 0.0100, 0.0305), (f + 0.0260, 0.0305), (f + 0.0300, 0.0280, 0.003), (f + 0.0340, 0.0050)], 0.0062), side([(f + 0.0060, -0.0060), (f + 0.0060, -0.0205, 0.002), (f + 0.0280, -0.0205, 0.002), (f + 0.0340, -0.0060)], 0.0052))
    c.cut(tube(0.40, 0.50, 0.0029, y=-0.0158, segs=14))
    c.into(b, bevel=0.0008)
    c = Carve("blued", tube(f + 0.0100, f + 0.0250, 0.0106, y=0.0430, segs=36), box(-0.0045, 0.0045, 0.0290, 0.0345, f + 0.0115, f + 0.0235))
    c.cut(tube(0.40, 0.50, 0.0080, y=0.0430, segs=32), box(-0.0048, 0.0048, 0.0480, 0.08, 0.40, 0.50))
    c.into(b, bevel=0.0004)
    post_sight(b, f + 0.0175, 0.0330, 0.0455)
    c = Carve("blued", tube(0.4840, 0.5130, 0.0102, segs=32))
    c.cut(turned(box(-0.03, 0.03, -0.03, 0.03, 0.5060, 0.56), (24, 0, 0), about=(0, 0, 0.5060)), tube(0.4950, 0.53, 0.0068, segs=24, zone="bore"))
    c.into(b, bevel=0.0006)
    # Trigger, guard, magazine catch, grip.
    guard(b, -0.0300, 0.0290, -0.0370, -0.0620, "stamped", half_width=0.0058, thick=0.0018, r=0.009)
    trigger(g, 0.0010, -0.0370, 0.0200)
    b.put("stamped", side([(0.0270, -0.0360), (0.0285, -0.0555, 0.003), (0.0335, -0.0600, 0.002), (0.0350, -0.0360)], 0.0055), bevel=0.0008)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0360), 0.042, 0.094, 24, "wood_up", half_width=0.0142, square=2.7, swell=0.0045))
    screw(b, (0, -0.1192, -0.0850), 0.0040, out=-1, side_axis="y", kind="slot")
    # The wooden stock, in the steel butt plate.
    s = g.stock
    c = Carve("wood", loft([(-0.0125, -0.1300, 0, 0.0150, 0.0185, 0.0185, 3.4), (-0.0170, -0.1650, 0, 0.0172, 0.0200, 0.0215, 3.0), (-0.0260, -0.2250, 0, 0.0186, 0.0265, 0.0290, 2.8), (-0.0420, -0.3100, 0, 0.0188, 0.0385, 0.0420, 2.8), (-0.0590, -0.3870, 0, 0.0180, 0.0510, 0.0560, 3.0)], segs=36, steps=6))
    c.into(s, bevel=0.0006)
    c = Carve("stamped", loft([(-0.0590, -0.3865, 0, 0.0186, 0.0516, 0.0566, 3.0), (-0.0592, -0.3930, 0, 0.0186, 0.0516, 0.0566, 3.0)], segs=36, steps=1, ends=(0.0, 0.0030)))
    c.into(s, bevel=0.0005)
    s.put("steel", tube(-0.3968, -0.3930, 0.0092, y=-0.0500, segs=24), bevel=0.0006)
    screw(s, (0, -0.0060, -0.3780), 0.0036, side_axis="y", kind="slot")
    c = Carve("steel", side(block(-0.3220, -0.2960, -0.0830, -0.0700, 0.004), -0.0215, -0.0190)).cut(side(block(-0.3190, -0.2990, -0.0800, -0.0730, 0.003), -0.03, 0.0))
    c.add(box(-0.0205, -0.0110, -0.0726, -0.0702, -0.3140, -0.3040))
    c.into(s, bevel=0.0006)
    # Thirty rounds in the ribbed steel magazine.
    m = g.mag
    M = BananaMag(0.0985, 0.0365, -0.0300, 0.2020, 0.300)
    c = Carve("stamped", side(M.strip(0, 1, 0, 1, 18), 0.0138))
    for s_ in (1, -1):
        for k0, k1 in ((0.09, 0.26), (0.35, 0.52), (0.61, 0.78)):
            c.cut(side(M.strip(k0, k1, 0.20, 0.95), min(s_ * 0.0127, s_ * 0.02), max(s_ * 0.0127, s_ * 0.02)))
        for t in (0.42, 0.62, 0.82):
            c.add(side(M.strip(0.02, 0.98, t - 0.012, t + 0.012, 3), min(s_ * 0.0120, s_ * 0.0142), max(s_ * 0.0120, s_ * 0.0142)))
    c.cut(box(-0.0115, 0.0115, -0.0380, 0, 0.0385, 0.0960, zone="bore"))
    c.into(m, bevel=0.0011)
    m.put("stamped", side(M.floor(0.0030, 0.0040), 0.0150), side(M.strip(0.96, 1.05, 0.16, 0.99, 12), 0.0045), bevel=0.0011)
    two_rounds(m, 0.0390, -0.0270, 0.0120, 0.0057, 0.0387, 0.0555, 0.76, 0.66)
    # The side rail an optic clamps to.
    mt = g.part("Mount")
    mt.put("anod_dark", side([(-0.0750, -0.0120, 0.003), (0.0150, -0.0120, 0.003), (0.0250, 0.0220, 0.004), (0.0250, 0.0400, 0.003), (-0.0700, 0.0400, 0.003), (-0.0700, 0.0220, 0.004)], -0.0240, -0.0165), box(-0.0240, 0.0110, 0.0335, 0.0400, -0.0700, 0.0250), bevel=0.0011)
    for z, y in ((-0.1240, -0.0060), (-0.1240, -0.0280), (-0.1140, -0.0180), (0.1060, -0.0060), (0.1060, -0.0300), (0.0960, -0.0060), (0.0230, -0.0300), (0.0200, -0.0230), (-0.0360, -0.0300)):
        k.rivet("RL", z, y, 0.0023)
    for z, y in ((-0.0070, -0.0220), (0.0090, -0.0190)):
        k.ring("RL", z, y, 0.0030)
        k.dot("RL", z, y, 0.0020, "raised")
    side_marks(g, "L", -0.0690, -0.0050, "NXTBIT ARMS", "RECOIL MODEL 47", "7.62 x 39 MM", "NB-1947-0318", 0.0030)
    k.text("R", -0.0330, 0.0045, 0.0026, "AB", "white")
    k.text("R", -0.0330, -0.0145, 0.0026, "OD", "white")
    g.point("Muzzle", (0, 0, 0.5080))
    g.point("Eye", (0, 0.0455, -0.2000))
    g.point("Rail", (0, 0.0400, -0.0300))
    g.point("Under", (0, -0.0360, 0.2350))
    g.point("Side", (0.0215, -0.0140, 0.2200))
    g.point("Support", (0, -0.0360, 0.2150), (0, 1, 0))
    g.point("Mag", (0, -0.0370, 0.0680), (0, 1, 0))
    g.point("Butt", (0, -0.0600, -0.3965))
    return g


# ---------------------------------------------------------------------------- the MP5

def mp5():
    g = Firearm("smg_mp5")
    b, k = g.body, g.marks
    # The pressed receiver, carrying the cocking tube on over the barrel.
    sect = [(-0.0145, -0.0230, 0.003), (0.0145, -0.0230, 0.003), (0.0160, -0.0100, 0.006), (0.0160, 0.0080, 0.009), (0.0100, 0.0290, 0.010), (-0.0100, 0.0290, 0.010), (-0.0160, 0.0080, 0.009), (-0.0160, -0.0100, 0.006)]
    c = Carve("anod", front(sect, -0.1240, 0.1240), front([(x * 0.93, y * 0.95 + 0.001) + tuple(r) for x, y, *r in sect], 0.1240, 0.1660))
    for s_ in (1, -1):
        for z0, z1, y, r in ((-0.1080, -0.0480, 0.0100, 0.0030), (0.0480, 0.1140, 0.0100, 0.0030), (-0.1100, 0.1140, -0.0140, 0.0022)):
            c.cut(side(capsule(z0, z1, y, r), min(s_ * 0.0151, s_ * 0.03), max(s_ * 0.0151, s_ * 0.03)))
    c.cut(side(block(-0.0310, 0.0350, 0.0005, 0.0145, 0.003), 0.0080, 0.03, zone="bore"))
    c.into(b, bevel=0.0009)
    b.put("steel", tube(-0.036, 0.040, 0.0108, y=0.0075, segs=28), bevel=0.0005)
    b.put("blued", tube(0.1600, 0.2700, 0.0104, y=0.0185, segs=32), bevel=0.0008)
    b.put("blued", turned_part([(0.2680, 0), (0.2680, 0.0112), (0.2800, 0.0112), (0.2840, 0.0090), (0.2850, 0)], y=0.0185, segs=32), bevel=0.0004)
    # The cocking handle, folded out to the left in its slot.
    k.fill("L", block(0.1750, 0.2480, 0.0170, 0.0205, 0.0015), "cut")
    ch = g.moving("Charge", travel=(0, 0, -0.0620))
    ch.put("blued", rod((-0.0070, 0.0185, 0.2420), (-0.0300, 0.0215, 0.2370), 0.0034, segs=16), bevel=0.0004)
    ch.put("poly", loft([(0.0218, 0.2300, 0, 0.0060, 0.0042, 0.0042, 2.6, -0.0320), (0.0218, 0.2380, 0, 0.0068, 0.0048, 0.0048, 2.6, -0.0325), (0.0212, 0.2450, 0, 0.0058, 0.0040, 0.0040, 2.6, -0.0315)], segs=18, ends=(0.003, 0.003)), bevel=0)
    # The trigger housing, all of a piece with its guard.
    c = Carve("poly", side([(-0.1180, -0.0200, 0.002), (-0.1180, -0.0400, 0.006), (-0.0700, -0.0480, 0.006), (-0.0300, -0.0480, 0.004), (-0.0290, -0.0690, 0.009), (0.0330, -0.0690, 0.010), (0.0350, -0.0420, 0.004), (0.0480, -0.0390, 0.003), (0.0480, -0.0200, 0.002)], 0.0170))
    c.keep(front([(-0.0170, -0.0100), (0.0170, -0.0100), (0.0170, -0.0420, 0.006), (0.0085, -0.0500, 0.006), (0.0075, -0.0800), (-0.0075, -0.0800), (-0.0085, -0.0500, 0.006), (-0.0170, -0.0420, 0.006)], -0.2, 0.2))
    c.cut(side([(-0.0260, -0.0460, 0.003), (-0.0255, -0.0655, 0.006), (0.0295, -0.0655, 0.007), (0.0310, -0.0460, 0.003)], 0.03))
    c.into(b, bevel=0.0012)
    trigger(g, 0.0000, -0.0460, 0.0180)
    for s_ in (1, -1):
        b.put("poly", side([(-0.0430, -0.0290, 0.003), (-0.0260, -0.0280, 0.002), (-0.0250, -0.0320, 0.002), (-0.0430, -0.0370, 0.004), (-0.0475, -0.0330, 0.003)], min(s_ * 0.0160, s_ * 0.0200), max(s_ * 0.0160, s_ * 0.0200)), bevel=0.0009)
    g.point("Grip", *pistol_grip(b, (-0.0260, -0.0440), 0.044, 0.090, 20, "stipple", half_width=0.0150, groove=0.0015, square=2.5, swell=0.005, flare=0.0010))
    # The magazine housing and its paddle.
    c = Carve("anod", side([(0.0470, -0.0180), (0.0470, -0.0360, 0.002), (0.1050, -0.0360, 0.002), (0.1080, -0.0180)], 0.0140))
    c.cut(box(-0.0100, 0.0100, -0.06, -0.020, 0.0540, 0.1000, zone="bore"))
    c.into(b, bevel=0.0009)
    b.put("blued", side([(0.0400, -0.0360), (0.0395, -0.0520, 0.002), (0.0420, -0.0560, 0.002), (0.0450, -0.0520, 0.002), (0.0465, -0.0360)], 0.0075), pin(-0.0162, 0.0170, -0.0290, 0.0440, 0.0040), bevel=0.0007)
    # The handguard, ribbed for the hand.
    c = Carve("poly", loft([(-0.0110, 0.1230, 0, 0.0180, 0.0170, 0.0165, 3.0), (-0.0115, 0.1400, 0, 0.0208, 0.0185, 0.0190, 2.8), (-0.0120, 0.1950, 0, 0.0222, 0.0195, 0.0192, 2.6), (-0.0115, 0.2450, 0, 0.0208, 0.0185, 0.0180, 2.6), (-0.0100, 0.2700, 0, 0.0172, 0.0160, 0.0150, 2.6)], segs=40, steps=6, ends=(0.001, 0.003)))
    c.cut(tube(0.10, 0.30, 0.0100, segs=28, zone="bore"), tube(0.10, 0.30, 0.0108, y=0.0185, segs=28))
    for z in row(0.1450, 0.2500, 0.0095):
        for s_ in (1, -1):
            c.cut(box(min(s_ * 0.0188, s_ * 0.03), max(s_ * 0.0188, s_ * 0.03), -0.0240, 0.0010, z - 0.0018, z + 0.0018))
    c.into(b, bevel=0.0007)
    # The barrel, its three lugs, and the front sight in its hood.
    b.put("barrel", tube(0.2650, 0.3150, 0.0085, segs=28), bevel=0.0003)
    c = Carve("barrel", turned_part([(0.3130, 0), (0.3130, 0.0092), (0.3215, 0.0092), (0.3220, 0.0086), (0.3220, 0)], segs=28))
    bore_hole(c, 0.3220, 0.0048)
    c.into(b, bevel=0.0004)
    for a in (90, 210, 330):
        t = math.radians(a)
        b.put("barrel", turned(box(0.0070, 0.0122, -0.0026, 0.0026, 0.2980, 0.3040), (0, 0, a)), bevel=0.0005)
    f = 0.2700
    c = Carve("blued", side([(f - 0.0080, 0.0180), (f - 0.0060, 0.0420, 0.004), (f + 0.0080, 0.0420, 0.004), (f + 0.0130, 0.0180), (f + 0.0130, -0.0130, 0.003), (f - 0.0010, -0.0130, 0.003), (f - 0.0010, 0.0100)], 0.0068), tube(f - 0.0080, f + 0.0100, 0.0112, y=0.0530, segs=36), tube(f - 0.0010, f + 0.0130, 0.0122, segs=28))
    c.cut(tube(0.2, 0.35, 0.0090, y=0.0530, segs=32), box(-0.0022, 0.0022, 0.0600, 0.08, 0.2, 0.35))
    c.into(b, bevel=0.0006)
    post_sight(b, f, 0.0430, 0.0530)
    # The drum sight.
    c = Carve("blued", side([(-0.1180, 0.0260), (-0.1160, 0.0400, 0.003), (-0.0920, 0.0400, 0.003), (-0.0880, 0.0260)], 0.0100), box(-0.0125, -0.0098, 0.0280, 0.0465, -0.1120, -0.0960), box(0.0098, 0.0125, 0.0280, 0.0465, -0.1120, -0.0960))
    c.into(b, bevel=0.0011)
    # (Its aperture stands clear of the drum as a thin ring, so the target shows round it.)
    c = Carve("blued", rod((0, 0.0385, -0.1080), (0, 0.0465, -0.1055), 0.0094, segs=36), tube(-0.1070, -0.1020, 0.0072, y=0.0530, segs=40))
    c.cut(tube(-0.13, -0.08, 0.0057, y=0.0530, segs=36))
    for t in range(12):
        a = 2 * math.pi * t / 12
        c.cut(rod((math.cos(a) * 0.0096, 0.0400, -0.1080 + math.sin(a) * 0.0096), (math.cos(a) * 0.0096, 0.0480, -0.1050 + math.sin(a) * 0.0096), 0.0010, segs=6))
    c.into(b, bevel=0.0004)
    # The sliding stock: the end cap, two rails, and the curved butt.
    s = g.stock
    c = Carve("blued", front([(-0.0165, -0.0250, 0.004), (0.0165, -0.0250, 0.004), (0.0175, 0.0060, 0.008), (0.0110, 0.0300, 0.010), (-0.0110, 0.0300, 0.010), (-0.0175, 0.0060, 0.008)], -0.1420, -0.1230))
    c.cut(side(capsule(-0.1360, -0.1290, -0.0060, 0.0030), 0.03))
    c.into(s, bevel=0.0014)
    for s_ in (1, -1):
        c = Carve("steel", side(block(-0.3450, -0.0350, -0.0100, -0.0025, 0.001), min(s_ * 0.0166, s_ * 0.0192), max(s_ * 0.0166, s_ * 0.0192)))
        c.into(s, bevel=0.0006)
    c = Carve("poly", side([(-0.3330, 0.0080, 0.006), (-0.3380, 0.0240, 0.007), (-0.3540, 0.0230, 0.008), (-0.3590, -0.0200, 0.06), (-0.3640, -0.0870, 0.007), (-0.3490, -0.0900, 0.007), (-0.3370, -0.0200, 0.03)], 0.0205))
    c.cut(box(-0.0120, 0.0120, -0.0700, -0.0350, -0.3450, -0.30))
    for y in row(-0.0800, 0.0180, 0.0074):
        c.cut(box(-0.03, 0.03, y - 0.0009, y + 0.0009, -0.38, -0.3610))
    c.into(s, bevel=0.0016)
    # Thirty rounds of 9 mm.
    m = g.mag
    M = BananaMag(0.0985, 0.0555, -0.0260, 0.2020, 0.360)
    c = Carve("blued", side(M.strip(0, 1, 0, 1, 16), 0.0114))
    for s_ in (1, -1):
        c.cut(side(M.strip(0.16, 0.36, 0.14, 0.95), min(s_ * 0.0107, s_ * 0.02), max(s_ * 0.0107, s_ * 0.02)), side(M.strip(0.62, 0.84, 0.14, 0.95), min(s_ * 0.0107, s_ * 0.02), max(s_ * 0.0107, s_ * 0.02)))
        for t in (0.36, 0.52, 0.68, 0.84):
            p = M.at(0.49, t)
            c.cut(pin(min(s_ * 0.0095, s_ * 0.02), max(s_ * 0.0095, s_ * 0.02), p[1], p[0], 0.0017, zone="brass"))
    c.cut(box(-0.0092, 0.0092, -0.033, 0, 0.0575, 0.0965, zone="bore"))
    c.into(m, bevel=0.0010)
    m.put("poly", side(M.floor(0.0030, 0.0050, 0.004), 0.0132), bevel=0.0012)
    two_rounds(m, 0.0600, -0.0230, 0.0094, 0.0049, 0.0191, 0.0296, 0.97, 0.90)
    mt = g.part("Mount")
    c = Carve("anod_dark", box(-0.0128, 0.0128, 0.0270, 0.0380, -0.0900, 0.0220))
    for z in (-0.0700, 0.0050):
        c.add(front([(-0.0190, 0.0120, 0.002), (-0.0165, 0.0100, 0.002), (-0.0150, 0.0300), (0.0150, 0.0300), (0.0165, 0.0100, 0.002), (0.0190, 0.0120, 0.002), (0.0180, 0.0340, 0.004), (-0.0180, 0.0340, 0.004)], z - 0.0090, z + 0.0090))
    c.into(mt, bevel=0.0010)
    side_marks(g, "R", 0.0800, -0.0050, "NXTBIT ARMS", "KAL. 9 MM x 19", None, None, 0.0026)
    side_marks(g, "L", 0.0050, 0.0030, "RECOIL MP5", "NB 62-88104", None, None, 0.0032)
    k.dot("RL", -0.0550, -0.0265, 0.0013, "white")
    k.dot("RL", -0.0600, -0.0330, 0.0013, "red")
    k.dot("RL", -0.0560, -0.0395, 0.0013, "red")
    for z, y in ((0.0400, -0.0300), (-0.1100, -0.0300)):
        k.ring("RL", z, y, 0.0036)
        k.dot("RL", z, y, 0.0026, "raised")
    g.point("Muzzle", (0, 0, 0.3220))
    g.point("Eye", (0, 0.0530, -0.2000))
    g.point("Rail", (0, 0.0380, -0.0350))
    g.point("Under", (0, -0.0310, 0.2200))
    g.point("Side", (0.0215, -0.0100, 0.2000))
    g.point("Support", (0, -0.0310, 0.2000), (0, 1, 0))
    g.point("Mag", (0, -0.0350, 0.0770), (0, 1, 0))
    g.point("Butt", (0, -0.0340, -0.3640))
    return g


# ---------------------------------------------------------------------------- the P90

def p90():
    g = Firearm("smg_p90")
    b, k = g.body, g.marks
    # The moulded body: the big trigger loop in front, the grip, the thumbhole behind it, the butt.
    c = Carve("poly_main", side([(-0.3000, 0.0200, 0.008), (-0.2850, 0.0312, 0.006), (0.1350, 0.0312, 0.010), (0.1760, 0.0080, 0.025), (0.1920, -0.0130, 0.012), (0.1880, -0.0360, 0.010), (0.1420, -0.0360, 0.012), (0.1230, -0.0520, 0.022),
                                 (0.1100, -0.0900, 0.018), (0.0700, -0.0960, 0.016), (-0.0100, -0.1100, 0.03), (-0.0420, -0.1200, 0.016), (-0.0800, -0.1190, 0.014), (-0.1100, -0.1030, 0.02), (-0.3000, -0.1000, 0.012)], 0.0272))
    c.keep(front([(-0.0190, 0.0315, 0.006), (0.0190, 0.0315, 0.006), (0.0272, 0.0190, 0.010), (0.0272, -0.0310, 0.016), (0.0178, -0.0500, 0.014), (0.0168, -0.1300), (-0.0168, -0.1300), (-0.0178, -0.0500, 0.014), (-0.0272, -0.0310, 0.016), (-0.0272, 0.0190, 0.010)], -0.35, 0.25))
    c.keep(top([(-0.32, -0.0230, 0.004), (-0.2900, -0.0272, 0.02), (0.1200, -0.0272, 0.04), (0.2000, -0.0180, 0.008), (0.2000, 0.0180, 0.008), (0.1200, 0.0272, 0.04), (-0.2900, 0.0272, 0.02), (-0.32, 0.0230, 0.004)], -0.15, 0.05))
    c.cut(side([(0.1000, -0.0480, 0.014), (0.0900, -0.0830, 0.012), (0.0100, -0.0920, 0.012), (-0.0310, -0.0960, 0.010), (-0.0260, -0.0400, 0.006), (0.0850, -0.0400, 0.012)], 0.05))
    c.cut(side([(-0.0700, -0.0440, 0.012), (-0.0800, -0.0960, 0.010), (-0.1180, -0.0830, 0.018), (-0.1300, -0.0580, 0.014), (-0.1160, -0.0440, 0.010)], 0.05))
    c.into(b, bevel=0.0024, segs=3)
    # Rubber at the shoulder, the join of the two halves, and the ejection chute under the butt.
    c = Carve("rubber", side([(-0.3000, 0.0160, 0.003), (-0.3065, 0.0130, 0.006), (-0.3065, -0.0940, 0.006), (-0.3000, -0.0980, 0.003)], 0.0205))
    for y in row(-0.090, 0.010, 0.0100):
        c.cut(box(-0.03, 0.03, y - 0.0015, y + 0.0015, -0.32, -0.3045))
    c.into(b, bevel=0.0012)
    k.line("RL", [(-0.2960, -0.0200), (-0.1500, -0.0200), (-0.1380, -0.0290), (0.1500, -0.0290), (0.1840, -0.0230)], 0.0007)
    k.loop("RL", [(-0.2850, -0.0320, 0.004), (-0.1700, -0.0320, 0.004), (-0.1500, -0.0880, 0.006), (-0.2850, -0.0880, 0.004)], 0.0009)
    for z in row(-0.0560, -0.0380, 0.0052):
        k.line("RL", [(z + 0.0050, -0.0580), (z - 0.0010, -0.1050)], 0.0010, "cut")
    # The upper receiver, the barrel and its shroud.
    c = Carve("anod_dark", side([(-0.1100, 0.0250), (-0.1040, 0.0310, 0.002), (0.1200, 0.0310, 0.002), (0.1560, 0.0170, 0.003), (0.1560, 0.0080), (-0.1100, 0.0080)], 0.0215))
    c.into(b, bevel=0.0009)
    b.put("barrel", tube(0.1500, 0.2100, 0.0082, segs=28), bevel=0.0003)
    c = Carve("blued", turned_part([(0.1960, 0), (0.1960, 0.0100), (0.1980, 0.0112), (0.2245, 0.0112), (0.2260, 0.0100), (0.2260, 0)], segs=32))
    c.cut(tube(0.2020, 0.24, 0.0062, segs=22, zone="bore"))
    for a in range(0, 360, 60):
        c.cut(turned(box(0.0040, 0.02, -0.0014, 0.0014, 0.2050, 0.2190), (0, 0, a + 30)))
    c.into(b, bevel=0.0004)
    ch = g.moving("Charge", travel=(0, 0, -0.0450))
    for s_ in (1, -1):
        k.fill("R" if s_ > 0 else "L", capsule(0.0040, 0.0560, 0.0120, 0.0024), "cut")
        ch.put("poly", rod((s_ * 0.0230, 0.0120, 0.0550), (s_ * 0.0330, 0.0120, 0.0550), 0.0046, segs=18), loft([(0.0120, 0.0490, 0, 0.0038, 0.0058, 0.0058, 2.6, s_ * 0.0360), (0.0120, 0.0610, 0, 0.0038, 0.0058, 0.0058, 2.6, s_ * 0.0360)], segs=16, ends=(0.002, 0.002)), bevel=0.0005)
    trigger(g, 0.0000, -0.0400, 0.0220, "poly", half_width=0.0048)
    b.put("poly", rod((0, -0.0560, -0.0080), (0, -0.0610, -0.0080), 0.0110, segs=28), bevel=0.0012)
    g.point("Grip", (0, -0.0700, -0.0520), (0, math.cos(math.radians(6)), math.sin(math.radians(6))))
    # Fifty rounds lying across the top, seen through the magazine's sides.
    m = g.mag
    c = Carve("smoke", side([(-0.2160, 0.0320, 0.002), (0.1100, 0.0320, 0.002), (0.1230, 0.0360, 0.004), (0.1230, 0.0500, 0.004), (0.1050, 0.0560, 0.003), (-0.2160, 0.0560, 0.003)], 0.0214))
    for s_ in (1, -1):
        c.cut(side(block(-0.1500, 0.0900, 0.0375, 0.0510, 0.002), min(s_ * 0.0180, s_ * 0.03), max(s_ * 0.0180, s_ * 0.03), zone="bore"))
    for z in (-0.0900, -0.0300, 0.0300):
        c.add(box(-0.0214, 0.0214, 0.0340, 0.0550, z - 0.0018, z + 0.0018))
    c.into(m, bevel=0.0010)
    for z in row(-0.1490, 0.0890, 0.0083):
        for s_ in (1, -1):
            m.put("brass", rod((s_ * 0.0040, 0.0442, z), (s_ * 0.0196, 0.0442, z), 0.0039, segs=10), bevel=0)
    m.put("smoke", rod((0, 0.0330, -0.1880), (0, 0.0585, -0.1880), 0.0205, segs=36), bevel=0.0014)
    m.put("poly", box(-0.0120, 0.0120, 0.0330, 0.0540, -0.2230, -0.2140), bevel=0.0010)
    # The bridge the sight stands on, a leg down either side of the magazine, which is drawn out from under it.
    c = Carve("anod_dark", box(-0.0256, 0.0256, 0.0568, 0.0592, -0.1080, -0.0070))
    for s_ in (1, -1):
        leg = min(s_ * 0.0224, s_ * 0.0256), max(s_ * 0.0224, s_ * 0.0256)
        c.add(side([(-0.1160, 0.0150), (-0.1080, 0.0592, 0.004), (-0.0070, 0.0592, 0.004), (0.0060, 0.0150)], *leg))
        c.cut(side([(-0.0960, 0.0300, 0.003), (-0.0930, 0.0510, 0.003), (-0.0620, 0.0510, 0.003), (-0.0620, 0.0300, 0.003)], min(0, s_ * 0.04), max(0, s_ * 0.04)))
        c.cut(side([(-0.0530, 0.0300, 0.003), (-0.0530, 0.0510, 0.003), (-0.0220, 0.0510, 0.003), (-0.0150, 0.0300, 0.003)], min(0, s_ * 0.04), max(0, s_ * 0.04)))
    c.into(b, bevel=0.0006)
    # The sight in its housing.
    i = g.irons
    c = Carve("anod_dark", side([(-0.1100, 0.0570, 0.002), (-0.1020, 0.0900, 0.008), (-0.0200, 0.0900, 0.010), (-0.0050, 0.0640, 0.006), (-0.0050, 0.0570, 0.002)], 0.0195))
    c.cut(front(block(-0.0145, 0.0145, 0.0625, 0.0858, 0.004), -0.2, 0.1))
    c.cut(side(capsule(-0.0780, -0.0420, 0.0745, 0.0030), 0.03))
    c.into(i, bevel=0.0012)
    c = Carve("blued", tube(-0.0290, -0.0265, 0.0070, y=0.0720, segs=32)).cut(tube(-0.05, 0, 0.0058, y=0.0720, segs=28))
    c.into(i, bevel=0.0003)
    i.put("blued", box(-0.0008, 0.0008, 0.0620, 0.0655, -0.0285, -0.0270), box(-0.0142, -0.0066, 0.0714, 0.0726, -0.0285, -0.0270), box(0.0066, 0.0142, 0.0714, 0.0726, -0.0285, -0.0270), bevel=0.0002)
    i.put("glow", ball((0, 0.0720, -0.0278), 0.0008, u=8, v=6), bevel=0)
    for z in (-0.0900, -0.0220):
        for s_ in (1, -1):
            screw(i, (s_ * 0.0197, 0.0640, z), 0.0026, out=s_)
    side_marks(g, "L", 0.0350, 0.0000, "NXTBIT ARMS", "RECOIL P90", "CAL. 5.7 x 28", None, 0.0034)
    side_marks(g, "R", 0.1000, -0.0040, "RECOIL P90", "NB 90-55012", None, None, 0.0030)
    g.point("Muzzle", (0, 0, 0.2260))
    g.point("Eye", (0, 0.0720, -0.2400))
    g.point("Rail", (0, 0.0580, -0.0550))
    g.point("Under", (0, -0.0360, 0.1600))
    g.point("Side", (0.0265, -0.0120, 0.1400))
    g.point("Support", (0, -0.0360, 0.1580), (0, 1, 0))
    g.point("Mag", (0, 0.0310, -0.0500), (0, -1, 0))
    g.point("Butt", (0, -0.0400, -0.3065))
    return g


ALL = {"ar_m4a1": m4a1, "ar_ak47": ak47, "smg_mp5": mp5, "smg_p90": p90}


def make(gid):
    """One gun, by its id."""
    import firearms_more
    import sidearms
    return {**ALL, **firearms_more.ALL, **sidearms.ALL}[gid]()


def ids():
    import firearms_more
    import sidearms
    return list(ALL) + list(firearms_more.ALL) + list(sidearms.ALL)
