"""
What is not a gun: the blades, the tools and the hammer, and whatever flies (rockets, grenades,
charges), at their real sizes, built from code. (The guns: firearms.py.)

Each weapon is modelled in its own frame, in metres: +z towards its point, +y up, +x to the
right, with the origin in the hand. It is one mesh named by its id in the game
(melee_katana...), with two named points, each a position and a direction:

  Grip      where the right hand holds: its direction is along the handle.
  Muzzle    the point, or the striking face.

Zones: primary is the weapon's main finish (a skin's pattern goes here), dark the secondary
finish (handles, wraps), metal bare steel (edges, guards, pommels), glow a light.
"""
import math
from mathutils import Vector

# ---------------------------------------------------------------------------- shapes

class Shape:
    """A Part with the shapes weapons are made of."""

    def __init__(self, Part, name):
        self.part = Part(name)

    @property
    def bm(self):
        return self.part.bm

    def box(self, x0, x1, y0, y1, z0, z1, zone, bevel=0.0015, segs=2, rot=(0, 0, 0), taper=None, taper_bottom=None):
        """An axis-aligned box between two corners."""
        centre = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        size = (abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))
        return self.part.box(centre, size, zone, bevel=bevel, segments=segs, rot=rot, taper=taper, taper_bottom=taper_bottom)

    def cbox(self, centre, size, zone, bevel=0.0015, segs=2, rot=(0, 0, 0), taper=None, taper_bottom=None):
        return self.part.box(centre, size, zone, bevel=bevel, segments=segs, rot=rot, taper=taper, taper_bottom=taper_bottom)

    def tube(self, z0, z1, r, zone, x=0.0, y=0.0, r2=None, segs=20, bevel=0.0):
        """A cylinder along the bore's direction."""
        return self.part.cylinder((x, y, z0), (x, y, z1), r, r if r2 is None else r2, zone, segments=segs, bevel=bevel)

    def ring(self, centre, axis, r_outer, r_inner, length, zone, segs=20):
        return self.part.ring(centre, axis, r_outer, r_inner, length, zone, segs)

    def prism(self, outline, x0, x1, zone, bevel=0.0012, segs=1):
        """
        A side profile drawn in (z, y), extruded across x from x0 to x1: the way most of a
        weapon's silhouette is best described.
        """
        outline = _clean(outline)
        bm = self.bm
        left = [bm.verts.new((x0, y, z)) for z, y in outline]
        right = [bm.verts.new((x1, y, z)) for z, y in outline]
        bm.faces.new(left)
        bm.faces.new(list(reversed(right)))
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((left[j], left[i], right[i], right[j]))
        bevel = min(bevel, abs(x1 - x0) * 0.4)
        return self.part._finish(left + right, zone, bevel, segs)

    def plate(self, outline, y0, y1, zone, bevel=0.0008, segs=1):
        """A top-down outline drawn in (x, z), extruded up from y0 to y1."""
        outline = _clean(outline)
        bm = self.bm
        low = [bm.verts.new((x, y0, z)) for x, z in outline]
        high = [bm.verts.new((x, y1, z)) for x, z in outline]
        bm.faces.new(low)
        bm.faces.new(list(reversed(high)))
        n = len(outline)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((low[j], low[i], high[i], high[j]))
        bevel = min(bevel, abs(y1 - y0) * 0.4)
        return self.part._finish(low + high, zone, bevel, segs)


def _clean(outline):
    """Drops repeated points, which would make degenerate faces."""
    out = []
    for p in outline:
        if not out or (abs(p[0] - out[-1][0]) > 1e-7 or abs(p[1] - out[-1][1]) > 1e-7):
            out.append((float(p[0]), float(p[1])))
    if len(out) > 2 and abs(out[0][0] - out[-1][0]) < 1e-7 and abs(out[0][1] - out[-1][1]) < 1e-7:
        out.pop()
    return out


# ---------------------------------------------------------------------------- weapons

class Blade:
    """A weapon being built: its mesh and its named points."""

    def __init__(self, Part, gid):
        self.id = gid
        self.body = Shape(Part, gid)
        self.points = {}

    def point(self, name, position, direction=(0, 0, 1)):
        self.points[name] = (tuple(position), tuple(Vector(direction).normalized()))

    def objects(self):
        obj = self.body.part.to_object()
        obj["uv_scale"] = 6.0
        obj["points"] = {k: list(p) + list(d) for k, (p, d) in self.points.items()}
        return [obj]


def knife(Part):
    g = Blade(Part, "melee_field_knife")
    b = g.body
    b.tube(-0.058, 0.05, 0.0125, "dark", segs=14, bevel=0.002)
    for i in range(9):
        z = -0.05 + i * 0.011
        b.tube(z, z + 0.0025, 0.0131, "dark", segs=14)
    b.box(-0.0095, 0.0095, -0.011, 0.011, -0.072, -0.058, "metal", bevel=0.003)
    b.box(-0.0058, 0.0058, -0.024, 0.017, 0.05, 0.057, "metal", bevel=0.0015)
    b.prism([(0.057, 0.011), (0.19, 0.011), (0.236, -0.002), (0.234, -0.005), (0.2, -0.013), (0.07, -0.016), (0.057, -0.012)],
            -0.0028, 0.0028, "primary", bevel=0.0012)
    b.prism([(0.068, -0.0125), (0.2, -0.0105), (0.233, -0.0035), (0.2, -0.0145), (0.07, -0.0168)], -0.0011, 0.0011, "metal", bevel=0.0003)
    g.point("Grip", (0, 0, -0.004), (0, 0, 1))
    g.point("Muzzle", (0, 0, 0.236))
    return g


def machete(Part):
    g = Blade(Part, "melee_machete")
    b = g.body
    b.tube(-0.068, 0.058, 0.0128, "dark", segs=14, bevel=0.003)
    b.ring((0, 0, -0.06), (1, 0, 0), 0.006, 0.003, 0.028, "dark", 12)
    b.box(-0.004, 0.004, -0.018, 0.016, 0.056, 0.064, "dark", bevel=0.001)
    b.prism([(0.064, 0.013), (0.4, 0.02), (0.47, 0.016), (0.505, 0.002), (0.5, -0.016), (0.42, -0.032), (0.064, -0.016)],
            -0.0018, 0.0018, "primary", bevel=0.0008)
    b.prism([(0.08, -0.015), (0.42, -0.0305), (0.5, -0.0152), (0.42, -0.034), (0.08, -0.0172)], -0.0008, 0.0008, "metal", bevel=0.0002)
    g.point("Grip", (0, 0, -0.004), (0, 0, 1))
    g.point("Muzzle", (0, -0.01, 0.505))
    return g


def tomahawk(Part):
    g = Blade(Part, "melee_tomahawk")
    b = g.body
    b.tube(-0.07, 0.325, 0.0138, "dark", r2=0.0118, segs=14, bevel=0.002)
    for i in range(6):
        z = -0.06 + i * 0.016
        b.tube(z, z + 0.006, 0.0145, "dark", segs=14)
    b.box(-0.0085, 0.0085, -0.016, 0.016, 0.276, 0.326, "primary", bevel=0.003)
    b.prism([(0.28, -0.012), (0.322, -0.012), (0.34, -0.04), (0.365, -0.08), (0.36, -0.09), (0.24, -0.09), (0.236, -0.082),
             (0.262, -0.04)], -0.0042, 0.0042, "primary", bevel=0.0015)
    b.prism([(0.24, -0.0875), (0.36, -0.0875), (0.358, -0.092), (0.242, -0.092)], -0.0018, 0.0018, "metal", bevel=0.0004)
    b.prism([(0.284, 0.012), (0.318, 0.012), (0.304, 0.07), (0.298, 0.07)], -0.0042, 0.0042, "primary", bevel=0.0012)
    g.point("Grip", (0, 0, -0.004), (0, 0, 1))
    g.point("Muzzle", (0, -0.09, 0.3))
    return g


def etool(Part):
    g = Blade(Part, "melee_etool")
    b = g.body
    b.tube(-0.075, 0.37, 0.0145, "primary", segs=14, bevel=0.002)
    b.tube(-0.08, -0.07, 0.016, "dark", segs=14)
    b.tube(0.36, 0.405, 0.019, "metal", segs=16, bevel=0.002)
    b.box(-0.006, 0.006, -0.02, 0.02, 0.385, 0.405, "metal", bevel=0.002)
    b.plate([(-0.075, 0.405), (0.075, 0.405), (0.08, 0.5), (0.062, 0.575), (0.0, 0.615), (-0.062, 0.575), (-0.08, 0.5)],
            -0.0016, 0.0016, "primary", bevel=0.0006)
    b.plate([(0.078, 0.5), (0.06, 0.577), (0.0, 0.617), (-0.06, 0.577), (-0.078, 0.5), (-0.074, 0.5), (-0.058, 0.571), (0.0, 0.61),
             (0.058, 0.571), (0.074, 0.5)], -0.0017, 0.0017, "metal", bevel=0.0)
    b.box(-0.004, 0.004, -0.0025, 0.0025, 0.405, 0.54, "primary", bevel=0.0008)
    g.point("Grip", (0, 0, -0.01), (0, 0, 1))
    g.point("Muzzle", (0, 0, 0.615))
    return g


def blade(Part, gid, handle, outline, edge, guard=None, knuckles=False, pommel=True, tip=None):
    g = Blade(Part, gid)
    b = g.body
    h0, h1, r = handle
    b.tube(h0, h1, r, "dark", segs=14, bevel=0.002)
    for i in range(int((h1 - h0) / 0.012)):
        z = h0 + 0.004 + i * 0.012
        b.tube(z, z + 0.0025, r + 0.0006, "dark", segs=14)
    if pommel:
        b.box(-r * 0.75, r * 0.75, -r * 0.9, r * 0.9, h0 - 0.012, h0, "metal", bevel=0.003)
    if guard:
        gy0, gy1 = guard
        b.box(-0.006, 0.006, gy0, gy1, h1, h1 + 0.007, "metal", bevel=0.0015)
    if knuckles:
        # The M1918's brass knuckle bow along the grip.
        for k in range(4):
            z = h0 + 0.01 + k * (h1 - h0 - 0.02) / 3
            b.ring((0, -0.024, z), (0, 0, 1), 0.011, 0.0075, 0.012, "metal", 14)
        b.box(-0.004, 0.004, -0.036, -0.03, h0, h1, "metal", bevel=0.001)
    b.prism(outline, -0.0028, 0.0028, "primary", bevel=0.0012)
    b.prism(edge, -0.0011, 0.0011, "metal", bevel=0.0003)
    g.point("Grip", (0, 0, (h0 + h1) / 2 - 0.02), (0, 0, 1))
    g.point("Muzzle", tip or (0, 0, max(z for z, _ in outline)))
    return g


def sledgehammer(Part):
    g = Blade(Part, "melee_sledge")
    b = g.body
    b.tube(-0.07, 0.62, 0.0155, "primary", r2=0.0135, segs=14, bevel=0.002)
    b.tube(-0.07, 0.08, 0.0175, "dark", segs=14)
    b.box(-0.03, 0.03, -0.042, 0.042, 0.6, 0.66, "metal", bevel=0.006)
    b.box(-0.032, 0.032, -0.046, -0.04, 0.6, 0.66, "dark", bevel=0.002)
    b.box(-0.032, 0.032, 0.04, 0.046, 0.6, 0.66, "dark", bevel=0.002)
    g.point("Grip", (0, 0, 0.0), (0, 0, 1))
    g.point("Muzzle", (0, 0.046, 0.63))
    return g


def katana(Part):
    g = Blade(Part, "melee_katana")
    b = g.body
    # The long, cord-wrapped hilt with its pommel cap, the round guard and the collar at the blade's root.
    b.tube(-0.25, 0.03, 0.0135, "dark", segs=14, bevel=0.002)
    for i in range(11):
        z = -0.235 + i * 0.025
        b.cbox((0, 0, z), (0.029, 0.029, 0.009), "primary", bevel=0.002, rot=(0, 0, 45))
    b.tube(-0.262, -0.25, 0.0145, "metal", segs=14, bevel=0.002)
    b.tube(0.03, 0.038, 0.038, "metal", segs=28, bevel=0.0015)
    b.box(-0.0055, 0.0055, -0.017, 0.013, 0.038, 0.056, "metal", bevel=0.0012)
    # The blade, curving up towards the point, the edge along its underside.
    n = 12
    def curve(z):
        return 0.045 * ((z - 0.056) / 0.72) ** 2
    zs = [0.056 + (0.72 - 0.056) * i / n for i in range(n + 1)]
    width = [0.03 - 0.006 * (z - 0.056) / 0.72 for z in zs]
    top = [(z, curve(z) + w * 0.4) for z, w in zip(zs, width)]
    bottom = [(z, curve(z) - w * 0.6) for z, w in zip(zs, width)]
    tip = (0.78, curve(0.78) + 0.004)
    b.prism(top + [tip] + list(reversed(bottom)), -0.0032, 0.0032, "primary", bevel=0.0012)
    edge = [(z, y + 0.0012) for z, y in bottom[1:]] + [(0.776, curve(0.776) - 0.002)] + [(z, y - 0.0008) for z, y in reversed(bottom[1:])]
    b.prism(edge, -0.0012, 0.0012, "metal", bevel=0.0003)
    g.point("Grip", (0, 0, -0.11), (0, 0, 1))
    g.point("Muzzle", (0, tip[1], tip[0]))
    return g


# ---------------------------------------------------------------------------- the list

def all_blades(Part):
    """Every blade, by its id in the game."""
    return [
        knife(Part),
        machete(Part),
        tomahawk(Part),
        etool(Part),
        blade(Part, "melee_karambit", (-0.055, 0.02, 0.0125),
              [(0.02, 0.008), (0.06, 0.016), (0.11, 0.008), (0.135, -0.02), (0.125, -0.024), (0.098, -0.004), (0.06, -0.006), (0.02, -0.01)],
              [(0.06, -0.006), (0.098, -0.0045), (0.125, -0.0235), (0.1, -0.0075), (0.06, -0.0085)],
              guard=None, pommel=False, tip=(0, -0.022, 0.13)),
        blade(Part, "melee_kukri", (-0.07, 0.04, 0.0135),
              [(0.04, 0.012), (0.18, 0.004), (0.3, -0.03), (0.34, -0.05), (0.33, -0.062), (0.22, -0.048), (0.12, -0.02), (0.04, -0.012)],
              [(0.12, -0.02), (0.22, -0.047), (0.33, -0.061), (0.22, -0.05), (0.12, -0.022)], guard=(-0.018, 0.018)),
        blade(Part, "melee_bowie", (-0.07, 0.04, 0.013),
              [(0.04, 0.014), (0.2, 0.014), (0.24, 0.004), (0.26, -0.004), (0.245, -0.012), (0.2, -0.02), (0.05, -0.022), (0.04, -0.014)],
              [(0.05, -0.02), (0.2, -0.019), (0.255, -0.006), (0.2, -0.022), (0.05, -0.024)], guard=(-0.03, 0.026)),
        blade(Part, "melee_trench", (-0.06, 0.035, 0.012),
              [(0.035, 0.01), (0.18, 0.006), (0.21, 0.0), (0.18, -0.006), (0.035, -0.01)],
              [(0.04, -0.008), (0.18, -0.0055), (0.208, 0.0), (0.18, -0.0075), (0.04, -0.0105)], guard=(-0.02, 0.02), knuckles=True),
        sledgehammer(Part),
        katana(Part),
    ]


# ---------------------------------------------------------------------------- what they fire

def projectiles(Part, ogive):
    """
    What flies, at its real size, pointing along +z and centred where the simulation has
    it: the RPG-7's grenade, a 40mm grenade, and the four thrown items. Zones: primary is
    the weapon's (or item's) colour, trim its accent, glow a fire's light, dark and metal the
    shared finishes.
    """
    parts = []
    # A PG-7V: the warhead's cone and body, the motor, folding fins and a burning tail.
    p = Part("Rocket")
    p.lathe([(-0.33, 0.0), (-0.33, 0.017), (-0.06, 0.019), (-0.04, 0.0)], "dark", 24)
    p.lathe([(-0.06, 0.0), (-0.06, 0.02), (-0.03, 0.0425), (0.09, 0.0425), (0.096, 0.04)] + ogive(0.096, 0.25, 0.04, 12, tip=0.009)[1:], "trim", 32)
    p.lathe([(0.25, 0.0), (0.25, 0.009), (0.268, 0.006), (0.272, 0.0)], "metal", 16)
    p.lathe([(0.085, 0.0430), (0.093, 0.0430)], "metal", 32)
    for k in range(4):
        a = math.radians(45 + k * 90)
        p.box((math.cos(a) * 0.04, math.sin(a) * 0.04, -0.29), (0.004, 0.004, 0.06), "metal", bevel=0.0005, rot=(0, 0, math.degrees(a)))
        p.box((math.cos(a) * 0.03, math.sin(a) * 0.03, -0.29), (0.02, 0.003, 0.05), "metal", bevel=0.0005, rot=(0, 0, math.degrees(a)))
    p.lathe([(-0.345, 0.0), (-0.345, 0.014), (-0.33, 0.016), (-0.33, 0.0)], "glow", 16)
    parts.append(p)

    # A 40mm M433: an aluminium case and the olive projectile with its fuse.
    p = Part("Grenade40")
    p.lathe([(-0.05, 0.0), (-0.05, 0.0205), (-0.002, 0.0205), (-0.002, 0.0)], "metal", 28)
    p.lathe([(-0.004, 0.0), (-0.004, 0.0198), (0.03, 0.0198)] + ogive(0.03, 0.062, 0.0198, 8, tip=0.006)[1:], "trim", 28)
    p.lathe([(0.012, 0.0201), (0.02, 0.0201)], "primary", 28)
    parts.append(p)

    # An M67: a smooth steel ball, the fuse on top, the spoon down its side, the pin's ring.
    p = Part("FragGrenade")
    p.sphere((0, 0, 0), 0.032, "primary", u=28, v=16)
    p.lathe([(0.026, 0.0), (0.026, 0.011), (0.044, 0.011), (0.047, 0.0085), (0.047, 0.0)], "metal", 18)
    p.box((0.0, 0.026, 0.02), (0.009, 0.004, 0.06), "metal", bevel=0.001, rot=(-28, 0, 0))
    p.ring((-0.014, -0.004, 0.04), (1, 0, 0), 0.0095, 0.007, 0.002, "metal", 18)
    parts.append(p)

    # An RGN: two shells round a fuse with an impact sensor.
    p = Part("ImpactGrenade")
    p.sphere((0, 0, 0), 0.029, "primary", scale=(1, 1, 1.12), u=28, v=16)
    p.lathe([(-0.002, 0.0298), (0.002, 0.0298)], "dark", 28)
    p.lathe([(0.03, 0.0), (0.03, 0.0105), (0.048, 0.0105), (0.051, 0.007), (0.051, 0.0)], "metal", 18)
    p.ring((-0.013, 0.0, 0.043), (1, 0, 0), 0.009, 0.0068, 0.002, "metal", 18)
    parts.append(p)

    # An MK3A2: a fibre tube with metal ends and the fuse.
    p = Part("ShockCharge")
    p.lathe([(-0.07, 0.0), (-0.07, 0.025), (-0.065, 0.027), (0.06, 0.027), (0.065, 0.025), (0.065, 0.0)], "primary", 28)
    for z in (-0.068, 0.062):
        p.lathe([(z - 0.003, 0.0275), (z + 0.003, 0.0275)], "metal", 28)
    p.lathe([(0.065, 0.0), (0.065, 0.011), (0.083, 0.011), (0.086, 0.007), (0.086, 0.0)], "metal", 18)
    p.box((0.0, 0.024, 0.04), (0.009, 0.004, 0.06), "metal", bevel=0.001, rot=(-14, 0, 0))
    parts.append(p)

    # A C4 block: wrapped in tape, a detonator in one end, a light blinking on it.
    p = Part("C4")
    p.box((0, 0, 0), (0.052, 0.034, 0.14), "primary", bevel=0.004)
    for z in (-0.04, 0.04):
        p.box((0, 0, z), (0.054, 0.036, 0.016), "dark", bevel=0.002)
    p.cylinder((0.012, 0.01, 0.07), (0.012, 0.01, 0.095), 0.0045, 0.0045, "metal", segments=12)
    p.box((-0.01, 0.019, 0.03), (0.022, 0.006, 0.03), "dark", bevel=0.001)
    p.sphere((-0.004, 0.0225, 0.038), 0.0028, "glow", u=10, v=6)
    parts.append(p)
    return parts
