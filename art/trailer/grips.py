"""
How the hands close on every weapon, as the game does it (art/blender/holds.py), written down for
battle.py: holds.json. Run again when a weapon's model changes.

    blender -b --python grips.py
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, os.path.join(HERE, "..", "blender"))
import holds
import recoil_models as R

closed, out = holds.Closed(R.ZONES), {}
flat = lambda m: [round(float(x), 5) for row in m for x in row]
for gun, hold in closed.all.items():
    out[gun] = {t: dict(left=bool(hold[t]["left"]), wrist=flat(hold[t]["wrist"]), bones=[flat(m) for m in closed.bones(gun, t)]) for t in ("Grip", "Support") if t in hold}
json.dump(out, open(os.path.join(HERE, "holds.json"), "w"), separators=(",", ":"))
print("holds:", len(out))
