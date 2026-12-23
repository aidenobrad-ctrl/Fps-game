"""
What happens in each of the trailer's battlefield shots.

    blender -b --python shots.py -- FILES OUT SHOT [FROM TO [WIDExHIGH [SAMPLES [THREADS [PART OF]]]]]

FILES holds maps/, fx/ and ph/ (README.md says how they are made). Frames are thirtieths of a second.
Nobody is seen shot: rounds strike walls, crates and the ground.
"""
import math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import battle
from battle import FPS, Hands, Soldier, World, smooth, clamp, render
import numpy as np

mix = lambda a, b, t: tuple(x + (y - x) * t for x, y in zip(a, b))
ease = lambda a, b, t: smooth(a, b, t)
ACROSS = ((.10, .16, .30), (24, -38, 8))             # a long gun carried across the chest
BLADE = ((.27, .10, .28), (-40, 55, 0))                # a sword carried out to the side: clear of the body, and never across the face
SEAT = (.06, .05, .10)                               # aimed: its butt against the front of the shoulder, not in the armor


def path(*points):
    """A smooth way through (when, place)."""
    def at(t):
        n = len(points)
        k = max(0, min(n - 2, sum(p[0] <= t for p in points) - 1))
        a, b = points[k], points[k + 1]
        s = clamp((t - a[0]) / (b[0] - a[0]))
        out = []
        for d in range(len(a[1])):
            m0 = (b[1][d] - points[k - 1][1][d]) / (b[0] - points[k - 1][0]) if k else (b[1][d] - a[1][d]) / (b[0] - a[0])
            m1 = (points[k + 2][1][d] - a[1][d]) / (points[k + 2][0] - a[0]) if k + 2 < n else (b[1][d] - a[1][d]) / (b[0] - a[0])
            h = b[0] - a[0]
            out.append((2 * s ** 3 - 3 * s * s + 1) * a[1][d] + (s ** 3 - 2 * s * s + s) * h * m0 + (-2 * s ** 3 + 3 * s * s) * b[1][d] + (s ** 3 - s * s) * h * m1)
        return tuple(out)
    return at


def run_line(a, b, pace, gait="run", phase=0.0, start=0.0, **more):
    """A soldier running from a towards b."""
    a, b = np.array(a, float), np.array(b, float)
    way = b - a
    yaw = math.degrees(math.atan2(way[0], way[2]))
    way = way / np.linalg.norm(way)
    stride = battle.GAITS[gait]["stride"]
    def how(s):
        def at(t):
            gone = start + pace * t
            return tuple(a + way * gone), yaw, s.pose(gait, gone / stride + phase, **{k: (v(t) if callable(v) else v) for k, v in more.items()})
        return at
    return how


def stand(at, yaw, **more):
    def how(s):
        def when(t):
            return (at(t) if callable(at) else at), (yaw(t) if callable(yaw) else yaw), s.pose(**{k: (v(t) if callable(v) else v) for k, v in more.items()})
        return when
    return how


def then(one, other, start, stop):
    """One way of moving, and from start to stop over into another."""
    def at(t):
        if t <= start: return one(t)
        much = smooth(start, stop, t)
        (p, yaw, a), (q, other_yaw, b) = one(start + (stop - start) * .5 * (1 - (1 - min(1, (t - start) / (stop - start))) ** 2)), other(t)
        bones = {}
        for n in a:
            pivot = np.array(battle.R.PIVOT[n]) if n in battle.R.PIVOT else np.zeros(3)
            ends = [(battle.Matrix(m[:3, :3].tolist()).to_quaternion(), m[:3, :3] @ pivot + m[:3, 3]) for m in (np.array(a[n]), np.array(b[n]))]
            m = np.eye(4)
            m[:3, :3] = np.array(ends[0][0].slerp(ends[1][0], much).to_matrix())
            m[:3, 3] = ends[0][1] * (1 - much) + ends[1][1] * much - m[:3, :3] @ pivot
            bones[n] = m
        return tuple(np.array(p) * (1 - much) + np.array(q) * much), yaw + (other_yaw - yaw) * much, bones
    return at


def kicks(frames, much=.028, fall=3.0):
    """How far the gun is kicked back, t seconds in, by shots on these frames."""
    return lambda t: sum(much * math.exp(-(t * FPS - k) / fall) for k in frames if t * FPS >= k - .01)


def bursts(first, last, every, on=(3, 6), off=(5, 14), seed=1):
    """Frames to fire on: a few rounds, a rest, a few more."""
    rng, f, out = random.Random(seed), first, []
    while f < last:
        for _ in range(rng.randint(*on)):
            if f < last: out.append(f)
            f += every
        f += rng.randint(*off)
    return out


def struck(w, start, towards, level):
    """Where a round from start going towards a place really meets the level."""
    a, d = battle.Vector(battle.B(start)), battle.Vector(battle.B(towards)) - battle.Vector(battle.B(start))
    d.normalize()
    graph = battle.bpy.context.evaluated_depsgraph_get()
    for _ in range(40):
        hit, p, _, _, ob, _ = w.scene.ray_cast(graph, a, d)
        if not hit: return towards
        if ob.name.startswith(level): return (p.x, p.z, p.y)
        a = p + d * .02
    return towards


# ---------------------------------------------------------------------------- the shots

def over(files):
    """Out of the O of RECOIL: over the wall and down into Saltworks, with the fight going on."""
    w = World(files, sun=(72, 15), wet=.60)
    w.level("saltworks"); w.outside(seed=8, gap=(72, 13), near=58)
    first, last = 0, 156
    end = last + 2
    guns = ["ar_m4a1", "ar_ak47", "smg_mp5", "lmg_pkm", "sg_m870", "mr_svd", "smg_p90"]
    lanes = [((-10.5, 0, 1.5), (9, 0, -1.3), 0.0), ((-12.6, 0, 1.3), (9, 0, -1.6), .4), ((-14.6, 0, 1.0), (9, 0, -.9), .75),
             ((-10, 0, 6.5), (9, 0, 6.3), .2), ((-13, 0, 6.7), (9, 0, 6.4), .66), ((-7.5, 0, -6.5), (12, 0, -6.4), .5), ((-10.2, 0, -6.6), (12, 0, -6.4), .1)]
    for k, (a, b, ph) in enumerate(lanes):
        s = Soldier(w, ("olive", "olive2")[k % 2], guns[k], (2, 1, 3, 1, 2, 1, 2)[k], ("Helmet",), (None, "AssaultPack", None, "RadioPack", None, "Rucksack", None)[k], far=True)
        fire = bursts(8 + k * 7, end, 3, seed=k + 3) if k in (0, 3, 5) else []          # (only the first of each file, or they would fire through their own)
        aim = dict(kick=kicks(fire), blade=16, seat=(.06, .05, .16)) if fire else dict(carry=ACROSS)
        s.play(first, last, run_line(a, b, 3.5, "jog", ph, pitch=2, **aim)(s))
        if fire: s.shoot(fire, .6, 90, 10, 2, cases=False, dark=(138, 144))
    foes = [((8.75, 0, 3.6), 262, "ar_ak47"), ((13.5, 0, -7.4), 268, "smg_mp5"), ((4.5, 1.2, -16.6), 305, "ar_ak47"), ((19, 0, 7.5), 266, "lmg_pkm"), ((10.6, 0, 12.2), 240, "ar_ak47")]
    for k, (at, yaw, gun) in enumerate(foes):
        s = Soldier(w, ("sand", "night")[k % 2], gun, 1 + k % 2, ("Helmet",), None, far=True, red=True)
        fire = bursts(3 + k * 5, end, 3, (4, 7), (6, 16), seed=k + 20)
        s.play(first, last, stand(at, yaw, stance="crouch", pitch=1, kick=kicks(fire), seat=(.06, .05, .13))(s))
        s.shoot(fire, .6, 90, 9, 2, cases=False)
    # Rounds striking all over the yard.
    rng = random.Random(7)
    for k in range(26):
        at = rng.choice([(rng.uniform(-6, 7), .02, rng.uniform(-7, 7)), (-5 + rng.uniform(-.1, .1), rng.uniform(.2, .5), rng.uniform(-4, 0))])
        how = (rng.uniform(-.4, .4), 1, 0), rng.randint(20, end - 8), rng.uniform(.5, 1.0), 3
        if k not in (7, 25): w.impact(at, *how)          # (those two would throw sparks before somebody, as if hit)
    # Fires, and the smoke of worse ones beyond the walls.
    w.fire((14.8, 0, -12.6), 3.0, 0, 700); w.column((15.0, .6, -12.4), 27, 10)
    w.fire((-1.2, 0, 13.4), 1.9, 31, 350)
    w.column((44, 0, 24), 62, 60, True, much=.95); w.column((66, 0, -20), 88, 25); w.column((30, 0, 52), 70, 95, True)
    w.fire((22.2, 0, 12.4), 2.6, 17, 500)
    # One big one behind the shed, where nobody is, and one beyond the wall.
    here = (20.0, 0, -1.6)
    w.blast(here, 27.0, 92, .95, 30000)
    for k in range(30):
        a, r = rng.uniform(0, 6.28), rng.uniform(2, 8)
        rock = w.prop("moon_rock_0%d" % rng.choice((1, 3, 5, 7)), here[:1] + (.4,) + here[2:], 0, rng.uniform(.08, .26))
        w.thrown(rock, here[:1] + (.4,) + here[2:], (math.cos(a) * r - 2, rng.uniform(8, 15), math.sin(a) * r), 92, last=last + 4)
    w.blast((47, 0, 3), 34, 30, .8, 90000, name="blast", flip=True)
    for k in range(5):
        w.drift((-8 + k * 7, 1.4 + (k % 2) * .8, (-9, 9, -3, 11, -10)[k]), 9 + k, (.7, .05, .1), k, .34, .42, flip=k % 2 > 0)
    w.rubble((0, 0, -9), 9, 24, 3); w.rubble((3, 0, 9), 7, 16, 5); w.rubble((8, 0, 0), 6, 12, 9)
    w.prop("Barrel_01", (-3.6, 0, 3.4), 20); w.prop("barrel_03", (-3.1, .29, 2.8), 60, 1, (90, 0)); w.prop("old_tyre", (3.4, 0, -2.6), 10); w.prop("Barrel_01", (9.4, 0, -4.4), 100)
    eye = path((0, (-41, 15.5, -7.5)), (1.2, (-31, 12.2, -7.0)), (2.6, (-17.5, 7.6, -3.2)), (3.45, (-9.6, 4.6, -1.0)), (4.2, (-4.0, 2.2, .4)), (5.3, (.8, 1.35, .9)))
    to = path((0, (4, 0, 1)), (1.6, (6, .4, 0)), (3.4, (9, 1.0, -.4)), (5.3, (16, 1.75, -.6)))
    w.film(lambda t: (eye(t), to(t), 5 * math.sin(clamp(t / 4.6) * math.pi) * -1, 62), first, last, .35, 3, jolts=((92 / 30 + .05, 1.3), (31 / 30, .35)))
    return w, first, last


def gunner(files):
    """A machine gunner behind a low wall, close."""
    w = World(files, sun=(28, 27), wet=.55)
    w.level("kiln"); w.outside(seed=4, gap=(28, 14))
    first, last = 0, 60
    fire = [f for f in range(5, 62, 3) if f not in (29, 32, 35)]
    s = Soldier(w, "olive2", "lmg_pkm", 3, ("Helmet",), None)
    s.play(first, last, stand((3.55, 0, 3.55), lambda t: 183 + 5 * math.sin(t * 1.8), drop=.035, pitch=-3, seat=(.06, .05, .12), kick=kicks(fire, .020, 2.2), lean=5)(s))
    s.shoot(fire, .55, 70, 42, 2)
    m = Soldier(w, "olive", "ar_m4a1", 2, ("Helmet",), None, far=True)
    f2 = bursts(14, 60, 3, seed=5)
    m.play(first, last, stand((-3.0, 0, 3.5), 176, drop=.05, pitch=-2.5, kick=kicks(f2), lean=4)(m))
    m.shoot(f2, .55, 80, 42, 2, cases=False)
    rng = random.Random(3)
    for k in range(9):
        w.impact((rng.uniform(2.2, 4.9), rng.uniform(.35, 1.0), 2.24), (0, .3, -1), rng.randint(2, 56), .34, 6, (1.0, .72, .55))
    w.fire((8.5, 0, 9.5), 2.4, 5, 600); w.column((8.6, .6, 9.6), 24, 30, True)
    w.drift((0, 1.2, 8), 9, (.8, 0, 0), 1, .40, .5); w.drift((6, .9, 5.6), 5, (.6, .05, 0), 3, .30, .5)
    w.rubble((3.4, 0, 1.4), 2.2, 26, 4, (.03, .10))
    w.film(lambda t: (mix((1.72, 1.22, 1.15), (2.2, 1.27, .92), t / 2), mix((3.42, 1.38, 3.3), (3.55, 1.40, 3.3), t / 2), -2, 48), first, last, .55, 5, jolts=tuple((f / 30, .16) for f in fire), focus=(2.5, 2.8))
    return w, first, last


def sniper(files):
    """One shot, slowed down."""
    w = World(files, sun=(62, 20), wet=.55)
    w.level("saltworks"); w.outside(seed=8, gap=(62, 12))
    first, last = 0, 54
    shot = 17
    s = Soldier(w, "night", "sr_m107", 2, ("Helmet",), None)
    kick = lambda t: 0 if t * 30 < shot else .085 * (1 - math.exp(-(t * 30 - shot) / 1.6)) * math.exp(-max(0, t * 30 - shot) / 16)
    s.play(first, last, stand((-1.6, 1.2, 17.2), 236, stance="crouch", pitch=3.5, kick=kick, lean=lambda t: -kick(t) * 22, seat=(.05, .07, .15))(s))
    s.shoot([shot], .50, 60, cases=False, seen=2)
    g = s.gun_at(shot)
    muzzle = (g @ np.array([0, 0, 1.0, 1]))[:3]; way = g[:3, 2]
    w.tracer(tuple(muzzle), tuple(muzzle + way * 40), shot, 46, 1.1, .010, 90)
    right = g[:3, 0]
    for k in range(7):
        side = right * (1 if k % 2 else -1)
        w.puff(tuple(muzzle + way * (.15 + .22 * k) + side * (.10 + .05 * k)), .55 + .22 * k, shot + 1 + k // 2, 34, (1, .95, .9), .42, .16, dark=.7)
    # The case, slowly.
    import mathutils
    port = battle.B((g @ np.array([.03, .02, .05, 1]))[:3])
    w.fire((-13, 0, 8.4), 2.6, 9, 500); w.column((-30, 0, 24), 50, 20); w.column((-34, 0, -8), 60, 70, True)
    w.drift((-6, 2.2, 14), 8, (.25, .02, 0), 0, .4, .5); w.drift((3, 2.4, 19.2), 5, (-.2, .03, 0), 4, .35, .6)
    a = muzzle + np.array([-.80, .05, -.10]); b = muzzle + np.array([-.86, .10, -.34])
    w.film(lambda t: (mix(a, b, t / 1.8), mix(s.gun_at(0)[:3, 3] + (.0, .06, 0), s.gun_at(0)[:3, 3] + (0, .1, 0), t / 1.8), 3, 52), first, last, .25, 6, jolts=((shot / 30 + .03, 1.0),),
           focus=(lambda t: .80 + 1.20 * smooth(.05, .5, t), 4.0))
    return w, first, last


def heavy(files):
    """Every layer of armor on, out of the smoke."""
    w = World(files, sun=(96, 25), wet=.68)
    w.level("relay_yard"); w.outside(seed=12, gap=(96, 15))
    first, last = 0, 62
    s = Soldier(w, "night", "sg_aa12", 3, ("Helmet",), None)
    walk = run_line((12.4, 0, -9.0), (3, 0, -9.1), 1.45, "walk", .1, pitch=2, carry=((.10, .13, .30), (22, -34, 8)), twist=2)
    s.play(first, last, walk(s))
    w.fire((14.6, 0, -11.4), 3.4, 12, 1100); w.fire((13.8, 0, -6.6), 2.0, 40, 500); w.column((14.8, .7, -11.4), 26, 45)
    # Smoke that comes on behind, never through anybody; and a little close to the camera.
    for k in range(6):
        w.drift((14.0 + k * .35, .9 + .35 * (k % 3), -9.6 + 1.5 * ((k * 2) % 3 - .7)), 4.2 + .8 * (k % 3), (-1.25, .06, .12 * (-1) ** k), k % 5, .50, .50, flip=k % 2 > 0, grow=.15)
    w.drift((8.9, .5, -9.6), 1.6, (.1, .04, .35), 2, .30, .5); w.drift((8.8, .9, -7.7), 1.5, (.1, .05, -.25), 4, .28, .5)
    rng = random.Random(8)
    for k in range(60):         # embers
        a = (rng.uniform(8, 14), rng.uniform(.1, 2.2), rng.uniform(-11, -7))
        w.tracer(a, (a[0] - rng.uniform(.8, 2.2), a[1] + rng.uniform(.6, 1.6), a[2] + rng.uniform(-.5, .5)), rng.randint(-20, 50), 1.2, .012, .0028, 16, (1.0, .32, .06))
    w.rubble((8.5, 0, -9), 3.2, 40, 6, (.03, .13))
    w.film(lambda t: (mix((8.35, .42, -8.45), (7.75, .50, -8.35), t / 2), (12.4 - 1.45 * t, 1.22 + .05 * t, -9.0), -3, 47), first, last, .4, 8, focus=(lambda t: 4.0 - .85 * t, 2.4))
    return w, first, last


def squad(files):
    """Four of them running at the camera out of the smoke, the sun behind them."""
    w = World(files, sun=(84, 17), wet=.62)
    w.level("crossroads", without=((12.3, 13.7, -2.2, 2.2),))         # (the barrier there would be in their way)
    w.outside(seed=3, gap=(84, 16))
    first, last = 0, 84
    who = [("olive", "ar_m4a1", 2, ("Helmet",), "AssaultPack", (0, 0, -.2), 0.0), ("olive2", "lmg_pkm", 3, ("Helmet",), None, (-1.5, 0, 1.6), .37),
           ("olive", "sg_m870", 1, ("Helmet",), "RadioPack", (-1.9, 0, -1.7), .62), ("olive2", "smg_mp5", 1, ("Cap", "Headset"), None, (-3.6, 0, .5), .15)]
    for army, gun, armor, head, back, off, ph in who:
        s = Soldier(w, army, gun, armor, head, back)
        a = np.array((13.6, 0, .3)) + np.array((-off[0], 0, off[2]))
        s.play(first, last, run_line(a, a + (-10, 0, 0), 5.0, "run", ph, pitch=6, twist=4, carry=ACROSS)(s))
    w.fire((22, 0, 6.5), 3.2, 0, 900); w.column((22.2, .8, 6.6), 26, 0)
    w.column((58, 0, -22), 60, 40, True); w.fire((16.5, 0, -7.2), 1.8, 22, 300)
    w.blast((21.5, 0, -3.4), 10.5, 40, 1.2, 26000)
    rng = random.Random(5)
    for k in range(22):
        a, r = rng.uniform(0, 6.28), rng.uniform(2, 7)
        w.thrown(w.prop("moon_rock_0%d" % rng.choice((1, 3, 5, 7)), (21.5, .4, -3.4), 0, rng.uniform(.06, .2)), (21.5, .4, -3.4), (math.cos(a) * r - 2, rng.uniform(4, 11), math.sin(a) * r), 40, last=last + 4)
    for k in range(7): rng.random(), rng.random(), rng.random(), rng.randint(0, 74)          # (rounds from nobody in sight went overhead here once; the dice go on from where they were)
    for k in range(8):
        w.impact((rng.uniform(7, 10.5), .02, rng.choice((-1, 1)) * rng.uniform(3.0, 4.4)), (.3, 1, 0), rng.randint(12, 70), rng.uniform(.4, .7), 4)          # (to both sides: sparks before somebody look like a hit)
    w.drift((19, 1.6, 1), 11, (-.6, .05, 0), 0, .45, .5); w.drift((17, 1.0, -5), 7, (-.5, .05, .2), 3, .40, .5, flip=True)
    w.rubble((8, 0, 2.6), 3, 22, 7, (.03, .12)); w.rubble((7, 0, -2.6), 2.5, 16, 8, (.03, .10))
    w.film(lambda t: ((4.6 - 2.7 * t, .58, -1.1), (12.6 - 5.0 * t, 1.24, .1), 0, 47), first, last, .5, 2, jolts=((41 / 30, .9),), focus=(lambda t: 8.0 - 2.1 * t, 2.8))
    return w, first, last


def firefight(files):
    """Through the player's own eyes, in Lattice."""
    w = World(files, sun=(118, 24), wet=.55)
    w.level("lattice"); w.outside(seed=15, gap=(118, 14), near=66)
    first, last = 0, 105
    # Up the street, round the crate, and at the ones on the plaza.
    eye = path((0, (-17.6, 1.60, 9.2)), (.9, (-14.4, 1.60, 8.7)), (1.5, (-12.9, 1.58, 8.2)), (3.6, (-11.6, 1.58, 7.7)))
    to = path((0, (-4, 1.2, 9.4)), (.8, (-4, 1.7, 6.4)), (1.25, (-2.75, 2.45, 3.15)), (2.2, (-2.55, 2.42, 3.2)), (2.55, (3.4, 1.5, 6.8)), (3.6, (3.6, 1.45, 6.6)))
    aside = lambda t: (to(t)[0], to(t)[1], to(t)[2] + .4 * smooth(2.2, 2.6, t))          # (past the mate, and wide of the ones over there: nobody is hit)
    fire = [36, 39, 42, 45, 48, 51, 54] + [78, 81, 84, 87, 90, 93, 96, 99]
    aim = lambda t: smooth(.75, 1.12, t)
    w.film(lambda t: (eye(t), aside(t), 0, 82 - 24 * aim(t)), first, last, .32, 9, jolts=tuple((f / 30 + .01, .20) for f in fire) + ((63 / 30, 1.2),))
    h = Hands(w, "olive", "ar_m4a1", 0)
    E = np.array(h.points["Eye"])
    kick = kicks(fire, .022, 2.0)
    def how(t):
        a, step = aim(t), 2 * math.pi * t * 1.75
        hip = np.array((.12, -.065, .22)) - E
        up = np.array((0, 0, .045)) - E
        sway = (1 - a * .85) * (1 if t < 1.4 else .35)
        at = hip * (1 - a) + up * a + np.array((.010 * math.sin(step), -.011 * abs(math.cos(step)), 0)) * sway + np.array((0, -.10, -.02)) * (1 - smooth(0, .35, t))
        turn = tuple(x * (1 - a) + d for x, d in zip((2, 1, -7), (1.2 * math.sin(step * 2) * sway + 14 * (1 - smooth(0, .35, t)), 1.5 * math.sin(step) * sway, 0)))
        return tuple(at), turn, kick(t)
    h.carry(first, last, how)
    bpy = battle.bpy
    bpy.context.view_layer.update()
    # The gun's flash, seen from behind it.
    for f in fire:
        w.scene.frame_set(f)
        m = h.rig.matrix_world @ battle.Matrix((battle.SWAP @ h.track[f][1]["Gun"] @ battle.SWAP).tolist())
        muzzle = m @ battle.Matrix.Translation((0, h.points["Muzzle"][2], 0))
        w.flash(muzzle, f, .20, 26)
        w.cases(m @ battle.Vector((.03, .03, .02)), (m.to_3x3() @ battle.Vector((1, 0, 0))).normalized(), f)
        at, out = muzzle.to_translation(), (muzzle.to_3x3() @ battle.Vector((0, 1, 0))).normalized()
        start, target = (at.x, at.z, at.y), at + out * 30 + battle.Vector([w.rng.gauss(0, .15) for _ in range(3)])          # (along the barrel)
        target = struck(w, start, (target.x, target.z, target.y), "lattice")
        w.tracer(start, target, f, 150, 3.0)
        w.impact(target, (-.4, .4, .9) if f < 60 else (-1, .3, 0), f + 2, .42, 6)
    # On the plaza, behind the low walls: up to fire, then across behind one of them and down.
    s = Soldier(w, "night", "ar_ak47", 2, ("Helmet",), None, red=True)
    f1 = [f for f in bursts(8, 50, 3, (4, 6), (5, 9), 3)]
    s.play(first, last, then(stand((-3.0, 1.2, 1.95), lambda t: 300 + 10 * t, drop=.10, pitch=6, seat=SEAT, kick=kicks(f1))(s),
                             stand((-1.9, 1.2, 1.75), 316, stance="crouch", pitch=2, lean=14, seat=SEAT)(s), 1.72, 2.25))
    s.shoot(f1, .6, 100, 14, cases=False)
    # The next, running across the street to the wall beyond.
    r = Soldier(w, "sand", "smg_mp5", 1, ("Helmet",), None, red=True)
    r.play(first, last, run_line((12.5, 0, 8.0), (4.4, 0, 8.1), 3.2, "run", .3, start=-1.0, pitch=3, blade=16, seat=SEAT)(r))
    r.shoot([80, 83, 86, 95, 98], .6, 100, 20, cases=False, dark=(80,))          # (the first would cross the friend's neck)
    mate = Soldier(w, "olive2", "sg_m870", 2, ("Helmet",), "AssaultPack")
    # Up the street, and down behind the corner of the plaza, out of the line of fire.
    mate.play(first, last, then(run_line((-14.6, 0, 5.4), (-6.8, 0, 6.6), 3.7, "jog", .5, pitch=2, blade=16, seat=(.05, .04, .10))(mate),
                                stand((-6.0, 0, 5.7), 78, stance="crouch", pitch=1, blade=16, seat=(.05, .04, .10))(mate), 2.2, 2.75))
    mate.shoot([40, 66, 92], .8, 160, 14, cases=False)
    # A near miss.
    w.blast((-8.6, 0, 12.4), 6.2, 61, 1.2, 9000)
    rng = random.Random(4)
    for k in range(16):
        a = rng.uniform(0, 6.28)
        w.thrown(w.prop("moon_rock_0%d" % rng.choice((1, 3, 5, 7)), (-8.6, .3, 12.4), 0, rng.uniform(.03, .11)), (-8.6, .3, 12.4), (math.cos(a) * 4 - 1, rng.uniform(3, 7), math.sin(a) * 4 - 1), 61, last=last + 4)
    w.fire((8.4, 0, 9.4), 2.4, 3, 600); w.column((8.6, .5, 9.5), 24, 0, True); w.column((40, 0, -14), 60, 40)
    w.drift((2, 1.5, 9), 8, (-.5, .04, 0), 2, .5, .5); w.drift((-4, .8, 8.8), 5, (-.4, .04, .1), 4, .3, .5)
    w.rubble((-7, 0, 9), 4, 34, 3, (.03, .12))
    w.prop("Barrel_01", (-8.4, 0, 5.0), 30); w.prop("Barrel_01", (-7.7, 0, 4.7), 200); w.prop("old_tyre", (-7.2, 0, 10.2), 0)
    return w, first, last


PILE = [
    (("old_military_crate", "_a"), 1.2, -0.93, 0, 43, (-3.54, 2.78, 1.9), (0.29, 0.35, 0.89), 4.1),
    (("old_military_crate", "_a"), 1.28, 0.02, 0, 50, (0.6, 3.62, -1.1), (0.07, 0.59, -0.8), 4.3),
    (("old_military_crate", "_b"), 1.3, 1.02, 0, 56, (1.89, 4.22, -4.19), (-0.49, 0.84, -0.21), 3.1),
    (("old_military_crate", "_a"), 1.24, -0.8, 0.303, 37, (-3.87, 4.89, -0.28), (-0.79, 0.55, 0.27), 4.9),
    (("old_military_crate", "_a"), 1.27, 0.12, 0.303, 57, (0.56, 6.78, -1.7), (0.45, 0.76, 0.47), 5.2),
    (("wooden_military_crate", ""), 2.25, -0.35, 0, 46, (0.73, 4.83, 3.4), (0.42, 0.12, -0.9), 5.0),
    (("wooden_military_crate", ""), 2.55, 1.15, 0, 30, (-0.97, 3.2, 4.87), (0.12, 0.71, 0.69), 5.1),
    (("Barrel_01", ""), 1.1, -1.75, 0, 0, (-4.95, 2.4, 1.23), (0.26, 0.19, -0.95), 2.7),
    (("Barrel_01", ""), 1.95, 1.75, 0, 80, (1.42, 5.06, 5.44), (0.3, 0.45, -0.84), 5.0),
    (("Barrel_01", ""), 2.45, -1.55, 0, 130, (-3.02, 2.94, 1.86), (0.9, -0.26, 0.34), 5.9),
]


def grenade(files, close=False):
    """It rolls up to the crates, waits, and goes off; then everything hangs in the air. close: the way in, from beside it (see throw)."""
    w = World(files, sun=(196, 23), wet=.60)
    w.level("kiln"); w.outside(seed=4)
    first, last = 0, 78
    boom = 29
    # The game's own grenade, thrown in from the right.
    start = (-9.15, 1.0, 5.95)
    ball = w.model("Projectiles.bytes", "FragGrenade", {0: w.plain("frag", (.085, .105, .055), .36, .3), 2: w.plain("lever", (.30, .31, .30), .34, .9), None: w.plain("frag dark", (.03, .03, .03), .5, .4)})
    ball.location = battle.B(start)
    battle.bpy.context.view_layer.update()
    root = w.thrown(ball, start, (-2.4, .9, 1.9), 0, (15, 19), 1.0, .036, boom, .45)
    w.only(ball, 0, boom)
    G = np.array(root["end"]) * (1, 0, 1)
    print("grenade comes to rest at", G.round(2))
    rng = random.Random(6)
    ahead, across = np.array((.64, 0, .77)), np.array((.77, 0, -.64))
    C = G + ahead * 1.5
    # Every piece by itself: which, how far ahead and across, how high, its turn; then how it flies off and tumbles.
    # (Worked out so that they stand on one another without a gap, and never go through each other, the walls, the floor or
    # the picture of the smoke, which would slice them.)
    for (name, part), f, r, up_, yaw, v, axis, rate in PILE:
        made = w.prop(name, (0, 0, 0), yaw)
        for o in [o for o in made if part and not o.name.split(".")[0].endswith(part)]:
            made.remove(o); battle.bpy.data.objects.remove(o)
        battle.bpy.context.view_layer.update()
        c = np.array([o.matrix_world @ battle.Vector(q) for o in made for q in np.array([p.co for p in o.data.vertices])]) @ np.array(battle.Matrix.Rotation(math.radians(yaw), 3, "Z")).T
        lo, hi = c.min(0), c.max(0)
        own = battle.Matrix.Rotation(-math.radians(yaw), 3, "Z") @ battle.Vector((lo + hi) / 2)     # (its middle, as it stands there)
        middle = G + ahead * f + across * r + (0, up_ + (hi[2] - lo[2]) / 2, 0)
        for o in made: o.matrix_world = battle.Matrix.Translation(battle.B(middle) - own) @ o.matrix_world
        battle.bpy.context.view_layer.update()
        w.thrown(made, tuple(middle), v, boom + 1, (3, 8), .27, .30, last + 4, .2, (axis, rate))
    for k in range(54):
        a, up_ = rng.uniform(0, 6.28), rng.uniform(1.5, 9)
        r = rng.uniform(1, 6.5)
        w.thrown(w.prop("moon_rock_0%d" % rng.choice((1, 3, 5, 7)), tuple(G + (0, .15, 0)), 0, rng.uniform(.02, .09)), tuple(G + (0, .15, 0)), (math.cos(a) * r, up_, math.sin(a) * r), boom, (5, 18), .34, .03, last + 4)
    for k in range(70):
        way = np.array((rng.gauss(0, 1), abs(rng.gauss(.4, .7)), rng.gauss(0, 1))); way /= np.linalg.norm(way)
        w.tracer(tuple(G + way * .3), tuple(G + way * rng.uniform(2, 6)), boom + rng.randint(0, 3), rng.uniform(4, 11), .22, .004, 60, (1.0, .55, .18))
    w.blast(tuple(C + ahead * .2 - across * .55), 6.2, boom, .62, 420, 1.15, .40)
    w.column((-3, 0, 26), 40, 20)
    w.rubble(tuple(G + across * .4 - ahead * .2), 1.9, 34, 2, (.02, .07))
    if close:
        # Low on the ground, following it in with a hand's delay.
        after = path((0, (-9.45, .82, 6.2)), (.33, (-10.05, .54, 6.66)), (.5, (-10.45, .22, 6.98)), (.7, (-10.74, .15, 7.2)), (.96, (-11.03, .075, 7.44)))
        w.film(lambda t: ((-11.73 + .06 * t, .11, 6.32 + .08 * t), after(t), 2.5, 38), first, boom, .3, 11,
               focus=(lambda t: 1.28 + 1.1 * (1 - smooth(0, .62, t)), 2.8))
        return w, first, boom
    eye = path((0, (-12.9, .15, 5.15)), (.95, (-12.75, .17, 5.3)), (2.6, (-13.1, .40, 4.8)))
    w.film(lambda t: (eye(t), (-10.5, .32 + .75 * smooth(.95, 1.5, t), 8.0), 1.5, 62), first, last, .3, 11, jolts=((boom / 30 + .02, 2.2),), focus=(lambda t: 2.7 + .8 * smooth(.95, 1.3, t), 2.8))
    return w, first, last


def throw(files):
    """The grenade coming in, up to the frame before it goes off."""
    return grenade(files, True)


# ---- the five maps, a blink each

def quick(w, first, last, eye, to, fov, seed=1, focus=None):
    far = (last - first) / FPS
    w.film(lambda t: (mix(eye[0], eye[1], t / far), mix(to[0], to[1], t / far), 0, fov), first, last, .3, seed, focus=focus)
    return w, first, last


def map_relay(files):
    w = World(files, sun=(118, 24), wet=.6); w.level("relay_yard"); w.outside(seed=12, gap=(118, 14))
    s = Soldier(w, "olive", "smg_p90", 1, ("Cap", "Headset"), None)
    s.play(0, 20, run_line((-6.2, 0, 7.6), (6, 0, 9.7), 5.6, "run", .0, pitch=4, carry=ACROSS)(s))
    w.fire((12.4, 0, -2.4), 2.2, 8, 400); w.column((13, .5, -2.4), 24, 3); w.column((40, 0, -30), 60, 60)
    w.rubble((-4, 0, 6), 4, 24, 2, (.03, .12))
    return quick(w, 0, 20, ((-10.6, 1.0, 10.9), (-9.0, 1.05, 11.2)), ((1, 1.7, 1.5), (3, 1.7, 2)), 66)


def map_kiln(files):
    w = World(files, sun=(52, 28), wet=.6); w.level("kiln"); w.outside(seed=4, gap=(52, 14))
    s = Soldier(w, "sand", "sg_m870", 2, ("Helmet",), None, red=True)
    s.play(0, 20, stand((1.35, 0, -1.0), lambda t: 160 - 16 * t, pitch=1, seat=SEAT, kick=kicks([9], .08, 5))(s))
    s.shoot([9], 1.0, 420, 12)
    w.fire((-5.2, 0, 9.6), 2.2, 28, 400); w.column((-5, .5, 9.8), 24, 80, True); w.column((40, 0, 34), 60, 10)
    w.rubble((0, 0, -4), 3.5, 24, 2, (.03, .12))
    return quick(w, 0, 20, ((-2.2, 1.0, -4.1), (-1.85, 1.06, -3.9)), ((1.6, 1.38, -1.2), (1.75, 1.4, -1.3)), 54)          # (from the side: from in front the gun is a stub, and nobody can tell where it points)


def map_salt(files):
    w = World(files, sun=(70, 22), wet=.6); w.level("saltworks"); w.outside(seed=8, gap=(70, 13))
    # From the side, and the launcher points across the picture: bell behind the shoulder, rocket in front, and out of the front it goes.
    fires = 6
    for without, first, last in (((), -1, fires), ((".Mag",), fires, 99)):
        s = Soldier(w, "olive", "rl_rpg7", 2, ("Helmet",), "Rucksack", without=without)
        s.play(0, 20, stand((3.6, 0, 6.8), 268, pitch=-1, seat=(.07, .19, .06), kick=kicks([fires], .05))(s))
        w.only(s.skin, first, last)
    g = s.gun_at(fires)
    w.rocket("rl_rpg7", g, fires, [.45, 1.5, 2.8, 4.3, 5.9, 7.6, 9.4, 11.2, 13.0, 14.8, 16.6, 18.4, 20.2])
    s.shoot([fires], .75, 420, cases=False)
    # A little of it comes out behind, low and soon gone.
    bell = (g @ np.array([0, 0, -.62, 1]))[:3]
    for q in range(3): w.puff(tuple(bell - g[:3, 2] * q * .35), .55 + q * .2, fires + q // 2, 7, (1, .94, .86), .45, .1, dark=.8)
    w.fire((14, 0, 13), 2.4, 28, 500); w.column((14.2, .5, 13.2), 25, 80); w.column((52, 0, 6), 62, 10, True)
    w.rubble((2, 0, 5), 3.5, 24, 2, (.03, .12))
    return quick(w, 0, 20, ((5.0, 1.42, 10.1), (4.85, 1.45, 9.9)), ((2.1, 1.5, 6.2), (1.3, 1.5, 6.1)), 60)


def map_cross(files):
    w = World(files, sun=(262, 20), wet=.62); w.level("crossroads"); w.outside(seed=3, gap=(262, 16))
    s = Soldier(w, "night", "pistol_deagle", 1, ("HairCrew", "Headset"), None, red=True)
    s.play(0, 20, stand((3.55, 0, -2.2), 262, stance="crouch", pitch=-3, seat=(0, .12, .16), kick=kicks([5, 13], .06, 3.5), lean=4)(s))
    s.shoot([5, 13], .7, 300, 24)
    for k in range(8): w.impact((2.65, .3 + .1 * (k % 6), -4.1 + .16 * k), (-1, .2, 0), 1 + k * 2, .32, 5, (1, .8, .6))
    w.fire((-15.6, 0, -4.4), 2.6, 28, 500); w.column((-15.6, .5, -4.4), 25, 80); w.column((-52, 0, 16), 62, 10, True)
    w.rubble((1, 0, -4), 3, 20, 2, (.03, .12))
    return quick(w, 0, 20, ((.8, 1.0, -.9), (1.0, 1.08, -.5)), ((3.4, 1.22, -2.4), (3.5, 1.22, -2.4)), 56, focus=(3.0, 3.2))


def map_lattice(files):
    w = World(files, sun=(98, 22), wet=.6); w.level("lattice"); w.outside(seed=15, gap=(98, 14), near=66)
    s = Soldier(w, "olive2", "melee_katana", 1, ("Bandana",), None)
    s.play(0, 20, run_line((-9.4, 0, -6.8), (3, 0, -8.6), 6.2, "run", .55, pitch=2, carry=BLADE)(s))
    w.fire((9, 0, -12), 2.6, 28, 500); w.column((9, .5, -12), 25, 80); w.column((52, 0, 6), 62, 10, True)
    w.rubble((-3, 0, -8), 3.5, 24, 2, (.03, .12))
    return quick(w, 0, 20, ((-3.8, .55, -9.9), (-1.6, .60, -10.3)), ((-6.8, 1.15, -7.3), (-3.6, 1.15, -7.8)), 56)


def final_push(files):
    """
    Everyone at once down the open street, their leader walking in the middle of it, against those who hold the
    far end: behind the concrete across the street, in sight, and firing back. Every round goes to their cover, and nobody is hit.
    """
    w = World(files, sun=(268, 12), wet=.62)
    w.level("crossroads"); w.outside(seed=3, gap=(268, 20), near=62)
    first, last = 0, 114
    # More concrete across the street: two at the sides of the one that is there, two behind.
    w.boxes("crossroads_cover", [((-12.2, .525, 5.3), (.55, 1.05, 2.9), 4), ((-12.4, .525, -5.3), (.55, 1.05, 2.9), -5), ((-17.2, .525, 3.0), (.55, 1.05, 2.7), 0), ((-17.0, .525, -3.0), (.55, 1.05, 2.7), 2)], w.surface(3, (.62, .60, .57)))
    battle.bpy.context.view_layer.update()
    meets = lambda a, b: struck(w, a, b, "crossroads")
    down = lambda at, to, pace=0.0, high=1.42: lambda t: math.degrees(math.atan2(high - to[1], math.hypot(to[0] - at[0], to[2] - at[2]) - pace * t))          # (how far down the gun points, to strike there)
    facing = lambda at, to: math.degrees(math.atan2(to[0] - at[0], to[2] - at[2]))
    s = Soldier(w, "olive", "ar_m4a1", 3, ("Helmet",))
    s.play(first, last, run_line((5.0, 0, 0), (-1, 0, 0), 1.45, "walk", .1, pitch=2, twist=2, carry=((.10, .15, .37), ACROSS[1]))(s))
    # (army, gun, armor, head, back, from here, what it fires at, metres a second, stride, fires from this frame on)
    team = [("olive2", "lmg_pkm", 2, ("Helmet",), None, (2.4, 0, 1.6), (-12.6, .5, .1), 1.8, .30, 2), ("olive", "ar_ak47", 1, ("Helmet",), "AssaultPack", (1.5, 0, -1.8), (-12.6, .5, -.1), 1.8, .75, 9),
            ("olive2", "smg_mp5", 1, ("Cap", "Headset"), None, (-.9, 0, 5.3), (-11.9, .5, 4.5), 1.8, .10, 5), ("olive", "ar_m4a1", 2, ("Helmet",), None, (-1.7, 0, -5.4), (-12.1, .5, -4.5), 1.8, .55, 7),
            ("olive2", "ar_ak47", 1, ("Helmet",), None, (-1.85, 0, 3.4), (-16.9, .3, 2.2), 0, .40, 0), ("olive", "ar_m4a1", 1, ("Helmet",), "RadioPack", (-1.85, 0, -3.4), (-16.7, .3, -2.2), 0, .85, 12),
            ("olive2", "sg_m870", 1, ("Helmet",), "RadioPack", (11.6, 0, -2.15), (-20, 0, -2.15), 3.5, .20, None), ("olive", "smg_mp5", 2, ("Helmet",), "AssaultPack", (12.0, 0, 2.25), (-20, 0, 2.25), 3.6, .65, None)]
    for k, (army, gun, armor, head, back, at, to, pace, ph, firing) in enumerate(team):
        s = Soldier(w, army, gun, armor, head, back)
        if firing is None:
            s.play(first, last, run_line(at, to, pace, "jog", ph, pitch=6, twist=4, carry=ACROSS)(s)); continue
        fire = bursts(firing, last, 3, seed=k + 3)
        aim = dict(pitch=down(at, to, pace), blade=16, seat=(.06, .05, .20), kick=kicks(fire, .018))
        if pace:          # (walking sways the body: the gun is held on what it is aimed at all the same)
            walk, round_ = battle.GAITS["walk"], lambda t, pace=pace, ph=ph: 2 * math.pi * (pace * t / battle.GAITS["walk"]["stride"] + ph)
            aim.update(twist=lambda t, q=round_: -walk["sway"] * math.sin(q(t)), pitch=lambda t, q=round_, d=aim["pitch"]: d(t) - 1.6 * math.cos(2 * q(t)))
        s.play(first, last, (run_line((at[0], 0, at[2]), (to[0], 0, to[2]), pace, "walk", ph, **aim) if pace else stand(at, facing(at, to), **{**aim, "pitch": aim["pitch"](0)}))(s))
        s.shoot(fire, .7, 160, 40, cases=False, pace=170, until=meets, dust=(.55, 0))          # (dust alone: sparks right before those behind it would look like a hit)
    # Those who hold the street, each up over its cover to fire at theirs.
    foes = [("sand", "ar_ak47", (-14.05, 0, 1.4), (-4.2, .7, 3.5), 4), ("night", "lmg_pkm", (-14.05, 0, -1.4), (-4.2, .7, -3.5), 0), ("sand", "ar_m4a1", (-13.3, 0, 6.0), (-1.0, .1, 7.0), 9),
            ("night", "ar_ak47", (-13.5, 0, -6.0), (-1.0, .1, -7.0), 6), ("night", "smg_mp5", (-18.2, 0, 3.6), (9, 3.9, 5.2), 13), ("sand", "ar_ak47", (-18.0, 0, -3.6), (9, 3.9, -4.2), 2)]
    for k, (army, gun, at, to, firing) in enumerate(foes):
        s = Soldier(w, army, gun, 1 + k % 2, ("Helmet",), None, red=True)
        fire = bursts(firing, last, 3, (3, 6), (7, 15), seed=k + 40)
        s.play(first, last, stand(at, facing(at, to), pitch=down(at, to, high=1.36)(0), drop=.06, blade=16, seat=(.06, .05, .18), kick=kicks(fire, .018))(s))
        s.shoot(fire, .7, 160, 40, cases=False, pace=170, until=meets, dust=(.3, 0))
    s = Soldier(w, "sand", "smg_mp5", 1, ("Helmet",), None, red=True)
    s.play(first, last, run_line((-19.5, 0, 7.5), (-19.5, 0, -9), 4.4, "run", .2, start=1.0, pitch=6, twist=4, carry=ACROSS)(s))
    for at, tall, s_ in (((-17, 0, 7.0), 3.0, 3), ((-15.6, 0, -6.9), 2.4, 21), ((5.4, 0, -7.0), 1.7, 40), ((-23.4, 0, 1.0), 2.2, 11)): w.fire(at, tall, s_, 600)
    w.column((-17, .6, 7.2), 26, 0); w.column((-15.8, .5, -7.1), 20, 90, True)
    w.column((-62, 0, -30), 90, 20); w.column((-80, 0, 26), 110, 70, True); w.column((-48, 0, 34), 66, 110); w.column((-52, 0, -52), 80, 45)
    # (Each stands well clear of the next, or the flat pictures of them would cut through one another.)
    w.blast((-26, 0, 10), 9, 22, 1.1, 20000); w.blast((-24.2, 0, -8.6), 8, 48, 1.1, 16000, flip=True); w.blast((-31.4, 0, -.6), 30, 66, .62, 90000); w.blast((-29.4, 0, 5.5), 21, 80, .7, 50000, flip=True); w.blast((-27.2, 0, -4.6), 22, 91, .7, 60000)
    w.drift((-22.2, 1.6, -6.4), 11, (0, .05, -.1), 0, .40, .50); w.drift((-22.2, 1.6, 6.4), 11, (0, .05, .1), 3, .40, .50, flip=True)
    w.rubble((2, 0, 2.2), 3, 26, 7, (.03, .12)); w.rubble((-3, 0, -2.4), 4, 26, 8, (.03, .12)); w.rubble((7.4, 0, -1.0), 2.2, 16, 9, (.03, .09)); w.rubble((-11, 0, 0), 5, 30, 12, (.04, .14))
    eye = path(*EYE)
    w.film(lambda t: (eye(t), mix(*LOOK, smooth(.4, 2.9, t)), 0, FOV), first, last, .35, 13, jolts=((23 / 30, .4), (49 / 30, .5), (66 / 30, 1.1), (80 / 30, .5), (91 / 30, .6)))
    return w, first, last


EYE = ((0, (11.4, 3.15, .75)), (1.2, (9.2, 2.6, .58)), (2.5, (6.4, 1.75, .35)), (3.8, (4.3, 1.05, .15)))
LOOK, FOV = ((-6, .8, -.1), (-6.5, 1.82, -.05)), 48


if __name__ == "__main__":
    a = sys.argv[sys.argv.index("--") + 1:]
    files, out, name = a[:3]
    w, first, last = globals()[name](files)
    lo, hi = (int(a[3]), int(a[4])) if len(a) > 4 else (first, last)
    size = tuple(int(v) for v in a[5].split("x")) if len(a) > 5 else (1120, 470)
    samples, threads = int(a[6]) if len(a) > 6 else 10, int(a[7]) if len(a) > 7 else 2
    part, of = (int(a[8]), int(a[9])) if len(a) > 9 else (0, 1)
    frames = [int(f) for f in os.environ["FRAMES"].split(",")] if "FRAMES" in os.environ else [f for f in range(lo, min(hi, last)) if f % of == part and not os.path.exists(os.path.join(out, name, "mist_%04d.exr" % f))]
    print("SHOT", name, first, last, len(frames), "frames", flush=True)
    render(w, os.path.join(out, name), frames, size, samples, threads)
