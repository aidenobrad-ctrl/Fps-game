"""
The trailer's sound. The start-up film keeps its own, untouched; from the O on it is cut to what
happens in the pictures (events.json, from events.py) and to the list in cut.py.

    python3 noise.py EVENTS.json OUT.wav

Like the film's, every sound is a recording: the game's own guns, blasts, bolts and steps, and those in
art/intro/recordings, slowed down so that they drop and gain weight. The beat is made of the same.
"""
import json, math, os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "intro"))
sys.path.insert(1, HERE)
import sound as S
import cut
from sound import RATE, recording, slowed, filtered, fade, looped, lands

PLAN = cut.plan()
END = PLAN[-1][4]
S.LENGTH = END + .05
when = {(k, w): (a, b) for k, w, _, a, b in PLAN}
BEAT = 20 / 30

VOICES = {              # the two recordings of each gun, how slow, how heavy
    "ar_m4a1": ("Guns/ar15/near1", "Guns/ar15/near2", .80, .8), "ar_ak47": ("Guns/ak47/near1", "Guns/ak47/near2", .74, .9), "smg_mp5": ("Guns/m45/near2", "Guns/ppq/near1", .86, .7),
    "smg_p90": ("Guns/ppq/near1", "Guns/m45/near1", .92, .65), "lmg_pkm": ("Guns/mosin/near2", "Guns/ak47/near3", .72, 1.0), "sg_m870": ("Guns/pump/near1", "Guns/model12/near1", .66, 1.2),
    "sg_aa12": ("Guns/model12/near1", "Guns/pump/near1", .70, 1.1), "mr_svd": ("Guns/mosin/near1", "Guns/tikka/near1", .70, 1.1), "pistol_deagle": ("Guns/revolver/near1", "Guns/m1911/near1", .66, 1.1),
    "sr_m107": ("Guns/tikka/near1", "Guns/mosin/near1", .48, 1.7), "rl_rpg7": ("Guns/mossberg/near1", "Guns/pump/near1", .46, 1.4)}


class Pile:
    """Short sounds laid over one another before they go into the mix."""
    def __init__(self, length): self.x = np.zeros(int(length * RATE))
    def hit(self, name, by, gain, after=0.0, low=None, high=None, dies=0.0, start=0.0):
        x = slowed(recording(name)[int(start * RATE):], by)
        if low or high: x = filtered(x, low, high)
        x = fade(x / np.abs(x).max(), .0008, .1)
        at = lands(x)
        if dies: x = x * np.exp(-np.maximum(np.arange(len(x)) - at, 0) / RATE * dies)
        a = int((.03 + after) * RATE) - at
        if a < 0: x, a = x[-a:], 0
        n = min(len(x), len(self.x) - a)
        self.x[a:a + n] += x[:n] * gain
        return self


_made = {}
def voice(gun, far):
    """One round from a gun, near by, across the yard or a long way off."""
    if (gun, far) not in _made:
        a, b, by, weight = VOICES[gun]
        p = Pile(1.5 if far else 1.1)
        if far == 0:
            p.hit(a, by, .80, dies=5).hit(b, by * .84, .5, high=3000, dies=6).hit("Guns/tikka/near1", .84, .75 * weight, high=420, dies=5).hit("blast_deep", 2.5, .75 * weight, dies=7).hit("Sfx/Explosion1", .72, .28 * weight, .004, high=1300, dies=9)
        elif far == 1:
            p.hit(a, by, .62, high=2600, dies=4).hit(b, by * .84, .4, high=1500, dies=4).hit("Guns/mossberg/far1", .60, .35 * weight, .03, high=900, dies=3)
        else:
            c = a.replace("near1", "far1").replace("near2", "far1")
            p.hit(c, by, .7, high=1300, dies=2.5).hit("Guns/mossberg/far1", .55, .3 * weight, .05, high=600, dies=2)
        _made[gun, far] = p.x
    return _made[gun, far]


def boom(size):
    """An explosion: the crack of it, its weight, and what comes down after."""
    if ("boom", size) not in _made:
        slow = 1.0 / (.8 + .35 * size)
        p = Pile(5.5)
        p.hit("Sfx/Explosion1", .74 * slow + .1, 1.0, dies=.9).hit("Sfx/Explosion2", .62 * slow + .08, .8, .01, high=2600, dies=.8).hit("blast_deep", 1.5 * slow, 1.15).hit("quake", .55, .45, .05, high=260, dies=.7)
        p.hit("wreck", .55, .45, .08, high=2200, dies=1.0).hit("thunder", .60, .30, .35, high=420, start=2.0, dies=.5)
        _made["boom", size] = p.x
    return _made["boom", size]


def muffled(x, dark):
    """dark: how high it still goes, for every moment (one of a few steps, faded between)."""
    steps = np.array([160, 320, 640, 1300, 2800, 9000.0])
    at = np.interp(np.log(np.maximum(dark, 160)), np.log(steps), np.arange(len(steps)))
    out = np.zeros_like(x)
    for k, h in enumerate(steps):
        share = np.clip(1 - np.abs(at - k), 0, 1)
        if share.max() > 0: out += filtered(x, None, h, 3) * share
    return out


def heard(mix, events, name, first, start, stop, gain=1.0, quiet=()):
    """Everything in a shot, from where the camera is."""
    shot = events[name]
    eyes = shot["eye"]
    rng = np.random.default_rng(len(name))
    busy = {}
    for e in shot["events"]:
        t = start + (e["frame"] - first) / 30
        if not start - .02 <= t < stop - .01 or e["kind"] in quiet: continue
        eye, to = (np.array(v) for v in eyes[min(int(e["frame"]), len(eyes) - 1)])
        way, look = np.array(e["at"]) - eye, to - eye
        far = np.linalg.norm(way)
        right = np.array([look[2], 0, -look[0]]) / max(math.hypot(look[0], look[2]), 1e-6)
        pan = float(np.clip(np.dot(way, right) / max(far, 1.0), -.8, .8))
        late = min(far, 60) / 340
        if e["kind"] == "shot":
            band = 0 if far < 4 else 1 if far < 14 else 2
            # Not every one of a hundred rounds in the distance: the ear could not tell them apart.
            slot = (band, int(t / (.05 if band == 0 else .075 if band == 1 else .10)))
            if slot in busy: continue
            busy[slot] = 1
            level = (.80, .40, .20)[band] * (1 if band == 0 else min(1.0, (9, 22)[band - 1] / far)) * VOICES[e["gun"]][3] ** .5
            mix.add(slowed(voice(e["gun"], band), 1 + rng.uniform(-.035, .035)), t - .03 + late * .5, level * gain, pan, (.30, .45, .60)[band])
        elif e["kind"] == "blast":
            size = 1 if e["wide"] < 9 else 2 if e["wide"] < 20 else 3
            x = boom(size)
            if far > 40: x = filtered(x, None, 700)
            mix.add(x, t - .03 + late * .4, gain * min(1.15, .55 + 9 / (far + 6)), pan * .6, .35)
        elif e["kind"] == "impact":
            mix.hit(("Sfx/GunClose1", "clink_a", "block", "clink_c")[int(rng.integers(4))], rng.uniform(.8, 1.2), t, gain * .30 / (1 + far / 5), pan, .4, high=5200, dies=9)
        elif e["kind"] == "step" and far < 9:
            heavy = .80 if name == "heavy" else .20
            mix.hit("Sfx/Footstep%d" % rng.integers(1, 7), .70 if name != "heavy" else .55, t, gain * heavy / (1 + far / 6), pan, .3, high=2600)
            mix.hit("door_thud", .8, t, gain * heavy * (1.3 if name == "heavy" else .7) / (1 + far / 6), pan, .2, high=200)
    # Whatever burns.
    fires = [e for e in shot["events"] if e["kind"] == "fire"]
    if fires:
        near = min(np.linalg.norm(np.array(e["at"]) - np.array(eyes[0][0])) for e in fires)
        x = looped(slowed(recording("wreck"), .42), stop - start + .1)
        x = filtered(x, 90, 900)
        mix.add(fade(x / np.abs(x).max(), .03, .08), start, gain * .11 / (1 + near / 14), 0, .2)


def slam(mix, at, gain=1.0):
    """A word, landing."""
    mix.hit("steel_deep", .46, at, .62 * gain, -.12, .5, high=1700)
    mix.hit("breaker", .38, at, .55 * gain, .1, .5, high=1600)
    mix.hit("door_heavy", .42, at, .60 * gain, 0, .4, high=700)
    mix.hit("blast_deep", 1.7, at, .95 * gain, 0, .1)
    mix.hit("Sfx/Explosion1", .50, at, .40 * gain, 0, .45, high=900, dies=1.6)


def rush(mix, start, stop, gain, pan=(0, 0), low=60, high=1500, power=2.6):
    """Air pulled in towards a moment."""
    n = int((stop - start) * RATE); s = np.arange(n) / n
    x = filtered(looped(slowed(recording("stone_door"), .62), stop - start + .1), low, high)[:n]
    mix.add(fade(x / np.abs(x).max() * s ** power, .01, .012), start, gain, np.interp(s, [0, 1], pan), .3)


def build(events, path):
    rng = np.random.default_rng(11)
    into, through, pause = cut.FILM, 13.94, when["out", None][0]
    battle, words = S.Mix(), S.Mix()

    # ---- the war itself: a low roll all the way under it, guns a long way off
    long_ = pause - cut.OPENS + 2.4
    bed = filtered(looped(slowed(recording("rumble"), .62), long_), 30, 240)
    battle.add(fade(bed / np.abs(bed).max(), .3, .6), cut.OPENS, .20, 0, .1)
    t = cut.OPENS
    guns = [g for g in VOICES if g not in ("rl_rpg7", "sr_m107")]
    while t < pause + 1.2:
        gun, pan = guns[int(rng.integers(len(guns)))], rng.uniform(-.8, .8)
        for k in range(int(rng.integers(1, 7))):
            battle.add(voice(gun, 2), t + k * rng.uniform(.095, .115), .115 * rng.uniform(.6, 1.2), pan, .8)
        t += rng.uniform(.25, .8)
    for t in np.arange(cut.OPENS + .5, pause + 1, 1.9):
        battle.add(filtered(boom(3), None, 420), t + rng.uniform(-.4, .4), .20, rng.uniform(-.7, .7), .5)

    # ---- the shots
    heard(battle, events, "over", 0, cut.OPENS, when["shot", "over"][1], .95)
    for kind, name, first, a, b in PLAN:
        if kind == "shot" and name != "over":
            heard(battle, events, name, first, a, b, {"final_push": .75, "sniper": 0, "firefight": .95, "grenade": 0, "heavy": 1.55, "squad": 1.55}.get(name, 1.0))
    a, b = when["shot", "final_push"]
    heard(battle, events, "final_push", 75, b, b + 1.25, .7)

    # The player's own feet, running.
    a, b = when["shot", "firefight"]
    for k in range(9): battle.hit("Sfx/Footstep%d" % (k % 6 + 1), .78, a + .05 + k / 3.5 * (1 if k < 5 else 1.35), .26, -.1 + .2 * (k % 2), .25, high=2800)
    for at in (a + .80,): battle.hit("Sfx/GunClose2", .9, at, .30, .1, .3, high=4200)

    # One round, in slow motion: all of it held back, then let go.
    a, b = when["shot", "sniper"]
    fired = a + (17 - 6) / 30
    words.hit("Sfx/BoltForward2", .55, a + .06, .34, .1, .4, high=2600)
    x = slowed(voice("sr_m107", 0), 1)
    words.add(x, fired - .03, 1.35, .1, .5)
    words.hit("Guns/tikka/near2", .30, fired, .75, -.2, .7, high=1700)
    words.hit("Sfx/Explosion2", .36, fired, .55, .2, .5, high=900, dies=.8)
    words.hit("Guns/mossberg/far1", .34, fired + .12, .45, -.4, .9, high=800)
    words.hit("clink_b", .36, fired + .62, .20, .5, .7, high=3000)

    # A grenade: every bounce of it, a breath, and then everything.
    a, b = when["shot", "grenade"]
    bang = a + 29 / 30
    words.hit("Sfx/GunOpen1", .8, a + .02, .26, .4, .4, high=4500)
    words.hit("steel_b", .95, a + 15 / 30, .44, .1, .5, high=4200, dies=7); words.hit("clink_a", .62, a + 15 / 30, .30, .1, .5)
    words.hit("steel_c", 1.05, a + 23 / 30, .20, 0, .5, high=4000, dies=9); words.hit("clink_c", .70, a + 27 / 30, .20, -.1, .5)
    words.add(boom(1), bang - .03, 1.25, 0, .35); words.add(boom(3), bang - .02, .95, .1, .35)
    words.hit("Guns/revolver/near1", .40, bang, .55, 0, .5, high=2600)
    for k, (after, pan) in enumerate(((.24, -.5), (.46, .5), (.72, -.3), (.95, .35), (1.16, -.6), (1.35, .1))):
        words.hit(("block", "steel_a", "door_thud", "wreck", "block", "steel_b")[k], .48 + .03 * k, bang + after, .30, pan, .5, high=1500, dies=4)

    # ---- the beat: a heart at first, then with iron on it
    beats = np.arange(when["card", "30 WEAPONS"][0], pause - .01, BEAT / 2)
    held = (when["shot", "sniper"][0] - .02, fired + .5), (when["shot", "grenade"][0] - .02, bang + .30), (when["shot", "final_push"][0] - .30, when["shot", "final_push"][0] - .01)
    for k, t in enumerate(beats):
        if any(x <= t < y for x, y in held): continue
        late = (t - beats[0]) / (pause - beats[0])
        if k % 2 == 0:
            words.hit("blast_deep", 2.1, t, .50 + .18 * late, 0, .08, dies=5)
            words.hit("door_thud", .60, t, .42 + .12 * late, 0, .25, high=260)
        if k % 4 == 2: words.hit("steel_deep", .72, t, .16 + .12 * late, .25, .5, high=1800, dies=5)
        if k % 2 == 1: words.hit("Sfx/BoltForward%d" % (k // 2 % 3 + 1), .70, t, .11 + .10 * late, -.35, .4, low=300, high=4200, dies=10)
        if late > .45: words.hit("block", .85, t + BEAT / 4, .08 + .09 * late, .4 - .8 * (k % 2), .35, high=2600, dies=12)
    for kind, name, extra, a, b in PLAN:
        if kind == "card":
            rush(words, a - .30, a, .16, (-.3, .1))
            slam(words, a, .95)
            if "|" in name: slam(words, a + (b - a) * .46, .85)
            rush(words, b - .34, b, .26, (.2, 0))
        elif kind == "shot" and name.startswith("map_"):
            words.hit("breaker", .55, a, .34, .2, .4, high=2400, dies=8); words.hit("blast_deep", 2.0, a, .55, 0, .1, dies=6)

    # Everyone at once: a pull, and one low blow.
    a, b = when["shot", "final_push"]
    rush(words, a - .34, a, .24, (-.2, .1))
    words.hit("blast_deep", 1.7, a, .85, 0, .1); words.hit("door_heavy", .42, a, .44, 0, .4, high=700)

    # ---- through the O
    opens = cut.OPENS
    words.hit("quake", .60, opens - .1, .32, 0, .2, high=240)
    words.add(filtered(boom(2), None, 520), opens - .02, .85, .15, .6)
    words.hit("wreck", .50, opens + .10, .30, .2, .5, high=1500, dies=2)
    words.hit("steel_deep", .40, opens + .02, .30, .1, .8, high=900)
    rush(words, into + .05, through, .55, (.35, 0), 40, 1900, 2.2)
    words.hit("blast_deep", 1.35, through, 1.05, 0, .1); words.hit("elevator_door", .60, through - .03, .34, 0, .5, high=1500, start=1.8, dies=4); words.hit("door_heavy", .44, through, .50, 0, .4, high=700)

    # ---- and back out of it
    rush(words, pause - .5, pause + .06, .40, (0, 0), 40, 1700, 2.5)
    words.hit("blast_deep", 1.4, pause + .08, 1.0, 0, .1); words.hit("elevator_door", .52, pause + .08, .36, 0, .6, high=1300, start=1.8, dies=3)
    stops = pause + 1.18
    words.hit("steel_deep", .44, stops, .80, -.15, .6, high=1500); words.hit("block", .42, stops, .62, .15, .5, high=1100); words.hit("breaker", .34, stops, .62, 0, .6, high=1300)
    words.hit("door_heavy", .40, stops, .62, 0, .5, high=600); words.hit("blast_deep", 1.8, stops, 1.0, 0, .1); words.hit("steel_a", .36, stops + .02, .26, .5, .9, high=1000)
    dark = pause + 2.05
    words.hit("switch", .42, dark, .50, .2, .8, high=2400); words.hit("door_heavy", .42, dark, .42, .1, .7, high=700); words.hit("breaker", .36, dark + .02, .34, -.1, .8, high=1200)
    words.hit("blast_deep", 1.5, pause + 2.55, .85, 0, .15); words.hit("steel_deep", .36, pause + 2.55, .42, 0, .9, high=1000); words.hit("thunder", .55, pause + 2.7, .22, -.2, .4, high=320, start=2.0)

    # ---- the open air gives it back, soon and from far off; what is on the wall's side of the O rings in the room
    size = battle.dry.shape[1]; t = np.arange(size) / RATE
    def rings(mix, echo, much):
        n = 2 ** int(np.ceil(np.log2(size + echo.shape[1])))
        return mix.dry + much * np.fft.irfft(np.fft.rfft(mix.wet, n) * np.fft.rfft(echo, n), n)[:, :size]
    n = int(2.6 * RATE); q = np.arange(n) / RATE
    yard = np.zeros((2, n))
    for low, high, ring, level in ((40, 200, 2.2, .8), (200, 900, 2.8, 1.0), (900, 2800, 4.4, .6)):
        yard += np.vstack([filtered(rng.normal(size=n), low, high, 3) for _ in range(2)]) * np.exp(-q * ring * 1.8) * level
    yard *= 1 - np.exp(-q * 22)
    for after, level in ((.071, 1.0), (.118, .7), (.173, .8), (.262, .5), (.390, .35)): yard[int(after * 1000) % 2, int(after * RATE)] += level * 26; yard[1 - int(after * 1000) % 2, int((after + .006) * RATE)] += level * 15
    yard = filtered(yard, 40, 3600, 1); yard /= np.sqrt((yard ** 2).sum(axis=1, keepdims=True))
    outside = rings(battle, yard, .42)
    # Through the hole in the wall: dull at first, and all of it once the letter is behind. And the other way about.
    open_ = np.interp(t, [opens, opens + .5, through - .22, through, pause + .02, pause + .30, pause + 1.1, pause + 1.9], [220, 420, 900, 9000, 9000, 1100, 420, 200])
    level = np.interp(t, [opens - .01, opens + .1, through - .2, through, pause + .05, pause + .35, pause + 1.2, dark - .05, dark], [0, .55, .75, 1, 1, .70, .45, .12, 0])
    # Held down under words, one careful round, and a grenade.
    down = np.ones(size)
    def duck(a, b, to, quick=.05, back=.25):
        nonlocal down
        down = np.minimum(down, np.interp(t, [a - quick, a, b, b + back], [1, to, to, 1]))
    for kind, name, extra, a, b in PLAN:
        if kind == "card": duck(a, b - .05, .22)
    a, b = when["shot", "sniper"]; duck(a, b - .05, .10, .02)
    a, b = when["shot", "grenade"]; duck(a, bang + 1.2, .14, .03, .3)
    outside = np.vstack([muffled(c, open_) for c in outside]) * level * down
    room = rings(words, S.walls(rng), .40)
    out = filtered(outside * .95 + room, 27, 11000, 1.5)
    deep = filtered(out, 27, 105)
    out = out + .50 * filtered(np.tanh(deep * 2.4), 85, 330)
    power = np.sqrt(np.maximum(filtered((out ** 2).sum(axis=0), None, 14, 1), 1e-9))
    out *= (np.maximum(power, .42) / .42) ** -.34
    out = np.tanh(out * .85)
    out *= .92 / np.abs(out).max()

    # ---- the film, as it is in the game; it goes on ringing under the way in
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(S.RESOURCES, "Audio", "Intro.ogg"), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    film = np.frombuffer(raw, np.float32).astype(float).reshape(-1, 2).T[:, :int(12.99 * RATE)]
    f = np.arange(film.shape[1]) / RATE
    film = film * np.interp(f, [12.78, 12.985], [1, 0])
    out *= np.interp(t, [into, into + .02], [0, 1])
    out[:, :film.shape[1]] += film
    out *= np.interp(t, [END - .7, END - .02], [1, 0]) ** 1.5
    out = np.clip(out, -.97, .97)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-ar", "48000", "-c:a", "pcm_s16le", path], input=out.T.astype(np.float32).tobytes(), check=True)
    print("sound: %.1f s" % (size / RATE))


if __name__ == "__main__":
    build(json.load(open(sys.argv[1])), sys.argv[2])
