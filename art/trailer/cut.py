"""
The trailer put together: which shot is on when, the words between them, and the finished video.
sound.py cuts to the same list.

    python3 cut.py list
    python3 cut.py sheet WORK OUT.jpg 1.5 13.2 ...      those moments, on one sheet
    python3 cut.py video WORK SOUND.wav OUT.mp4

WORK holds film/, in/ and out/ (a picture for every sixtieth of a second) and shots/<shot>/ (thirtieths).
"""
import os, subprocess, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "..", "game", "Assets", "_Project", "Resources", "Fonts")
FPS, WIDE, HIGH, TALL = 60, 1920, 1080, 804

# (kind, what, first picture, how many thirtieths). Cut to a beat of twenty pictures, 90 to the minute.
CUT = [("card", "30 WEAPONS", ("firefight", 38), 30), ("shot", "gunner", 0, 55), ("shot", "sniper", 6, 45),
       ("card", "3 LAYERS OF ARMOR", ("squad", 44), 30), ("shot", "heavy", 3, 55), ("shot", "squad", 0, 80),
       ("card", "5 MAPS   7 MODES", ("over", 92), 30),
       ("shot", "map_relay", 0, 15), ("shot", "map_kiln", 2, 15), ("shot", "map_salt", 2, 15), ("shot", "map_cross", 0, 15), ("shot", "map_lattice", 2, 15),
       ("shot", "firefight", 0, 100), ("shot", "grenade", 0, 75),
       ("card", "HOST A GAME.|SEND THE CODE.", ("last_stand", 14), 50), ("shot", "last_stand", 0, 75)]
NAMES = dict(map_relay="RELAY YARD", map_kiln="KILN", map_salt="SALTWORKS", map_cross="CROSSROADS", map_lattice="LATTICE")
FILM, OPENS, THROUGH, OVER = 12.70, 12.90, 14.10, 156
OUT = 4.60              # the way back out of the O, and the last words
SILENCE = 0.9           # black, while it rings


def plan():
    """[(kind, what, extra, starts, ends)], in seconds."""
    at = OPENS + OVER / 30
    out = [("film", None, None, 0, FILM), ("in", None, None, FILM, THROUGH), ("shot", "over", round((THROUGH - OPENS) * 30), THROUGH, at)]
    for kind, what, extra, many in CUT:
        out.append((kind, what, extra, at, at + many / 30)); at += many / 30
    out.append(("out", None, None, at, at + OUT)); at += OUT
    out.append(("black", None, None, at, at + SILENCE))
    return out


def font(size, name="BarlowCondensed-Bold"):
    return ImageFont.truetype(os.path.join(FONTS, name + ".ttf"), size)


def words(text, size, name="BarlowCondensed-Bold", spread=0.0, colours=None):
    """Letters with room between them, on nothing: how solid each point is (and its colour)."""
    f = font(size, name)
    x, places = 0.0, []
    for c in text:
        places.append(x); x += f.getlength(c) + spread * size
    m = Image.new("RGBA", (int(x - spread * size) + 8, int(size * 1.3)), (0, 0, 0, 0))
    d = ImageDraw.Draw(m)
    for k, c in enumerate(text):
        d.text((places[k] + 4, 0), c, font=f, fill=(colours[k] if colours else (255, 255, 255)) + (255,))
    a = np.asarray(m).astype(np.float32) / 255
    rows = np.where(a[..., 3].max(axis=1) > 0)[0]
    return a[rows[0]:rows[-1] + 1]


_kept = {}
def shot(work, name, k):
    key = (name, k)
    if key not in _kept:
        if len(_kept) > 6: _kept.clear()
        a = cv2.imread(os.path.join(work, "shots", name, "%04d.png" % k))
        if a is None: raise SystemExit("missing %s %d" % key)
        _kept[key] = a[..., ::-1].astype(np.float32) / 255
    return _kept[key]


def ease(x): return 1 - (1 - min(1.0, max(0.0, x))) ** 3


def card(work, text, fill, s, whole):
    """Words that are windows onto the battle, coming slowly nearer."""
    lines = text.split("|")
    if len(lines) > 1:
        half = whole * .46
        k = int(s >= half); text, s0, long_ = lines[k], s - half * k, half if k == 0 else whole - half
    else: text, s0, long_ = lines[0], s, whole
    key = "card " + text
    if key not in globals()["_words"]:
        m = words(text, 520, spread=.035)[..., 3]
        _words[key] = np.pad(m, 40)
    m = _words[key]
    fit = min(1500 / m.shape[1], 300 / m.shape[0])
    z = fit * (1 + .045 * s0 / long_ + .10 * np.exp(-s0 * 26))
    M = np.float32([[z, 0, WIDE / 2 - z * m.shape[1] / 2], [0, z, TALL / 2 - z * m.shape[0] / 2]])
    small = cv2.resize(m, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA) if z < .5 else m
    if small is not m: M[:, :2] *= 2
    solid = cv2.warpAffine(small, M, (WIDE, TALL), flags=cv2.INTER_LINEAR)[..., None]
    a = shot(work, fill[0], fill[1] + int(s * 30 + 1e-6))
    a = cv2.warpAffine(a, np.float32([[1.12, 0, -.06 * WIDE], [0, 1.12, -.06 * TALL]]), (WIDE, TALL))
    grey = a.mean(axis=2, keepdims=True)
    lit = np.clip((grey + (a - grey) * 1.45) * 1.22 + .05, 0, 1.1)
    flash = np.exp(-s0 * 16)
    out = solid * np.clip(lit + flash, 0, 1)
    halo = cv2.resize(cv2.GaussianBlur(cv2.resize(out, (WIDE // 8, TALL // 8), interpolation=cv2.INTER_AREA), (0, 0), 9), (WIDE, TALL))
    return np.clip(out + halo * (.30 + 1.2 * flash), 0, 1)
_words = {}


def label(a, name, s):
    """A map's name, low on the left."""
    key = "label " + name
    if key not in _words: _words[key] = words(name, 92, spread=.05)
    m = _words[key]
    x, y = int(110 - 60 * (1 - ease(s / .12))), TALL - 150
    v = m[..., 3:] * min(1, s / .05)
    a = a.copy()
    soft = np.zeros((TALL, WIDE, 1), np.float32); soft[y - 30:y + m.shape[0] + 30, max(0, x - 60):x + m.shape[1] + 60] = .55
    a *= 1 - cv2.GaussianBlur(soft, (0, 0), 40)[..., None]
    a[y:y + m.shape[0], x:x + m.shape[1]] = a[y:y + m.shape[0], x:x + m.shape[1]] * (1 - v) + m[..., :3] * v
    a[y:y + m.shape[0], x - 26:x - 16] = np.float32([1.0, .42, .10]) * min(1, s / .05) + a[y:y + m.shape[0], x - 26:x - 16] * (1 - min(1, s / .05))
    return a


def wide(a):
    out = np.zeros((HIGH, WIDE, 3), np.float32); out[(HIGH - TALL) // 2:(HIGH + TALL) // 2] = a
    return out


def picture(work, step, k):
    """The k-th sixtieth of a step of the plan."""
    kind, what, extra, a, b = step
    s = k / FPS
    if kind in ("film", "in"): 
        n = k if kind == "film" else round(FILM * FPS) + k
        return cv2.imread(os.path.join(work, kind, "%0*d.png" % (4 if kind == "film" else 5, n)))[..., ::-1].astype(np.float32) / 255
    if kind == "out":
        p = cv2.imread(os.path.join(work, "out", "%05d.png" % k))[..., ::-1].astype(np.float32) / 255
        come = min(1.0, max(0.0, (s - 2.45) / .5))
        if come > 0:
            if "end" not in _words:
                blue, white = (54, 116, 226), (236, 240, 246)
                _words["end"] = words("NXTBIT GAMES", 84, spread=.34, colours=[blue] * 3 + [white] * 9)
            m = _words["end"]; v = m[..., 3:] * (come * come * (3 - 2 * come))
            x, y = (WIDE - m.shape[1]) // 2, 800
            p[y:y + m.shape[0], x:x + m.shape[1]] = p[y:y + m.shape[0], x:x + m.shape[1]] * (1 - v) + m[..., :3] * v
        if s > OUT - .30: p = p * max(0.0, (OUT - s) / .30) ** 1.5
        return p
    if kind == "black": return np.zeros((HIGH, WIDE, 3), np.float32)
    if kind == "card": return wide(card(work, what, extra, s, b - a))
    n = extra + k // 2
    p = shot(work, "throw" if what == "grenade" and n < 29 else what, n)          # (the grenade comes in close by, and goes off seen from further away)
    if what in NAMES: p = label(p, NAMES[what], s)
    if what != "over" and s < .08: p = np.clip(p * (1 + .9 * (1 - s / .08)), 0, 1)          # each cut lands
    return wide(p)


def moments(step): return round(step[4] * FPS) - round(step[3] * FPS)


def piece(a):
    """One step of the plan as a piece of video."""
    work, n, path = a
    step = plan()[n]
    cv2.setNumThreads(1)
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (WIDE, HIGH), "-r", str(FPS), "-i", "-", "-threads", "2",
                          "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-g", "60", "-bf", "2", path], stdin=subprocess.PIPE)
    last = (None, None)
    for k in range(moments(step)):
        still = step[0] == "shot" and step[1] not in NAMES and k % 2 and k / FPS >= .1
        if not still: last = (np.clip(picture(work, step, k), 0, 1) * 255 + .5).astype(np.uint8).tobytes()
        p.stdin.write(last if not still else last)
    p.stdin.close()
    if p.wait(): raise SystemExit("ffmpeg failed")
    return path


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "list":
        for s in plan(): print("%6.2f  %6.2f  %-6s %s" % (s[3], s[4], s[0], s[1] or ""))
    elif what == "sheet":
        ps = []
        for t in map(float, sys.argv[4:]):
            step = next(s for s in plan() if s[3] <= t < s[4])
            ps.append(cv2.resize(picture(sys.argv[2], step, int(round((t - step[3]) * FPS))), (640, 360), interpolation=cv2.INTER_AREA))
        while len(ps) % 3: ps.append(np.zeros((360, 640, 3), np.float32))
        sheet = np.vstack([np.hstack(ps[k:k + 3]) for k in range(0, len(ps), 3)])
        cv2.imwrite(sys.argv[3], (np.clip(sheet, 0, 1)[..., ::-1] * 255).astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 90])
    else:
        from multiprocessing import Pool
        work, sound, out = sys.argv[2:5]
        os.makedirs(os.path.join(work, "pieces"), exist_ok=True)
        with Pool(4) as pool:
            made = pool.map(piece, [(work, n, os.path.join(work, "pieces", "%02d.mp4" % n)) for n in range(len(plan()))], chunksize=1)
        with open(os.path.join(work, "pieces", "list.txt"), "w") as f: f.writelines("file '%s'\n" % os.path.abspath(m) for m in made)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(work, "pieces", "list.txt"), "-i", sound, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                        "-map_metadata", "-1", "-movflags", "+faststart", out], check=True)
        print("wrote", out)
