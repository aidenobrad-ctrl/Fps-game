"""Makes everything that is laid over something else in the game: stencils and signs on the crates and
containers, bullet holes in what they were shot into, and the wounds on people.

    python3 art/surfaces/build_decals.py [marks|holes|wounds ...]

Drawn here from nothing: no photographs. In game/Assets/_Project/Resources/Decals it writes:

    MarksColor         the stencils, in white (the game gives them their ink), and the signs in colour
    Holes...           a sheet of 4 x 4: stone, metal, wood, and brick (2) with blood on a wall (2).
                       Color (with how much of it shows), Normal, Mask, and Height for its depth
    Wound...           a torn hole in cloth, one in skin, a struck plate, and the blood that spreads
                       from them (Color, Normal, Mask)

Where each stencil is on the sheet is in Client/Visuals/Marks.cs as well.
"""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

import build_surfaces as base
from build_props import noise, slopes, step
from build_surfaces import encoded, linear

BOLD = WIDE = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
SIZE = 2048

# Each stencil's place on the sheet: left, top, width, height.
MARKS = {
    "Ammunition": (0, 0, 896, 448), "Studio": (896, 0, 896, 448), "Explosives": (0, 448, 896, 448), "Recoil": (896, 448, 896, 448),
    "ThisWayUp": (0, 896, 384, 384), "Fragile": (384, 896, 384, 384), "KeepDry": (768, 896, 384, 384), "HighVoltage": (1152, 896, 384, 384), "ContainerData": (1536, 896, 384, 384),
    "Number1": (0, 1280, 256, 256), "Number2": (256, 1280, 256, 256), "ContainerCode": (512, 1280, 1024, 256), "StripesLong": (0, 1536, 2048, 256), "Serial": (0, 1792, 1024, 256),
}


# ---------------------------------------------------------------------- stencils

def letters(draw, text, box, font=BOLD, bridge=True, spacing=0.05):
    """Text cut as a stencil is, with bridges across the closed letters, filling a box."""
    left, top, wide, high = box
    size = int(high * 1.36)
    while True:
        f = ImageFont.truetype(font, size)
        gap = size * spacing
        total = sum(f.getlength(c) + gap for c in text) - gap
        if total <= wide:
            break
        size = int(size * min(0.98, wide / total))
    caps = f.getbbox("H")
    x, y = left + (wide - total) / 2, top + (high - (caps[3] - caps[1])) / 2 - caps[1]
    for c in text:
        w = f.getlength(c)
        draw.text((x, y), c, 255, font=f)
        if bridge and c in "ABDOPQR046890":
            at, half = x + w * 0.5, max(2, size * 0.026)
            draw.rectangle((at - half, y + caps[1] - 4, at + half, y + caps[3] + 4), 0)
        x += w + gap


def arrow(draw, x, y, w, h):
    draw.polygon([(x, y - h / 2), (x + w / 2, y - h * 0.08), (x + w * 0.2, y - h * 0.08), (x + w * 0.2, y + h / 2), (x - w * 0.2, y + h / 2), (x - w * 0.2, y - h * 0.08), (x - w / 2, y - h * 0.08)], 255)


def marks(out):
    ink = Image.new("L", (SIZE, SIZE), 0)
    colour = np.ones((SIZE, SIZE, 3), np.float32)
    draw = ImageDraw.Draw(ink)

    def place(name, inset=14):
        x, y, w, h = MARKS[name]
        return x + inset, y + inset, w - inset * 2, h - inset * 2

    x, y, w, h = place("Ammunition")
    letters(draw, "AMMUNITION", (x, y, w, h * 0.36))
    letters(draw, "5.56 MM  BALL", (x, y + h * 0.44, w, h * 0.22))
    letters(draw, "1680 RDS   LOT NX-0417", (x, y + h * 0.78, w, h * 0.15))
    x, y, w, h = place("Studio")
    letters(draw, "NXTBIT", (x, y + h * 0.08, w, h * 0.58))
    letters(draw, "ARMS  AND  SUPPLY", (x, y + h * 0.77, w, h * 0.17))
    x, y, w, h = place("Explosives")
    letters(draw, "EXPLOSIVE", (x, y, w, h * 0.40))
    letters(draw, "HANDLE WITH CARE", (x, y + h * 0.50, w, h * 0.20))
    letters(draw, "GRENADES HAND  M67  30 EA", (x, y + h * 0.80, w, h * 0.14))
    x, y, w, h = place("Recoil")
    letters(draw, "RECOIL", (x, y + h * 0.14, w, h * 0.66))
    draw.rectangle((x, y, x + w, y + h * 0.045), 255)
    draw.rectangle((x, y + h * 0.955, x + w, y + h), 255)

    x, y, w, h = place("ThisWayUp", 20)
    arrow(draw, x + w * 0.27, y + h * 0.36, w * 0.4, h * 0.7)
    arrow(draw, x + w * 0.73, y + h * 0.36, w * 0.4, h * 0.7)
    draw.rectangle((x + w * 0.04, y + h * 0.76, x + w * 0.96, y + h * 0.80), 255)
    letters(draw, "THIS WAY UP", (x, y + h * 0.86, w, h * 0.13))
    x, y, w, h = place("Fragile", 20)
    m = x + w / 2
    draw.polygon([(m - w * 0.25, y), (m + w * 0.25, y), (m + w * 0.20, y + h * 0.34), (m + w * 0.06, y + h * 0.45), (m - w * 0.06, y + h * 0.45), (m - w * 0.20, y + h * 0.34)], 255)
    draw.line([(m + w * 0.06, y - 4), (m + w * 0.01, y + h * 0.11), (m + w * 0.08, y + h * 0.17), (m + w * 0.02, y + h * 0.27)], 0, 7)
    draw.rectangle((m - w * 0.030, y + h * 0.47, m + w * 0.030, y + h * 0.68), 255)
    draw.rectangle((m - w * 0.18, y + h * 0.69, m + w * 0.18, y + h * 0.75), 255)
    letters(draw, "FRAGILE", (x, y + h * 0.84, w, h * 0.15))
    x, y, w, h = place("KeepDry", 20)
    m = x + w / 2
    draw.pieslice((m - w * 0.36, y + h * 0.02, m + w * 0.36, y + h * 0.72), 180, 360, 255)
    for k in (-1, 0, 1):
        draw.ellipse((m + k * w * 0.24 - w * 0.12, y + h * 0.31, m + k * w * 0.24 + w * 0.12, y + h * 0.43), 0)
    draw.line([(m, y + h * 0.36), (m, y + h * 0.68)], 255, 11)
    draw.arc((m - w * 0.12, y + h * 0.60, m + 5, y + h * 0.76), 0, 180, 255, 11)
    letters(draw, "KEEP DRY", (x, y + h * 0.84, w, h * 0.15))

    x, y, w, h = place("ContainerData", 18)
    for k, (a, b) in enumerate((("MAX GROSS", "30480 KG"), ("TARE", "3820 KG"), ("NET", "26660 KG"), ("CU CAP", "67.7 M3"))):
        letters(draw, a, (x, y + h * k / 4 + h * 0.05, w * 0.47, h * 0.11), bridge=False)
        letters(draw, b, (x + w * 0.54, y + h * k / 4 + h * 0.05, w * 0.46, h * 0.11), bridge=False)
        draw.rectangle((x, y + h * (k + 1) / 4 - 5, x + w, y + h * (k + 1) / 4 - 2), 255)
    for name, text in (("Number1", "07"), ("Number2", "23")):
        x, y, w, h = place(name)
        letters(draw, text, (x, y + h * 0.05, w, h * 0.9))
    x, y, w, h = place("ContainerCode")
    letters(draw, "NXTU 417 205  6", (x, y + h * 0.10, w, h * 0.42), bridge=False)
    letters(draw, "22G1", (x + w * 0.74, y + h * 0.64, w * 0.26, h * 0.32), bridge=False)
    x, y, w, h = place("Serial")
    letters(draw, "NSN 1305-01-155-5459", (x, y + h * 0.10, w, h * 0.36))
    letters(draw, "WT 34.5 KG   CUBE 0.03", (x, y + h * 0.62, w, h * 0.28))

    # The sign: a yellow plate with the bolt on it.
    x, y, w, h = MARKS["HighVoltage"]
    big = 4
    sign = Image.new("L", (w * big, h * big), 0)
    s = ImageDraw.Draw(sign)
    s.rounded_rectangle((6 * big, 6 * big, (w - 6) * big, (h - 6) * big), 22 * big, 255)
    plate = np.asarray(sign.resize((w, h), Image.LANCZOS), np.float32) / 255
    s.rectangle((0, 0, w * big, h * big), 0)
    cx = w / 2
    s.polygon([(cx * big, 30 * big), ((w - 44) * big, 268 * big), (44 * big, 268 * big)], 255)
    s.polygon([(cx * big, 62 * big), ((w - 72) * big, 252 * big), (72 * big, 252 * big)], 0)
    s.polygon([((cx + a) * big, b * big) for a, b in ((14, 98), (-26, 176), (-2, 176), (-16, 236), (28, 158), (4, 158), (30, 98))], 255)
    letters(s, "DANGER", (34 * big, 290 * big, (w - 68) * big, 58 * big), WIDE, bridge=False)
    black = np.asarray(sign.resize((w, h), Image.LANCZOS), np.float32)[..., None] / 255
    colour[y:y + h, x:x + w] = linear(np.array((0.93, 0.70, 0.08), np.float32)) * (1 - black) + 0.006 * black
    area = np.asarray(ink, np.float32) / 255
    area[y:y + h, x:x + w] = plate

    # Stripes, slanting, yellow and black.
    x, y, w, h = MARKS["StripesLong"]
    yy, xx = np.mgrid[0:h * 2, 0:w * 2] / 2.0
    band = (((xx - yy) % 256) < 128).astype(np.float32).reshape(h, 2, w, 2).mean((1, 3))[..., None]
    colour[y:y + h, x:x + w] = linear(np.array((0.90, 0.62, 0.07), np.float32)) * band + 0.010 * (1 - band)
    edge = np.ones((h, w), np.float32)
    edge[:5] = edge[-5:] = 0
    area[y:y + h, x:x + w] = edge

    # Sprayed by hand, and out in the weather since: thin in places, flecked, soft at the edges.
    soft = ndimage.gaussian_filter(area, 1.1)
    fleck = noise(SIZE, 170, 3, 3) * 0.55 + noise(SIZE, 22, 4, 5) * 0.62
    worn = step(0.87, 0.78, fleck)
    thin = 0.72 + 0.28 * step(0.25, 0.6, noise(SIZE, 40, 5, 4))
    alpha = soft * worn * thin
    picture = np.dstack([encoded(colour), alpha])
    save(out, "MarksColor", picture, SIZE, clamp=True)


# ---------------------------------------------------------------------- bullet holes

TILE = 512


def grid():
    y, x = np.mgrid[0:TILE, 0:TILE].astype(np.float32) - TILE / 2 + 0.5
    return x, y, np.hypot(x, y), np.arctan2(y, x)


def ragged(angle, rng, amounts):
    """A radius that wanders round the circle: one number for each angle, about 1."""
    r = np.ones_like(angle)
    for k, a in amounts:
        r += a * np.sin(angle * k + rng.uniform(0, 6.28)) * rng.uniform(0.5, 1.0)
    return r


def patch(cells, seed, octaves=4):
    rng = np.random.default_rng(seed)
    big = noise(TILE, cells, int(rng.integers(1 << 30)), octaves)
    return big


def cracks(x, y, rng, count, reach, thick):
    """Hairlines running out from the middle, wandering as they go."""
    out = np.zeros((TILE, TILE), np.float32)
    im = Image.new("L", (TILE * 2, TILE * 2), 0)
    d = ImageDraw.Draw(im)
    for _ in range(count):
        a, r = rng.uniform(0, 6.28), 30.0
        end = reach * rng.uniform(0.55, 1.0)
        at = (TILE + 2 * r * np.cos(a), TILE + 2 * r * np.sin(a))
        while r < end:
            r += rng.uniform(7, 16)
            a += rng.normal(0, 0.11)
            to = (TILE + 2 * r * np.cos(a), TILE + 2 * r * np.sin(a))
            d.line([at, to], int(255 * (1 - 0.75 * r / end)), max(1, int(round(thick * 2 * (1.25 - r / end)))))
            at = to
    return np.asarray(im.resize((TILE, TILE), Image.LANCZOS), np.float32) / 255


def stone(seed, inner, dust):
    """A crater in something cast: the hole, the cup the bullet broke out round it, cracks, and pale dust."""
    rng = np.random.default_rng(seed)
    x, y, r, a = grid()
    r = r + (patch(9, seed + 1) - 0.5) * 34 + (patch(40, seed + 2, 3) - 0.5) * 13
    cup = 86 * rng.uniform(0.82, 1.15) * ragged(a, rng, ((2, 0.16), (3, 0.14), (5, 0.09), (9, 0.05)))
    core = 21 * ragged(a, rng, ((2, 0.10), (3, 0.08)))
    inside = step(1.0, 0.955, r / cup)
    # Broken in steps, as stone breaks: shells of it, each a little deeper.
    t = np.clip(r / cup, 0, 1)
    shell = t + (patch(7, seed + 3) - 0.5) * 0.36
    depth = (1 - t ** 1.7) * 0.40 + 0.15 * (np.floor(shell * 4.0) / 4.0 < 0.5) + 0.10 * (shell < 0.8)
    depth = ndimage.gaussian_filter(depth, 1.2)
    hole = step(1.08, 0.80, r / core)
    grit = patch(80, seed + 4, 3)
    depth = depth * inside + hole * 0.85 + (grit - 0.5) * 0.12 * inside
    line = cracks(x, y, rng, int(rng.integers(3, 6)), 190, 1.1) * (1 - hole)
    height = 1 - np.clip(depth + line * 0.25 * (1 - inside), 0, 1.25) / 1.25

    stones = patch(28, seed + 5, 2)
    c = linear(np.array(inner, np.float32)) * (0.70 + 0.5 * grit + 0.34 * (stones > 0.63) - 0.2 * (stones < 0.3))[..., None]
    shade = np.clip(1 - 0.95 * hole - 0.35 * inside * (1 - t), 0.03, 1)[..., None]
    halo = np.exp(-np.clip(r / cup - 0.95, 0, None) * 2.6) * step(0.25, 0.75, patch(12, seed + 6, 5)) * 0.62 * step(235, 150, np.hypot(x, y))
    c = c * inside[..., None] + linear(np.array(dust, np.float32)) * (1 - inside[..., None])
    c = c * shade * (1 - 0.8 * (line * (1 - inside)))[..., None]
    alpha = np.maximum(np.maximum(inside, halo), line * 0.8 * (1 - inside))
    rough = np.full_like(r, 0.94)
    return c, alpha, height, rough, np.zeros_like(r), shade[..., 0]


def metal(seed):
    """A hole punched in sheet: a dent, its lip bent in, paint cracked off it round about, and lead smeared on it."""
    rng = np.random.default_rng(seed)
    x, y, r0, a = grid()
    r = r0 + (patch(18, seed + 1, 3) - 0.5) * 5
    core = 30 * ragged(a, rng, ((2, 0.06), (3, 0.05), (7, 0.05), (11, 0.03)))
    flake = 66 * rng.uniform(0.85, 1.25) * ragged(a, rng, ((2, 0.13), (3, 0.15), (5, 0.13), (8, 0.10), (13, 0.07))) + (patch(22, seed + 2) - 0.5) * 26
    hole = step(1.03, 0.95, r / core)
    bare = step(1.02, 0.97, r0 / flake)
    dent = np.exp(-(r0 / 74) ** 2)
    lip = np.exp(-((r / core - 1.16) / 0.13) ** 2)
    petals = 0.5 + 0.5 * np.sin(a * int(rng.integers(5, 8)) + rng.uniform(0, 6))
    height = 0.95 - 0.40 * dent - 0.55 * hole + 0.13 * lip * (0.5 + 0.5 * petals) - 0.030 * bare
    fine = patch(120, seed + 3, 2)
    radial = 0.5 + 0.5 * np.sin(a * 46 + (patch(10, seed + 4) - 0.5) * 22)
    height = np.clip(height + (radial - 0.5) * 0.009 * bare * (1 - hole) + (fine - 0.5) * 0.02 * bare, 0, 1)
    steel = np.array((0.34, 0.335, 0.33), np.float32) * (0.66 + 0.22 * radial + 0.22 * fine)[..., None]
    lead = step(1.75, 1.15, r / core)[..., None]
    c = steel * (1 - 0.55 * lead) + 0.10 * lead
    primer = np.exp(-((r0 / flake - 1.0) / 0.055) ** 2)[..., None]
    c = c * (1 - 0.6 * primer) + np.array((0.17, 0.085, 0.045), np.float32) * 0.6 * primer
    c = c * (1 - 0.985 * hole)[..., None]
    soot = np.exp(-np.clip(r0 - 40, 0, None) / 36) * 0.40 * (1 - bare) * (0.5 + patch(14, seed + 5))
    c = c * bare[..., None] + 0.020 * (1 - bare[..., None])
    alpha = np.maximum(bare, soot)
    return c, alpha, height, np.clip(0.36 + 0.25 * fine + 0.5 * hole, 0, 1), bare * (1 - hole) * 0.75, np.clip(1 - 0.95 * hole - 0.4 * dent * (1 - hole) * 0.5, 0.05, 1)


def wood(seed):
    """A hole in a board: the fibres torn and lifted along the grain, which runs across the picture."""
    rng = np.random.default_rng(seed)
    x, y, r0, a = grid()
    grain = ndimage.zoom(np.random.default_rng(seed + 1).random((TILE // 3, 12)).astype(np.float32), (3.02, TILE / 12 + 1), order=1)[:TILE, :TILE]
    grain = ndimage.gaussian_filter(grain, (0.9, 10))
    grain = np.clip((grain - grain.mean()) / (grain.std() * 5) + 0.5, 0, 1)
    core = 25 * ragged(a, rng, ((2, 0.10), (3, 0.09), (5, 0.07)))
    wob = (patch(30, seed + 2, 3) - 0.5)
    hole = step(1.12, 0.90, (r0 + wob * 12) / core)
    # Splinters: each row of fibres torn off at its own length to either side.
    rows = np.random.default_rng(seed + 3)
    left, right = (ndimage.gaussian_filter1d(rows.random(TILE).astype(np.float32), 2.0) for _ in range(2))
    long = np.where(x[0][None] < 0, ((left - left.min()) / np.ptp(left))[:, None], ((right - right.min()) / np.ptp(right))[:, None])
    open_ = np.exp(-(y / 27.0) ** 2)
    reach = 26 + 118 * long ** 1.5 * open_ + 10 * open_
    torn = step(1.04, 0.93, np.abs(x) / np.maximum(reach, 1)) * step(46, 36, np.abs(y) + wob * 16)
    torn = np.maximum(torn, hole)
    edge = np.clip(np.abs(x) / np.maximum(reach, 1), 0, 1)
    fibres = 0.5 + 0.5 * np.sin(y * 1.35 + (grain - 0.5) * 9)
    height = 0.92 - torn * (0.36 * (1 - edge) + 0.10) - 0.55 * hole + torn * (fibres - 0.5) * 0.17
    # A check running along the grain from it.
    way = np.cumsum(np.random.default_rng(seed + 4).normal(0, 0.22, TILE)) - 0
    way = way - way[TILE // 2]
    split = np.exp(-((y - way[None]) / 1.5) ** 2) * step(215, 60, np.abs(x)) * (rng.uniform(0, 1) < 0.75)
    height = np.clip(height - split * 0.42, 0, 1)
    fresh = linear(np.array((0.80, 0.63, 0.41), np.float32)) * (0.55 + 0.45 * fibres + 0.35 * (grain - 0.5))[..., None]
    c = fresh * (1 - 0.97 * hole)[..., None] * (0.42 + 0.58 * step(0.0, 0.75, edge))[..., None]
    c = c * (1 - 0.85 * split)[..., None]
    burn = np.exp(-np.clip(r0 - core, 0, None) / 10) * (1 - hole)
    c = c * (1 - 0.50 * burn)[..., None]
    bruise = np.exp(-(np.abs(x) / 88) ** 2 - (y / 44) ** 2) * 0.40 * (1 - torn)
    c = c * torn[..., None] + 0.030 * (1 - torn[..., None])
    alpha = np.maximum(np.maximum(torn, bruise), split * 0.9)
    return c, alpha, height, np.full_like(r0, 0.88), np.zeros_like(r0), np.clip(1 - 0.95 * hole - 0.5 * split, 0.05, 1)


def spatter(seed):
    """Blood on a wall: a fine spray thrown out from one side, the drops longer the further out, and a few that ran."""
    rng = np.random.default_rng(seed)
    big = 2
    im = Image.new("L", (TILE * big, TILE * big), 0)
    d = ImageDraw.Draw(im)
    middle = np.array((TILE * 0.5, TILE * 0.40))
    for k in range(520):
        a = rng.uniform(0, 2 * np.pi)
        far = abs(rng.normal(0, 1)) * 76
        p = middle + far * np.array((np.cos(a), np.sin(a) * 0.9))
        s = (0.6 + 5.4 * rng.random() ** 5.5) * (1.25 - min(far / 260, 0.8))
        stretch = 1 + far / 75 * rng.uniform(0.4, 1.4)
        pts = []
        for t in np.linspace(0, 2 * np.pi, 14, endpoint=False):
            u, v = np.cos(t) * s * stretch, np.sin(t) * s * (1.0 if np.cos(t) < 0 else 0.7)
            pts.append(tuple(big * (p + u * np.array((np.cos(a), np.sin(a))) + v * np.array((-np.sin(a), np.cos(a))))))
        d.polygon(pts, 255)
    for k in range(9):
        p = middle + rng.normal(0, 1, 2) * (30, 18)
        s, long = rng.uniform(3.0, 6.0), rng.uniform(40, 170)
        x, y = p
        for t in np.linspace(0, 1, int(long)):
            x += rng.normal(0, 0.10)
            w = s * (0.42 + 0.35 * (1 - t))
            d.ellipse([big * (x - w), big * (y + t * long - w), big * (x + w), big * (y + t * long + w)], 255)
        d.ellipse([big * (x - s * 0.72), big * (y + long - s * 1.0), big * (x + s * 0.72), big * (y + long + s * 0.9)], 255)
    a = np.asarray(im.resize((TILE, TILE), Image.LANCZOS), np.float32) / 255
    pool = step(1.0, 0.86, np.hypot((grid()[0]) / 40, (grid()[1] + TILE * 0.10) / 34) + (patch(14, seed + 1, 4) - 0.5) * 1.3)
    a = np.maximum(a, pool)
    thick = ndimage.gaussian_filter(a, 3.5)
    c = np.array((0.125, 0.0042, 0.0036), np.float32) * (1.25 - 0.75 * thick)[..., None]
    height = 0.6 + 0.4 * ndimage.gaussian_filter(a, 1.8)
    return c, a * (0.80 + 0.20 * thick), height, 0.20 + 0.22 * (1 - thick), np.zeros_like(a), np.ones_like(a)


def holes(out):
    makes = [lambda k: stone(100 + k * 10, (0.66, 0.645, 0.61), (0.74, 0.73, 0.70))] * 4 + [lambda k: metal(200 + k * 10)] * 4 + [lambda k: wood(300 + k * 10)] * 4
    makes += [lambda k: stone(400 + k * 10, (0.66, 0.36, 0.25), (0.74, 0.52, 0.42))] * 2 + [lambda k: spatter(500 + k * 10)] * 2
    parts = [np.zeros((SIZE, SIZE, 3), np.float32), np.zeros((SIZE, SIZE), np.float32), np.ones((SIZE, SIZE), np.float32)] + [np.zeros((SIZE, SIZE), np.float32) for _ in range(3)]
    normal = np.zeros((SIZE, SIZE, 3), np.float32)
    x, y, _, _ = grid()
    rim = step(TILE / 2 - 3, TILE / 2 - 34, np.maximum(np.abs(x), np.abs(y)))
    for i, make in enumerate(makes):
        row, col = divmod(i, 4)
        at = (slice(row * TILE, (row + 1) * TILE), slice(col * TILE, (col + 1) * TILE))
        tile = make(i % 4)
        for whole, piece in zip(parts, tile):
            whole[at] = piece
        parts[1][at] = tile[1] * rim
        normal[at] = slopes(ndimage.gaussian_filter(tile[2], 0.8), 11.0 if row != 1 else 9.0)
    finish(out, "Holes", *parts, normal, SIZE, relief=True)


# ---------------------------------------------------------------------- wounds

def weave(seed):
    """Cloth, close to: threads over and under, a little uneven."""
    x, y, _, _ = grid()
    bend = (patch(6, seed) - 0.5) * 5
    return 0.5 + 0.25 * np.sin((x + bend) * 1.9) * np.sign(np.sin((y + bend) * 0.95)) + 0.25 * np.sin((y + bend) * 1.9)


def wound_cloth(seed):
    """A tear in cloth with the wound under it: frayed threads across a dark, wet hole."""
    rng = np.random.default_rng(seed)
    x, y, r, a = grid()
    r = r + (patch(16, seed + 1) - 0.5) * 32
    tear = 74 * ragged(a, rng, ((2, 0.20), (3, 0.16), (4, 0.12), (7, 0.10)))
    fray = 0.5 + 0.5 * np.sin(a * 37 + (patch(12, seed + 2) - 0.5) * 24)
    edge = r / (tear * (0.86 + 0.26 * fray))
    open_ = step(1.03, 0.94, edge)
    deep = step(1.0, 0.45, r / (tear * 0.62))
    flesh = patch(30, seed + 3, 4)
    c = np.array((0.20, 0.012, 0.010), np.float32) * (0.45 + 1.0 * flesh)[..., None]
    c = c * (1 - 0.94 * deep)[..., None]
    soaked = np.exp(-np.clip(edge - 1, 0, None) * 3.2) * (1 - open_)
    c = c * open_[..., None] + np.array((0.045, 0.0042, 0.0040), np.float32) * (0.5 + weave(seed + 4))[..., None] * (1 - open_[..., None])
    height = np.clip(0.9 - 0.45 * open_ - 0.4 * deep + 0.16 * flesh * open_, 0, 1)
    alpha = np.maximum(open_, soaked * 0.95)
    return c, alpha, height, 0.16 + 0.35 * flesh * open_ + 0.42 * (1 - open_), np.zeros_like(r), np.clip(1 - 0.85 * deep, 0.1, 1)


def wound_skin(seed):
    """The same in skin: smaller, its rim swollen and red."""
    rng = np.random.default_rng(seed)
    x, y, r, a = grid()
    r = r + (patch(12, seed + 1) - 0.5) * 24
    edge = r / (58 * ragged(a, rng, ((2, 0.13), (3, 0.12), (5, 0.08))))
    open_ = step(1.04, 0.90, edge)
    deep = step(0.86, 0.35, edge)
    flesh = patch(26, seed + 3, 4)
    bruise = np.exp(-(np.clip(edge - 1, 0, None) * 1.0) ** 2 * 2.4) * (1 - open_)
    c = np.array((0.23, 0.014, 0.012), np.float32) * (0.5 + 0.9 * flesh)[..., None] * (1 - 0.94 * deep)[..., None]
    c = c * open_[..., None] + np.array((0.20, 0.022, 0.024), np.float32) * (1 - open_[..., None])
    height = np.clip(0.72 - 0.40 * open_ - 0.3 * deep + 0.20 * np.exp(-((edge - 1.12) / 0.22) ** 2) + 0.12 * flesh * open_, 0, 1)
    return c, np.maximum(open_, bruise * 0.72), height, 0.15 + 0.30 * flesh * open_ + 0.25 * (1 - open_), np.zeros_like(r), np.clip(1 - 0.85 * deep, 0.1, 1)


def wound_plate(seed):
    """A plate that stopped one: a star of bare, crushed plate, cracks, and lead smeared over it."""
    rng = np.random.default_rng(seed)
    x, y, r0, a = grid()
    r = r0 + (patch(14, seed + 1) - 0.5) * 30
    star = 88 * ragged(a, rng, ((2, 0.10), (3, 0.13), (5, 0.17), (9, 0.12), (14, 0.07)))
    bare = step(1.02, 0.95, r / star)
    core = step(1.05, 0.70, r0 / (34 * ragged(a, rng, ((2, 0.1), (3, 0.1)))))
    line = cracks(x, y, rng, 7, 225, 1.5) * (1 - core)
    grit = patch(60, seed + 2, 3)
    c = np.array((0.30, 0.29, 0.27), np.float32) * (0.45 + 0.8 * grit)[..., None]
    lead = np.exp(-(r0 / 52) ** 2)[..., None]
    c = (c * (1 - 0.6 * lead) + 0.075 * lead) * (1 - 0.88 * core)[..., None]
    soot = np.exp(-np.clip(r0 - 66, 0, None) / 40) * 0.5 * (1 - bare) * (0.4 + patch(12, seed + 4))
    c = c * bare[..., None] + 0.012 * (1 - bare[..., None])
    c = c * (1 - 0.8 * line * bare)[..., None]
    height = np.clip(0.95 - 0.22 * bare - 0.18 * np.exp(-(r0 / 70) ** 2) - 0.45 * core + 0.10 * (grit - 0.5) * bare - 0.18 * line, 0, 1)
    return c, np.maximum(np.maximum(bare, soot), line * 0.9), height, np.clip(0.55 + 0.3 * grit, 0, 1), bare * 0.25, np.clip(1 - 0.8 * core, 0.1, 1)


def soak(seed):
    """Blood spreading through cloth from a wound two thirds of the way up, and running down from it."""
    rng = np.random.default_rng(seed)
    x, y, _, a = grid()
    y = y + TILE * 0.18                                  # the wound is at this height, not the middle
    r = np.hypot(x, y * np.where(y > 0, 0.80, 1.12))
    r = r + (patch(8, seed + 1, 5) - 0.5) * 92 + (patch(46, seed + 2, 3) - 0.5) * 17
    blot = step(118, 92, r)
    wet = step(112, 25, r)
    # Runs: wander a little, gather at their ends.
    im = Image.new("L", (TILE * 2, TILE * 2), 0)
    d = ImageDraw.Draw(im)
    top = TILE * 0.32
    for k in range(8):
        px = TILE / 2 + rng.normal(0, 34)
        long, w = rng.uniform(110, 290), rng.uniform(4.0, 9.5)
        py = top + rng.uniform(0, 50)
        lean = rng.normal(0, 0.10)
        steps = int(long)
        for i in range(steps):
            t = i / steps
            px += lean * 0.5 + rng.normal(0, 0.28)
            s = w * (1.0 - 0.45 * t)
            d.ellipse([2 * (px - s), 2 * (py + i - s), 2 * (px + s), 2 * (py + i + s)], 255)
        d.ellipse([2 * (px - w * 0.85), 2 * (py + long - w), 2 * (px + w * 0.85), 2 * (py + long + w * 1.15)], 255)
    runs = np.asarray(im.resize((TILE, TILE), Image.LANCZOS), np.float32) / 255
    runs = step(0.30, 0.62, ndimage.gaussian_filter(runs, 1.6) + (patch(60, seed + 3, 3) - 0.5) * 0.34)
    threads = weave(seed + 5)
    alpha = np.maximum(blot * (0.80 + 0.17 * wet), runs * 0.92)
    # The rim, where it has dried, is darker than what is still wet.
    rim = np.clip(blot - step(100, 72, r), 0, 1)
    c = np.array((0.105, 0.0052, 0.0046), np.float32) * (0.72 + 0.32 * threads - 0.30 * rim - 0.28 * wet)[..., None]
    alpha = alpha * step(TILE / 2 - 2, TILE / 2 - 26, np.maximum(np.abs(grid()[0]), np.abs(grid()[1])))
    height = 0.5 + 0.22 * np.maximum(wet, ndimage.gaussian_filter(runs, 2.5)) + 0.05 * threads * (1 - runs)
    return c, alpha, height, np.clip(0.62 - 0.40 * np.maximum(wet, runs * 0.9) + 0.10 * rim, 0.18, 1), np.zeros_like(r), np.ones_like(r)


def wounds(out):
    for name, tile, steep in (("WoundCloth", wound_cloth(601), 7.0), ("WoundSkin", wound_skin(611), 7.0), ("WoundPlate", wound_plate(621), 8.0), ("WoundBlood", soak(631), 6.0)):
        c, alpha, height, rough, metallic, shade = tile
        x, y, _, _ = grid()
        alpha = alpha * step(TILE / 2 - 1, TILE / 2 - 24, np.maximum(np.abs(x), np.abs(y)))
        finish(out, name, c, alpha, height, rough, metallic, shade, slopes(ndimage.gaussian_filter(height, 0.8), steep), TILE, clamp=True)


# ---------------------------------------------------------------------- files

def finish(out, name, colour, alpha, height, rough, metallic, shade, normal, size, clamp=True, relief=False):
    # What does not show still colours what does, once the picture is made smaller: carry the edge's colour outwards.
    solid = alpha > 0.02
    near = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    colour = colour[near[0], near[1]]
    save(out, name + "Color", np.dstack([encoded(np.clip(colour, 0, 1)), alpha]), size, clamp)
    save(out, name + "Normal", (normal + 1) / 2, size, clamp, kind=1)
    save(out, name + "Mask", np.dstack([metallic, shade, np.zeros_like(rough), 1 - rough]), size, clamp, srgb=0)
    if relief:
        save(out, name + "Height", height, size // 2, clamp, srgb=0)


def save(out, name, picture, size, clamp, srgb=1, kind=0):
    a = (np.clip(picture, 0, 1) * 255 + 0.5).astype(np.uint8)
    im = Image.fromarray(a)
    if im.size[0] != size:
        im = im.resize((size, size), Image.LANCZOS)
    path = out / (name + ".png")
    im.save(path, optimize=True)
    more = {"srgb": 0, "kind": 1, "compression": 2} if kind else {"srgb": srgb, "compression": 2}
    base.meta(path, size=size, wrap_u=int(clamp), wrap_v=int(clamp), **more)
    print(name, round(path.stat().st_size / 1e6, 2), "MB", flush=True)


def main():
    out = base.folder("Decals")
    wanted = sys.argv[1:] or ["marks", "holes", "wounds"]
    for name in wanted:
        {"marks": marks, "holes": holes, "wounds": wounds}[name](out)


if __name__ == "__main__":
    main()
