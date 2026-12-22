"""
What there is to hear in each battle shot: when and where every round is fired, strikes and explodes,
where feet come down, and where the camera is. sound.py cuts the trailer's sound to it.

    blender -b --python events.py -- FILES OUT.json SHOT ...
"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import battle, shots
import numpy as np

heard, holding = {}, [None]
place = lambda p: [round(float(v), 2) for v in p]


def note(kind, frame, at, **more):
    heard["events"].append(dict(kind=kind, frame=round(float(frame), 2), at=place(at), **more))


def wrap(owner, name, before):
    was = getattr(owner, name)
    def now(*a, **k):
        before(*a, **k)
        return was(*a, **k)
    setattr(owner, name, now)


wrap(battle.World, "blast", lambda w, at, wide, frame, *a, **k: note("blast", frame, at, wide=wide))
wrap(battle.World, "impact", lambda w, at, out, frame, wide=.5, *a, **k: note("impact", frame, at))
wrap(battle.World, "fire", lambda w, at, tall, *a, **k: note("fire", 0, at, tall=tall))
wrap(battle.World, "flash", lambda w, muzzle, frame, *a, **k: note("shot", frame, np.array(muzzle.to_translation())[[0, 2, 1]], gun=holding[0]))
wrap(battle.Soldier, "shoot", lambda s, *a, **k: holding.__setitem__(0, s.gun_name))
def film(w, path, first, last, *a, **k):
    heard["eye"] = [[place(p) for p in path(f / battle.FPS)[:2]] for f in range(first, last + 1)]
wrap(battle.World, "film", film)

start = battle.Soldier.__init__
def named(s, world, army, gun, *a, **k):
    s.gun_name = gun
    holding[0] = gun
    start(s, world, army, gun, *a, **k)
battle.Soldier.__init__ = named

line = shots.run_line
def walked(a, b, pace, gait="run", phase=0.0, start=0.0, **more):
    p, q = np.array(a, float), np.array(b, float)
    way, stride = (q - p) / np.linalg.norm(q - p), battle.GAITS[gait]["stride"]
    for k in range(-4, 40):
        t = ((k / 2 - phase) * stride - start) / pace
        if 0 <= t < 5.5: note("step", t * battle.FPS, p + way * (start + pace * t), gait=gait)
    return line(a, b, pace, gait, phase, start, **more)
shots.run_line = walked

was = battle.World.thrown
def thrown(w, make, *a, **k):
    root = was(w, make, *a, **k)
    if isinstance(make, (list, tuple)) and heard["name"] == "grenade" or not isinstance(make, (list, tuple)):
        curve = next(c for c in root.animation_data.action.fcurves if c.data_path == "location" and c.array_index == 2)
        p = [(q.co[0], q.co[1]) for q in curve.keyframe_points]
        x = [next(c for c in root.animation_data.action.fcurves if c.data_path == "location" and c.array_index == n) for n in (0, 1)]
        for j in range(1, len(p) - 1):
            if p[j][1] < p[j - 1][1] - .004 and p[j + 1][1] > p[j][1] + .002:
                note("lands", p[j][0], (x[0].evaluate(p[j][0]), p[j][1], x[1].evaluate(p[j][0])), hard=round(p[j - 1][1] - p[j][1], 3), of=len(heard["events"]))
    return root
battle.World.thrown = thrown

if __name__ == "__main__":
    files, out, *names = sys.argv[sys.argv.index("--") + 1:]
    everything = json.load(open(out)) if os.path.exists(out) else {}
    for name in names:
        battle.bpy.ops.wm.read_factory_settings(use_empty=True)
        heard.clear(); heard.update(name=name, events=[], eye=[])
        getattr(shots, name)(files)
        heard["events"].sort(key=lambda e: e["frame"])
        everything[name] = dict(events=heard["events"], eye=heard["eye"])
        print("HEARD", name, {k: sum(e["kind"] == k for e in heard["events"]) for k in ("shot", "impact", "blast", "step", "lands", "fire")}, flush=True)
        json.dump(everything, open(out, "w"))
