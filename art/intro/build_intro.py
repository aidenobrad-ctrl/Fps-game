"""
The start-up film: NXTBIT GAMES PRESENTS, then RECOIL.

The film is drawn live by a shader (Resources/Shaders/StudioIntro.shader), so it is sharp on any
screen and there is no video file. This script holds what the picture and the sound share, the
moments things happen, and makes the two files that come from them:

  Resources/Shaders/StudioIntroLetters.hlsl   the moments, and every letter's outline
  Resources/Audio/Intro.ogg                   the sound, cut to the same moments

  python3 build_intro.py            both files
  python3 build_intro.py letters    only the letters
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESOURCES = os.path.join(HERE, "..", "..", "game", "Assets", "_Project", "Resources")

# ---------------------------------------------------------------------------- the moments, in seconds

RAKE = 0.70        # somebody walks in: a thin light goes along the edges of NXTBIT
SLAM = 3.20        # the breaker is thrown: the lamp comes on, and the name stands there
LINE = 4.00        # GAMES PRESENTS comes up under it
OUT = 5.75         # the lamp is cut
DARK = 6.15        # black, and very close to something made of steel
COCK = 7.05        # a round goes home
ONE = 8.10         # a shot lights R E C, for a moment
TWO = 9.20         # and another O I L; then only the empty case on the floor
SHOT = 10.95       # the last one comes out of the O, straight at you
HOME = 11.37       # RECOIL, thrown back by it, slams home again
FLY = 13.75        # the camera goes down the barrel of the O, into the menu
END = 15.00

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


# The O is the way into the menu: its hole's half-size and corner are given to the shader too.
O_WIDTH = 0.94
O_HOLE = (O_WIDTH / 2 - T, 0.5 - T * 0.95, C * 0.62)


def o():
    w = O_WIDTH
    hx, hy, k = O_HOLE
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
    o_at = next(q[2] for q in title if q[1] == "O")
    split = (max(px for q in blue for outline in q[3] for px, _ in outline) + min(px for q in white for outline in q[3] for px, _ in outline)) / 2

    text = ["// Made by art/intro/build_intro.py: change it there. The moments of the film, and its letters' outlines.",
            "#ifndef RECOIL_INTRO_LETTERS", "#define RECOIL_INTRO_LETTERS", ""]
    for name, value in (("RAKE", RAKE), ("SLAM", SLAM), ("LINE", LINE), ("OUT", OUT), ("DARK", DARK), ("COCK", COCK), ("ONE", ONE), ("TWO", TWO), ("SHOT", SHOT), ("HOME", HOME), ("FLY", FLY), ("END", END)):
        text.append("#define T_%s %.3f" % (name, value))
    text += ["", "// Half the width of each line of letters, where NXT ends and BIT begins, and the O of RECOIL.",
             "#define LOGO_HALF %.4f" % (logo_width / 2), "#define LOGO_SPLIT %.4f" % split, "#define TITLE_HALF %.4f" % (title_width / 2),
             "#define LINE_HALF %.4f" % (line_width / 2), "#define O_AT %.4f" % o_at,
             "#define O_HOLE float3(%.4f, %.4f, %.4f)" % tuple(v * TITLE_HEIGHT for v in O_HOLE), "",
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


if __name__ == "__main__":
    letters()
    if "letters" not in sys.argv[1:]:
        import sound
        sound.build(os.path.join(RESOURCES, "Audio", "Intro.ogg"))
