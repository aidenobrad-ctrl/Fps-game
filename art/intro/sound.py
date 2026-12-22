"""
The start-up film's sound, cut to the moments in build_intro.py.

There is no music in it and nothing is synthesised: every sound is a recording (the ones in
recordings/, see its README, and the game's own guns and footsteps), slowed down so that it
drops in pitch and gains weight, in one concrete room. Somebody walking in, and the breaker; a
magazine home and a bolt forward in the dark, then one gun after another, each with its own voice
and each sooner than the last; an empty case on the floor; a hammer going back; the last shot, a
ton of steel slamming home; and a large room opening up around it as its lamps are struck.
"""
import os
import subprocess

import numpy as np

from build_intro import SLAM, LINE, OUT, DARK, MAG, BOLT, READY, ONE, FIVE, AIM, HAMMER, SHOT, HOME, FLY, SWAP, BENCH, RACK, END, CUTS, RESOURCES

RATE = 44100
LENGTH = END + 1.8          # what still rings while the menu comes up
HERE = os.path.dirname(os.path.abspath(__file__))
_read = {}


def recording(name):
    """One of the recordings here, or one of the game's own (with a folder in its name)."""
    if name not in _read:
        path = os.path.join(RESOURCES, "Audio", name + ".ogg") if "/" in name else os.path.join(HERE, "recordings", name + ".ogg")
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], check=True, capture_output=True).stdout
        x = np.frombuffer(raw, np.float32).astype(float)
        _read[name] = x / np.abs(x).max()
    return _read[name]


def slowed(x, by):
    """Played slower (below 1), and so lower. by: one speed, or one for every moment of the result."""
    at = np.cumsum(np.broadcast_to(by, (int(len(x) / np.min(by)),)))
    at = at[at < len(x) - 1]
    return np.interp(at, np.arange(len(x)), x)


def filtered(x, low=None, high=None, slope=2.0):
    """Between two frequencies, with gentle edges."""
    n = x.shape[-1]
    spectrum = np.fft.rfft(x, axis=-1)
    f = np.fft.rfftfreq(n, 1 / RATE)
    gain = np.ones_like(f)
    if low:
        gain *= 1 / np.sqrt(1 + (low / np.maximum(f, 1e-3)) ** (2 * slope))
    if high:
        gain *= 1 / np.sqrt(1 + (f / high) ** (2 * slope))
    return np.fft.irfft(spectrum * gain, n, axis=-1)


def fade(x, start=0.004, end=0.05):
    x = np.array(x, float)
    a, b = min(int(start * RATE), len(x)), min(int(end * RATE), len(x))
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b) ** 1.5
    return x


def lands(x):
    """When a recording's blow lands: the first moment it is nearly as loud as it gets."""
    return int(np.argmax(np.abs(x) > 0.55 * np.abs(x).max()))


def looped(x, length):
    """As long as is wanted, each pass laid over the end of the last."""
    n, over = int(length * RATE), int(0.8 * RATE)
    out = np.zeros(n + len(x))
    at = 0
    body = x.copy()
    body[:over] *= np.sin(np.linspace(0, np.pi / 2, over))
    body[-over:] *= np.cos(np.linspace(0, np.pi / 2, over))
    while at < n:
        out[at:at + len(body)] += body
        at += len(body) - over
    return out[over // 2:over // 2 + n]


class Mix:
    def __init__(self):
        self.dry = np.zeros((2, int(LENGTH * RATE)))
        self.wet = np.zeros_like(self.dry)

    def add(self, x, at, gain=1.0, pan=0.0, room=0.3):
        """pan: -1 left to 1 right. room: how much of it the walls give back."""
        start = int(round(at * RATE))
        if start < 0:
            x, start = x[-start:], 0
        n = min(len(x), self.dry.shape[1] - start)
        if n <= 0:
            return
        angle = (np.broadcast_to(pan, (len(x),))[:n] + 1) * np.pi / 4
        both = np.vstack([x[:n] * np.cos(angle), x[:n] * np.sin(angle)]) * 1.2 * gain
        self.dry[:, start:start + n] += both
        self.wet[:, start:start + n] += both * room

    def hit(self, name, by, at, gain, pan=0.0, room=0.3, low=None, high=None, start=0.0, length=None, dies=0.0):
        """A recording, slowed, with its blow landing exactly on a moment. start, length: which part of it. dies: how fast it is hushed after the blow."""
        x = recording(name)[int(start * RATE):]
        if length:
            x = x[:int(length * RATE)]
        x = slowed(x, by)
        if low or high:
            x = filtered(x, low, high)
        x = fade(x / np.abs(x).max(), 0.0008, min(0.35, len(x) / RATE * 0.4))
        blow = lands(x)
        if dies:
            x = x * np.exp(-np.maximum(np.arange(len(x)) - blow, 0) / RATE * dies)
        self.add(x, at - blow / RATE, gain, pan, room)


def walls(rng):
    """The room: concrete, large and bare. Its first echoes, then a tail whose lows last longest."""
    n = int(3.6 * RATE)
    t = np.arange(n) / RATE
    out = np.zeros((2, n))
    for low, high, ring, level in ((30, 160, 2.3, 0.75), (160, 600, 2.0, 1.0), (600, 1900, 2.7, 0.75), (1900, 5200, 5.0, 0.35)):
        out += np.vstack([filtered(rng.normal(size=n), low, high, 3) for _ in range(2)]) * np.exp(-t * ring * 1.9) * level
    out *= 1 - np.exp(-t * 40)
    for k, (after, level) in enumerate(((0.017, 1.0), (0.029, 0.8), (0.043, 0.7), (0.061, 0.55), (0.084, 0.45), (0.113, 0.33))):
        at = int(after * RATE)
        out[k % 2, at] += level * 22
        out[1 - k % 2, at + 190] += level * 14
    out = filtered(out, 34, 4200, 1.0)
    return out / np.sqrt((out ** 2).sum(axis=1, keepdims=True))


def shot(mix, at, gain, pan, lead, second, dies, by=0.62, weight=1.0, room=1.0):
    """One shot, in a closed room: the crack, the slam under it, and the pressure. room: how much of it the walls give back."""
    mix.hit(lead, by, at, 0.86 * gain, pan, 0.55 * room)
    mix.hit(second, by * 0.81, at, 0.55 * gain, pan * 0.5, 0.45 * room, high=2600)
    mix.hit("Guns/tikka/near1", 0.80, at, 0.95 * gain * weight, 0, 0.25, high=420)
    mix.hit("blast_deep", 2.3, at, 1.15 * gain * weight, 0, 0.10)
    mix.hit("Sfx/Explosion1", 0.62, at + 0.004, 0.56 * gain * weight, -pan * 0.4, 0.35 * room, high=1500, dies=dies)
    mix.hit("wreck", 0.55, at + 0.006, 0.36 * gain * weight, pan, 0.50 * room, high=1800, dies=dies)
    # The street outside giving it back.
    mix.hit("Guns/mossberg/far1", 0.46, at + 0.09, 0.24 * gain * weight * room, -pan, 0.65, high=1100)


def build(path):
    rng = np.random.default_rng(20)
    mix = Mix()

    # ---- the room itself, all the way through: something large, running, a long way below
    bed = filtered(slowed(recording("rumble"), 0.55), 26, 210)
    bed = looped(bed / np.abs(bed).max(), LENGTH)
    t = np.arange(len(bed)) / RATE
    level = np.interp(t, [0, 1.1, SLAM - 0.2, SLAM, OUT, DARK, READY, ONE, FIVE, AIM, SHOT - 0.35, SHOT - 0.05, SHOT, FLY, END - 0.35, END + 1.7],
                      [0, 0.30, 0.62, 0.40, 0.40, 0.34, 0.62, 0.30, 0.36, 0.34, 0.66, 0.08, 0.45, 0.40, 0.75, 0])
    mix.add(bed * level, 0, 0.13, 0, 0.1)

    # ---- in the dark: a door, a long way off; then somebody walking in
    mix.hit("elevator_door", 0.46, 0.30, 0.20, -0.5, 1.6, high=620, start=1.7)
    for k, (at, gain, pan) in enumerate(((0.80, 0.17, -0.60), (1.39, 0.22, -0.42), (1.96, 0.27, -0.22), (2.48, 0.31, -0.04))):
        mix.hit("Sfx/Footstep%d" % (k % 6 + 1), 0.58, at, gain, pan, 0.75, high=1700)
        mix.hit("door_thud", 0.62, at, gain * 0.62, pan, 0.45, high=190)

    # ---- the breaker is thrown, and something hums
    mix.hit("breaker", 0.46, SLAM, 0.78, 0.1, 0.7)
    mix.hit("steel_deep", 0.60, SLAM, 0.72, -0.1, 0.55, high=1700)
    mix.hit("door_heavy", 0.50, SLAM, 0.66, 0, 0.5, high=900)
    mix.hit("steel_c", 0.42, SLAM + 0.01, 0.34, 0.35, 0.9, high=1300)
    mix.hit("blast_deep", 2.0, SLAM, 0.62, 0, 0.1)
    hum = recording("generator")
    on = OUT - SLAM
    n = int((on + 1.3) * RATE)
    s = np.arange(n) / RATE
    speed = np.where(s < on, 0.36 + 0.16 * (1 - np.exp(-s * 5)), 0.52 * np.exp(-np.maximum(s - on, 0) * 2.3) + 0.03)
    x = filtered(np.interp(np.cumsum(speed), np.arange(len(hum)), hum), 38, 520)
    x = x / np.abs(x).max() * (1 - np.exp(-s * 5)) * np.exp(-np.maximum(s - on, 0) * 2.4)
    mix.add(fade(x, 0.02, 0.2), SLAM + 0.03, 0.105, 0, 0.25)
    mix.hit("thunder", 0.60, LINE + 0.55, 0.10, 0.5, 0.6, high=240, start=2.0, length=4.0)

    # ---- and cut
    mix.hit("switch", 0.42, OUT, 0.50, 0.2, 0.8, high=2400)
    mix.hit("door_heavy", 0.42, OUT, 0.55, 0.1, 0.6, high=700)
    mix.hit("breaker", 0.36, OUT + 0.02, 0.42, -0.1, 0.7, high=1200)

    # ---- hands, in the dark: a magazine pushed home, a bolt let go, a pistol brought up
    mix.hit("Sfx/MagazineIn1", 0.62, MAG, 0.62, -0.15, 0.40, high=3600)
    mix.hit("block", 0.62, MAG, 0.46, -0.1, 0.40, high=1300)
    mix.hit("door_thud", 0.72, MAG, 0.44, 0, 0.35, high=260)
    mix.hit("Sfx/BoltBack2", 0.66, BOLT - 0.13, 0.36, 0.2, 0.40, high=3400)
    mix.hit("Sfx/BoltForward2", 0.62, BOLT, 0.66, 0.2, 0.45, high=3600)
    mix.hit("steel_deep", 0.90, BOLT, 0.26, 0.15, 0.40, high=1500)
    mix.hit("door_thud", 0.72, BOLT, 0.42, 0.05, 0.35, high=260)
    mix.hit("Sfx/Footstep5", 0.60, READY + 0.05, 0.24, -0.2, 0.5, high=1500)

    # ---- one gun after another, each closer on the last
    voices = {
        "pistol": ("Guns/m1911/near1", "Guns/m45/near1", 0.62, 0.74), "shotgun": ("Guns/pump/near1", "Guns/model12/near1", 0.60, 0.84),
        "carbine": ("Guns/ar15/near1", "Guns/ar15/near2", 0.74, 0.62), "lmg": ("Guns/mosin/near2", "Guns/ak47/near3", 0.72, 0.64),
        "smg": ("Guns/m45/near2", "Guns/ppq/near1", 0.80, 0.56), "rifle": ("Guns/ak47/near1", "Guns/ak47/near2", 0.70, 0.66),
        "sniper": ("Guns/tikka/near1", "Guns/mosin/near1", 0.50, 1.02),
    }
    for name, start, fires, *_ in CUTS:
        name, turned = name.lstrip("-"), name.startswith("-")
        if name not in voices:
            continue
        lead, second, by, gain = voices[name]
        side = -0.4 if (name in ("pistol", "carbine", "sniper", "smg")) != turned else 0.4
        for k, at in enumerate(fires):
            shot(mix, at, gain * (1 - 0.06 * k), side, lead, second, 2.6 if name == "sniper" else 6.5, by * (1 + 0.015 * k), 1.1 if name == "sniper" else 0.8, 1.0 if name in ("pistol", "sniper") else 0.45)
    # (The camera swinging from one to the next: a breath of air, pulled in towards each.)
    air = filtered(slowed(recording("stone_door"), 0.9), 180, 1500)
    for name, start, fires, *_ in CUTS[5:13]:
        s = np.arange(int(0.16 * RATE)) / RATE
        mix.add(fade(air[:len(s)] / np.abs(air[:len(s)]).max() * (s / 0.16) ** 2.5, 0.01, 0.02), start - 0.14, 0.16, 0, 0.3)

    # ---- its empty case, going round on the floor; and a hammer, drawn back
    for k, (after, gain) in enumerate(((0.60, 0.23), (0.84, 0.16), (0.99, 0.11), (1.09, 0.072), (1.15, 0.050), (1.19, 0.033))):
        mix.hit(("clink_b", "clink_a", "clink_c")[k % 3], 0.44 + 0.015 * k, FIVE + after, gain, -0.25 + 0.05 * k, 0.55, high=3200)
    mix.hit("Sfx/Footstep2", 0.50, AIM + 0.08, 0.24, 0.1, 0.6, high=1300)
    mix.hit("Sfx/BoltBack1", 0.50, HAMMER, 0.44, 0.12, 0.45, high=3000)
    mix.hit("switch", 0.40, HAMMER, 0.32, 0.12, 0.45, high=2200)
    mix.hit("door_thud", 0.62, HAMMER, 0.26, 0.05, 0.30, high=230)

    # ---- the last one, straight at you
    shot(mix, SHOT, 1.15, 0.12, "Guns/revolver/near1", "Guns/pump/near1", 0.7, 0.55)
    mix.hit("Guns/tikka/near2", 0.44, SHOT, 0.62, -0.2, 0.6, high=2200)
    mix.hit("quake", 0.55, SHOT + 0.12, 0.24, 0, 0.2, high=300, dies=0.6)
    mix.hit("thunder", 0.62, SHOT + 0.75, 0.20, -0.3, 0.3, high=380, start=2.2, length=5.0)

    # ---- the word slams home: steel, a lot of it, stopping dead; and the guns on the wall rattle
    mix.hit("elevator_door", 0.55, HOME, 0.72, 0.1, 0.5, high=1500, start=1.8)
    mix.hit("steel_deep", 0.44, HOME, 0.95, -0.15, 0.5, high=1500)
    mix.hit("block", 0.42, HOME, 0.75, 0.15, 0.45, high=1100)
    mix.hit("breaker", 0.34, HOME, 0.72, 0, 0.5, high=1300)
    mix.hit("door_heavy", 0.40, HOME + 0.005, 0.70, 0, 0.4, high=600)
    mix.hit("blast_deep", 1.9, HOME, 1.05, 0, 0.1)
    mix.hit("steel_a", 0.36, HOME + 0.01, 0.30, 0.5, 0.8, high=1000)
    mix.hit("steel_b", 0.33, HOME + 0.02, 0.28, -0.5, 0.8, high=900)
    for k, (name, after, pan) in enumerate((("Sfx/BoltForward3", 0.07, -0.7), ("Sfx/MagazineOut1", 0.13, 0.7), ("Sfx/BoltForward1", 0.20, 0.3))):
        mix.hit(name, 0.52, HOME + after, 0.15 - 0.03 * k, pan, 0.6, high=2400)
    # The lamp over it, coming up.
    n = int((FLY - HOME + 1.1) * RATE)
    s = np.arange(n) / RATE
    x = filtered(np.interp(np.cumsum(0.30 + 0.20 * (1 - np.exp(-s * 1.6))), np.arange(len(hum)), hum), 38, 420)
    mix.add(fade(x / np.abs(x).max() * (1 - np.exp(-s * 1.6)), 0.05, 1.0), HOME, 0.080, 0, 0.25)

    # ---- the camera pulls back: a great weight of air, moving past; the lamp over the wall drops
    # out and is back; and the two that hang there are struck, one after the other
    into = END - FLY
    drag = filtered(looped(slowed(recording("stone_door"), 0.34), into + 0.5), 30, 760)
    s = np.arange(len(drag)) / RATE
    swell = np.sin(np.pi * np.clip(s / (into * 0.98), 0, 1)) ** 1.6
    mix.add(drag / np.abs(drag).max() * swell, FLY, 0.20, np.interp(s, [0, into], [0.25, -0.45]), 0.45)
    quake = filtered(slowed(recording("quake"), 0.75), 28, 380)[:int((into + 0.5) * RATE)]
    s = np.arange(len(quake)) / RATE
    mix.add(quake / np.abs(quake).max() * np.sin(np.pi * np.clip(s / (into * 0.98), 0, 1)) ** 1.6, FLY, 0.24, np.interp(s, [0, into], [0.2, -0.4]), 0.2)
    mix.hit("switch", 0.46, SWAP - 0.05, 0.34, -0.3, 0.8, high=2000)
    mix.hit("door_thud", 0.60, SWAP - 0.05, 0.30, -0.2, 0.4, high=240)
    for at, pan, gain in ((SWAP + 0.05, -0.4, 0.36), (BENCH, 0.10, 0.52), (RACK, 0.60, 0.46)):
        mix.hit("breaker", 0.46, at, 0.62 * gain, pan, 0.9, high=1900)
        mix.hit("steel_deep", 0.62, at, 0.60 * gain, pan, 0.6, high=1500)
        mix.hit("door_heavy", 0.50, at, 0.70 * gain, pan, 0.5, high=700)
        mix.hit("blast_deep", 2.2, at, 0.70 * gain, 0, 0.1)
        # The lamp itself, catching.
        n = int((END + 1.4 - at) * RATE)
        s = np.arange(n) / RATE
        x = filtered(np.interp(np.cumsum(0.42 + 0.14 * (1 - np.exp(-s * 9))), np.arange(len(hum)), hum), 45, 620)
        lit = np.where(s < 0.05, 0.9, np.where(s < 0.19, 0.25, 1.0)) * np.exp(-np.maximum(s - 0.3, 0) * 1.7)
        mix.add(fade(x / np.abs(x).max() * lit, 0.004, 0.4), at, 0.10, pan, 0.35)

    # ---- the walls, then everything pressed together the way loud things are
    size = mix.dry.shape[1]
    echo = walls(rng)
    n = 2 ** int(np.ceil(np.log2(size + echo.shape[1])))
    back = np.fft.irfft(np.fft.rfft(mix.wet, n) * np.fft.rfft(echo, n), n)[:, :size]
    # The room holds its breath before the last shot.
    t = np.arange(size) / RATE
    hush = 1 - 0.85 * np.clip((t - (SHOT - 0.40)) / 0.32, 0, 1) * (t < SHOT)
    out = filtered(mix.dry + back * 0.40 * hush, 27, 9000, 1.5)
    # The very lowest notes, which small speakers cannot play, made audible by their own overtones.
    deep = filtered(out, 27, 105)
    out = out + 0.55 * filtered(np.tanh(deep * 2.6), 85, 330)
    # A slow hand on the volume: quick to pull down, slow to let up.
    power = np.sqrt(np.maximum(filtered((out ** 2).sum(axis=0), None, 14, 1), 1e-9))
    out *= (np.maximum(power, 0.42) / 0.42) ** -0.30
    out = np.tanh(out * 0.80)
    out *= 0.94 / np.abs(out).max()
    out[:, -int(0.9 * RATE):] *= np.linspace(1, 0, int(0.9 * RATE)) ** 1.5

    raw = out.T.astype(np.float32).tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                    "-c:a", "libvorbis", "-q:a", "6", path], input=raw, check=True)
    print("sound: %.1f s" % (size / RATE))


if __name__ == "__main__":
    build(os.path.join(RESOURCES, "Audio", "Intro.ogg"))
