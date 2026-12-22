"""
Turns the battlefield's raw frames (battle.render) into finished pictures.

    python3 develop.py clean RAW/SHOT OIDN [FROM TO]        takes the grain out (Intel's Open Image Denoise), as clean_0001.npy beside the raw ones
    python3 develop.py print RAW/SHOT OUT [FROM TO]         haze, glow, colour, a little grain: 1920 x 804 pictures

The haze is laid on afterwards, from how far away everything is: thicker near the ground, and
bright towards the sun.
"""
import glob, json, math, os, subprocess, sys
import cv2
import numpy as np
import OpenEXR

WIDE, HIGH = 1920, 804
# Shots that are thicker or thinner, brighter or darker than the rest: haze, exposure, warmth.
HOUSE = dict(haze=1.0, light=1.0, warm=1.0, glow=1.0)
SHOTS = {}


def steady(far):
    """The depths, with the speckle taken out of paint that is partly see-through."""
    far = np.nan_to_num(far.astype(np.float32))
    odd = (np.abs(far - cv2.medianBlur(far, 3)) > .02 * far.max() + .06 * far).astype(np.float32)
    bad = (cv2.blur(odd, (7, 7)) > .22).astype(np.uint8)
    if not bad.any(): return far
    # Only small patches with something even all round them: in real smoke the depths do differ.
    bad = cv2.dilate(bad, np.ones((5, 5), np.uint8))
    n, which, stats, _ = cv2.connectedComponentsWithStats(bad)
    out = far.copy()
    for k in range(1, n):
        x, y, w, h, size = stats[k]
        if size > .012 * far.size: continue
        x0, y0, x1, y1 = max(x - 6, 0), max(y - 6, 0), min(x + w + 6, far.shape[1]), min(y + h + 6, far.shape[0])
        part = (which[y0:y1, x0:x1] == k).astype(np.uint8)
        ring = (cv2.dilate(part, np.ones((9, 9), np.uint8)) > 0) & (bad[y0:y1, x0:x1] == 0)
        near = far[y0:y1, x0:x1]
        if ring.sum() < 20 or np.subtract(*np.percentile(near[ring], (85, 15))) > .30 * np.median(near[ring]): continue
        sure, good = ring.astype(np.float32), near * ring
        spread = max(3, min(w, h) / 2)
        filled = cv2.GaussianBlur(good, (0, 0), spread) / np.maximum(cv2.GaussianBlur(sure, (0, 0), spread), 1e-6)
        out[y0:y1, x0:x1][part > 0] = filled[part > 0]
    return out


def read(path):
    if path.endswith(".npy"):
        return np.load(path).astype(np.float32)
    with OpenEXR.File(path, separate_channels=True) as f:
        c = {k.split(".")[-1]: v.pixels for k, v in f.channels().items()}
    names = [k for k in ("R", "G", "B") if k in c] or [k for k in ("X", "Y", "Z") if k in c] or list(c)[:1]
    a = np.stack([c[k] for k in names], -1).astype(np.float32)
    return a[..., 0] if a.shape[-1] == 1 else a


def pfm(path, a):
    with open(path, "wb") as f:
        f.write(b"PF\n%d %d\n-1.0\n" % (a.shape[1], a.shape[0]) + a[::-1].astype("<f4").tobytes())


def frames(folder, name, a):
    fs = sorted(int(os.path.basename(p)[len(name) + 1:-4]) for p in glob.glob(os.path.join(folder, name + "_*.*")))
    return [f for f in fs if len(a) < 2 or int(a[0]) <= f < int(a[1])]


def clean(folder, oidn, *a):
    tmp = os.path.join(folder, "tmp%d_" % os.getpid())
    for f in frames(folder, "mist", a):
        out = os.path.join(folder, "clean_%04d.npy" % f)
        if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(os.path.join(folder, "raw_%04d.exr" % f)):
            continue
        raw = np.nan_to_num(read(os.path.join(folder, "raw_%04d.exr" % f)), nan=0, posinf=60).clip(0, 400)
        pfm(tmp + "c.pfm", raw); pfm(tmp + "a.pfm", read(os.path.join(folder, "alb_%04d.exr" % f)).clip(0, 1)); pfm(tmp + "n.pfm", read(os.path.join(folder, "nrm_%04d.exr" % f)))
        run = lambda *q: subprocess.run([oidn, *q, "--threads", os.environ.get("THREADS", "2"), "--affinity", "0"], check=True, stdout=subprocess.DEVNULL)      # (or every copy sits on the same core)
        # What guides it is cleaned first: seen through smoke, it is as grainy as the picture.
        guide, main = os.environ.get("QUALITY", "fast high").split()
        run("--alb", tmp + "a.pfm", "-o", tmp + "a2.pfm", "-q", guide); run("--nrm", tmp + "n.pfm", "-o", tmp + "n2.pfm", "-q", guide)
        run("--hdr", tmp + "c.pfm", "--alb", tmp + "a2.pfm", "--nrm", tmp + "n2.pfm", "--clean_aux", "-o", tmp + "d.pfm", "-q", main)
        with open(tmp + "d.pfm", "rb") as h:
            made = np.frombuffer(h.read()[-raw.size * 4:], "<f4").reshape(raw.shape)[::-1]
        # How far away everything is, too: seen through thin smoke it is one thing or the other by turns.
        far = read(os.path.join(folder, "mist_%04d.exr" % f)); far = far[..., 0] if far.ndim == 3 else far
        far = steady(far)
        pfm(tmp + "m.pfm", np.repeat(np.sqrt(far.clip(0, 1))[..., None], 3, -1))
        run("--hdr", tmp + "m.pfm", "--alb", tmp + "a2.pfm", "--nrm", tmp + "n2.pfm", "--clean_aux", "-o", tmp + "e.pfm", "-q", guide)
        with open(tmp + "e.pfm", "rb") as h:
            far = np.frombuffer(h.read()[-raw.size * 4:], "<f4").reshape(raw.shape)[::-1][..., 0].clip(0, 1) ** 2
        np.save(out, np.dstack([made, far]).astype(np.float16))
    for p in glob.glob(tmp + "*"):
        os.remove(p)


def curve(x):
    """Film: soft in the lights, firm in the darks."""
    a, b, c, d, e = 2.51, .03, 2.43, .59, .14
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0, 1)


def develop(folder, f, kind=None, wide=WIDE, high=HIGH):
    """One frame, as light from 0 to 1 in screen values."""
    k = dict(HOUSE, **SHOTS.get(kind or os.path.basename(os.path.normpath(folder)), {}))
    col = read(os.path.join(folder, "clean_%04d.npy" % f)).clip(0, None)
    col, far = col[..., :3], col[..., 3] * 400
    with open(os.path.join(folder, "eye_%04d.json" % f)) as h:
        eye = json.load(h)
    h, w = far.shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    ray = np.stack([(x + .5) / w - .5, -((y + .5) / h - .5) * h / w, np.full_like(x, -eye["lens"])], -1)
    ray /= np.linalg.norm(ray, axis=-1, keepdims=True)
    ray = ray @ np.array(eye["turn"], np.float32).T
    toward = (ray @ np.array(eye["sun"], np.float32)).clip(-1, 1)
    # How much haze lies along the way: it thins out with height, e-fold every 14 m.
    up = np.where(np.abs(ray[..., 2]) < 1e-3, 1e-3, ray[..., 2])
    path = far / np.cos(np.arctan(np.hypot((x + .5) / w - .5, ((y + .5) / h - .5) * h / w) / eye["lens"]))
    thick = .0062 * k["haze"] * math.exp(-max(eye["at"][2], 0) / 14) * (1 - np.exp(-(path * up / 14).clip(-20, 60))) * 14 / up
    much = 1 - np.exp(-thick.clip(0, 30))
    g = .72
    lobe = (1 - g * g) / (1 + g * g - 2 * g * toward) ** 1.5 * .16
    # The sun in it only shows over a distance: whoever stands close by, against the light, stays dark.
    lobe = lobe * (1 - np.exp(-(far / 16) ** 2))
    haze = np.array([.155, .175, .21], np.float32) + np.array([1.0, .50, .20], np.float32) * (lobe * .62 * k["warm"])[..., None]
    col = col * (1 - much[..., None]) + haze * much[..., None]
    col *= 1.12 * k["light"]
    # Glow round whatever is very bright.
    col = np.minimum(col, 30)
    # (By how bright it is, not colour by colour: of an evening sky only the red would be left.)
    bright = col @ np.array([.2126, .7152, .0722], np.float32)
    small = cv2.resize(col * (np.maximum(bright - .9, 0) ** .9 / np.maximum(bright, 1e-4))[..., None], (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    glow = sum(m * cv2.GaussianBlur(small, (0, 0), s) for s, m in ((2, .30), (6, .20), (18, .13), (48, .07)))
    # A streak from flashes and lamps, but not from a whole bright sky: that would lie red over whoever stands before it.
    spots = np.maximum(small - 1.5 * cv2.GaussianBlur(small, (0, 0), 14), 0)
    streak = cv2.GaussianBlur(spots, (0, 0), sigmaX=60, sigmaY=.9) * np.array([1.0, .66, .44], np.float32) * .10
    col = col + cv2.resize((glow + streak) * k["glow"], (w, h), interpolation=cv2.INTER_LINEAR)
    col = cv2.resize(col, (wide, high), interpolation=cv2.INTER_CUBIC).clip(0, None) if (w, h) != (wide, high) else col
    lum = col @ np.array([.2126, .7152, .0722], np.float32)
    # Cold in the darks, warm in the lights.
    s = (lum / (lum + .30))[..., None]
    col = col * (np.array([.90, .99, 1.10], np.float32) * (1 - s) + np.array([1.05, .995, .91], np.float32) * s)
    col = lum[..., None] + (col - lum[..., None]) * .93
    col = curve(col * .88)
    col = np.where(col <= .0031308, col * 12.92, 1.055 * np.maximum(col, 1e-6) ** (1 / 2.4) - .055)
    soft = cv2.GaussianBlur(col, (0, 0), 1.4)
    col = col + (col - soft) * .35
    y, x = np.mgrid[0:high, 0:wide].astype(np.float32)
    r = ((x / wide * 2 - 1) ** 2 * .8 + (y / high * 2 - 1) ** 2 * .5)
    col = col * (1 - .30 * (r ** 1.3))[..., None]
    grain = np.random.default_rng(f * 7 + 1).standard_normal((high, wide)).astype(np.float32)
    grain = cv2.GaussianBlur(grain, (0, 0), .7) * 1.9
    return (col + (grain * .007)[..., None]).clip(0, 1)


def print_(folder, out, *a):
    os.makedirs(out, exist_ok=True)
    for f in frames(folder, "clean", a):
        cv2.imwrite(os.path.join(out, "%04d.png" % f), (develop(folder, f)[..., ::-1] * 255 + .5).astype(np.uint8), [cv2.IMWRITE_PNG_COMPRESSION, 2])


if __name__ == "__main__":
    {"clean": clean, "print": print_}[sys.argv[1]](*sys.argv[2:])
