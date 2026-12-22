"""
Every way every weapon is held: where each hand starts from, for grips.py to settle on that
weapon's own surface. One function a hold, and a list for each weapon of the ones it needs:

  Grip, Ready     the right hand on the pistol grip, its finger on the trigger or straight
  Support         the left hand where it rests: under the handguard, round the right hand
  Support+...     the same with a vertical or an angled grip fitted
  Mag, Mag+Drum   a hand on the magazine (or the rocket, shell or rounds that are the magazine)
  Push            a flat hand sending the magazine home
  Bolt, Slide...  a hand on the part that works the action
  Round           one round between the fingers

  blender -b --python holds.py -- PART OF OUT.pkl [weapon ...]    solves a share of the weapons
  blender -b --python holds.py -- --pack IN.pkl ...               writes them all to the game's Handling.bytes
"""
import math, os, pickle, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import glove
import grips
from grips import ALL, ARM_L, ARM_R, FINGERS_AT, HEEL, PALM, Weapon, hold_frame, rotation, unit

# A hand with nothing in it: a little curled. And held flat.
LOOSE = {"Index": (3, 12, 20, 10), "Middle": (-3, 18, 26, 12), "Ring": (-9, 24, 30, 14), "Little": (-14, 28, 32, 16), "Thumb": (18, 4, 12, 14)}
FLAT = {"Index": (3, 2, 8, 4), "Middle": (-3, 2, 8, 4), "Ring": (-9, 3, 9, 4), "Little": (-14, 4, 10, 5), "Thumb": (6, -4, 4, 6)}
TUCKED = {"Ring": (-12, 58, 70, 40), "Little": (-17, 62, 72, 42)}


def box(centre, size, turn=None):
    """A box as a closed piece (vertices, triangles), for the grips the game fits itself."""
    v = np.array([[x, y, z] for x in (-.5, .5) for y in (-.5, .5) for z in (-.5, .5)]) * np.array(size)
    # Rounded off a little by more points, so that a nearest face always tells inside from out.
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    if turn is not None:
        v = v @ np.array(turn).T
    v = v + np.array(centre)
    return v, np.array([t for a, b, c, d in f for t in ((a, b, c), (a, c, d))])


def posed(w, name):
    """One of the weapon's solved hands as a piece for the next one to keep out of."""
    pose = w.poses[name]
    rig = w.sampler.rig
    v = rig.skin(rig.bones(glove.joints(pose["angles"])))
    v = v @ pose["wrist"][:3, :3].T + pose["wrist"][:3, 3]
    if pose["hand"] == "L":
        return v * np.array([-1.0, 1, 1]), rig.tris[:, ::-1]
    return v, rig.tris


def lower_part(w, name="Mag", share=0.55, body=True):
    """The middle and the direction (up into the weapon) of the part of a magazine that shows."""
    v, _ = w.piece(name)
    inward = w.points["Mag"][1]
    h = v @ inward
    if body and "" in w.objects:
        # Only what hangs clear of the weapon.
        solid = w.piece("")[0]
        reach = solid[(np.abs(solid[:, 0]) < 0.03) & (solid[:, 2] > v[:, 2].min()) & (solid[:, 2] < v[:, 2].max())] @ inward
        top = min(h.max(), max(reach.min() if len(reach) else h.max(), h.min() + 0.045))
    else:
        top = h.max()
    clear = v[h < h.min() + (top - h.min()) * 1.0]
    low = clear[clear @ inward < h.min() + (top - h.min()) * share]
    a, b = clear[clear @ inward > h.min() + (top - h.min()) * 0.6].mean(axis=0), clear[clear @ inward < h.min() + (top - h.min()) * 0.4].mean(axis=0)
    axis = unit(a - b) if np.linalg.norm(a - b) > 0.01 else inward
    c = low.mean(axis=0)
    size = low.max(axis=0) - low.min(axis=0)
    return c, axis, size


# ---------------------------------------------------------------------------- the right hand

def grip(w):
    return grips.pistol_grip(w)


def handle(w, name="Grip", hand="R"):
    """A blade's handle, or a tool's: a fist round it, the thumb's side towards the blade."""
    p, d = w.points["Grip"]
    return grips.round_handle(w, name, hand, p, (0, 0, 1), yaw=20, seeds=(-30, 0, 30), at=np.array([0.002, -0.0235, 0.080]), arm=np.array([0.1, -0.55, -0.6]),
                              thumb=(62, 10), weights={"Thumb": 0.6}, slack=(0.02, 0.012, 0.016))


# ---------------------------------------------------------------------------- the left hand where it rests

def support(w, part=""):
    return grips.under_support(w, part=part, extra=[posed(w, "Ready")])


def pistol_support(w):
    """The left hand wrapped round the right: its palm on the bare left side of the grip, its fingers over the right hand's."""
    p, up = w.points["Grip"]
    fwd = np.cross(np.array([1.0, 0, 0]), up)
    return w.solve("Support", "L", p + np.array([0.026, 0, 0]) + fwd * 0.004 - up * 0.012, up * 0.95 + fwd * 0.32, (-1.0, 0, 0.10), seeds=(-18, 0, 18), extra=[posed(w, "Grip")],
                   thumb=(24, 8), limit={"Thumb": (0, 0, 24, 26)}, slack=(0.016, 0.016, 0.016), palm=0.8, weights={"Thumb": 0.5, "Little": 0.5},
                   arm=np.array([0.45, -0.45, -0.77]))


def foregrip(w, name="Support", part="", extra=()):
    p, up = w.points["Foregrip"]
    return grips.round_handle(w, name, "L", p, up, yaw=48, part=part, extra=[posed(w, "Ready")] + list(extra), seeds=(-20, 0, 20), thumb=(56, 12), slack=(0.012, 0.014, 0.012))


def vertical(w):
    under = w.points["Under"][0]
    piece = box(under + np.array([0, -0.04, 0]), (0.028, 0.08, 0.03))
    return grips.round_handle(w, "Support+Vertical", "L", under + np.array([0, -0.044, 0]), (0, 1, 0), yaw=48, extra=[piece, posed(w, "Ready")], radius=0.015,
                              seeds=(-20, 0, 20), thumb=(56, 12), slack=(0.012, 0.012, 0.012))


def angled(w):
    under = w.points["Under"][0]
    piece = box(under + np.array([0, -0.016, 0.01]), (0.03, 0.03, 0.09), rotation((1, 0, 0), -22))
    return w.solve("Support+Angled", "L", under + np.array([0, -0.033, 0.012]), (0.72, 0.0, 0.69), (0.1, 0.995, 0), extra=[piece, posed(w, "Ready")], seeds=(-12, 12),
                   at=np.array([0.004, -0.0235, 0.086]), thumb=(4, 0), limit={"Thumb": (0, 0, 26, 30)}, palm=1.2, slack=(0.022, 0.012, 0.022))


# ---------------------------------------------------------------------------- magazines and what goes for them

def magazine(w, name="Mag", down=0.0, **more):
    """Round a box magazine from its left side, the fingers in front of it."""
    c, axis, size = lower_part(w)
    more.setdefault("seeds", (-35, 0, 35))
    return grips.round_handle(w, name, "L", c - axis * down, axis, yaw=30, part="Mag", radius=0.5 * size[0] + 0.002, extra=[posed(w, "Ready")],
                              thumb=(40, 12), slack=(0.014, 0.02, 0.014), **more)


def drum(w):
    well, inward = w.points["Mag"]
    # (As ViewModelBuilder fits it, along the weapon's own axes.)
    centre = well - inward * 0.045
    piece = box(centre, (0.085, 0.09, 0.075))
    return w.solve("Mag+Drum", "L", centre + np.array([0.030, -0.045, 0]), (0.35, 0.35, 0.87), (-0.42, 0.90, 0), part="Mag", only=("",), extra=[piece, posed(w, "Ready")], seeds=(-20, 15),
                   thumb=(20, 4), slack=(0.02, 0.012, 0.02), limit={"Thumb": (0, 0, 30, 30)})


def loose_magazine(w):
    """A pistol's magazine on its own way in: held by its lower end."""
    c, axis, size = lower_part(w, share=0.42, body=False)
    fwd = np.cross(np.array([1.0, 0, 0]), axis)
    return w.solve("Mag", "L", c + np.array([0.004, 0, 0]) - axis * 0.012 - fwd * 0.012, unit(axis * 0.75 + np.array([0.55, 0, 0])), unit(fwd * 0.62 + axis * 0.55 - np.array([0.50, 0, 0])), part="Mag",
                   only=("Mag",), seeds=(-25, 0, 25), at=np.array([0.0, -0.020, 0.094]), thumb=(34, 8), slack=(0.014, 0.012, 0.014), palm=0.5, weights={"Little": 0.35, "Ring": 0.6},
                   arm=np.array([0.40, -0.75, -0.50]))


def push(w, at_point=None, into=None, part="Mag", name="Push", only=("Mag",)):
    """The heel of a flat hand under it."""
    if at_point is None:
        v, _ = w.piece("Mag")
        inward = w.points["Mag"][1]
        h = v @ inward
        at_point, into = v[h < h.min() + 0.006].mean(axis=0), inward
    into = unit(into)
    across = unit(np.cross(into, (1.0, 0, 0))) if abs(into[0]) < 0.8 else np.array([0, 1.0, 0])
    if across[2] < 0:
        across = -across
    fixed = {f: FLAT[f] for f in glove.FINGERS}
    return w.solve(name, "L", at_point, unit(np.array([0.75, 0, 0]) + across * 0.66), into, part=part, only=only, at=np.array([0.004, -0.0235, 0.062]), open=fixed, fixed=tuple(glove.FINGERS), seeds=1,
                   palm=2.0, slack=(0.008, 0.02, 0.008), arm=np.array([0.40, -0.80, -0.45]))


def round_in_hand(w, name="Round", only=("Round",), hand="L", thumbward=(0.70, 0.0, 0.70), into=(0.0, 1.0, 0.0), centre=None, **more):
    """One round lying across the fingers, the thumb on it."""
    v = np.concatenate([w.piece(n)[0] for n in only])
    c = (v.min(axis=0) + v.max(axis=0)) / 2 if centre is None else np.array(centre, float)
    if hand == "L":
        c = c * np.array([-1.0, 1, 1])
    r = 0.5 * min(v[:, 0].max() - v[:, 0].min(), v[:, 1].max() - v[:, 1].min())
    more.setdefault("arm", np.array([0.40, -0.75, -0.50]) if hand == "L" else ARM_R)
    more.setdefault("weights", {"Ring": 0.3, "Little": 0.15})
    return w.solve(name, hand, c - unit(into) * r, thumbward, into, part=name if name in w.objects else "Mag", only=only, at=np.array([-0.006, -0.018, 0.108]), palm=0.10, thumb=(30, 6),
                   slack=(0.014, 0.010, 0.016), seeds=(-25, 0, 25), **more)


def rocket(w, z, radius, name="Mag", only=("Mag",), **more):
    """Under a rocket, carrying it."""
    return w.solve(name, "L", (0.0, -radius, z), (0.80, 0.0, 0.60), (0.12, 0.99, 0), part="Mag", only=only, seeds=(-15, 15), at=np.array([0.004, -0.0235, 0.082]), thumb=(6, 0),
                   limit={"Thumb": (0, 0, 40, 40)}, palm=1.3, slack=(0.02, 0.008, 0.03), arm=np.array([0.40, -0.75, -0.50]), **more)


# ---------------------------------------------------------------------------- working the action

def side_handle(w, piece, hand, name=None, only=None):
    """Two fingers hooked in front of a handle on the side of the receiver, to pull it back."""
    v, _ = w.piece(piece)
    side = 1.0 if hand == "R" else -1.0
    v = v[v[:, 0] * side > 0.004]
    out = np.abs(v[:, 0]).max()
    c = np.array([side * (out - 0.012), (v[:, 1].min() + v[:, 1].max()) / 2, v[:, 2].max()])
    if hand == "L":
        c = c * np.array([-1.0, 1, 1])
    away = {f: TUCKED[f] for f in TUCKED}
    arm = np.array([0.62, -0.42, -0.66]) if hand == "R" else np.array([0.60, -0.45, -0.66])
    return w.solve(name or piece, hand, c, (0.0, 0.94, 0.34), (-0.28, 0.10, -0.95), part=piece, at=np.array([-0.012, -0.014, 0.116]), open=away, fixed=("Ring", "Little"), free=("Thumb",),
                   seeds=(-30, 0, 30), palm=0.0, thumb=(16, 6), limit={"Thumb": (0, 0, 20, 20), "Index": (60, 80, 50), "Middle": (60, 80, 50)}, weights={"Index": 1.6, "Middle": 1.3},
                   slack=(0.010, 0.012, 0.012), arm=arm)


def over_top(w, piece, name, z=None, extra=(), knobs=False, **more):
    """A palm-down hand over the top of a slide, or on knobs either side: fingers down the far side, thumb down the near one."""
    v, _ = w.piece(piece)
    if z is None:
        z = v[:, 2].min() + 0.034
    solids = np.concatenate([w.piece(n)[0] for n in w.objects if n not in ("Mount", "Round", "Mag")])
    near = solids[np.abs(solids[:, 2] - z) < 0.03]
    top = near[:, 1].max()
    return w.solve(name, "L", (0.0, top, z), (0.0, 0.10, -1.0), (-0.16, -0.98, 0), part=piece, extra=[posed(w, "Ready")] + list(extra), at=np.array([0.0, -0.0225, 0.088]), seeds=(-22, 0, 22),
                   thumb=(44, 10), slack=(0.014, 0.012, 0.016), palm=0.8, weights={"Little": 0.5}, arm=np.array([0.62, -0.45, -0.60]), **more)


def bolt_knob(w):
    """The M24's bolt: its knob in the hooked fingers and the palm, from the right."""
    v, _ = w.piece("Bolt")
    knob = v[v[:, 0] > v[:, 0].max() - 0.016].mean(axis=0)
    return w.solve("Bolt", "R", knob + np.array([0.008, 0.002, -0.002]), (0.10, 0.80, 0.55), (-0.80, 0.15, 0.40), part="Bolt", at=np.array([-0.008, -0.020, 0.100]), seeds=(-30, 0, 30), palm=0.35,
                   thumb=(46, 10), slack=(0.014, 0.012, 0.014), weights={"Ring": 0.4, "Little": 0.2}, arm=np.array([0.50, -0.50, -0.70]))


def slap(w, point, name="Slap"):
    """A flat hand against the left of the receiver, on the bolt catch."""
    fixed = {f: FLAT[f] for f in glove.FINGERS}
    p = np.array(point, float) * np.array([-1.0, 1, 1])
    return w.solve(name, "L", p, (0.0, 0.90, 0.42), (-1.0, 0, 0.06), at=np.array([-0.010, -0.020, 0.088]), open=fixed, fixed=tuple(glove.FINGERS), palm=1.4, slack=(0.02, 0.006, 0.02), seeds=(-15, 15),
                   arm=np.array([0.55, -0.50, -0.66]))


def cover(w):
    """The PKM's top cover, by its back end."""
    v, _ = w.piece("Cover")
    back = v[v[:, 2] < v[:, 2].min() + 0.03]
    top = np.array([0.0, back[:, 1].max(), back[:, 2].min() + 0.016])
    return w.solve("Cover", "L", top, (-0.30, 0.10, -0.95), (-0.20, -0.95, 0.2), part="Cover", at=np.array([-0.004, -0.018, 0.106]), seeds=(-25, 0, 25), extra=[posed(w, "Ready")], palm=0.25,
                   thumb=(40, 10), weights={"Ring": 0.5, "Little": 0.3}, slack=(0.012, 0.012, 0.014), arm=np.array([0.60, -0.45, -0.62]))


def belt(w):
    """The PKM's belt, pinched where it goes into the feed."""
    v, _ = w.piece("Belt")
    top = v[v[:, 1] > v[:, 1].max() - 0.012]
    c = np.array([-(top[:, 0].max() - 0.016), top[:, 1].max(), top[:, 2].mean()])
    return w.solve("Belt", "L", c, (-0.35, 0.10, -0.93), (-0.10, -0.97, 0.2), part="Belt", only=("", "Belt"), at=np.array([-0.006, -0.018, 0.112]), seeds=(-25, 0, 25), palm=0.15,
                   thumb=(40, 10), weights={"Ring": 0.4, "Little": 0.2}, slack=(0.014, 0.012, 0.014), arm=np.array([0.60, -0.45, -0.62]))


def ammo_box(w):
    """The PKM's box, carried from underneath."""
    v, _ = w.piece("Mag")
    lo, hi = v.min(axis=0), v.max(axis=0)
    return w.solve("Mag", "L", ((lo[0] + hi[0]) / -2 + 0.012, lo[1], (lo[2] + hi[2]) / 2), (0.45, 0.12, 0.88), (-0.28, 0.96, 0), part="Mag", extra=[posed(w, "Ready")], seeds=(-15, 15), thumb=(20, 4),
                   limit={"Thumb": (0, 0, 30, 30)}, slack=(0.02, 0.010, 0.02), arm=np.array([0.45, -0.70, -0.55]))


# ---------------------------------------------------------------------------- weapon by weapon

RIFLE_GRIPS = [vertical, angled]
HOLDS = {
    "ar_ak47": [grip, support, *RIFLE_GRIPS, magazine, drum, lambda w: side_handle(w, "Bolt", "R")],
    "ar_m4a1": [grip, support, *RIFLE_GRIPS, magazine, drum, lambda w: slap(w, (-0.017, -0.012, 0.030))],
    "smg_mp5": [grip, support, *RIFLE_GRIPS, magazine, drum, lambda w: side_handle(w, "Charge", "L")],
    "smg_p90": [grip, support, lambda w: over_top(w, "Mag", "Mag", z=-0.172), lambda w: side_handle(w, "Charge", "L")],
    "lmg_pkm": [grip, support, ammo_box, belt, cover, lambda w: side_handle(w, "Bolt", "R")],
    "mr_svd": [grip, support, magazine, lambda w: side_handle(w, "Bolt", "R")],
    "sg_aa12": [grip, support, magazine, drum, lambda w: side_handle(w, "Bolt", "R")],
    "sg_m870": [grip, lambda w: support(w, "Pump"), round_in_hand],
    "sg_sawed_off": [grip, lambda w: support(w, "Barrels"), lambda w: round_in_hand(w, "Mag", ("Mag",))],
    "sr_m24": [grip, support, bolt_knob, lambda w: round_in_hand(w, "Round", ("Round",), "R", thumbward=(-0.55, 0.45, 0.70), into=(-0.45, -0.85, 0.0))],
    "sr_m107": [grip, support, magazine, lambda w: side_handle(w, "Bolt", "R")],
    "pistol_357": [grip, pistol_support, lambda w: round_in_hand(w, "Mag", ("Mag",))],
    "rl_rpg7": [grip, foregrip, lambda w: rocket(w, 0.50, 0.040)],
    "rl_m202": [grip, foregrip, lambda w: rocket(w, 0.34, 0.047), lambda w: push(w, (0.0, 0.0, w.piece("Mag")[0][:, 2].max()), (0, 0, -1.0))],
    "gl_m32": [grip, foregrip, round_in_hand],
    "pistol_skorpion": [grip, pistol_support, magazine, lambda w: over_top(w, "Bolt", "Slide", z=0.030)],
}
for _p in ("pistol_m17", "pistol_m1911", "pistol_deagle", "pistol_93r"):
    HOLDS[_p] = [grip, pistol_support, loose_magazine, push, lambda w: over_top(w, "Slide", "Slide")]


def holds_of(weapon_id):
    return [handle] if weapon_id.startswith("melee_") else HOLDS[weapon_id]


def solve_all(sampler, weapons, only=None):
    """{weapon id: {pose name: pose}} for these guns (firearms.py) and blades (blades.py)."""
    out = {}
    for gun in weapons:
        began = time.time()
        gun.made = gun.objects()
        w = Weapon(gun, sampler)
        for step in holds_of(gun.id):
            step(w)
        out[gun.id] = w.poses
        print("== %s: %d holds, %.0f s" % (gun.id, len(w.poses), time.time() - began), flush=True)
    return out


# ---------------------------------------------------------------------------- with no weapon

def framed(along, back, centre, at):
    """A wrist from which the hand points along, its back to back, with the point at (in the hand) at centre."""
    z = grips.unit(np.array(along, float))
    y = np.array(back, float)
    y = grips.unit(y - z * (y @ z))
    m = np.eye(4)
    m[:3, :3] = np.stack([np.cross(y, z), y, z], axis=1)
    m[:3, 3] = np.array(centre, float) - m[:3, :3] @ np.array(at, float)
    return m


def fists():
    """Two fists up in front of you, the left a little further on and higher: over the root of ViewModelBuilder's bare hands."""
    middle = (0.0, -0.030, 0.085)
    return {
        "Grip": dict(hand="R", part="", angles=FIST, wrist=framed((-0.20, 0.62, 0.76), (0.72, 0.52, -0.25), (0.11, -0.02, 0.03), middle)),
        # (In the mirror, as every left hand is: +x is the player's left.)
        "Support": dict(hand="L", part="", angles=FIST, wrist=framed((-0.16, 0.66, 0.73), (0.74, 0.50, -0.25), (0.13, 0.01, 0.07), middle)),
    }


class Thrown:
    """The shape of what is thrown, near enough to close a hand on: a grenade's body, upright where HeldThrowable puts it in the grip's frame."""
    id = "thrown"
    points = {"Grip": ((-0.012, 0.015, 0.008), (0.0, 1.0, 0.0))}

    def __init__(self):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20, radius=1.0, location=(0, 0, 0))
        obj = bpy.context.object
        obj.name = self.id
        x, y, z = self.points["Grip"][0]
        for v in obj.data.vertices:
            v.co = (x + v.co.x * 0.0315, y + v.co.y * 0.036, z + v.co.z * 0.0315)
        self.made = [obj]


def thrown(sampler):
    w = Weapon(Thrown(), sampler)
    centre, axis = w.points["Grip"]
    grips.round_handle(w, "Grip", "R", centre, axis, yaw=50, radius=0.0315, seeds=(-25, 0, 25), at=np.array([0.0, -0.020, 0.090]), thumb=(40, 10), weights={"Little": 0.4}, slack=(0.02, 0.012, 0.016))
    return w.poses


# ---------------------------------------------------------------------------- for the game

FIST = {"Index": (3, 60, 70, 40), "Middle": (-3, 75, 85, 50), "Ring": (-9, 78, 88, 52), "Little": (-14, 80, 88, 52), "Thumb": (50, 10, 30, 40)}
OUT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../game/Assets/_Project/Resources/Models/Handling.bytes"))


def pack(poses, path=OUT):
    """
    {weapon id: {name: pose}} as Client/Weapons/HandHolds.cs reads it (RCH2), with the empty hands'
    under "". A left hand, solved in the mirror, is turned back round: x and the turns about y and z
    change sign.
    """
    import struct
    from mathutils import Matrix

    def name(text):
        data = text.encode("utf-8")
        return struct.pack("<B", len(data)) + data

    def quaternion(m, left):
        q = Matrix(np.array(m)[:3, :3].tolist()).to_quaternion()
        q.normalize()
        return (q.x, -q.y, -q.z, q.w) if left else (q.x, q.y, q.z, q.w)

    empty = {}
    for which, angles in (("Loose", LOOSE), ("Fist", FIST)):
        for hand in "RL":
            empty[which + (" L" if hand == "L" else "")] = dict(hand=hand, part="", wrist=np.eye(4), angles=angles)
    every = {"": empty, "melee_fists": fists(), **poses}
    joints = grips.JOINTS
    out = bytearray(b"RCH2" + struct.pack("<B", len(joints)) + b"".join(name(j) for j in joints) + struct.pack("<H", len(every)))
    for weapon, holds in every.items():
        out += name(weapon) + struct.pack("<B", len(holds))
        for hold, pose in holds.items():
            left = pose["hand"] == "L"
            m = np.array(pose["wrist"])
            out += name(hold) + struct.pack("<B", left) + name(pose["part"])
            out += struct.pack("<3f", -m[0, 3] if left else m[0, 3], m[1, 3], m[2, 3]) + struct.pack("<4f", *quaternion(m, left))
            turned = glove.joints(pose["angles"])
            for joint in joints:
                q = quaternion(turned[joint], left) if joint in turned else (0, 0, 0, 1)
                out += struct.pack("<4h", *[int(round(x * 32767)) for x in q])
    with open(path, "wb") as f:
        f.write(out)
    print("wrote %s: %d weapons, %d holds, %d KB" % (path, len(poses), sum(len(h) for h in every.values()), len(out) // 1024))


def read(path=OUT):
    """
    The game's Handling.bytes back again: {weapon id: {name: dict(left, part, wrist, joints)}}, the
    wrist a 4x4 in the weapon's frame and joints {bone: 3x3}, a left hand's as a left hand's.
    """
    import struct
    from mathutils import Quaternion
    with open(path, "rb") as f:
        data = f.read()
    at = 4

    def take(form):
        nonlocal at
        values = struct.unpack_from("<" + form, data, at)
        at += struct.calcsize("<" + form)
        return values

    def name():
        nonlocal at
        n, = take("B")
        text = data[at:at + n].decode("utf-8")
        at += n
        return text

    def matrix(q):
        return np.array(Quaternion((q[3], q[0], q[1], q[2])).to_matrix())

    assert data[:4] == b"RCH2"
    bones = [name() for _ in range(take("B")[0])]
    out = {}
    for _ in range(take("H")[0]):
        weapon = out.setdefault(name(), {})
        for _ in range(take("B")[0]):
            title, left, part = name(), take("B")[0] == 1, name()
            wrist = np.eye(4)
            wrist[:3, 3] = take("3f")
            wrist[:3, :3] = matrix(take("4f"))
            weapon[title] = dict(left=left, part=part, wrist=wrist, joints={b: matrix(np.array(take("4h")) / 32767.0) for b in bones})
    return out


class Closed:
    """The glove closed round weapons, as objects to draw with a soldier."""

    def __init__(self, zones):
        # (Laid out as the game's is, so that its pictures fit.)
        self.source = glove.finish(glove.build(zones), zones, None, bake=False)
        self.source.data["maps"] = "Hands"
        self.source.hide_render = True
        self.rig = glove.Rig(self.source)
        self.all = read()

    def on(self, weapon):
        """{"R": (object, its wrist in the weapon's frame), "L": ...} for the hands at rest on it."""
        out = {}
        for side, title in (("R", "Grip"), ("L", "Support")):
            hold = self.all.get(weapon, {}).get(title)
            if hold is None:
                continue
            flip = grips.MIRROR if hold["left"] else np.eye(3)
            verts = self.rig.skin(self.rig.bones({b: flip @ m @ flip for b, m in hold["joints"].items()})) @ flip
            mesh = self.source.data.copy()
            mesh.vertices.foreach_set("co", verts.ravel())
            if hold["left"]:
                mesh.flip_normals()
            # (No materials of its own: whoever draws it gives it the wearer's.)
            zones = np.empty(len(mesh.polygons), np.int32)
            mesh.polygons.foreach_get("material_index", zones)
            mesh.materials.clear()
            mesh.polygons.foreach_set("material_index", zones)
            mesh.update()
            obj = bpy.data.objects.new("Hand%s.%s" % (side, weapon), mesh)
            bpy.context.scene.collection.objects.link(obj)
            obj["pivot"] = [0, 0, 0]
            obj.hide_render = True
            out[side] = (obj, hold["wrist"])
        return out

    def bones(self, weapon, title):
        """Every bone of the hand in one hold, over its wrist, ready to move the hand's own points at rest (what a skinned mesh needs)."""
        hold = self.all[weapon][title]
        flip = grips.MIRROR if hold["left"] else np.eye(3)
        out = []
        for bone, m in zip(glove.BONES, self.rig.bones({b: flip @ m @ flip for b, m in hold["joints"].items()})):
            m = m.copy()
            m[:3, 3] -= m[:3, :3] @ self.rig.pivot[bone]
            m[:3, :3], m[:3, 3] = flip @ m[:3, :3] @ flip, flip @ m[:3, 3]
            out.append(hold["wrist"] @ m)
        return np.array(out)


if __name__ == "__main__":
    if "--pack" in sys.argv:
        solved = {}
        for path in sys.argv[sys.argv.index("--pack") + 1:]:
            with open(path, "rb") as f:
                solved.update(pickle.load(f))
        pack(solved)
        sys.exit()
    import recoil_models as R
    import blades
    import firearms
    bpy.ops.wm.read_factory_settings(use_empty=True)
    args = sys.argv[sys.argv.index("--") + 1:]
    part, of, path, wanted = int(args[0]), int(args[1]), args[2], args[3:]
    hand = glove.build(R.ZONES)
    sampler = grips.Sampler(glove.Rig(hand))
    every = [firearms.make(i) for i in firearms.ids() if not wanted or i in wanted] + [b for b in blades.all_blades(R.Part) if not wanted or b.id in wanted]
    # The longest first, shared out in turn.
    every.sort(key=lambda g: -len(holds_of(g.id)))
    solved = solve_all(sampler, every[part::of])
    if (part == 0 and not wanted) or Thrown.id in wanted:
        solved[Thrown.id] = thrown(sampler)
    with open(path, "wb") as f:
        pickle.dump(solved, f)
