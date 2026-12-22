"""
Paints the soldier's face: its skin, the relief of its skin, and its eyes.

    python3 art/blender/paint_face.py <maps.npz> <out folder>

face.py bakes the maps: for every texel of the head's texture, where on the head it is, how
enclosed it is, and whether hair grows there. This paints on the head itself rather than on
the flat texture. What lies on the skin (hairs, lines, pores) is drawn on a sheet wrapped
round the head like a label round a tin, at ten or more pixels a millimetre, and each texel
looks up its own place on the sheet, so nothing is stretched by the texture's layout.

  SkinAlbedo.png  the colour of the skin over a neutral grey (0.75 in light), which the game
                  multiplies by the player's skin tone: the warmth of the cheeks, nose and
                  ears, the cooler jaw, lips, lids, each hair of the brows and of a day's
                  stubble, the scalp under the hair;
  SkinNormal.jpg  its relief: pores, the lips' creases, the lines a face makes;
  EyeAlbedo.png   the eyes, on MakeHuman's eye layout.

Needs numpy and Pillow (the system Python; Blender's may have neither).
"""
import math, os, sys

import numpy as np
from PIL import Image, ImageDraw

RNG = np.random.default_rng(7)

# The sheet round the head: across is the angle about this upright axis times this radius, so
# near the front it is in metres on the skin; up is height.
AXIS_Z, RADIUS = 0.045, 0.092


# ---------------------------------------------------------------------------- small tools

def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def blur(a, sigma):
    """A Gaussian blur of a 2D array, sigma in pixels."""
    if sigma <= 0:
        return a
    r = max(1, int(math.ceil(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k = (k / k.sum()).astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (r, r)
        b = np.pad(a, pad, mode="edge")
        out = np.zeros_like(a, dtype=np.float32)
        for i, w in enumerate(k):
            out += w * (b[i:i + a.shape[0], :] if axis == 0 else b[:, i:i + a.shape[1]])
        a = out
    return a


def look_up(image, col, row):
    """Bilinear samples of image at fractional columns and rows; 0 outside it."""
    h, w = image.shape
    inside = (col >= 0) & (col < w - 1) & (row >= 0) & (row < h - 1)
    c, r = np.where(inside, col, 0), np.where(inside, row, 0)
    c0, r0 = c.astype(np.int32), r.astype(np.int32)
    fc, fr = (c - c0).astype(np.float32), (r - r0).astype(np.float32)
    top = image[r0, c0] * (1 - fc) + image[r0, c0 + 1] * fc
    low = image[r0 + 1, c0] * (1 - fc) + image[r0 + 1, c0 + 1] * fc
    return np.where(inside, top * (1 - fr) + low * fr, 0.0)


class Sheet:
    """Part of the sheet round the head: from a0 to a1 across and y0 to y1 up (metres), at some pixels a millimetre."""

    def __init__(self, a0, a1, y0, y1, per_mm):
        self.a0, self.a1, self.y0, self.y1, self.scale = a0, a1, y0, y1, per_mm * 1000.0
        self.size = (int((a1 - a0) * self.scale), int((y1 - y0) * self.scale))

    def px(self, a, y):
        return ((a - self.a0) * self.scale, (y - self.y0) * self.scale)

    def grid(self):
        a = self.a0 + (np.arange(self.size[0]) + 0.5) / self.scale
        y = self.y0 + (np.arange(self.size[1]) + 0.5) / self.scale
        return np.meshgrid(a, y)

    def noise(self, wavelength, seed):
        """Smooth noise about 0, roughly -1 to 1, with features this many metres across."""
        rng = np.random.default_rng(seed)
        cells = wavelength * self.scale
        h, w = int(self.size[1] / cells) + 4, int(self.size[0] / cells) + 4
        coarse = blur(rng.standard_normal((h, w)).astype(np.float32), 0.6)
        coarse /= coarse.std() * 2
        col, row = np.meshgrid((np.arange(self.size[0]) / cells) + 1, (np.arange(self.size[1]) / cells) + 1)
        # Eased between the coarse points, so they do not show as a grid.
        ec, er = np.floor(col), np.floor(row)
        fc, fr = col - ec, row - er
        return look_up(coarse, ec + fc * fc * (3 - 2 * fc), er + fr * fr * (3 - 2 * fr))

    def hairs(self, strands, over=2):
        """
        Draws hairs: each is (points on the sheet, width in metres at the root, strength).
        They taper to their tips. Returns how much each pixel is covered, 0..1.
        """
        w, h = self.size[0] * over, self.size[1] * over
        image = Image.new("L", (w, h), 0)
        draw = ImageDraw.Draw(image)
        for points, width, strength in strands:
            pts = [tuple(c * over for c in self.px(a, y)) for a, y in points]
            n = len(pts) - 1
            for k in range(n):
                t = k / n
                wide = width * self.scale * over * (1 - 0.75 * t)
                draw.line([pts[k], pts[k + 1]], fill=int(255 * strength * min(1.0, wide)), width=max(1, int(round(wide))))
        image = image.resize(self.size, Image.BOX)
        return np.asarray(image, dtype=np.float32) / 255.0

    def groove(self, points, width):
        """A soft line through points on the sheet, 1 along its middle, fading at its ends."""
        a, y = np.array(points).T
        t = np.linspace(0, 1, len(a))
        fine = np.linspace(0, 1, 60)
        a, y = np.interp(fine, t, a), np.interp(fine, t, y)
        a, y = np.convolve(np.pad(a, 6, mode="edge"), np.ones(13) / 13, "valid"), np.convolve(np.pad(y, 6, mode="edge"), np.ones(13) / 13, "valid")
        ga, gy = self.grid()
        out = np.zeros(ga.shape, np.float32)
        for k in range(len(a) - 1):
            pa, py = ga - a[k], gy - y[k]
            da, dy = a[k + 1] - a[k], y[k + 1] - y[k]
            u = np.clip((pa * da + py * dy) / max(1e-12, da * da + dy * dy), 0, 1)
            d2 = (pa - u * da) ** 2 + (py - u * dy) ** 2
            along = (k + 0.5) / (len(a) - 1)
            fade = min(1.0, along / 0.22) * min(1.0, (1 - along) / 0.22)
            out = np.maximum(out, np.exp(-0.5 * d2 / width ** 2) * fade)
        return out


# ---------------------------------------------------------------------------- the face

class Face:
    def __init__(self, path):
        m = np.load(path)
        self.pos = m["position"].astype(np.float32)
        self.cover = m["cover"]
        self.size = self.cover.shape[0]
        x, y, z = (self.pos[..., k] for k in range(3))
        self.x, self.y, self.z = x, y, z
        self.a = RADIUS * np.arctan2(x, z - AXIS_Z)
        self.front = smooth(0.03, 0.075, z)
        self.near, self.wide, self.scalp, self.ear = (self.enlarge(m[k]) for k in ("near", "wide", "scalp", "ear"))
        self.upper_lip, self.lower_lip, self.lip_line = m["upper_lip"], m["lower_lip"], m["lip_line"]
        self.lids = {-1: m["lid_left"], 1: m["lid_right"]}
        self.mouth_y = float(self.lip_line[0][1])
        self.mouth_half = float(max(self.upper_lip[-1][0], self.lower_lip[-1][0]))
        self.eye_y = float(np.mean([l[:, 1:].mean() for l in self.lids.values()]))

    def enlarge(self, a):
        """A map baked at half size, brought up to the texture's."""
        if a.shape[0] == self.size:
            return a.astype(np.float32)
        image = Image.fromarray(a.astype(np.float32), "F").resize((self.size, self.size), Image.BICUBIC)
        return np.clip(np.asarray(image, dtype=np.float32), 0, 1)

    def from_sheet(self, sheet, image):
        col, row = sheet.px(self.a, self.y)
        return look_up(image, col - 0.5, row - 0.5) * self.cover


def lips(f):
    """Where the lips are (1 on them), how far from the line between them (metres, up positive), and the way across them (0 at the middle, 1 at a corner)."""
    ax = np.abs(f.x)
    half = f.mouth_half
    line = np.interp(ax, f.lip_line[:, 0], f.lip_line[:, 1])
    up = np.interp(ax, f.upper_lip[:, 0], f.upper_lip[:, 1])
    low = np.interp(ax, f.lower_lip[:, 0], f.lower_lip[:, 1])
    # The edges come together at the corners.
    close = smooth(half, half * 0.86, ax)
    up, low = line + (up - line) * close, line + (low - line) * close
    soft = 0.0008
    on = smooth(up + soft, up - soft, f.y) * smooth(low - soft, low + soft, f.y) * smooth(half + 0.0005, half - 0.0015, ax)
    on = on * smooth(0.09, 0.11, f.z)
    return on, f.y - line, np.clip(ax / half, 0, 1), up - line, line - low


def beard_edge(ax):
    """The height the beard reaches on the cheek, by how far round from the middle."""
    return np.interp(ax, [0.0, 0.020, 0.030, 0.040, 0.055, 0.080, 0.098, 0.106, 0.112, 0.130],
                     [1.5865, 1.5855, 1.5800, 1.5690, 1.5650, 1.5730, 1.5880, 1.6050, 1.6300, 1.6400])


def beard(f, lip):
    ax = np.abs(f.a)
    edge = beard_edge(ax)
    on = smooth(edge + 0.010, edge - 0.010, f.y) * smooth(1.468, 1.505, f.y) * smooth(0.150, 0.128, ax)
    # Thin beside the mouth and under the lower lip, except the patch in the middle.
    below = f.mouth_y - f.y
    bare = smooth(0.010, 0.013, below) * smooth(0.024, 0.018, below) * smooth(0.006, 0.010, ax) * smooth(0.024, 0.016, ax)
    on = on * (1 - 0.65 * bare) * (1 - lip) * (1 - f.ear)
    return on


def brow_line(u):
    """The middle of a brow and half its height, along it from the inner end (0) to the tail (1)."""
    y = np.interp(u, [0, 0.15, 0.35, 0.62, 0.8, 1.0], [0.0120, 0.0130, 0.0147, 0.0163, 0.0154, 0.0122])
    half = np.interp(u, [0, 0.12, 0.35, 0.62, 0.85, 1.0], [0.0036, 0.0046, 0.0046, 0.0037, 0.0021, 0.0007])
    return y, half


BROW_IN, BROW_OUT = 0.0125, 0.0600


def brow_hairs(f, side):
    strands = []
    count = 820
    for _ in range(count):
        u = RNG.random() ** 0.92
        v = np.clip(RNG.normal(0, 0.5), -1.15, 1.15)
        mid, half = brow_line(u)
        a = BROW_IN + (BROW_OUT - BROW_IN) * u + RNG.normal(0, 0.0004)
        y = f.eye_y + mid + half * v
        # Upright at the inner end, laid over towards the tail; the top hairs comb down and the bottom ones up.
        angle = np.interp(u, [0, 0.1, 0.3, 0.65, 1.0], [78, 58, 32, 6, -22]) - 20 * v * smooth(0.06, 0.3, u) + RNG.normal(0, 9)
        length = np.interp(u, [0, 0.15, 0.6, 1.0], [0.0052, 0.0075, 0.0072, 0.0046]) * RNG.uniform(0.6, 1.1)
        points, th = [], math.radians(angle)
        steps = 6
        # Rooted back along the hair, so the brow's middle is where the hairs' middles are.
        pa, py = a - math.cos(th) * length * 0.4, y - math.sin(th) * length * 0.4
        for k in range(steps + 1):
            points.append((side * pa, py))
            pa += math.cos(th) * length / steps
            py += math.sin(th) * length / steps
            th -= math.radians(5) * (1 if v > -0.2 else -0.4)
        edge = 1 - 0.45 * max(0.0, abs(v) - 0.6) / 0.55
        strands.append((points, RNG.uniform(0.00015, 0.00023), RNG.uniform(0.6, 1.0) * edge))
    # A few finer stragglers round it.
    for _ in range(90):
        u, v = RNG.random(), RNG.choice([-1, 1]) * RNG.uniform(1.0, 1.7)
        mid, half = brow_line(u)
        a, y = BROW_IN - 0.002 + (BROW_OUT - BROW_IN) * u, f.eye_y + mid + half * v
        th = math.radians(np.interp(u, [0, 0.3, 1.0], [75, 30, -15]) + RNG.normal(0, 15))
        length = RNG.uniform(0.002, 0.0035)
        strands.append(([(side * a, y), (side * (a + math.cos(th) * length), y + math.sin(th) * length)], 0.00009, 0.4))
    return strands


def stubble_hairs(count, sheet, density):
    """Short hairs, thick on the ground where density(a, y) is high, lying down and outwards."""
    a = RNG.uniform(sheet.a0, sheet.a1, count)
    y = RNG.uniform(sheet.y0, sheet.y1, count)
    keep = RNG.random(count) < density(a, y)
    strands = []
    for pa, py in zip(a[keep], y[keep]):
        th = math.radians(-90 + (35 if pa > 0 else -35) * min(1.0, abs(pa) / 0.05) + RNG.normal(0, 28))
        length = RNG.uniform(0.0007, 0.0015)
        strands.append(([(pa, py), (pa + math.cos(th) * length, py + math.sin(th) * length)], RNG.uniform(0.00010, 0.00017), RNG.uniform(0.5, 1.0)))
    return strands


def mix(colour, other, amount):
    amount = amount[..., None]
    return colour * (1 - amount) + colour * np.array(other, np.float32) * amount


def cover_with(colour, solid, amount):
    amount = amount[..., None]
    return colour * (1 - amount) + np.array(solid, np.float32) * amount


def paint_skin(f):
    """The skin's colour (light, not sRGB), and its height in metres."""
    ax = np.abs(f.a)
    whole = Sheet(-0.30, 0.30, 1.40, 1.80, 2)
    fine = Sheet(-0.135, 0.135, 1.46, 1.72, 8)
    lip, from_line, across, tall_up, tall_low = lips(f)
    grow = beard(f, lip)
    eye = f.eye_y

    # ---- the ground: a neutral skin, never one flat colour
    colour = np.full(f.pos.shape, 0.75, np.float32)
    blotch = f.from_sheet(whole, whole.noise(0.016, 1)) * 0.6 + f.from_sheet(whole, whole.noise(0.006, 2)) * 0.4
    colour = mix(colour, (1.05, 0.93, 0.90), np.clip(blotch, 0, 1) * 0.55)
    colour = mix(colour, (0.95, 0.97, 0.97), np.clip(-blotch, 0, 1) * 0.55)
    grain = f.from_sheet(fine, fine.noise(0.0016, 3) * 0.6 + fine.noise(0.0007, 4) * 0.4)
    colour = colour * (1 + 0.035 * grain)[..., None]

    # ---- a face's three bands: pale gold brow, red middle, cooler jaw
    colour = mix(colour, (1.05, 1.02, 0.94), smooth(eye + 0.022, eye + 0.045, f.y) * f.front * 0.7)

    def spot(a, y, ra, ry, both=True):
        d = ((ax if both else f.a) - a) ** 2 / ra ** 2 + (f.y - y) ** 2 / ry ** 2
        return np.exp(-1.2 * d) * f.front

    red = 0.42 * spot(0.046, eye - 0.030, 0.028, 0.022) + 0.45 * spot(0.0, eye - 0.033, 0.017, 0.014, False) + 0.20 * spot(0.0, eye - 0.012, 0.010, 0.02, False)
    red = np.clip(red + 0.45 * f.ear * smooth(0.95, 0.5, f.wide) + 0.25 * f.ear, 0, 1)
    colour = mix(colour, (1.03, 0.80, 0.76), red)
    # Broken veins at the wings of the nose.
    colour = mix(colour, (1.0, 0.72, 0.70), 0.6 * spot(0.015, eye - 0.040, 0.006, 0.007))
    colour = mix(colour, (0.92, 0.94, 0.95), grow * 0.5)

    # ---- a few moles and freckles, where they fell
    marks = np.zeros_like(f.x)
    for ma, my, r, s in ((0.041, eye - 0.047, 0.0009, 0.75), (-0.028, eye + 0.034, 0.0007, 0.6), (-0.057, eye - 0.071, 0.0008, 0.65), (0.066, eye - 0.018, 0.0006, 0.5)):
        marks = np.maximum(marks, s * smooth(r * 1.5, r * 0.7, np.hypot(f.a - ma, f.y - my)))
    freckles = np.zeros(fine.size[::-1], np.float32)
    n = 420
    fa, fy = RNG.normal(0, 0.038, n), RNG.normal(eye - 0.024, 0.013, n)
    col, row = (c.astype(int) for c in fine.px(fa, fy))
    ok = (col >= 0) & (col < fine.size[0]) & (row >= 0) & (row < fine.size[1])
    np.add.at(freckles, (row[ok], col[ok]), RNG.uniform(0.3, 1.0, n)[ok])
    freckles = blur(freckles, 3.2)
    freckles = np.clip(freckles / 0.0155, 0, 1)
    colour = mix(colour, (0.88, 0.78, 0.70), f.from_sheet(fine, freckles) * 0.35)
    colour = mix(colour, (0.42, 0.32, 0.28), marks)

    # ---- the eyes: lids a little darker and pinker, a lash line, tired skin beneath
    height = np.zeros_like(f.x)
    for side, lid in f.lids.items():
        xs, up, low = lid.T
        cx = (xs[0] + xs[-1]) / 2
        here = (f.x * side > 0) & (f.z > 0.08)
        u = np.interp(f.x, xs, up)
        l = np.interp(f.x, xs, low)
        beyond = np.maximum(np.maximum(xs[0] - f.x, f.x - xs[-1]), 0)
        du = np.hypot(np.maximum(f.y - u, 0), beyond)
        dl = np.hypot(np.maximum(l - f.y, 0), beyond)
        round_eye = np.exp(-((f.x - cx) / 0.021) ** 2 - ((f.y - eye) / 0.012) ** 2) * here
        colour = mix(colour, (0.93, 0.83, 0.82), round_eye * 0.75)
        under = np.exp(-((f.x - cx + side * 0.003) / 0.014) ** 2 - ((f.y - (eye - 0.0125)) / 0.0045) ** 2) * here
        colour = mix(colour, (0.88, 0.80, 0.84), under * 0.65)
        above = f.y > (u + l) / 2
        inner = xs[-1] if side < 0 else xs[0]
        # The rim of the lids, wet and pink, pinkest at the inner corner.
        rim = np.where(above, smooth(0.0011, 0.0002, du), smooth(0.0016, 0.0003, dl)) * here
        colour = mix(colour, (0.98, 0.66, 0.62), rim * 0.75)
        corner = smooth(0.0035, 0.0010, np.hypot(f.x - inner, f.y - np.interp(inner, xs, low))) * here
        colour = mix(colour, (1.0, 0.62, 0.58), corner * 0.8)
        # The lash line: dark along the upper lid, a hint along the lower.
        along = np.clip((f.x - xs[0]) / (xs[-1] - xs[0]), 0, 1)
        outer = along if side > 0 else 1 - along
        lash = np.where(above, smooth(0.0011, 0.0004, np.abs(du - 0.0003)) * (0.55 + 0.45 * outer), 0.30 * smooth(0.0009, 0.0003, np.abs(dl - 0.0006)) * outer)
        colour = cover_with(colour, (0.05, 0.035, 0.03), lash * here * 0.8 * smooth(0.0025, 0.0, beyond))

    # ---- lips: a dry, even colour, deeper on the upper lip and towards the line between them
    upper = from_line > 0
    inside = np.where(upper, np.clip(from_line / np.maximum(tall_up, 1e-4), 0, 1), np.clip(-from_line / np.maximum(tall_low, 1e-4), 0, 1))
    tone = np.where(upper[..., None], np.array((0.80, 0.60, 0.57), np.float32), np.array((0.88, 0.70, 0.67), np.float32))
    tone = tone * (0.86 + 0.14 * smooth(0.0, 0.5, inside))[..., None]
    colour = colour * (1 - 0.85 * lip[..., None]) + colour * tone * 0.85 * lip[..., None]
    seam = np.exp(-(from_line / 0.0007) ** 2) * smooth(f.mouth_half + 0.002, f.mouth_half - 0.001, np.abs(f.x)) * smooth(0.10, 0.115, f.z)
    colour = mix(colour, (0.42, 0.27, 0.26), seam * 0.8)
    # Paler along the upper lip's edge, and a shadow under the lower one.
    edge = np.exp(-((from_line - tall_up - 0.0008) / 0.0008) ** 2) * smooth(1.0, 0.6, across) * smooth(0.10, 0.115, f.z)
    colour = mix(colour, (1.05, 1.0, 0.98), edge * 0.5)
    creases = np.zeros_like(f.x)
    for wave, seed in ((0.0011, 11), (0.0019, 12)):
        phase = 2 * math.pi * f.x / wave + 2.2 * f.from_sheet(fine, fine.noise(0.004, seed))
        creases += 0.5 * np.maximum(0, np.sin(phase)) ** 3
    creases *= lip * smooth(1.0, 0.75, across)
    colour = colour * (1 - 0.13 * creases)[..., None]
    height -= 0.00010 * creases

    # ---- hairs: the brows, the day's stubble, the scalp
    brows = Sheet(-0.070, 0.070, eye + 0.001, eye + 0.034, 14)
    hairs = brows.hairs(brow_hairs(f, -1) + brow_hairs(f, 1))
    under = f.from_sheet(brows, blur(hairs, 9.0))
    on_brow = f.from_sheet(brows, hairs)
    colour = mix(colour, (0.50, 0.42, 0.38), np.clip(under * 1.25, 0, 0.75) * f.front)
    colour = cover_with(colour, (0.050, 0.036, 0.030), np.clip(on_brow * 0.92, 0, 1) * f.front)
    height += 0.00012 * on_brow * f.front

    def ground(a, y):
        # The same beard, asked of the sheet rather than the texture.
        g = np.abs(a)
        e = beard_edge(g)
        d = smooth(e + 0.008, e - 0.008, y) * smooth(1.468, 1.505, y) * smooth(0.146, 0.128, g)
        chin = np.exp(-(a / 0.030) ** 2 - ((y - 1.533) / 0.022) ** 2)
        lip_top = np.exp(-(a / 0.024) ** 2 - ((y - (f.mouth_y + 0.015)) / 0.007) ** 2)
        return d * (0.50 + 0.5 * np.maximum(chin, lip_top))
    low = Sheet(-0.150, 0.150, 1.465, 1.655, 10)
    stubble = f.from_sheet(low, low.hairs(stubble_hairs(70000, low, ground)))
    colour = mix(colour, (0.72, 0.71, 0.73), grow * 0.36)
    colour = cover_with(colour, (0.10, 0.085, 0.08), np.clip(stubble * 0.75, 0, 1) * smooth(0.05, 0.4, grow))
    height += 0.00005 * stubble * grow

    # The scalp: clipped hair everywhere it grows, soft at the hairline.
    crop = Sheet(-RADIUS * math.pi, RADIUS * math.pi, 1.54, 1.80, 4)
    clipped = f.from_sheet(crop, crop.hairs(stubble_hairs(95000, crop, lambda a, y: np.full(a.shape, 0.9)), over=2))
    # Over the crown the sheet bunches up; there the tone alone does.
    on_top = smooth(1.735, 1.700, f.y)
    scalp = smooth(0.10, 0.55, f.scalp)
    colour = mix(colour, (0.42, 0.38, 0.36), smooth(0.10, 0.75, f.scalp))
    colour = cover_with(colour, (0.050, 0.040, 0.034), np.clip((clipped * 0.85 * on_top + 0.45 * (1 - on_top)) * scalp, 0, 1))

    # ---- relief: pores, and the lines this face makes
    shallow = 1 - 0.6 * grow
    pores = np.zeros(fine.size[::-1], np.float32)
    n = 52000
    pa, py = RNG.uniform(fine.a0, fine.a1, n), RNG.uniform(fine.y0, fine.y1, n)
    col, row = (c.astype(int) for c in fine.px(pa, py))
    pores[np.clip(row, 0, fine.size[1] - 1), np.clip(col, 0, fine.size[0] - 1)] = RNG.uniform(0.3, 1.0, n)
    pores = blur(pores, 1.15)
    pores = np.clip(pores / 0.12, 0, 1)
    where = 0.35 + 0.65 * np.clip(spot(0.030, eye - 0.030, 0.022, 0.022) + spot(0.0, eye - 0.030, 0.016, 0.024, False) + 0.6 * spot(0.0, eye + 0.035, 0.03, 0.014, False), 0, 1)
    open_pores = f.from_sheet(fine, pores) * where * (1 - lip) * smooth(0.0, 0.5, f.front)
    height -= 0.000045 * open_pores * shallow
    colour = colour * (1 - 0.055 * open_pores)[..., None]
    height += 0.000022 * f.from_sheet(fine, fine.noise(0.0011, 21)) + 0.00003 * f.from_sheet(fine, fine.noise(0.0028, 22))

    lines = Sheet(-0.105, 0.105, 1.47, 1.70, 3)
    relief = np.zeros(lines.size[::-1], np.float32)
    # Across the forehead, broken and wandering.
    for y, a0, a1, d in ((0.0335, -0.030, 0.034, 0.7), (0.0415, -0.038, 0.031, 1.0), (0.0500, -0.028, 0.036, 0.6)):
        pts = [(a, eye + y + 0.0010 * math.sin(a * 130 + y * 900) - 7.0 * a * a * 0.4) for a in np.linspace(a0, a1, 12)]
        relief += 0.00011 * d * lines.groove(pts, 0.0008)
    for side in (-1, 1):
        # Between the brows.
        relief += 0.00013 * lines.groove([(side * 0.0075, eye + 0.0105), (side * 0.0085, eye + 0.0165), (side * 0.0070, eye + 0.0235)], 0.0009)
        # From the wing of the nose round the mouth.
        relief += 0.00030 * lines.groove([(side * 0.0185, eye - 0.0375), (side * 0.0245, eye - 0.0460), (side * 0.0305, eye - 0.0570), (side * 0.0325, eye - 0.0690)], 0.0013)
        # Under the eye.
        relief += 0.00016 * lines.groove([(side * 0.0170, eye - 0.0090), (side * 0.0240, eye - 0.0135), (side * 0.0330, eye - 0.0140), (side * 0.0420, eye - 0.0105)], 0.0009)
        # Crow's feet, just a few.
        for up, reach, d in ((0.0045, 0.011, 0.8), (0.0000, 0.013, 1.0), (-0.0050, 0.011, 0.7)):
            relief += 0.00009 * d * lines.groove([(side * 0.0500, eye - 0.0010 + up * 0.35), (side * (0.0500 + reach * 0.5), eye - 0.0015 + up * 0.75), (side * (0.0500 + reach), eye - 0.0030 + up * 1.3)], 0.0006)
    # Round the neck.
    for y in (1.488, 1.502):
        relief += 0.00016 * lines.groove([(a, y - 1.2 * a * a) for a in np.linspace(-0.06, 0.06, 9)], 0.0010)
    cut = f.from_sheet(lines, relief)
    height -= cut
    colour = colour * (1 - np.clip(cut / 0.0003, 0, 1) * 0.10)[..., None]

    # ---- shade where the skin folds in on itself: nostrils, ears, the corners of the eyes, under the jaw
    close, open_ = np.clip(f.near, 0, 1), np.clip(f.wide, 0, 1)
    shade = (0.45 + 0.55 * smooth(0.0, 0.9, close)) * (0.80 + 0.20 * open_)
    tint = 1 - (1 - shade)[..., None] * np.array((0.80, 1.0, 1.02), np.float32)
    colour = colour * tint
    return np.clip(colour, 0.004, 1.0), height


def to_normals(f, height):
    """The relief as a tangent-space normal map (x along u, y along v), from the real size of each texel."""
    def slope(axis):
        dh = np.roll(height, -1, axis) - np.roll(height, 1, axis)
        dp = np.roll(f.pos, -1, axis) - np.roll(f.pos, 1, axis)
        size = np.sqrt((dp ** 2).sum(-1))
        good = f.cover & np.roll(f.cover, -1, axis) & np.roll(f.cover, 1, axis) & (size > 1e-6) & (size < 0.004)
        return np.where(good, dh / np.maximum(size, 1e-6), 0.0)
    nx, ny = -slope(1), -slope(0)
    nz = np.ones_like(nx)
    n = np.stack([nx, ny, nz], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


# ---------------------------------------------------------------------------- the eyes

def paint_eyes(size=1024, over=2):
    """
    Both eyes on MakeHuman's eye layout (two discs, each an eye seen from the front): a warm
    white that darkens and reddens towards the lids, fine veins, and a hazel-brown iris with
    a dark rim, fibres and a paler ring round the pupil. The lids' shadow falls across the
    top of each, as nothing in the game casts it.
    """
    n = size * over
    v, u = np.mgrid[0:n, 0:n].astype(np.float32)
    u, v = (u + 0.5) / n, (v + 0.5) / n              # v down
    out = np.empty((n, n, 3), np.float32)
    out[:] = (0.62, 0.58, 0.55)
    iris_r, mm = 0.1143, 0.0193                       # the iris's radius, and a millimetre, in the texture
    for k, (cx, cy) in enumerate(((0.2925, 0.7100), (0.7071, 0.2971))):
        dx, dy = u - cx, v - cy
        r = np.hypot(dx, dy)
        th = np.arctan2(dy, dx)
        disc = r < 0.291
        white = np.empty_like(out)
        white[:] = (0.62, 0.595, 0.575)
        far = smooth(iris_r * 1.1, 0.27, r)[..., None]
        white = white * (1 - far) + np.array((0.46, 0.34, 0.30), np.float32) * far
        # Veins, reaching in from the corners.
        rng = np.random.default_rng(40 + k)
        veins = Image.new("L", (n // 2, n // 2), 0)
        d = ImageDraw.Draw(veins)
        for _ in range(46):
            a = rng.choice([0.0, math.pi]) + rng.normal(0, 0.55)
            rr, aa, pts = 0.28, a, []
            while rr > iris_r * rng.uniform(1.15, 1.7):
                pts.append(((cx + rr * math.cos(aa)) * n / 2, (cy + rr * math.sin(aa)) * n / 2))
                rr -= 0.006
                aa += rng.normal(0, 0.05)
            if len(pts) > 1:
                d.line(pts, fill=int(rng.uniform(40, 110)), width=1)
        veins = blur(np.asarray(veins.resize((n, n), Image.BICUBIC), np.float32) / 255, 1.2)[..., None]
        white = white * (1 - veins * 0.55) + np.array((0.62, 0.20, 0.17), np.float32) * veins * 0.55

        t = r / iris_r
        rng = np.random.default_rng(60 + k)
        # Fibres: noise that changes quickly round the iris and slowly out along it.
        table = rng.standard_normal((9, 420)).astype(np.float32)
        table = np.concatenate([table, table[:, :2]], 1)
        fibre = look_up(table, (th + math.pi) / (2 * math.pi) * 419.9, np.clip(t, 0, 1) * 7.9)
        coarse = rng.standard_normal((5, 60)).astype(np.float32)
        coarse = np.concatenate([coarse, coarse[:, :2]], 1)
        fibre = 0.55 * fibre + 0.5 * look_up(coarse, (th + math.pi) / (2 * math.pi) * 59.9, np.clip(t, 0, 1) * 3.9)
        body, ring = np.array((0.125, 0.068, 0.035), np.float32), np.array((0.215, 0.120, 0.054), np.float32)
        inner = np.exp(-((t - 0.56) / 0.17) ** 2)[..., None]
        iris = body * (1 - inner) + ring * inner
        iris = iris * np.clip(1 + 0.42 * fibre, 0.25, 2.2)[..., None]
        iris = iris * (1 - 0.80 * smooth(0.80, 1.0, t))[..., None]
        # Lighter opposite the light, as light through the cornea gathers there.
        iris = iris * (1 + 0.55 * smooth(-0.2, 0.9, dy / iris_r) * smooth(0.38, 0.65, t))[..., None]
        # Wide open, so that it can be made out from across a room.
        pupil = smooth(0.445, 0.405, t + 0.006 * np.sin(th * 9))[..., None]
        iris = iris * (1 - pupil) + 0.002 * pupil
        on = smooth(1.03, 0.97, t)[..., None]
        eye = white * (1 - on) + iris * on
        # The upper lid's shadow, and a little at the lower.
        shadow = 1 - 0.70 * smooth(-1.2 * mm, -4.4 * mm, dy) - 0.18 * smooth(3.4 * mm, 5.6 * mm, dy)
        eye = eye * np.clip(shadow, 0.2, 1)[..., None]
        out = np.where(disc[..., None], eye, out)
    out = out.reshape(size, over, size, over, 3).mean((1, 3))
    return out


# ---------------------------------------------------------------------------- writing

def srgb(light):
    light = np.clip(light, 0, 1)
    return np.where(light <= 0.0031308, light * 12.92, 1.055 * light ** (1 / 2.4) - 0.055)


def fill_empty(image, known):
    """Colours the space round the pieces from their edges, so smaller mipmaps never blend black into the face (fill_margins.py)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fill_margins import fill
    return fill(image.astype(np.float64), known)


def main(maps, out):
    f = Face(maps)
    colour, height = paint_skin(f)
    skin = fill_empty(srgb(colour) * 255, f.cover)
    # The texture's rows run bottom to top.
    Image.fromarray(np.clip(skin[::-1] + 0.5, 0, 255).astype(np.uint8), "RGB").save(os.path.join(out, "SkinAlbedo.png"), optimize=True)
    normals = to_normals(f, height)
    normals[~f.cover] = (0, 0, 1)
    pixels = np.clip((normals * 0.5 + 0.5) * 255 + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(pixels[::-1], "RGB").save(os.path.join(out, "SkinNormal.jpg"), quality=93, subsampling=0)
    Image.fromarray(np.clip(srgb(paint_eyes()) * 255 + 0.5, 0, 255).astype(np.uint8), "RGB").save(os.path.join(out, "EyeAlbedo.png"), optimize=True)
    print("painted the face: eye height %.4f, mouth %.4f, half its width %.4f" % (f.eye_y, f.mouth_y, f.mouth_half))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
