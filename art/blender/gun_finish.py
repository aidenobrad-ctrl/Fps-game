"""
What the guns are made of, and the pictures of it the game shows.

Each piece of a gun is made in a finish (FINISHES): blued or parkerised steel, anodised aluminium,
polymer, wood, brass... A finish is a small set of shader nodes working in the gun's own space:
its colour, how metallic and how smooth it is, its grain, where its edges have rubbed bare and
where dirt has settled. bake() paints a gun's finishes, and the markings on its sides (Marks), on to
one set of pictures for the whole gun:

  <id>Albedo.jpg  colour
  <id>Mask.png    red: metallic, green: ambient occlusion, alpha: smoothness (as Unity's lit shader reads them)
  <id>Normal.jpg  the relief: grain, engraving, rounded edges
  <id>Shade.jpg   the wear and shade alone, in grey, for a weapon skin to be laid over

Every finish belongs to one of the game's zones, which say what a skin covers: primary (the skin's
pattern), dark (its darker colour), metal (never covered), glow (the sights' dots).
"""
import math
import os

import bpy
import numpy as np

import gunsmith
import textures
from fill_margins import fill

# finish: zone, colour (as seen on screen), metallic, roughness, kind of grain,
#         worn colour, worn metallic, worn roughness, how much wear
F = {
    "anod":      ("primary", (0.205, 0.208, 0.218), 0.55, 0.47, "blast", (0.60, 0.60, 0.62), 1.0, 0.34, 0.55),
    "anod_dark": ("dark",    (0.165, 0.167, 0.176), 0.55, 0.45, "blast", (0.55, 0.55, 0.57), 1.0, 0.34, 0.55),
    "blued":     ("dark",    (0.225, 0.232, 0.252), 0.90, 0.33, "brushed", (0.66, 0.65, 0.63), 1.0, 0.27, 0.75),
    "stamped":   ("dark",    (0.200, 0.205, 0.215), 0.70, 0.44, "paint", (0.62, 0.60, 0.57), 1.0, 0.33, 0.95),
    "park":      ("primary", (0.330, 0.335, 0.325), 0.75, 0.52, "blast", (0.66, 0.65, 0.63), 1.0, 0.33, 0.8),
    "blued_main": ("primary", (0.215, 0.222, 0.242), 0.90, 0.33, "brushed", (0.66, 0.65, 0.63), 1.0, 0.27, 0.75),
    "stainless": ("primary", (0.720, 0.715, 0.705), 1.00, 0.30, "brushed", (0.84, 0.83, 0.81), 1.0, 0.20, 0.35),
    "tan":       ("primary", (0.580, 0.490, 0.360), 0.05, 0.54, "paint", (0.30, 0.29, 0.29), 0.8, 0.38, 0.55),
    "tan_poly":  ("primary", (0.560, 0.475, 0.350), 0.00, 0.60, "poly", (0.64, 0.56, 0.44), 0.0, 0.48, 0.35),
    "olive":     ("primary", (0.300, 0.330, 0.225), 0.00, 0.56, "paint", (0.43, 0.42, 0.36), 0.4, 0.45, 0.6),
    "olive_steel": ("dark",  (0.285, 0.310, 0.215), 0.15, 0.50, "paint", (0.55, 0.54, 0.50), 1.0, 0.36, 0.7),
    "fibre":     ("primary", (0.315, 0.335, 0.235), 0.00, 0.66, "web", (0.40, 0.42, 0.32), 0.0, 0.52, 0.3),
    "poly":      ("dark",    (0.130, 0.132, 0.137), 0.00, 0.52, "poly", (0.27, 0.27, 0.275), 0.0, 0.40, 0.4),
    "poly_main": ("primary", (0.145, 0.147, 0.153), 0.00, 0.50, "poly", (0.29, 0.29, 0.295), 0.0, 0.40, 0.4),
    "stipple":   ("dark",    (0.120, 0.122, 0.127), 0.00, 0.62, "stipple", (0.24, 0.24, 0.245), 0.0, 0.46, 0.4),
    "stipple_tan": ("primary", (0.535, 0.455, 0.335), 0.00, 0.66, "stipple", (0.62, 0.54, 0.42), 0.0, 0.5, 0.35),
    "checker":   ("dark",    (0.135, 0.136, 0.140), 0.00, 0.50, "checker", (0.30, 0.30, 0.30), 0.0, 0.38, 0.5),
    "wood":      ("primary", (0.455, 0.235, 0.120), 0.00, 0.36, "wood", (0.62, 0.42, 0.25), 0.0, 0.52, 0.6),
    "wood_up":   ("primary", (0.440, 0.225, 0.115), 0.00, 0.36, "wood_up", (0.60, 0.40, 0.24), 0.0, 0.52, 0.6),
    "walnut":    ("primary", (0.385, 0.215, 0.120), 0.00, 0.40, "wood", (0.54, 0.37, 0.24), 0.0, 0.54, 0.6),
    "walnut_up": ("primary", (0.375, 0.210, 0.118), 0.00, 0.40, "wood_up", (0.54, 0.37, 0.24), 0.0, 0.54, 0.6),
    "walnut_checker": ("dark", (0.330, 0.185, 0.105), 0.00, 0.50, "checker", (0.50, 0.34, 0.22), 0.0, 0.5, 0.6),
    "rubber":    ("dark",    (0.105, 0.105, 0.108), 0.00, 0.78, "poly", (0.17, 0.17, 0.17), 0.0, 0.66, 0.3),
    "steel":     ("metal",   (0.560, 0.555, 0.550), 1.00, 0.29, "brushed", (0.76, 0.75, 0.73), 1.0, 0.20, 0.4),
    "barrel":    ("metal",   (0.260, 0.265, 0.280), 0.95, 0.31, "lathe", (0.62, 0.61, 0.59), 1.0, 0.25, 0.6),
    "bore":      ("metal",   (0.030, 0.030, 0.032), 0.30, 0.70, None, (0.03, 0.03, 0.03), 0.3, 0.7, 0.0),
    "brass":     ("metal",   (0.830, 0.640, 0.330), 1.00, 0.26, "brushed", (0.90, 0.75, 0.48), 1.0, 0.18, 0.3),
    "copper":    ("metal",   (0.780, 0.470, 0.330), 1.00, 0.28, "brushed", (0.86, 0.60, 0.46), 1.0, 0.2, 0.2),
    "hull":      ("metal",   (0.560, 0.075, 0.060), 0.00, 0.36, "poly", (0.65, 0.20, 0.17), 0.0, 0.34, 0.2),
    "glass":     ("metal",   (0.110, 0.080, 0.190), 0.60, 0.05, None, (0.1, 0.1, 0.2), 0.6, 0.05, 0.0),
    "warhead":   ("metal",   (0.330, 0.350, 0.220), 0.00, 0.46, "paint", (0.55, 0.54, 0.50), 1.0, 0.38, 0.45),
    "cloth":     ("metal",   (0.360, 0.345, 0.255), 0.00, 0.90, "weave", (0.42, 0.40, 0.31), 0.0, 0.9, 0.1),
    "smoke":     ("metal",   (0.210, 0.195, 0.165), 0.00, 0.22, "poly", (0.32, 0.30, 0.26), 0.0, 0.3, 0.3),
    "glow":      ("glow",    (0.700, 1.000, 0.700), 0.00, 0.50, None, (0.7, 1, 0.7), 0.0, 0.5, 0.0),
}
ORDER = list(F)
ZONE = {"primary": 0, "dark": 1, "metal": 2, "glow": 3}
gunsmith.FINISHES.update({name: i for i, name in enumerate(ORDER)})
# The plain zone names still work, for the blades and whatever flies.
gunsmith.FINISHES.setdefault("primary", ORDER.index("poly_main"))


def zone_of(material_index):
    return ZONE[F[ORDER[material_index]][0]]


def linear(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


# ---------------------------------------------------------------------------- markings

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


class Marks:
    """
    What is stamped, engraved, painted or riveted on a gun's two flat sides, drawn in its own (z, y)
    metres. ink: "cut" (engraved), "raised", "white" or "red" (paint in an engraving), "seam" (a
    fine dark join). side: "R", "L" or "RL" for both.
    """
    STEP = 0.00016

    def __init__(self):
        self.jobs = []

    def _add(self, *job):
        self.jobs.append(job)

    def text(self, side, z, y, height, words, ink="cut", turn=0):
        self._add("text", side, (z, y), height, words, ink, turn)

    def line(self, side, points, width=0.0006, ink="seam"):
        self._add("line", side, points, width, ink)

    def loop(self, side, points, width=0.0006, ink="seam"):
        pts = [tuple(p) for p in gunsmith.fillet(points)]
        self._add("line", side, pts + [pts[0]], width, ink)

    def fill(self, side, points, ink="cut"):
        self._add("fill", side, [tuple(p) for p in gunsmith.fillet(points)], 0, ink)

    def ring(self, side, z, y, r, width=0.0005, ink="seam"):
        self._add("line", side, gunsmith.circle(z, y, r, 40) + [(z + r, y)], width, ink)

    def dot(self, side, z, y, r, ink="cut"):
        self._add("fill", side, gunsmith.circle(z, y, r, 28), 0, ink)

    def rivet(self, side, z, y, r=0.0026):
        self.dot(side, z, y, r, "raised")
        self.ring(side, z, y, r + 0.0002, 0.0004)

    def draw(self, z0, z1, y0, y1):
        """Pictures for the right and left sides: depth (0.5 flat, 0 cut, 1 raised), white paint, red paint."""
        from PIL import Image, ImageDraw, ImageFont, ImageFilter
        w, h = int((z1 - z0) / self.STEP) + 1, int((y1 - y0) / self.STEP) + 1
        out = {}
        for which in "RL":
            depth, white, red = Image.new("L", (w, h), 128), Image.new("L", (w, h), 0), Image.new("L", (w, h), 0)
            pens = {"depth": ImageDraw.Draw(depth), "white": ImageDraw.Draw(white), "red": ImageDraw.Draw(red)}

            def at(p):
                u = (p[0] - z0) / (z1 - z0) if which == "R" else (z1 - p[0]) / (z1 - z0)
                return (u * (w - 1), (y1 - p[1]) / (y1 - y0) * (h - 1))

            def inks(ink):
                if ink == "raised":
                    return [("depth", 225)]
                if ink == "seam":
                    return [("depth", 40)]
                if ink == "cut":
                    return [("depth", 20)]
                return [("depth", 70), (ink, 255)]

            for job in self.jobs:
                kind, side = job[0], job[1]
                if which not in side:
                    continue
                if kind == "text":
                    _, _, p, height, words, ink, turn = job
                    font = ImageFont.truetype(FONT, max(6, int(height / 0.73 / self.STEP)))
                    x, y = at(p)
                    for name, value in inks(ink):
                        if turn:
                            box = font.getbbox(words)
                            stamp = Image.new("L", (box[2] + 8, box[3] + 8), 0)
                            ImageDraw.Draw(stamp).text((4, 4), words, font=font, fill=255)
                            stamp = stamp.rotate(turn, expand=True, resample=Image.BICUBIC)
                            target = {"depth": depth, "white": white, "red": red}[name]
                            target.paste(value, (int(x - stamp.width / 2), int(y - stamp.height / 2)), stamp)
                        else:
                            pens[name].text((x, y), words, font=font, fill=value, anchor="mm")
                elif kind == "line":
                    _, _, points, width, ink = job
                    for name, value in inks(ink):
                        pens[name].line([at(p) for p in points], fill=value, width=max(2, int(width / self.STEP)), joint="curve")
                else:
                    _, _, points, _, ink = job
                    for name, value in inks(ink):
                        pens[name].polygon([at(p) for p in points], fill=value)
            soft = depth.filter(ImageFilter.GaussianBlur(0.9))
            out[which] = Image.merge("RGB", (soft, white, red))
        return out


# ---------------------------------------------------------------------------- nodes

class Finish:
    """The material of one finish: everything it can be asked for, as sockets."""

    def __init__(self, name, marks=None, bounds=None, data=None):
        zone, colour, metal, rough, grain, worn, worn_metal, worn_rough, wear = F[name]
        self.mat = bpy.data.materials.new("gun_" + name)
        self.mat.use_nodes = True
        g = self.g = textures.Nodes(self.mat)
        n, link = g.n, g.l.new
        self.bsdf = n["Principled BSDF"]
        self.out = n["Material Output"]
        self.emit = n.new("ShaderNodeEmission")
        x, y, z = (g.xyz.outputs[a] for a in "XYZ")

        # How open each point is, how deep in a corner, and how near a sharp edge: measured, or read back.
        if data is None:
            self.open_, self.cavity, self.edge = self.measure()
        else:
            tex = n.new("ShaderNodeTexImage")
            tex.image = data
            uv = n.new("ShaderNodeUVMap")
            link(uv.outputs[0], tex.inputs["Vector"])
            split = n.new("ShaderNodeSeparateColor")
            link(tex.outputs["Color"], split.inputs[0])
            self.open_, self.cavity, self.edge = split.outputs[0], split.outputs[1], split.outputs[2]

        # The grain: a height, and how much it darkens and roughens.
        bumps, tint, rougher = [], None, None
        if grain == "blast":
            bumps.append((g.noise(1500.0, 2.0), 0.00006))
            tint = g.noise(38.0, 4.0)
        elif grain == "paint":
            bumps.append((g.noise(700.0, 3.0), 0.00008))
            bumps.append((g.noise(60.0, 2.0), 0.00006))
            tint = g.noise(30.0, 5.0)
        elif grain == "brushed":
            bumps.append((g.noise(1100.0, 2.0, (1.0, 1.0, 0.03)), 0.00003))
            tint = g.noise(24.0, 5.0)
        elif grain == "lathe":
            bumps.append((g.noise(1600.0, 1.0, (0.02, 0.02, 1.0)), 0.00003))
            tint = g.noise(20.0, 5.0)
        elif grain == "poly":
            bumps.append((g.noise(1300.0, 3.0), 0.00012))
            tint = g.noise(26.0, 4.0)
        elif grain == "stipple":
            bumps.append((g.math('MULTIPLY', g.ramp(g.voronoi(760.0), 0.55, 0.15), 1.0), 0.00042))
            tint = g.noise(26.0, 4.0)
        elif grain == "checker":
            # Two sets of fine grooves crossing: small pyramids.
            lines = None
            for s in (1.0, -1.0):
                a = g.math('ADD', g.math('MULTIPLY', y, 0.80), g.math('MULTIPLY', z, 0.60 * s))
                w = g.math('ABSOLUTE', g.math('SUBTRACT', g.math('FRACT', g.math('DIVIDE', a, 0.0014)), 0.5))
                w = g.math('MULTIPLY', w, 2.0)
                lines = w if lines is None else g.math('MAXIMUM', lines, w)
            bumps.append((g.math('MULTIPLY', lines, -1.0), 0.0005))
            tint = g.noise(26.0, 4.0)
        elif grain == "weave":
            bumps.append((g.lines(0.0011, 0.0007), 0.0003))
            tint = g.noise(50.0, 4.0)
        elif grain == "web":
            # The paint on a fibreglass stock: a web of spattered lines over a rough coat.
            bumps.append((g.noise(420.0, 3.0), 0.00025))
            bumps.append((g.ramp(g.math('ABSOLUTE', g.math('SUBTRACT', g.noise(95.0, 3.0), 0.5)), 0.03, 0.0), 0.00025))
            tint = g.ramp(g.math('ABSOLUTE', g.math('SUBTRACT', g.noise(95.0, 3.0), 0.5)), 0.0, 0.035)
        elif grain in ("wood", "wood_up"):
            along = (1.0, 1.0, 0.055) if grain == "wood" else (1.0, 0.07, 1.0)
            figure = g.noise(75.0, 4.0, along)
            rings = g.math('SINE', g.math('MULTIPLY', g.math('ADD', g.noise(20.0 if grain == "wood" else 9.0, 2.0, along), g.math('MULTIPLY', x, 6.0)), 60.0 if grain == "wood" else 34.0))
            fine = g.noise(900.0, 2.0, tuple(a if a == 1.0 else a * 0.35 for a in along))
            tint = g.math('ADD', g.math('MULTIPLY', figure, 0.62), g.math('ADD', g.math('MULTIPLY', g.ramp(rings, -1.0, 1.0), 0.23 if grain == "wood" else 0.13), g.math('MULTIPLY', fine, 0.22)))
            bumps.append((fine, 0.00012))
            rougher = fine

        # The markings on the flat sides.
        cut = white = red = None
        if marks is not None:
            z0, z1, y0, y1 = bounds
            for which, sign in (("R", 1.0), ("L", -1.0)):
                u = g.math('DIVIDE', g.math('SUBTRACT', z, z0), z1 - z0)
                if which == "L":
                    u = g.math('SUBTRACT', 1.0, u)
                v = g.math('DIVIDE', g.math('SUBTRACT', y, y0), y1 - y0)
                place = n.new("ShaderNodeCombineXYZ")
                g.link(u, place.inputs[0])
                g.link(v, place.inputs[1])
                tex = n.new("ShaderNodeTexImage")
                tex.image, tex.extension = marks[which], 'EXTEND'
                link(place.outputs[0], tex.inputs["Vector"])
                split = n.new("ShaderNodeSeparateColor")
                link(tex.outputs["Color"], split.inputs[0])
                flat = g.ramp(g.math('MULTIPLY', g.nrm.outputs["X"], sign), 0.75, 0.9)
                d = g.math('MULTIPLY', g.math('SUBTRACT', split.outputs[0], 0.502), flat)
                wh = g.math('MULTIPLY', split.outputs[1], flat)
                rd = g.math('MULTIPLY', split.outputs[2], flat)
                cut = d if cut is None else g.math('ADD', cut, d)
                white = wh if white is None else g.math('ADD', white, wh)
                red = rd if red is None else g.math('ADD', red, rd)
            bumps.append((cut, 0.0011))

        # Where it has worn: edges, in patches; and a few scratches.
        patches = g.ramp(g.noise(46.0, 5.0), 0.40, 0.66)
        rub = g.math('MULTIPLY', g.ramp(self.edge, 0.16, 0.62), g.math('ADD', 0.30, g.math('MULTIPLY', patches, 0.9)))
        scratch = g.math('MULTIPLY', g.ramp(g.noise(9.0, 2.0, (4.0, 60.0, 14.0)), 0.735, 0.775), g.ramp(g.noise(13.0, 2.0), 0.5, 0.6))
        rub = g.math('MULTIPLY', g.math('ADD', rub, g.math('MULTIPLY', scratch, 0.45)), wear, clamp=True)
        if grain in ("poly", "stipple", "wood", "wood_up", "web", "checker"):
            rub = g.math('MULTIPLY', rub, 0.75)
        rub = g.math('MULTIPLY', rub, g.ramp(self.cavity, 0.45, 0.8))
        self.rub = rub

        def mix(a, b, f):
            m = n.new("ShaderNodeMixRGB")
            m.inputs[1].default_value = (*a, 1) if isinstance(a, tuple) else (0, 0, 0, 1)
            m.inputs[2].default_value = (*b, 1) if isinstance(b, tuple) else (0, 0, 0, 1)
            if not isinstance(a, tuple):
                link(a, m.inputs[1])
            if not isinstance(b, tuple):
                link(b, m.inputs[2])
            g.link(f, m.inputs[0])
            return m.outputs[0]

        c = linear(colour)
        if grain in ("wood", "wood_up"):
            deep, pale = tuple(k * 0.42 for k in c), tuple(min(1, k * 1.45) for k in c)
            col = mix(deep, pale, g.ramp(tint, 0.30, 0.74) if grain == "wood" else g.ramp(tint, 0.20, 0.74))
        elif grain == "web":
            col = mix(tuple(k * 0.28 for k in c), tuple(k * 1.1 for k in c), tint)
        elif tint is not None:
            k0, k1 = (0.94, 1.05) if grain == "paint" or name == "stainless" else (0.86, 1.13)
            col = mix(tuple(k * k0 for k in c), tuple(k * k1 for k in c), g.ramp(tint, 0.3, 0.7))
        else:
            col = mix(c, c, 0.0)
        col = mix(col, linear(worn), rub)
        # Dirt and oil where nothing rubs it off.
        dirt = g.math('MULTIPLY', g.ramp(self.cavity, 0.85, 0.25), 0.62)
        col = mix(col, (0.006, 0.0055, 0.005), dirt)
        smooth_loss = g.math('MULTIPLY', dirt, 0.25)
        if cut is not None:
            col = mix(col, (0.004, 0.004, 0.004), g.math('MULTIPLY', g.ramp(cut, -0.05, -0.38), 0.8))
            col = mix(col, (0.55, 0.54, 0.50), g.math('MULTIPLY', white, 0.9))
            col = mix(col, (0.42, 0.018, 0.012), g.math('MULTIPLY', red, 0.95))
        self.colour = col

        paint = g.math('ADD', white, red, clamp=True) if cut is not None else 0.0
        m = g.math('ADD', metal, g.math('MULTIPLY', rub, worn_metal - metal))
        self.metal = g.math('MULTIPLY', m, g.math('SUBTRACT', 1.0, paint), clamp=True)
        r = g.math('ADD', rough, g.math('MULTIPLY', rub, worn_rough - rough))
        if grain is not None:
            r = g.math('ADD', r, g.math('MULTIPLY', g.math('SUBTRACT', g.noise(17.0, 5.0), 0.5), 0.26))
        if rougher is not None:
            r = g.math('ADD', r, g.math('MULTIPLY', g.math('SUBTRACT', rougher, 0.5), 0.25))
        self.rough = g.math('ADD', r, g.math('ADD', smooth_loss, g.math('MULTIPLY', paint, 0.15)), clamp=True)

        # The relief: edges rounded, then the grain and the markings.
        soft = n.new("ShaderNodeBevel")
        soft.samples = 6
        soft.inputs["Radius"].default_value = 0.0005
        normal = soft.outputs["Normal"]
        for height, distance in bumps:
            normal = g.bump(height, distance, normal)
        link(normal, self.bsdf.inputs["Normal"])

        # The grey a skin is laid over: worn a little paler, dirt a little darker.
        shade = g.math('ADD', 0.74, g.math('MULTIPLY', rub, 0.26))
        shade = g.math('MULTIPLY', shade, g.math('SUBTRACT', 1.0, g.math('MULTIPLY', dirt, 0.8)))
        self.shade = g.math('MULTIPLY', shade, g.math('ADD', 0.55, g.math('MULTIPLY', self.open_, 0.45)), clamp=True)

        link(col, self.bsdf.inputs["Base Color"])
        g.link(self.metal, self.bsdf.inputs["Metallic"])
        g.link(self.rough, self.bsdf.inputs["Roughness"])
        if name == "glow":
            self.bsdf.inputs["Emission Color"].default_value = (0.13, 1, 0.17, 1)
            self.bsdf.inputs["Emission Strength"].default_value = 1.5
        self.image = n.new("ShaderNodeTexImage")

    def measure(self):
        g, n, link = self.g, self.g.n, self.g.l.new

        def ao(distance):
            a = n.new("ShaderNodeAmbientOcclusion")
            a.samples = 8
            a.inputs["Distance"].default_value = distance
            return a.outputs["AO"]
        wide, near = ao(0.05), ao(0.0045)
        soft = n.new("ShaderNodeBevel")
        soft.samples = 6
        soft.inputs["Radius"].default_value = 0.0011
        real = n.new("ShaderNodeNewGeometry")
        agree = n.new("ShaderNodeVectorMath")
        agree.operation = "DOT_PRODUCT"
        link(soft.outputs["Normal"], agree.inputs[0])
        link(real.outputs["Normal"], agree.inputs[1])
        edge = g.math('MULTIPLY', g.math('SUBTRACT', 1.0, agree.outputs["Value"]), 7.0, clamp=True)
        return wide, near, edge

    def show(self, what):
        """What the material gives off: "lit" to look at it, or one of the things to bake."""
        g = self.g
        if what == "lit":
            g.l.new(self.bsdf.outputs[0], self.out.inputs[0])
            return
        if what == "data":
            sockets = (self.open_, self.cavity, self.edge)
        elif what == "colour":
            g.l.new(self.colour, self.emit.inputs[0])
            g.l.new(self.emit.outputs[0], self.out.inputs[0])
            return
        elif what == "mask":
            sockets = (self.metal, self.open_, g.math('SUBTRACT', 1.0, self.rough))
        else:
            sockets = (self.shade, self.shade, self.shade)
        join = g.n.new("ShaderNodeCombineColor")
        for a, b in zip(sockets, join.inputs):
            g.link(a, b)
        g.l.new(join.outputs[0], self.emit.inputs[0])
        g.l.new(self.emit.outputs[0], self.out.inputs[0])


# ---------------------------------------------------------------------------- on a gun

def bounds_of(objects):
    pts = np.array([v.co for o in objects for v in o.data.vertices])
    lo, hi = pts.min(0) - 0.002, pts.max(0) + 0.002
    return lo[2], hi[2], lo[1], hi[1]


def _picture(name, image):
    """A PIL picture as one of Blender's, not colour-managed."""
    a = np.asarray(image.convert("RGBA"), np.float32)[::-1] / 255.0
    made = bpy.data.images.new(name, image.width, image.height, alpha=False, float_buffer=True)
    made.colorspace_settings.name = 'Non-Color'
    made.pixels.foreach_set(a.ravel())
    return made


def dress(objects, marks, data=None):
    """Every object in its finishes' materials. Returns them by name."""
    bounds = bounds_of(objects)
    drawn = marks.draw(*bounds)
    pictures = {k: _picture("marks" + k, v) for k, v in drawn.items()}
    used = {p.material_index for o in objects for p in o.data.polygons}
    made = {i: Finish(ORDER[i], pictures, bounds, data) for i in used}
    for obj in objects:
        slots = np.empty(len(obj.data.polygons), np.int32)
        obj.data.polygons.foreach_get("material_index", slots)
        obj.data.materials.clear()
        for i in range(len(ORDER)):
            obj.data.materials.append(made[i].mat if i in made else None)
        obj.data.polygons.foreach_set("material_index", slots)
    return {ORDER[i]: f for i, f in made.items()}


def surface(objects):
    return sum(p.area for o in objects for p in o.data.polygons)


def size_for(objects):
    """2048 across: from a sixth of a millimetre to a texel on a pistol to half on the longest rifle."""
    return 2048


def unwrap(objects, margin, inside=0.35):
    """
    One layout for all the meshes, every face laid flat along the axis it looks down most, at one
    scale, with the muzzle always to the right: so a skin's stripes run the same way over the whole
    gun. The insides of barrels, ports and wells (the "bore" finish) are laid out smaller: they are
    only ever black.
    """
    bore = ORDER.index("bore")
    for obj in objects:
        mesh = obj.data
        if not mesh.uv_layers:
            mesh.uv_layers.new(name="UVMap")
        n = len(mesh.polygons)
        normal = np.empty(n * 3, np.float32)
        mesh.polygons.foreach_get("normal", normal)
        slot = np.empty(n, np.int32)
        mesh.polygons.foreach_get("material_index", slot)
        count = np.empty(n, np.int32)
        mesh.polygons.foreach_get("loop_total", count)
        start = np.empty(n, np.int32)
        mesh.polygons.foreach_get("loop_start", start)
        assert (np.diff(start) == count[:-1]).all()
        of = np.empty(len(mesh.loops), np.int32)
        mesh.loops.foreach_get("vertex_index", of)
        co = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", co)
        co, normal = co.reshape(-1, 3)[of], normal.reshape(-1, 3)
        axis = np.argmax(np.abs(normal) * (1.02, 1.0, 1.01), axis=1)
        side = axis * 2 + (normal[np.arange(n), axis] < 0) + 6 * (slot == bore)
        face = np.repeat(np.arange(n), count)
        axis, side = axis[face], side[face]
        uv = np.where((axis == 2)[:, None], co[:, (0, 1)], np.where((axis == 0)[:, None], co[:, (2, 1)], co[:, (2, 0)]))
        uv = uv * np.where(slot[face] == bore, inside, 1.0)[:, None]
        # (Each side of the box in a place of its own, so that faces of two sides never join up.)
        uv[:, 0] += side * 4.0
        mesh.uv_layers.active.data.foreach_set("uv", uv.astype(np.float32).ravel())
        mesh.polygons.foreach_set("select", np.ones(n, bool))
    pack(objects, margin)
    for obj in objects:
        obj["own_uv"] = True


def islands(mesh):
    """Which patch of the layout each corner belongs to: faces that meet with the same coordinates are one patch."""
    n = len(mesh.loops)
    of = np.empty(n, np.int32)
    mesh.loops.foreach_get("vertex_index", of)
    uv = np.empty(n * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)
    key = np.concatenate([of[:, None], np.round(uv * 1e5).astype(np.int64)], 1)
    _, point = np.unique(key, axis=0, return_inverse=True)
    point = point.reshape(-1)
    count = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", count)
    first = np.repeat(np.cumsum(count) - count, count)
    label = np.arange(point.max() + 1)
    while True:                                    # every corner takes the least name among its face's, and its point's
        least = np.full(n, n, np.int64)
        np.minimum.at(least, first, label[point])
        new = label.copy()
        np.minimum.at(new, point, least[first])
        new = new[new]
        if (new == label).all():
            break
        label = new
    return label[point], uv


def pack(objects, margin, grid=768, apart=4):
    """
    Fits the patches of all the meshes into one square, as large as they will go, none of them
    turned: largest first, each in the lowest place its own outline fits (into the hollows of others
    too). `margin` is the gap between them, as a share of the square. The coloured finishes (brass,
    copper, wood, tan...) go in together before the greys, `apart` squares of the grid from them, so
    that seen from afar, in the picture's smaller copies, no brass shows on the edge of black steel.
    """
    corners, names, base = [], [], 0
    for obj in objects:
        label, uv = islands(obj.data)
        corners.append(uv)
        names.append(label + base)
        base += label.max() + 1
    uv, names = np.concatenate(corners).astype(np.float64), np.concatenate(names)
    _, island = np.unique(names, return_inverse=True)
    island = island.reshape(-1)
    many = island.max() + 1
    low, high = np.full((many, 2), 1e9), np.full((many, 2), -1e9)
    np.minimum.at(low, island, uv)
    np.maximum.at(high, island, uv)
    size = high - low
    # Each patch's triangles, to draw its outline from.
    triangles, base = [], 0
    for obj in objects:
        mesh = obj.data
        mesh.calc_loop_triangles()
        t = np.empty(len(mesh.loop_triangles) * 3, np.int32)
        mesh.loop_triangles.foreach_get("loops", t)
        triangles.append(t.reshape(-1, 3) + base)
        base += len(mesh.loops)
    triangles = np.concatenate(triangles)
    owner = island[triangles[:, 0]]
    order = np.argsort(owner, kind="stable")
    triangles, starts = triangles[order], np.searchsorted(owner[order], np.arange(many + 1))
    at = uv - low[island]
    loud = np.array([max(F[name][1]) - min(F[name][1]) > 0.12 for name in ORDER])
    slots = []
    for obj in objects:
        slot = np.empty(len(obj.data.loop_triangles), np.int32)
        obj.data.loop_triangles.foreach_get("material_index", slot)
        slots.append(slot)
    slots = np.concatenate(slots)[order]
    coloured = loud[slots[np.minimum(starts[:-1], len(slots) - 1)]]
    tall = np.lexsort((-(size[:, 0] * size[:, 1] + 0.02 * size.max(1) ** 2), ~coloured))
    greys = np.argmax(~coloured[tall]) if (~coloured).any() else many     # where the greys begin in it

    def outline(i, scale, gap):
        """The squares of the grid a patch covers, the gap round it included (half a gap on every side)."""
        w, h = (int(math.ceil(size[i, k] * scale + gap)) for k in (0, 1))
        w, h = max(w, 1), max(h, 1)
        if w * h <= 160 or min(w, h) <= 3:
            return np.ones((h, w), bool)
        mask = np.zeros((h, w), bool)
        reach = gap / 2 + 0.5
        for a, b, c in at[triangles[starts[i]:starts[i + 1]]] * scale + gap / 2:
            x0, x1 = max(int(min(a[0], b[0], c[0]) - reach), 0), min(int(max(a[0], b[0], c[0]) + reach) + 1, w)
            y0, y1 = max(int(min(a[1], b[1], c[1]) - reach), 0), min(int(max(a[1], b[1], c[1]) + reach) + 1, h)
            X, Y = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            turn = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            inside = np.ones(X.shape, bool)
            if abs(turn) > 1e-9:
                for p, q in ((a, b), (b, c), (c, a)):
                    long = math.hypot(q[0] - p[0], q[1] - p[1])
                    inside &= ((q[0] - p[0]) * (Y - p[1]) - (q[1] - p[1]) * (X - p[0])) * math.copysign(1, turn) >= -(reach + 0.2) * long
            mask[y0:y1, x0:x1] |= inside
        return mask

    def place(scale):
        """Every patch's place on the grid at this scale, and the height they come to."""
        gap = margin * grid
        full = np.zeros((grid * 2, grid), bool)
        spot = np.zeros((many, 2), np.int64)
        top = 0
        for turn, i in enumerate(tall):
            if turn == greys and turn > 0:
                for _ in range(apart):              # the greys keep clear of all the coloured ones
                    wide = full.copy()
                    wide[1:] |= full[:-1]
                    wide[:-1] |= full[1:]
                    wide[:, 1:] |= full[:, :-1]
                    wide[:, :-1] |= full[:, 1:]
                    full = wide
                top = min(top + apart, grid * 2)
            mask = outline(i, scale, gap)
            h, w = mask.shape
            if w > grid:
                return None, 1e9
            limit = min(top + h, grid * 2)
            area = full[:limit]
            if mask.all():
                total = np.zeros((limit + 1, grid + 1), np.int32)
                np.cumsum(np.cumsum(area, 0, dtype=np.int32), 1, out=total[1:, 1:])
                hits = total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w]
            else:
                tall_, wide = limit + h, grid + w
                tall_, wide = (int(2 ** math.ceil(math.log2(v))) for v in (tall_, wide))
                hits = np.fft.irfft2(np.fft.rfft2(area, (tall_, wide)) * np.conj(np.fft.rfft2(mask, (tall_, wide))), (tall_, wide))
                hits = np.round(hits[:limit - h + 1, :grid - w + 1])
            free = np.argwhere(hits.ravel() == 0)[:1, 0] if (hits == 0).any() else None
            if free is None:
                return None, 1e9
            y, x = divmod(int(free[0]), hits.shape[1])
            full[y:y + h, x:x + w] |= mask
            spot[i] = (x, y)
            top = max(top, y + h)
        return spot, top

    drawn = (size[:, 0] * size[:, 1]).sum()
    scale = min(grid / math.sqrt(drawn) * 1.0, (grid - 2 - margin * grid) / size[:, 0].max(), (grid - 2 - margin * grid) / size[:, 1].max())
    best = None
    for attempt in range(9):
        spot, top = place(scale)
        if top <= grid:
            if best is None or scale > best[1]:
                best = (spot, scale)
            if top > 0.985 * grid or attempt >= 6:
                break
            scale *= min(math.sqrt(grid / top) * 0.998, 1.10)
            if scale * size.max() > grid - 2 - margin * grid:
                break
        else:
            scale *= max(math.sqrt(grid / top) if top < 1e8 else 0.9, 0.9) * 0.997
            if best and scale <= best[1] * 1.004:
                break
    assert best, "the patches do not fit"
    spot, scale = best
    out = (at * scale + margin * grid / 2 + spot[island]) / grid
    base = 0
    for obj in objects:
        n = len(obj.data.loops)
        obj.data.uv_layers.active.data.foreach_set("uv", out[base:base + n].astype(np.float32).ravel())
        base += n


def bake(gid, objects, marks, out_dir, loose=(), size=None, log=print):
    """
    The pictures for a gun. objects are all its meshes; those in loose (names) can come away from the
    gun, so they throw no shade on it, nor it on them.
    """
    import time
    began = time.time()
    size = size or size_for(objects)
    for i, obj in enumerate(objects):
        if obj.name in loose:
            obj.location = (2.0 * (i + 1), 0, 0)
    unwrap(objects, 3.5 / size)
    textures.ensure_world(0.05)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 0

    def image(name, colour=False):
        im = bpy.data.images.new(name, size, size, alpha=False, float_buffer=True)
        im.colorspace_settings.name = 'Non-Color'
        return im

    def run(finishes, what, target, samples):
        for f in finishes.values():
            if what != "normal":
                f.show(what)
            else:
                f.show("lit")
            f.image.image = target
            f.g.n.active = f.image
        textures.bake(objects, 'NORMAL' if what == "normal" else 'EMIT', target, samples, margin=5)
        px = np.empty(size * size * 4, np.float32)
        target.pixels.foreach_get(px)
        return px.reshape(size, size, 4)[::-1, :, :3]

    data = image("data")
    finishes = dress(objects, marks)
    first = run(finishes, "data", data, 5)
    from PIL import Image, ImageFilter

    def eight(a):
        return Image.fromarray(np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8))
    clean = np.asarray(eight(first).filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 255.0
    back = np.ones((size, size, 4), np.float32)
    back[..., :3] = clean[::-1]
    data.pixels.foreach_set(back.ravel())
    log("%s measured %.0f s" % (gid, time.time() - began))
    normal = run(finishes, "normal", image("normal"), 5)
    log("%s relief %.0f s" % (gid, time.time() - began))
    for f in finishes.values():
        bpy.data.materials.remove(f.mat)
    finishes = dress(objects, marks, data)
    colour = run(finishes, "colour", image("colour"), 3)
    mask = run(finishes, "mask", image("mask"), 3)
    shade = run(finishes, "shade", image("shade"), 2)
    # The gaps between the patches take on the colours round them, so none of the black behind shows from afar.
    known = normal.max(-1) > 0.02
    colour, mask, shade, normal = (fill(a.astype(np.float64), known).astype(np.float32) for a in (colour, mask, shade, normal))
    srgb = np.where(colour <= 0.0031308, colour * 12.92, 1.055 * np.clip(colour, 1e-6, 1) ** (1 / 2.4) - 0.055)
    os.makedirs(out_dir, exist_ok=True)
    eight(srgb).save(os.path.join(out_dir, gid + "Albedo.jpg"), quality=88, subsampling=0)
    eight(normal).save(os.path.join(out_dir, gid + "Normal.jpg"), quality=90)
    half = size // 2
    small = eight(mask).resize((half, half), Image.LANCZOS)
    # Steps too fine to see, taken out: the file is a third of the size.
    m = np.asarray(small).astype(np.int32)
    m = np.clip(np.dstack([(m[..., 0] + 8) // 16 * 16, (m[..., 1] + 4) // 8 * 8, (m[..., 2] + 1) // 3 * 3]), 0, 255).astype(np.uint8)
    Image.fromarray(np.dstack([m[..., 0], m[..., 1], np.zeros_like(m[..., 0]), m[..., 2]]), "RGBA").save(os.path.join(out_dir, gid + "Mask.png"), optimize=True)
    grey = np.clip(shade[..., 0], 0, 1)
    eight(np.where(grey <= 0.0031308, grey * 12.92, 1.055 * np.clip(grey, 1e-6, 1) ** (1 / 2.4) - 0.055)).resize((half, half), Image.LANCZOS).save(os.path.join(out_dir, gid + "Shade.jpg"), quality=85)
    for f in finishes.values():
        bpy.data.materials.remove(f.mat)
    for obj in objects:
        obj.location = (0, 0, 0)
        slots = np.empty(len(obj.data.polygons), np.int32)
        obj.data.polygons.foreach_get("material_index", slots)
        obj.data.materials.clear()
        obj.data.polygons.foreach_set("material_index", slots)
    log("%s painted at %d in %.0f s" % (gid, size, time.time() - began))
    return size
