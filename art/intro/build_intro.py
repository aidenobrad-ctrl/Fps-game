"""
The start-up film: NXTBIT GAMES PRESENTS, then RECOIL.

The film is drawn live by a shader (Resources/Shaders/StudioIntro.shader), so it is sharp on any
screen and there is no video file; it ends in the menu's own room (art/menu/build_room.py). This script holds what the picture and the sound share, the
moments things happen, and makes the files that come from them:

  Resources/Shaders/StudioIntroTimes.hlsl     the moments, and the guns' cuts
  Resources/Shaders/StudioIntroLetters.hlsl   every letter's outline
  Resources/Audio/Intro.ogg                   the sound, cut to the same moments
  Resources/UI/IntroGuns.jpg, IntroGuns2.jpg  the guns, from render_guns.py's pictures
  Resources/UI/RecoilWordmark.png             the menu's title, which the film ends on

  python3 build_intro.py                  the moments, the letters and the sound
  python3 build_intro.py letters          the moments and the letters
  python3 build_intro.py guns FOLDER      packs the pictures render_guns.py left in FOLDER
  python3 build_intro.py title            draws the title again (needs what preview.py needs)
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESOURCES = os.path.join(HERE, "..", "..", "game", "Assets", "_Project", "Resources")

# ---------------------------------------------------------------------------- the moments, in seconds

RAKE = 0.60        # somebody walks in: one line goes across, and draws the edges of NXTBIT
SLAM = 3.00        # the breaker is thrown, and the name stands there
LINE = 3.75        # GAMES PRESENTS comes up under it
OUT = 5.40         # it is cut
DARK = 5.75        # black, for a breath
MAG = 6.10         # and then quickly: a magazine is pushed home,
BOLT = 6.46        # a bolt goes forward on the first round,
READY = 6.80       # and a pistol comes up in the dark
ONE = 7.05         # it fires, and then every gun does, each sooner after the last (CUTS)
FIVE = 9.02        # up to a .50, and then only its empty case on the floor
AIM = 9.86         # a revolver, looking at you
HAMMER = 10.22     # its hammer goes back
SHOT = 10.80       # it fires
HOME = 11.22       # RECOIL, thrown back by it, slams home on a wall of guns
FLY = 12.75        # the camera pulls back: the wall is one side of an armoury, and that is the menu
SWAP = 13.05       # (its own lamp drops out for a moment as that starts)
BENCH = 13.32      # its lamps come on, one
RACK = 13.68       # and another
END = 14.25
BURST = 0.075      # between two shots of one burst

# The guns, one cut after another. Each: when it starts, the picture (render_guns.py; -name is the
# picture the other way round), when it fires, how large its flame is, how close the camera is and
# how much closer it gets in a second, which part of the picture is in the middle, and the camera's tilt.
CUTS = (
    ("mag_out", MAG - 0.27, (), 0, 1.10, 0.25, (0.50, 0.46), 0),
    ("mag_in", MAG, (), 0, 1.17, 0.2, (0.50, 0.46), 0),
    ("bolt_back", BOLT - 0.13, (), 0, 1.12, 0.6, (0.50, 0.50), 0),
    ("bolt_home", BOLT, (), 0, 1.17, 0.2, (0.50, 0.50), 0),
    ("pistol", READY, (ONE,), 0.62, 1.10, 0.16, (0.50, 0.50), 0),
    ("shotgun", 7.39, (7.42,), 0.95, 1.10, 0.10, (0.50, 0.50), 0),
    ("carbine", 7.70, (7.72, 7.72 + BURST), 0.66, 1.12, 0.10, (0.48, 0.50), 0),
    ("lmg", 7.95, (7.97, 7.97 + BURST, 7.97 + 2 * BURST), 0.70, 1.10, 0.10, (0.50, 0.50), 0),
    ("-smg", 8.20, (8.22, 8.22 + BURST), 0.60, 1.10, 0.10, (0.50, 0.50), 0),
    ("rifle", 8.40, (8.41, 8.41 + BURST), 0.72, 1.16, 0.10, (0.54, 0.50), 0),
    ("-shotgun", 8.56, (8.57,), 0.80, 1.55, 0.10, (0.62, 0.48), 5),
    ("-carbine", 8.70, (8.71,), 0.66, 1.45, 0.10, (0.36, 0.52), -4),
    ("smg", 8.82, (8.825,), 0.60, 1.30, 0.10, (0.50, 0.50), 5),
    ("sniper", 8.93, (FIVE,), 1.15, 1.10, 0.05, (0.50, 0.50), 0),
    ("revolver", AIM - 0.10, (SHOT,), 0, 1.10, 0.042, (0.50, 0.50), 0),
)
# Where each picture's muzzle is in it, and which way it points: what render_guns.py prints.
MUZZLES = {
    "pistol": (0.1806, 0.6207, -0.993, -0.119), "shotgun": (0.8206, 0.4103, 0.981, -0.196), "carbine": (0.1002, 0.5436, -1.0, 0.03),
    "rifle": (0.8801, 0.4613, 0.975, -0.222), "sniper": (0.1592, 0.2829, -0.938, -0.347), "revolver": (0.6059, 0.4667, 0.0, 0.0),
    "mag_out": (0, 0, 0, 0), "mag_in": (0, 0, 0, 0), "bolt_back": (0, 0, 0, 0), "bolt_home": (0, 0, 0, 0),
    "lmg": (0.7700, 0.5072, 0.998, -0.069), "smg": (0.1941, 0.6715, -0.999, 0.041),
}
# One corner of the magazine, where mag_out's picture of it ends: there, and in mag_in; and its size
# there against here, being further off. (Read off the two pictures: render_guns.py prints about how far apart they are, as MOVED.)
MAG_LOW, MAG_HOME, MAG_GROWS = (0.3381, 0.0120), (0.3967, 0.4772), 0.954
# The lip of the magazine's well there: its near corner, and how steeply it falls to the right and to the left.
WELL = (0.4349, 0.5567, 0.345, 0.702)
# Which place each has in its sheet: IntroGuns.jpg, then IntroGuns2.jpg.
PICTURES = ("pistol", "shotgun", "carbine", "rifle", "sniper", "revolver", "mag_out", "mag_in", "bolt_back", "bolt_home", "lmg", "smg")

# ---------------------------------------------------------------------------- letters
# Each is one unit tall: its width, then its outlines (a hole is an outline inside another).

T = 0.205          # how thick a stroke is
C = 0.13           # how much is cut off a corner
# The studio's name is heavier and squarer: a plate of steel, not a sign.
LOGO_T, LOGO_C = 0.268, 0.055


class weight:
    """Letters drawn inside this have these strokes and corners."""

    def __init__(self, stroke, corner):
        self.now = (stroke, corner)

    def __enter__(self):
        global T, C
        self.before = (T, C)
        T, C = self.now

    def __exit__(self, *_):
        global T, C
        T, C = self.before


def nick():
    """The cut on one corner of an N or a T: the studio's are left square."""
    return C if C > 0.1 else 0.0


def n():
    w, d = 0.86 + (T - 0.205), 0.40 + 0.9 * (T - 0.205)
    return w, [[(0, 0), (T, 0), (T, 1 - d), (w - T, 0), (w, 0), (w, 1), (w - T, 1), (w - T, d), (T, 1), (nick(), 1), (0, 1 - nick())]]


def x():
    w, a = 0.92 + (T - 0.205), T * 1.317
    b = 0.5 - (w / 2 - a) / (w - a)
    return w, [[(0, 0), (a, 0), (w / 2, 0.5 - b), (w - a, 0), (w, 0), (w / 2 + a / 2, 0.5), (w, 1), (w - a, 1),
                (w / 2, 0.5 + b), (a, 1), (0, 1), (w / 2 - a / 2, 0.5)]]


def t():
    w = 0.80
    m = w / 2
    return w, [[(m - T / 2, 0), (m + T / 2, 0), (m + T / 2, 1 - T), (w, 1 - T), (w, 1), (nick(), 1), (0, 1 - nick()), (0, 1 - T), (m - T / 2, 1 - T)]]


def i():
    return T, [[(0, 0), (T, 0), (T, 1), (0, 1)]]


def b():
    w, h = 0.82 + (T - 0.205), T * 0.92 - 0.35 * (T - 0.205)
    c = C * 0.45
    top = [(T, 0.5 + h / 2), (w - T - 0.04 - c, 0.5 + h / 2), (w - T - 0.04, 0.5 + h / 2 + c), (w - T - 0.04, 1 - h - c), (w - T - 0.04 - c, 1 - h), (T, 1 - h)]
    low = [(T, h), (w - T - c, h), (w - T, h + c), (w - T, 0.5 - h / 2 - c), (w - T - c, 0.5 - h / 2), (T, 0.5 - h / 2)]
    return w, [[(0, 0), (w - C, 0), (w, C), (w, 0.5 - 0.075), (w - 0.075, 0.5), (w - 0.04, 0.5 + 0.06), (w - 0.04, 1 - C), (w - 0.04 - C, 1), (0, 1)], top, low]


def r():
    w, h = 0.84, T * 0.95
    c = C * 0.45
    return w, [[(0, 0), (T, 0), (T, 0.36), (0.36, 0.36), (w - 0.25, 0), (w, 0), (w - 0.25, 0.365), (w - C, 0.365), (w, 0.365 + C), (w, 1 - C), (w - C, 1), (0, 1)],
               [(T, 0.36 + h), (w - T - c, 0.36 + h), (w - T, 0.36 + h + c), (w - T, 1 - h - c), (w - T - c, 1 - h), (T, 1 - h)]]


def e():
    w, h = 0.74, T * 0.95
    m = h / 2
    return w, [[(0, 0), (w, 0), (w, h), (T, h), (T, 0.5 - m), (w - 0.10, 0.5 - m), (w - 0.10, 0.5 + m), (T, 0.5 + m), (T, 1 - h), (w, 1 - h), (w, 1), (C, 1), (0, 1 - C)]]


def c():
    w, h = 0.82, T * 0.95
    k = C * 0.45
    return w, [[(C, 0), (w - C, 0), (w, C), (w, 0.32), (w - T, 0.32), (w - T, h + k), (w - T - k, h), (T + k, h), (T, h + k),
                (T, 1 - h - k), (T + k, 1 - h), (w - T - k, 1 - h), (w - T, 1 - h - k), (w - T, 0.68), (w, 0.68), (w, 1 - C), (w - C, 1), (C, 1), (0, 1 - C), (0, C)]]


def o():
    w = 0.94
    hx, hy, k = w / 2 - T, 0.5 - T * 0.95, C * 0.62
    m = w / 2
    return w, [[(C, 0), (w - C, 0), (w, C), (w, 1 - C), (w - C, 1), (C, 1), (0, 1 - C), (0, C)],
               [(m - hx + k, 0.5 - hy), (m + hx - k, 0.5 - hy), (m + hx, 0.5 - hy + k), (m + hx, 0.5 + hy - k),
                (m + hx - k, 0.5 + hy), (m - hx + k, 0.5 + hy), (m - hx, 0.5 + hy - k), (m - hx, 0.5 - hy + k)]]


def l():
    w, h = 0.70, T * 0.95
    return w, [[(0, 0), (w - 0.06, 0), (w, 0.06), (w, h), (T, h), (T, 1), (0, 1)]]


def g():
    w, h = 0.84, T * 0.95
    k = C * 0.45
    return w, [[(C, 0), (w - C, 0), (w, C), (w, 0.55), (0.44, 0.55), (0.44, 0.55 - h), (w - T, 0.55 - h), (w - T, h + k), (w - T - k, h), (T + k, h), (T, h + k),
                (T, 1 - h - k), (T + k, 1 - h), (w, 1 - h), (w, 1), (C, 1), (0, 1 - C), (0, C)]]


def a():
    w = 0.90
    s = 0.24
    top = 0.15
    m = w / 2
    # Two legs leaning in, and a bar between them.
    def leg(y): return (m - top) * y          # the outside of the left leg at height y
    def inside(y): return s + (m - s) * y / 0.80
    return w, [[(0, 0), (s, 0), (inside(0.18), 0.18), (w - inside(0.18), 0.18), (w - s, 0), (w, 0), (m + top, 1), (m - top, 1)],
               [(inside(0.35), 0.35), (w - inside(0.35), 0.35), (m, 0.80)]]


def m():
    w = 1.02
    return w, [[(0, 0), (T, 0), (T, 0.62), (w / 2, 0.24), (w - T, 0.62), (w - T, 0), (w, 0), (w, 1), (w - T * 0.95, 1), (w / 2, 0.55), (T * 0.95, 1), (0, 1)]]


def p():
    w, h = 0.80, T * 0.95
    k = C * 0.45
    return w, [[(0, 0), (T, 0), (T, 0.34), (w - C, 0.34), (w, 0.34 + C), (w, 1 - C), (w - C, 1), (0, 1)],
               [(T, 0.34 + h), (w - T - k, 0.34 + h), (w - T, 0.34 + h + k), (w - T, 1 - h - k), (w - T - k, 1 - h), (T, 1 - h)]]


def s():
    w, h = 0.78, T * 0.95
    q = 0.5
    return w, [[(0, 0), (w - C, 0), (w, C), (w, q + h / 2 - C * 0.6), (w - C * 0.6, q + h / 2), (T, q + h / 2), (T, 1 - h), (w, 1 - h), (w, 1), (C, 1), (0, 1 - C),
                (0, q - h / 2 + C * 0.6), (C * 0.6, q - h / 2), (w - T, q - h / 2), (w - T, h), (0, h)]]


LETTERS = {"N": n, "X": x, "T": t, "I": i, "B": b, "R": r, "E": e, "C": c, "O": o, "L": l, "G": g, "A": a, "M": m, "P": p, "S": s}


def write(text, height, gap, space=0.55):
    """A line of text in the middle of the box, as [(letter's index, letter, outlines)], and its width."""
    out, at = [], 0.0
    for index, letter in enumerate(text):
        if letter == " ":
            at += space
            continue
        width, outlines = LETTERS[letter]()
        out.append((index, letter, at, width, outlines))
        at += width + gap
    total = at - gap
    placed = []
    for index, letter, x0, width, outlines in out:
        placed.append((index, letter, (x0 + width / 2 - total / 2) * height,
                       [[((x0 + px - total / 2) * height, (py - 0.5) * height) for px, py in outline] for outline in outlines]))
    return placed, total * height


def edges(placed):
    out = []
    for _, _, _, outlines in placed:
        for outline in outlines:
            # (A corner cut by nothing is one point twice over.)
            outline = [q for k, q in enumerate(outline) if abs(q[0] - outline[k - 1][0]) + abs(q[1] - outline[k - 1][1]) > 1e-9]
            for k in range(len(outline)):
                p0, p1 = outline[k], outline[(k + 1) % len(outline)]
                out.append((*p0, *p1))
    return out


LOGO_HEIGHT, TITLE_HEIGHT, LINE_HEIGHT = 0.58, 0.56, 0.17


def letters():
    with weight(LOGO_T, LOGO_C):
        logo, logo_width = write("NXTBIT", LOGO_HEIGHT, 0.15)
    blue, white = [q for q in logo if q[0] < 3], [q for q in logo if q[0] >= 3]
    title, title_width = write("RECOIL", TITLE_HEIGHT, 0.17)
    line, line_width = write("GAMES PRESENTS", LINE_HEIGHT, 0.42, space=0.95)
    lists = [edges(blue), edges(white), edges(title), edges(line)]
    flat = [q for part in lists for q in part]
    ends = []
    for part in lists:
        ends.append((ends[-1] if ends else 0) + len(part))

    text = ["// Made by art/intro/build_intro.py: change it there. The film's letters' outlines.",
            "#ifndef RECOIL_INTRO_LETTERS", "#define RECOIL_INTRO_LETTERS", ""]
    text += ["// Half the width of each line of letters.",
             "#define LOGO_HALF %.4f" % (logo_width / 2), "#define TITLE_HALF %.4f" % (title_width / 2), "#define LINE_HALF %.4f" % (line_width / 2), "",
             "// Outline edges (from x, y, to x, y): NXT, BIT, RECOIL, GAMES PRESENTS, one after another."]
    for name, end in zip(("NXT", "BIT", "TITLE", "LINE"), ends):
        text.append("#define EDGES_%s %d" % (name, end))
    text.append("static const float4 EDGES[%d] =" % len(flat))
    text.append("{")
    for q in flat:
        text.append("    float4(%.5f, %.5f, %.5f, %.5f)," % q)
    text[-1] = text[-1].rstrip(",")
    text += ["};", "", "#endif", ""]
    with open(os.path.join(RESOURCES, "Shaders", "StudioIntroLetters.hlsl"), "w", newline="\n") as f:
        f.write("\n".join(text))
    print("letters: %d edges, logo %.2f wide, title %.2f wide, line %.2f wide" % (len(flat), logo_width, title_width, line_width))


def times():
    """The moments, and the guns' cuts, for the shaders."""
    text = ["// Made by art/intro/build_intro.py: change it there. The moments of the start-up film, in seconds.",
            "#ifndef RECOIL_INTRO_TIMES", "#define RECOIL_INTRO_TIMES", ""]
    for name in ("RAKE", "SLAM", "LINE", "OUT", "DARK", "MAG", "BOLT", "ONE", "FIVE", "AIM", "HAMMER", "SHOT", "HOME", "FLY", "SWAP", "BENCH", "RACK", "END"):
        text.append("#define T_%s %.3f" % (name, globals()[name]))
    text += ["#define BURST %.3f" % BURST, "// One corner of the magazine in its two pictures, and its size in the second against the first.",
             "#define MAG_LOW float2(%.4f, %.4f)" % MAG_LOW, "#define MAG_HOME float2(%.4f, %.4f)" % MAG_HOME, "#define MAG_GROWS %.3f" % MAG_GROWS,
             "// The lip of its well: the near corner, and how steeply it falls to the right and to the left.",
             "#define WELL float4(%.4f, %.4f, %.3f, %.3f)" % WELL, "", "// The guns' cuts, three to each:",
             "//   when it starts, the picture (plus a half if it is turned round), when it fires (0: it does not), how many times",
             "//   where in the picture its muzzle is, and which way it points",
             "//   the flame's size, how close the camera is, how much closer in a second, its tilt; the middle is in CUT_AT",
             "#define CUTS %d" % len(CUTS)]
    rows, middles = [], []
    for name, start, fires, flame, close, closer, middle, tilt in CUTS:
        turned, name = name.startswith("-"), name.lstrip("-")
        rows.append("    float4(%.3f, %.1f, %.3f, %.1f)" % (start, PICTURES.index(name) + (0.5 if turned else 0.0), fires[0] if fires else 0, len(fires)))
        rows.append("    float4(%.4f, %.4f, %.3f, %.3f)" % MUZZLES[name])
        rows.append("    float4(%.2f, %.2f, %.3f, %.4f)" % (flame, close, closer, math.radians(tilt)))
        middles.append("    float4(%.2f, %.2f, 0.0, 0.0)" % middle)
    text += ["static const float4 CUT[%d] =" % len(rows), "{", ",\n".join(rows), "};", "static const float4 CUT_AT[%d] =" % len(middles), "{", ",\n".join(middles), "};", "", "#endif", ""]
    with open(os.path.join(RESOURCES, "Shaders", "StudioIntroTimes.hlsl"), "w", newline="\n") as f:
        f.write("\n".join(text))


def guns(folder):
    """
    render_guns.py's pictures in two sheets: three rows of two guns that fire, over two strips of the
    wall's; and three rows of two more, smaller, since they are seen for a moment each.
    """
    import numpy as np
    from PIL import Image
    def put(whole, name, x, y, w, h):
        import subprocess
        # (Read by ffmpeg, which keeps all 16 bits.)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(folder, name + ".png"), "-vf", "scale=%d:%d" % (w, h), "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"], check=True, capture_output=True).stdout
        whole[y:y + h, x:x + w] = np.frombuffer(raw, "<u2").reshape(h, w, 3) / 65535.0
    def save(whole, file):
        # Where there is no gun there is nothing, not a trace of noise.
        whole *= whole[..., 2:] > 0.002
        curve = np.where(whole <= 0.0031308, whole * 12.92, 1.055 * np.maximum(whole, 1e-9) ** (1 / 2.4) - 0.055)
        out = os.path.join(RESOURCES, "UI", file)
        Image.fromarray((curve * 255 + 0.5).astype(np.uint8)).save(out, quality=88, subsampling=0, optimize=True)
        print("%s: %.1f MB" % (file, os.path.getsize(out) / 1e6))
    if os.path.exists(os.path.join(folder, "row_top.png")):
        first = np.zeros((4096, 4096, 3))
        for k, name in enumerate(PICTURES[:6]):
            put(first, name, 2048 * (k % 2), 1152 * (k // 2), 2048, 1152)
        put(first, "row_top", 0, 3456, 4096, 320)
        put(first, "row_low", 0, 3776, 4096, 320)
        save(first, "IntroGuns.jpg")
    if os.path.exists(os.path.join(folder, PICTURES[6] + ".png")):
        second = np.zeros((2592, 3072, 3))
        for k, name in enumerate(PICTURES[6:]):
            put(second, name, 1536 * (k % 2), 864 * (k // 2), 1536, 864)
        save(second, "IntroGuns2.jpg")


if __name__ == "__main__":
    asked = sys.argv[1:]
    if asked[:1] == ["guns"]:
        guns(asked[1])
    elif asked[:1] == ["title"]:
        import preview
        preview.title()
    else:
        times()
        letters()
        if "letters" not in asked:
            import sound
            sound.build(os.path.join(RESOURCES, "Audio", "Intro.ogg"))
