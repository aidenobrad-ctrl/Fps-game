"""
Makes the trailer's smoke and fire, with the gas solver of art/effects/build_explosion.py.

    python3 smoke.py plume OUT      a tall column of black smoke, blown over by the wind: 150 frames (30 a second), round and round
    python3 smoke.py flames OUT     the fire under it: 60 frames
    python3 smoke.py blast OUT      the grenade's explosion, finer than the game's: 72 frames (40 a second of its own time)
    python3 smoke.py puffs OUT      five still clouds of drifting smoke

Each frame is a picture that keeps its lights apart, for battle.py to colour:

    red    how much of the sun, low behind it to the right, comes through
    green  the fire (0 none, 1 white hot)
    blue   how open it is to the sky
    alpha  how much is hidden behind it
"""
import math, os, sys, time
import numpy as np
from scipy.ndimage import gaussian_filter, zoom
from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "effects"))
import build_explosion as gas

SUN = np.array([.62, .70, .34]) / np.linalg.norm([.62, .70, .34])


def look(thick, heat, h, side, glow=11 * 3):
    """What is seen through a cloud from the front (the second axis runs away from the eye). `thick` is what a cell hides."""
    lit = gas.shade(thick.astype(np.float32), *[np.float32(v) for v in SUN], 60)
    above = np.cumsum(thick[:, :, ::-1], axis=2)[:, :, ::-1] - thick
    above = gaussian_filter(above, 3)
    before = np.cumsum(thick, axis=1) - thick
    through, part = np.exp(-before), 1 - np.exp(-thick)
    cover = 1 - np.exp(-thick.sum(axis=1))
    sun = .75 * np.exp(-lit * .55) + .25 * np.exp(-lit * .12)
    sky = .30 + .70 * np.exp(-above * .30)
    fire = np.clip((heat - .20) / .85, 0, 1.3) ** 1.7 * glow * h
    fire = 1 - np.exp(-(np.exp(-before * .55) * fire).sum(axis=1))
    planes = []
    for light in (sun, sky):
        shown = (through * part * light).sum(axis=1) / np.maximum(cover, 1e-3)
        shown = np.where(cover > .02, shown, 0)
        sure = np.clip(cover * 5, 1e-4, 1)
        spread = gaussian_filter(shown * sure, 5) / gaussian_filter(sure, 5)
        k = np.clip(cover * 6, 0, 1)
        planes.append(gaussian_filter(shown * k + spread * (1 - k), .7))
    many = side / thick.shape[0]
    tall = int(round(thick.shape[2] * many))
    tile = np.zeros((tall, side, 4), np.float32)
    for c, plane in ((0, planes[0]), (1, fire), (2, planes[1]), (3, gaussian_filter(cover, .5))):
        big = zoom(plane.T[::-1], (tall / thick.shape[2], many), order=3)
        tile[:, :, c] = big[:tall, :side]
    return tile


def soften(tile, left=.08, top=.16, foot=0.0):
    """Nothing may stop at the picture's edge."""
    tall, wide = tile.shape[:2]
    y, x = np.mgrid[0:tall, 0:wide].astype(np.float32)
    x, y = x / (wide - 1), y / (tall - 1)
    k = np.minimum(np.minimum(x, 1 - x) / left, y / top)
    if foot:
        k = np.minimum(k, (1 - y) / foot)
    k = np.clip(k, 0, 1)
    k = k * k * (3 - 2 * k)
    tile[..., 1] *= k
    tile[..., 3] *= k
    return tile


def save(tile, path):
    Image.fromarray((np.clip(tile, 0, 1) * 255 + .5).astype(np.uint8), "RGBA").save(path, compress_level=3)


def step(u, v, w, smoke, heat, dt, h, lift, grow, curl, slow):
    w[:, :, 1:-1] += .5 * (lift[:, :, 1:] + lift[:, :, :-1])
    fx, fy, fz = gas.curl_push(u, v, w, np.float32(curl * dt))
    u[1:-1] += 6 * (fx[1:] + fx[:-1]); v[:, 1:-1] += 6 * (fy[:, 1:] + fy[:, :-1]); w[:, :, 1:-1] += 6 * (fz[:, :, 1:] + fz[:, :, :-1])
    u *= slow; v *= slow; w *= slow
    gas.settle(u, v, w, grow)
    s = np.float32(dt / h)
    nu = gas.carry(u, u, v, w, s, 0., .5, .5); nv = gas.carry(v, u, v, w, s, .5, 0., .5); nw = gas.carry(w, u, v, w, s, .5, .5, 0.)
    return nu, nv, nw, gas.carry(smoke, u, v, w, s, .5, .5, .5), gas.carry(heat, u, v, w, s, .5, .5, .5)


def billow(k, n=150, side=448):
    """One lump of thick smoke: a ball with smaller balls all over it, and smaller ones on those, as rising smoke rolls up."""
    rng = np.random.default_rng(100 + k)
    balls = [(np.zeros(3), .40)]
    def bud(parents, many, size, out):
        made = []
        for _ in range(many):
            at, r = parents[rng.integers(len(parents))]
            way = rng.normal(size=3); way /= np.linalg.norm(way)
            made.append((at + way * r * out, r * size * rng.uniform(.7, 1.25)))
        return made
    big = bud(balls, 15, .58, .78)
    mid = bud(big, 110, .46, .86)
    small = bud(mid, 620, .46, .90)
    axis = ((np.arange(n) + .5) / n * 2 - 1).astype(np.float32)
    body = np.zeros((n, n, n), np.float32)
    for at, r in balls + big + mid + small:
        r = max(r, 2.2 / n)
        lo = np.clip(((at - r * 1.15 + 1) / 2 * n).astype(int), 0, n); hi = np.clip(((at + r * 1.15 + 1) / 2 * n).astype(int) + 2, 0, n)
        if (hi <= lo).any():
            continue
        x, y, z = (axis[l:h] - c for l, h, c in zip(lo, hi, at))
        d = np.sqrt(x[:, None, None] ** 2 + y[None, :, None] ** 2 + z[None, None, :] ** 2)
        part = body[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
        np.maximum(part, np.clip((r - d) / (r * .30 + 1.6 / n), 0, 1), out=part)
    body *= np.clip(1.0 + .55 * gas.noise(body.shape, 5, k), .2, 1.6)
    return look(gaussian_filter(body, .6) * .19 * 150 / n, np.zeros_like(body), 2 / n, side)


def turned(tile, angle, size):
    """A picture turned and brought to a size, with its colours already laid on nothing."""
    import cv2
    wide = tile.shape[0]
    m = cv2.getRotationMatrix2D((wide / 2, wide / 2), angle, size / wide)
    m[:, 2] += size / 2 - wide / 2
    return cv2.warpAffine(tile, m, (int(size), int(size)), flags=cv2.INTER_AREA if size < wide else cv2.INTER_LINEAR)


def plume(out, frames=150, wide=448, tall=1008, every=2.5):
    """A tall column of black smoke, one lump after another. After the last picture it goes on from the first."""
    kinds = []
    for k in range(10):
        a = billow(k)
        a[..., :3] *= a[..., 3:]
        kinds.append(a)
    print("ten lumps", flush=True)
    rng = np.random.default_rng(9)
    many = int(round(frames / every))                      # lumps to a round of the film
    seeds = [dict(kind=rng.integers(10), turn=rng.uniform(-40, 40), spin=rng.uniform(-22, 22), side=rng.normal() * .55, size=rng.uniform(.8, 1.25), flip=rng.random() < 0) for _ in range(many)]
    life = 2.35 * frames                                   # frames from the fire to the top
    for f in range(frames):
        page = np.zeros((tall, wide, 4), np.float32)
        there = []
        for n in range(-int(life / every) - 1, many + 1):
            age = (f - n * every) / life
            if 0 <= age < 1:
                there.append((age, seeds[n % many], n))
        # The oldest are highest and furthest: behind.
        for age, s, n in sorted(there, key=lambda q: -q[0]):
            up = age ** .80
            size = (46 + 330 * up ** .85) * s["size"]
            x = wide * .27 + 175 * up ** 1.6 + s["side"] * (8 + 74 * up) + 16 * up * math.sin(n * 1.3 + 5 * up)
            y = tall - 18 - up * (tall * .93)
            a = turned(kinds[s["kind"]], s["turn"] + s["spin"] * age * 3, max(size, 8))
            show = min(1, age / .025) * (1 - max(0, (age - .42) / .58)) ** 1.25 * .96
            # Close to the fire it is lit from below.
            x0, y0 = int(round(x - a.shape[1] / 2)), int(round(y - a.shape[0] / 2))
            cx0, cy0, cx1, cy1 = max(x0, 0), max(y0, 0), min(x0 + a.shape[1], wide), min(y0 + a.shape[0], tall)
            if cx1 <= cx0 or cy1 <= cy0:
                continue
            a = a[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0] * show
            page[cy0:cy1, cx0:cx1] = page[cy0:cy1, cx0:cx1] * (1 - a[..., 3:]) + a
        page[..., :3] /= np.maximum(page[..., 3:], 1e-3)
        page[..., 1] = 0
        save(soften(page, .10, .25), os.path.join(out, "plume_%04d.png" % f))
    print("plume done", flush=True)


def flames(out, frames=60, nx=88, ny=64, nz=150, wide=3.2, side=384, warm=60, seed=0):
    """A fire a metre or two high."""
    clock = time.time()
    h = wide / nx
    u = np.zeros((nx + 1, ny, nz), np.float32); v = np.zeros((nx, ny + 1, nz), np.float32); w = np.zeros((nx, ny, nz + 1), np.float32)
    smoke = np.zeros((nx, ny, nz), np.float32); heat = np.zeros_like(smoke)
    X, Y, Z = np.meshgrid((np.arange(nx) + .5) * h - wide / 2, (np.arange(ny) + .5) * h - ny * h / 2, (np.arange(nz) + .5) * h, indexing="ij")
    X, Y, Z = X.astype(np.float32), Y.astype(np.float32), Z.astype(np.float32)
    rough = [gas.noise(smoke.shape, 12, 60 + k) for k in range(12)]
    t = 0.0
    for f in range(-warm, frames):
        for _ in range(2):
            dt = 1 / 60
            t += dt
            k = t * 6
            flicker = rough[int(k) % 12] * (1 - k % 1) + rough[int(k + 1) % 12] * (k % 1)
            r = np.sqrt((X / 1.5) ** 2 + (Y / 1.0) ** 2)
            ball = np.clip((.40 - r + flicker * .16) / .14, 0, 1) * np.clip((.22 - Z) / .12, 0, 1)
            heat = np.maximum(heat, ball * (1.0 + .3 * flicker))
            lift = dt * 13.0 * heat
            u, v, w, smoke, heat = step(u, v, w, smoke, heat, dt, h, lift, np.clip(heat - .5, 0, 1) * .5 * dt, .22, math.exp(-.9 * dt))
            heat = np.clip(heat - dt * (.55 + .75 * heat), 0, None)
        if f >= 0:
            tile = look(np.zeros_like(heat) + 1e-6, heat, h, side, 30)
            tile[..., 3] = 0
            save(soften(tile, .10, .2, .045), os.path.join(out, "flames_%04d.png" % f))
        if f % 20 == 0:
            print("flames", f, round(time.time() - clock), "s heat %.2f up %.1f" % (heat.max(), w.max()), flush=True)


def blast(out, frames=72, nx=168, nz=150, wide=5.6, side=768, steps=3, fps=40):
    """As the game's (build_explosion.main), with a finer grid and the lights kept apart."""
    clock = time.time()
    h = wide / nx
    u = np.zeros((nx + 1, nx, nz), np.float32); v = np.zeros((nx, nx + 1, nz), np.float32); w = np.zeros((nx, nx, nz + 1), np.float32)
    smoke = np.zeros((nx, nx, nz), np.float32); heat = np.zeros_like(smoke)
    X, Y, Z = np.meshgrid((np.arange(nx) + .5) * h - wide / 2, (np.arange(nx) + .5) * h - wide / 2, (np.arange(nz) + .5) * h, indexing="ij")
    X, Y, Z = X.astype(np.float32), Y.astype(np.float32), Z.astype(np.float32)
    rough = .55 * gas.noise(smoke.shape, 11, 1) + .3 * gas.noise(smoke.shape, 5, 2) + .25 * gas.noise(smoke.shape, 2.5, 3)
    rng = np.random.default_rng(23)
    lumps = []
    for i in range(22):
        a = i * 2.39996 + rng.uniform(-.2, .2)
        rise = rng.uniform(.16, 1.0) if i % 3 else rng.uniform(1.0, 1.5)
        way = np.array([math.cos(a) * math.cos(rise), math.sin(a) * math.cos(rise), math.sin(rise)])
        lumps.append((way, rng.uniform(10, 23) * (1.2 if rise > 1 else 1), rng.uniform(.10, .24), rng.uniform(.05, .13)))
    dt, t = 1 / fps / steps, 0.0
    for f in range(frames):
        for _ in range(steps):
            t += dt
            grow = np.zeros_like(smoke)
            if t < .06:
                r = np.sqrt(X * X + Y * Y + (Z - .22) ** 2) + rough * .13
                ball = np.clip((.48 + t * 6 - r) / .14, 0, 1)
                smoke = np.maximum(smoke, ball * 1.15); heat = np.maximum(heat, ball * (1.25 + .3 * rough))
                grow += ball * 78 * dt * (1 - t / .06)
            for way, speed, size, last in lumps:
                if t > last + .05:
                    continue
                gone = speed / 7.0 * (1 - math.exp(-7.0 * t))
                c = way * gone + np.array([0, 0, .2 - 4.9 * t * t])
                r = np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2 + (Z - max(c[2], .05)) ** 2) + rough * size * .6
                ball = np.clip((size - r) / (size * .5), 0, 1)
                smoke = np.maximum(smoke, ball); heat = np.maximum(heat, ball * 1.2 * (1 if t < last else .4))
                pace = speed * math.exp(-7.0 * t)
                u[:-1] += ball * (way[0] * pace - u[:-1]) * .7; v[:, :-1] += ball * (way[1] * pace - v[:, :-1]) * .7; w[:, :, :-1] += ball * (way[2] * pace - w[:, :, :-1]) * .7
                grow += ball * 9 * dt
            burning = np.clip(heat - .32, 0, 1)
            grow += burning * 3.2 * dt
            lift = dt * (24.0 * heat - .35 * smoke)
            u, v, w, smoke, heat = step(u, v, w, smoke, heat, dt, h, lift, grow, 1.7 if t < .4 else .5, math.exp(-1.7 * dt))
            smoke = np.clip(smoke + burning * 1.5 * dt, 0, 2.5) * math.exp(-(.3 + .4 * max(0, t - .8)) * dt)
            heat *= np.exp(-dt * (1.8 + 4.6 * np.clip(heat, 0, 1.2) ** 2))
        thick = np.clip(smoke - .02, 0, None) * h * 14
        save(soften(look(thick, heat, h, side), .07, .16, .02), os.path.join(out, "blast_%04d.png" % f))
        if f % 8 == 0:
            print(f, round(time.time() - clock), "s smoke %.2f heat %.2f up %.1f" % (smoke.max(), heat.max(), w.max()), flush=True)


def puffs(out, n=132, side=640):
    X, Y, Z = np.meshgrid(*[(np.arange(n) + .5) / n * 2 - 1] * 3, indexing="ij")
    for k in range(5):
        lumpy = sum(a * gas.noise((n, n, n), c, 40 + k * 7 + i) for i, (a, c) in enumerate(((.62, 34), (.42, 17), (.26, 8.5), (.15, 4.2), (.07, 2.2))))
        flat = 1.0 + .5 * (k % 3)
        r = np.sqrt(X * X + Y * Y + (Z * flat) ** 2)
        body = np.clip((.62 - r + lumpy * .30) / .5, 0, 1).astype(np.float32)
        thick = body * body * (.030, .045, .022, .036, .028)[k] * 132 / n
        save(soften(look(thick, np.zeros_like(body), 2 / n, side), .16, .16, .16), os.path.join(out, "puff_%d.png" % k))
        print("puff", k, "thick %.2f" % thick.sum(1).max(), flush=True)


if __name__ == "__main__":
    os.makedirs(sys.argv[2], exist_ok=True)
    {"plume": plume, "flames": flames, "blast": blast, "puffs": puffs}[sys.argv[1]](sys.argv[2])
