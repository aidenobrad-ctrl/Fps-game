"""
Makes the grenade explosion's animated picture: Resources/Effects/Explosion.png, 64 frames in
eight rows of eight, first frame top left. A burst of burning gas on the floor is worked out with a
small gas solver of our own (velocity on the faces of a grid, carried along by itself, kept from
piling up by a pressure solve that lets it out at the sides and top but not through the floor), and
each frame is drawn by looking through it. The sheet keeps smoke and fire apart, so that the game
can light the one and make the other glow:

    red    how brightly the smoke is lit
    green  the fire (0 none, 1 white hot)
    alpha  how much is hidden behind it

    python3 art/effects/build_explosion.py          (needs numpy, scipy, numba and pillow; about two minutes)
"""
import hashlib, math, os, sys, time
import numpy as np
from numba import njit, prange, set_num_threads
from scipy.fft import dst, idst, dct, idct
from scipy.ndimage import gaussian_filter, zoom
from PIL import Image

FRAMES, SIDE, ROWS = 64, 256, 8
FPS = 40                                    # the sheet lasts 1.6 s of the burst's own time
WIDE, HIGH = 5.0, 4.4                       # metres shown and simulated
NX, NZ = 136, 120
H = WIDE / NX
STEPS = 3                                   # of the solver for each frame
set_num_threads(4)


@njit(fastmath=True)
def at(f, x, y, z):
    nx, ny, nz = f.shape
    x = min(max(x, 0.0), nx - 1.001); y = min(max(y, 0.0), ny - 1.001); z = min(max(z, 0.0), nz - 1.001)
    i, j, k = int(x), int(y), int(z)
    a, b, c = x - i, y - j, z - k
    return ((f[i, j, k] * (1 - c) + f[i, j, k + 1] * c) * (1 - b) + (f[i, j + 1, k] * (1 - c) + f[i, j + 1, k + 1] * c) * b) * (1 - a) + \
           ((f[i + 1, j, k] * (1 - c) + f[i + 1, j, k + 1] * c) * (1 - b) + (f[i + 1, j + 1, k] * (1 - c) + f[i + 1, j + 1, k + 1] * c) * b) * a


@njit(parallel=True, fastmath=True)
def carry(f, u, v, w, s, ox, oy, oz):
    """Moves a field along with the gas. ox, oy, oz: where its values sit within a cell. Twice, there and back, so that it stays sharp."""
    nx, ny, nz = f.shape
    once = np.empty_like(f)
    for i in prange(nx):
        for j in range(ny):
            for k in range(nz):
                x, y, z = i + ox, j + oy, k + oz
                a, b, c = at(u, x, y - .5, z - .5), at(v, x - .5, y, z - .5), at(w, x - .5, y - .5, z)
                mx, my, mz = x - a * s * .5, y - b * s * .5, z - c * s * .5
                a, b, c = at(u, mx, my - .5, mz - .5), at(v, mx - .5, my, mz - .5), at(w, mx - .5, my - .5, mz)
                once[i, j, k] = at(f, x - a * s - ox, y - b * s - oy, z - c * s - oz)
    out = np.empty_like(f)
    for i in prange(nx):
        for j in range(ny):
            for k in range(nz):
                x, y, z = i + ox, j + oy, k + oz
                a, b, c = at(u, x, y - .5, z - .5), at(v, x - .5, y, z - .5), at(w, x - .5, y - .5, z)
                back = at(once, x + a * s - ox, y + b * s - oy, z + c * s - oz)
                bx, by, bz = x - a * s - ox, y - b * s - oy, z - c * s - oz
                q = once[i, j, k] + .5 * (f[i, j, k] - back)
                bx = min(max(bx, 0.0), nx - 1.001); by = min(max(by, 0.0), ny - 1.001); bz = min(max(bz, 0.0), nz - 1.001)
                p, r, t = int(bx), int(by), int(bz)
                lo = hi = f[p, r, t]
                for d in range(1, 8):
                    e = f[p + (d & 1), r + ((d >> 1) & 1), t + ((d >> 2) & 1)]
                    lo = min(lo, e); hi = max(hi, e)
                out[i, j, k] = min(max(q, lo), hi)
    return out


@njit(parallel=True, fastmath=True)
def curl_push(u, v, w, much):
    """Gives small eddies back the strength the grid takes from them."""
    nx, ny, nz = u.shape[0] - 1, u.shape[1], u.shape[2]
    cx = np.zeros((nx, ny, nz), np.float32); cy = np.zeros_like(cx); cz = np.zeros_like(cx); m = np.zeros_like(cx)
    for i in prange(1, nx - 1):
        for j in range(1, ny - 1):
            for k in range(1, nz - 1):
                a = .25 * (w[i, j + 1, k] + w[i, j + 1, k + 1] - w[i, j - 1, k] - w[i, j - 1, k + 1]) - .25 * (v[i, j, k + 1] + v[i, j + 1, k + 1] - v[i, j, k - 1] - v[i, j + 1, k - 1])
                b = .25 * (u[i, j, k + 1] + u[i + 1, j, k + 1] - u[i, j, k - 1] - u[i + 1, j, k - 1]) - .25 * (w[i + 1, j, k] + w[i + 1, j, k + 1] - w[i - 1, j, k] - w[i - 1, j, k + 1])
                c = .25 * (v[i + 1, j, k] + v[i + 1, j + 1, k] - v[i - 1, j, k] - v[i - 1, j + 1, k]) - .25 * (u[i, j + 1, k] + u[i + 1, j + 1, k] - u[i, j - 1, k] - u[i + 1, j - 1, k])
                cx[i, j, k], cy[i, j, k], cz[i, j, k] = a, b, c
                m[i, j, k] = math.sqrt(a * a + b * b + c * c)
    fx = np.zeros_like(cx); fy = np.zeros_like(cx); fz = np.zeros_like(cx)
    for i in prange(1, nx - 1):
        for j in range(1, ny - 1):
            for k in range(1, nz - 1):
                a, b, c = m[i + 1, j, k] - m[i - 1, j, k], m[i, j + 1, k] - m[i, j - 1, k], m[i, j, k + 1] - m[i, j, k - 1]
                q = much / (math.sqrt(a * a + b * b + c * c) + 1e-4)
                a *= q; b *= q; c *= q
                fx[i, j, k] = b * cz[i, j, k] - c * cy[i, j, k]
                fy[i, j, k] = c * cx[i, j, k] - a * cz[i, j, k]
                fz[i, j, k] = a * cy[i, j, k] - b * cx[i, j, k]
    return fx, fy, fz


def settle(u, v, w, grow):
    """Takes out of the velocity whatever would squeeze the gas, but for the swelling asked for."""
    d = (u[1:] - u[:-1]) + (v[:, 1:] - v[:, :-1]) + (w[:, :, 1:] - w[:, :, :-1]) - grow
    q = dct(dst(dst(d, 2, axis=0, workers=4), 2, axis=1, workers=4), 4, axis=2, workers=4)
    n, m, o = d.shape
    ex = 2 * np.cos(np.pi * np.arange(1, n + 1) / n) - 2
    ey = 2 * np.cos(np.pi * np.arange(1, m + 1) / m) - 2
    ez = 2 * np.cos(np.pi * (np.arange(o) + .5) / o) - 2
    q /= (ex[:, None, None] + ey[None, :, None] + ez[None, None, :]).astype(np.float32)
    p = idst(idst(idct(q, 4, axis=2, workers=4), 2, axis=1, workers=4), 2, axis=0, workers=4).astype(np.float32)
    u[1:-1] -= p[1:] - p[:-1]; u[0] -= 2 * p[0]; u[-1] += 2 * p[-1]
    v[:, 1:-1] -= p[:, 1:] - p[:, :-1]; v[:, 0] -= 2 * p[:, 0]; v[:, -1] += 2 * p[:, -1]
    w[:, :, 1:-1] -= p[:, :, 1:] - p[:, :, :-1]; w[:, :, -1] += 2 * p[:, :, -1]; w[:, :, 0] = 0


@njit(parallel=True, fastmath=True)
def shade(d, sx, sy, sz, reach):
    """How much smoke the sun has to come through to every place."""
    nx, ny, nz = d.shape
    out = np.empty_like(d)
    for i in prange(nx):
        for j in range(ny):
            for k in range(nz):
                t = 0.0; x, y, z = float(i), float(j), float(k)
                for _ in range(reach):
                    x += sx * 2; y += sy * 2; z += sz * 2
                    if x < 0 or y < 0 or x > nx - 1 or y > ny - 1 or z > nz - 1: break
                    t += at(d, x, y, z)
                out[i, j, k] = t * 2
    return out


def noise(shape, cell, seed):
    r = np.random.default_rng(seed)
    n = [int(math.ceil(s / cell)) + 3 for s in shape]
    g = zoom(r.standard_normal(n).astype(np.float32), [s / (m - 1) * 1.02 for s, m in zip(shape, n)], order=1)
    return g[:shape[0], :shape[1], :shape[2]]


def main():
    clock = time.time()
    u = np.zeros((NX + 1, NX, NZ), np.float32); v = np.zeros((NX, NX + 1, NZ), np.float32); w = np.zeros((NX, NX, NZ + 1), np.float32)
    smoke = np.zeros((NX, NX, NZ), np.float32); heat = np.zeros_like(smoke)
    X, Y, Z = np.meshgrid((np.arange(NX) + .5) * H - WIDE / 2, (np.arange(NX) + .5) * H - WIDE / 2, (np.arange(NZ) + .5) * H, indexing='ij')
    X, Y, Z = X.astype(np.float32), Y.astype(np.float32), Z.astype(np.float32)
    rough = 0.6 * noise(smoke.shape, 9, 1) + 0.4 * noise(smoke.shape, 4, 2)
    rng = np.random.default_rng(11)
    # Lumps thrown out of the middle, each burning as it goes.
    lumps = []
    for i in range(15):
        a = i * 2.39996 + rng.uniform(-.2, .2)
        rise = rng.uniform(0.16, 1.0) if i % 3 else rng.uniform(1.0, 1.5)
        way = np.array([math.cos(a) * math.cos(rise), math.sin(a) * math.cos(rise), math.sin(rise)])
        lumps.append((way, rng.uniform(10, 21) * (1.25 if rise > 1 else 1), rng.uniform(.13, .24), rng.uniform(.05, .11)))
    dt = 1 / FPS / STEPS
    sheet = np.zeros((ROWS * SIDE, ROWS * SIDE, 4), np.float32)
    sun = np.array([-.52, -.42, .74]); sun /= np.linalg.norm(sun)
    t = 0.0
    for f in range(FRAMES):
        for _ in range(STEPS):
            t += dt
            grow = np.zeros_like(smoke)
            if t < .06:
                r = np.sqrt(X * X + Y * Y + (Z - .22) ** 2) + rough * .11
                ball = np.clip((.46 + t * 6 - r) / .16, 0, 1)
                smoke = np.maximum(smoke, ball * 1.15); heat = np.maximum(heat, ball * (1.25 + .3 * rough))
                grow += ball * 78 * dt * (1 - t / .06)
            for way, speed, size, last in lumps:
                if t > last + .05: continue
                gone = speed / 7.0 * (1 - math.exp(-7.0 * t))
                c = way * gone + np.array([0, 0, .2 - 4.9 * t * t])
                r = np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2 + (Z - max(c[2], .05)) ** 2) + rough * size * .5
                ball = np.clip((size - r) / (size * .5), 0, 1)
                smoke = np.maximum(smoke, ball * 1.0); heat = np.maximum(heat, ball * 1.2 * (1 if t < last else .4))
                pace = speed * math.exp(-7.0 * t)
                u[:-1] += ball * (way[0] * pace - u[:-1]) * .7; v[:, :-1] += ball * (way[1] * pace - v[:, :-1]) * .7; w[:, :, :-1] += ball * (way[2] * pace - w[:, :, :-1]) * .7
                grow += ball * 9 * dt
            # Hot gas swells, rises, burns out, and leaves smoke.
            burning = np.clip(heat - .32, 0, 1)
            grow += burning * 3.2 * dt
            lift = dt * (24.0 * heat - .35 * smoke)
            w[:, :, 1:-1] += .5 * (lift[:, :, 1:] + lift[:, :, :-1])
            fx, fy, fz = curl_push(u, v, w, np.float32(1.5 * dt * (1 if t < .4 else .4)))
            u[1:-1] += .5 * (fx[1:] + fx[:-1]) * 12; v[:, 1:-1] += .5 * (fy[:, 1:] + fy[:, :-1]) * 12; w[:, :, 1:-1] += .5 * (fz[:, :, 1:] + fz[:, :, :-1]) * 12
            # Thin air takes the speed out of it.
            slow = math.exp(-1.7 * dt); u *= slow; v *= slow; w *= slow
            settle(u, v, w, grow / 1.0 * (WIDE / NX) / (WIDE / NX))
            s = np.float32(dt / H)
            nu = carry(u, u, v, w, s, 0., .5, .5); nv = carry(v, u, v, w, s, .5, 0., .5); nw = carry(w, u, v, w, s, .5, .5, 0.)
            smoke = carry(smoke, u, v, w, s, .5, .5, .5); heat = carry(heat, u, v, w, s, .5, .5, .5)
            u, v, w = nu, nv, nw
            smoke = np.clip(smoke + burning * 1.5 * dt, 0, 2.5) * math.exp(-(.35 + .5 * max(0, t - .7)) * dt)
            heat *= np.exp(-dt * (1.9 + 5.2 * np.clip(heat, 0, 1.2) ** 2))
        # Looking through it, from the front.
        thick = np.clip(smoke - .02, 0, None) * H * 15
        lit = shade(thick.astype(np.float32), np.float32(sun[0]), np.float32(sun[1]), np.float32(sun[2]), 60)
        above = np.cumsum(thick[:, :, ::-1], axis=2)[:, :, ::-1] - thick
        above = gaussian_filter(above, 3)
        light = 1.05 * (.72 * np.exp(-lit * .8) + .28 * np.exp(-lit * .2)) + .42 * (.35 + .65 * np.exp(-above * .35)) * (.75 + .25 * np.clip(Z / 1.2, 0, 1))
        glow = np.clip((heat - .20) / .85, 0, 1.3) ** 1.7 * 11 * H * 3
        through = np.exp(-(np.cumsum(thick, axis=1) - thick)); part = 1 - np.exp(-thick)
        cover = 1 - np.exp(-thick.sum(axis=1))
        shown = (through * part * light).sum(axis=1) / np.maximum(cover, 1e-3)
        fire = 1 - np.exp(-(np.exp(-(np.cumsum(thick, axis=1) - thick) * .55) * glow).sum(axis=1))
        shown = np.where(cover > .02, shown, 0)
        blur = np.clip(cover * 5, 1e-4, 1)
        spread = gaussian_filter(shown * blur, 5) / gaussian_filter(blur, 5)
        shown = shown * np.clip(cover * 6, 0, 1) + spread * (1 - np.clip(cover * 6, 0, 1))
        shown, cover = gaussian_filter(shown, .9), gaussian_filter(cover, .6)          # the grid's own grain
        tile = np.zeros((SIDE, SIDE, 4), np.float32)
        for c, plane in ((0, shown), (1, fire), (3, cover)):
            big = zoom(plane.T[::-1], (NZ * SIDE / NX / NZ, SIDE / NX), order=3)       # square pixels; the floor is the bottom row
            tile[SIDE - big.shape[0]:, :, c] = big[:, :SIDE]
        yy, xx = np.mgrid[0:SIDE, 0:SIDE] / (SIDE - 1.0)
        edge = np.clip(np.minimum(np.minimum(np.minimum(xx, 1 - xx) / .07, yy / .16), (1 - yy) / .07 + .08), 0, 1); edge = edge * edge * (3 - 2 * edge)
        tile[..., 1] *= edge
        tile[..., 3] *= edge * min(1, (FRAMES - 1 - f) / 24) ** .8
        y, x = f // ROWS * SIDE, f % ROWS * SIDE
        sheet[y:y + SIDE, x:x + SIDE] = tile
        if f % 8 == 0: print(f, round(time.time() - clock, 1), 's  smoke', round(float(smoke.max()), 2), 'heat', round(float(heat.max()), 2), 'speed', round(float(np.abs(w).max()), 1), flush=True)
    seen = sheet[..., 3] > .3
    print('light', np.percentile(sheet[..., 0][seen], [5, 50, 95]).round(2), 'fire', [round(float(sheet[(i // 8) * SIDE:(i // 8 + 1) * SIDE, (i % 8) * SIDE:(i % 8 + 1) * SIDE, 1].max()), 2) for i in range(0, 40, 4)])
    sheet[..., 0] *= .95 / np.percentile(sheet[..., 0][seen], 99.5)
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../game/Assets/_Project/Resources/Effects')
    os.makedirs(folder, exist_ok=True)
    path = os.path.normpath(os.path.join(folder, 'Explosion.png'))
    Image.fromarray((np.clip(sheet, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA').save(path, optimize=True)
    print(path, os.path.getsize(path) // 1024, 'KB', round(time.time() - clock), 's')


if __name__ == '__main__':
    main()
