"""Makes the sheets the crates, containers and cabinets are covered with, from Poly Haven's photographs (CC0).

    python3 art/surfaces/build_props.py [--cache FOLDER] [--only crates|steel]

Needs what build_surfaces.py needs. In game/Assets/_Project/Resources/Surfaces it writes:

    Crate...        boards, ten different ones in strips two metres long that run on without a
                    seam, over a row of sawn ends (Color, Normal, Mask); and CrateOliveColor, the
                    same boards under army paint that has worn thin
    Steel...        a sheet of painted steel two metres square, scratched to the primer and rusted
                    where the paint has gone. The paint is in the picture (SteelNavyColor,
                    SteelRedColor...), not laid over it, so rust stays the colour of rust

Where the strips are is in Client/Visuals/PropMesh.cs as well (Boards).
"""
import argparse
import pathlib

import numpy as np
from PIL import Image
from scipy import ndimage

import build_surfaces as base
from build_surfaces import encoded, linear

SIZE = 2048
STRIPS, STRIP = 10, 184          # how many boards, and how high each is in pixels (0.18 m)
ENDS, END = 8, 1848              # how many sawn ends along the row, and where the row starts

# Which photograph, which way its boards run, and one board of it: from, to, in pixels of 2048.
BOARDS = [
    ("old_planks_02", 1, 50, 328), ("old_planks_02", 1, 343, 634), ("brown_planks_09", 0, 445, 688), ("old_planks_02", 1, 650, 926),
    ("raw_plank_wall", 0, 1361, 1452), ("old_planks_02", 1, 942, 1215), ("brown_planks_09", 0, 1010, 1306), ("wood_planks_grey", 1, 418, 812),
    ("old_planks_02", 1, 1522, 1793), ("wood_planks_grey", 1, 1232, 1627),
]
# Paint: its colour, sRGB.
PAINTS = {
    "Navy": (0.115, 0.205, 0.335), "Green": (0.150, 0.330, 0.285), "Red": (0.455, 0.135, 0.095), "Olive": (0.265, 0.290, 0.180),
    "Orange": (0.800, 0.370, 0.075), "Yellow": (0.850, 0.610, 0.090), "Grey": (0.420, 0.440, 0.455), "Black": (0.090, 0.093, 0.098),
}


def load(asset, kind, cache):
    return np.asarray(base.picture(asset, kind, cache).resize((SIZE, SIZE), Image.LANCZOS), np.float32) / 255


def noise(size, cells, seed, octaves=4):
    """Soft noise, 0 to 1, that runs on without a seam."""
    rng = np.random.default_rng(seed)
    out, total = np.zeros((size, size), np.float32), 0.0
    for k in range(octaves):
        n = cells << k
        if n > size:
            break
        grid = rng.random((n, n)).astype(np.float32)
        grid = np.pad(grid, 2, mode="wrap")
        big = ndimage.zoom(grid, size / n, order=3, mode="grid-wrap", grid_mode=True)
        at = 2 * size // n
        out += big[at:at + size, at:at + size] * 0.5 ** k
        total += 0.5 ** k
    out /= total
    return np.clip((out - out.mean()) / (out.std() * 5.0) + 0.5, 0, 1)


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def slopes(height, strength):
    """The normal map of a height map (green up), wrapping round."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    dy = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * strength
    n = np.stack([-dx, -dy, np.ones_like(dx)], 2)
    return n / np.linalg.norm(n, axis=2, keepdims=True)


def blend(a, b):
    """One normal map over another."""
    n = np.stack([a[..., 0] + b[..., 0], a[..., 1] + b[..., 1], a[..., 2] * b[..., 2]], 2)
    return n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-4)


def mirror(a, high):
    """A board's picture at the height of a strip, its middle kept, twisted end for end where the photograph is shorter."""
    return np.asarray(Image.fromarray(a).resize((SIZE, high), Image.LANCZOS)) if a.ndim == 2 else np.stack([mirror(a[..., c], high) for c in range(a.shape[2])], 2)


def boards(cache):
    colour = np.zeros((SIZE, SIZE, 3), np.float32)
    normal = np.zeros((SIZE, SIZE, 3), np.float32)
    normal[..., 2] = 1
    rough = np.full((SIZE, SIZE), 0.8, np.float32)
    shade = np.ones((SIZE, SIZE), np.float32)
    # Weathered pine, each board its own.
    tones = [(0.41, 0.335, 0.255), (0.46, 0.375, 0.275), (0.52, 0.425, 0.310), (0.38, 0.320, 0.255), (0.56, 0.435, 0.290),
             (0.43, 0.350, 0.262), (0.49, 0.400, 0.300), (0.36, 0.320, 0.275), (0.44, 0.355, 0.255), (0.40, 0.345, 0.285)]
    for k, (asset, across, a, b) in enumerate(BOARDS):
        c, n, m = (load(asset, kind, cache) for kind in ("Diffuse", "nor_gl", "arm"))
        n = n * 2 - 1
        if across:
            # The boards stand up in the photograph: lay them down.
            c, m = np.rot90(c), np.rot90(m)
            n = np.rot90(n)
            n = np.stack([-n[..., 1], n[..., 0], n[..., 2]], 2)
            a, b = SIZE - b, SIZE - a
        at = k * STRIP
        c = linear(mirror(c[a:b].copy(), STRIP).clip(0, 1))
        mean = c.mean((0, 1))
        # Its own grain and knots, brought most of the way to the colour of the rest.
        want = linear(np.array(tones[k], np.float32))
        c = c * (want / mean) * 0.8 + c * (want.mean() / mean.mean()) * 0.2
        n = mirror(n[a:b].copy(), STRIP)
        m = mirror(m[a:b].copy(), STRIP)
        y = (np.arange(STRIP) + 0.5) / STRIP
        edge = np.minimum(y, 1 - y)[:, None] * STRIP
        wobble = noise(SIZE, 32, 40 + k)[:STRIP] * 9
        worn = 1 - step(3, 11, edge + wobble - 3)                 # corners rubbed pale
        dirt = 1 - step(8, 46, edge + noise(SIZE, 16, 60 + k)[:STRIP] * 34 - 10)
        c = c * (1 - 0.34 * dirt[..., None]) 
        c = c + worn[..., None] * (linear(np.array((0.62, 0.52, 0.40), np.float32)) - c) * 0.42
        colour[at:at + STRIP], rough[at:at + STRIP], shade[at:at + STRIP] = c, m[..., 1], 0.35 + 0.65 * m[..., 0]
        normal[at:at + STRIP] = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-4)

    # The sawn ends: rings, saw marks, and the cracks that open from the heart.
    high = SIZE - END
    wide = SIZE // ENDS
    rng = np.random.default_rng(5)
    height = np.zeros((SIZE, SIZE), np.float32)
    for k in range(ENDS):
        y, x = np.mgrid[0:high, 0:wide].astype(np.float32)
        cx, cy = rng.uniform(-0.4, 1.4) * wide, high * rng.uniform(1.1, 2.4)
        bend = noise(256, 4, 90 + k)[:high, :wide] * 16
        r = np.hypot(x - cx, (y - cy) * 1.15) + bend
        rings = 0.5 + 0.5 * np.sin(r / rng.uniform(1.6, 2.6))
        saw = 0.5 + 0.5 * np.sin((x * 0.75 + y * 0.3 + bend) * 1.1)
        angle = np.arctan2(y - cy, x - cx)
        cracks = np.exp(-(((angle * 7 + bend * 0.03 + k) % 1.0 - 0.5) / 0.018) ** 2) * step(0.45, 0.62, noise(256, 8, 120 + k)[:high, :wide])
        tone = linear(np.array(tones[k], np.float32)) * 0.80
        c = tone * (0.68 + 0.42 * rings + 0.10 * saw)[..., None] * (1 - 0.8 * cracks)[..., None]
        colour[END:, k * wide:(k + 1) * wide] = c
        height[END:, k * wide:(k + 1) * wide] = rings * 0.25 + saw * 0.16 - cracks
        shade[END:, k * wide:(k + 1) * wide] = 1 - 0.7 * cracks
        rough[END:] = 0.93
    ends = slopes(height, 0.9)
    normal[END:] = ends[END:]
    return colour, normal, rough, shade


def crates(out, cache):
    colour, normal, rough, shade = boards(cache)
    save_colour(out, "CrateColor", colour)
    save_normal(out, "CrateNormal", normal)
    save_mask(out, "CrateMask", np.zeros_like(rough), shade, rough)

    # Army paint over the same boards: gone from the corners, thin on the raised grain.
    grain = colour.mean(2)
    grain = grain / np.maximum(ndimage.uniform_filter(grain, 61, mode="wrap"), 1e-4)
    y = np.arange(SIZE) % STRIP
    edge = np.minimum(y, STRIP - 1 - y)[:, None].astype(np.float32)
    edge[END:] = 30
    gone = noise(SIZE, 10, 7, 6) * 0.75 + noise(SIZE, 96, 8, 3) * 0.35 + np.exp(-edge / 5.0) * 0.30 + (grain - 1) * 0.14
    bare = step(0.735, 0.80, gone)[..., None]
    paint = linear(np.array((0.300, 0.298, 0.215), np.float32)) * (0.72 + 0.36 * noise(SIZE, 6, 9)[..., None]) * np.clip(0.55 + 0.45 * grain, 0.35, 1.25)[..., None]
    save_colour(out, "CrateOliveColor", paint * (1 - bare) + colour * 0.92 * bare)


def steel(out, cache):
    scratched = load("green_metal_rust", "Diffuse", cache)
    flaked = load("rusty_metal_04", "Diffuse", cache)
    rust = linear(load("rust_coarse_01", "Diffuse", cache))
    small = np.asarray(Image.fromarray((scratched * 255).astype(np.uint8)).resize((SIZE // 2,) * 2, Image.LANCZOS), np.float32) / 255
    # Two metres from a one metre photograph: turned and turned about, so that it does not show.
    scratched = np.concatenate([np.concatenate([small, small[::-1, ::-1]], 1), np.concatenate([small[:, ::-1], small[::-1]], 1)], 0)
    lin = linear(scratched)
    grey = lin.mean(2)
    # (Paint is green in the photograph; whatever is not green is bare.)
    green = lin[..., 1] / np.maximum(lin[..., 0], 1e-4)
    bare = step(1.45, 1.05, green)
    # Flakes: the shapes rust really makes, a few of them, thickest in some places.
    white = linear(flaked)
    whole = step(0.6, 1.4, white[..., 2] / np.maximum(white[..., 0], 1e-4))
    whole = ndimage.gaussian_filter(whole, 0.8, mode="wrap")
    where = noise(SIZE, 5, 21, 5)
    flakes = step(0.50, 0.66, (1 - whole) * step(0.89, 0.96, noise(SIZE, 13, 26, 4)))
    chips = step(0.905, 0.93, noise(SIZE, 90, 22, 3) * 0.72 + where * 0.40)
    bare = np.clip(np.maximum(np.maximum(bare * 0.9, flakes), chips), 0, 1)
    near = ndimage.gaussian_filter(bare, 7, mode="wrap")
    # Rust runs down from where the paint has gone (down is +y in the picture).
    runs = bare.copy()
    for k in range(7):
        runs = np.maximum(runs * 0.985, np.roll(runs, 2 ** k, 0) * (0.93 - 0.05 * k))
    runs = ndimage.gaussian_filter(runs, (9, 1.6), mode="wrap") * (0.35 + 0.9 * noise(SIZE, 48, 23, 2))
    runs = np.clip(runs * 0.62, 0, 0.7) * (1 - bare)

    mottle = np.clip(grey / np.maximum(ndimage.gaussian_filter(grey, 90, mode="wrap"), 1e-4), 0.5, 1.6)
    dust = noise(SIZE, 4, 24, 6)
    height = ndimage.gaussian_filter(1 - bare, 0.9, mode="wrap") * 0.55 + rust.mean(2) * bare * 1.6
    # A sheet that has been leaned on: broad dents, too shallow to see except by the light on them.
    dents = noise(SIZE, 7, 25, 2)
    n = blend(slopes(height, 1.6), slopes(dents, 9.0))
    fine = load("rust_coarse_01", "nor_gl", cache) * 2 - 1
    n = blend(n, np.stack([fine[..., 0] * bare, fine[..., 1] * bare, 1 - bare * (1 - fine[..., 2])], 2))
    save_normal(out, "SteelNormal", n)
    rough = (0.40 + 0.16 * dust + 0.25 * runs) * (1 - bare) + 0.86 * bare
    save_mask(out, "SteelMask", bare * 0.35 * (1 - near), np.clip(1 - 0.25 * near, 0, 1), rough)

    rust = rust * np.array((1.0, 0.92, 0.86), np.float32) * 0.85
    primer = linear(np.array((0.40, 0.36, 0.33), np.float32))
    for name, srgb in PAINTS.items():
        paint = linear(np.array(srgb, np.float32)) * (mottle * (0.86 + 0.28 * dust))[..., None]
        # Sun and dust take the colour out of it, unevenly.
        paint = paint + ((paint * (0.2126, 0.7152, 0.0722)).sum(2, keepdims=True) + 0.010 - paint) * (0.03 + 0.14 * dust[..., None])
        ring = np.clip(near * 2.4, 0, 1)[..., None] * (1 - bare[..., None])
        paint = paint * (1 - 0.30 * ring) + primer * 0.30 * ring
        stain = np.array((0.30, 0.125, 0.045), np.float32) * (0.35 + paint.mean(2, keepdims=True))
        c = paint * (1 - runs[..., None]) + stain * runs[..., None]
        save_colour(out, "Steel%sColor" % name, c * (1 - bare[..., None]) + rust * bare[..., None], quality=88)


def save_colour(out, name, lin, quality=90):
    Image.fromarray((encoded(lin) * 255 + 0.5).astype(np.uint8)).save(out / (name + ".jpg"), quality=quality, subsampling=0)
    base.meta(out / (name + ".jpg"), size=SIZE)
    print(name, round((out / (name + ".jpg")).stat().st_size / 1e6, 2), "MB", flush=True)


def save_normal(out, name, n):
    n = n / np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-4)
    Image.fromarray(((n + 1) * 127.5 + 0.5).clip(0, 255).astype(np.uint8)).save(out / (name + ".jpg"), quality=88, subsampling=0)
    base.meta(out / (name + ".jpg"), srgb=0, kind=1, size=SIZE, compression=1)
    print(name, round((out / (name + ".jpg")).stat().st_size / 1e6, 2), "MB", flush=True)


def save_mask(out, name, metal, shade, rough, size=1024):
    def small(a):
        return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.LANCZOS), np.uint8)
    m = np.zeros((size, size, 4), np.uint8)
    m[..., 0] = small(metal) // 4 * 4
    m[..., 1] = np.minimum(small(shade) // 4 * 4 + 2, 255)
    m[..., 3] = np.minimum((255 - small(rough)) // 4 * 4 + 2, 255)
    Image.fromarray(m, "RGBA").save(out / (name + ".png"), optimize=True)
    base.meta(out / (name + ".png"), srgb=0, size=size)
    print(name, round((out / (name + ".png")).stat().st_size / 1e6, 2), "MB", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", default=str(base.HERE / "cache"))
    parser.add_argument("--only", choices=("crates", "steel"))
    args = parser.parse_args()
    cache = pathlib.Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    out = base.folder("Surfaces")
    if args.only != "steel":
        crates(out, cache)
    if args.only != "crates":
        steel(out, cache)


if __name__ == "__main__":
    main()
