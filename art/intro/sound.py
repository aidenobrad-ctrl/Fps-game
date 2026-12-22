"""
The start-up film's sound, made from nothing but arithmetic and the game's own gun recordings
(Resources/Audio, all CC0: see art/audio/README.md), and cut to the moments in build_intro.py.
Key of D minor, like the menu music that follows it.
"""
import os
import subprocess

import numpy as np

from build_intro import SLAM, LINE, OUT, DARK, SHOT, LOCK, FLY, END, RESOURCES

RATE = 44100
LENGTH = END + 1.5          # what still rings while the menu comes up
rng = np.random.default_rng(20)


def seconds(n):
    return np.arange(int(n * RATE)) / RATE


def note(semitones_from_d2):
    return 73.416 * 2 ** (semitones_from_d2 / 12)


def filtered(x, low=None, high=None, slope=2.0):
    """Between two frequencies, by weighing the spectrum: gentle edges, no ringing to speak of."""
    spectrum = np.fft.rfft(x, axis=-1)
    f = np.fft.rfftfreq(x.shape[-1], 1 / RATE)
    gain = np.ones_like(f)
    if low:
        gain *= 1 / np.sqrt(1 + (low / np.maximum(f, 1e-3)) ** (2 * slope))
    if high:
        gain *= 1 / np.sqrt(1 + (f / high) ** (2 * slope))
    return np.fft.irfft(spectrum * gain, x.shape[-1], axis=-1)


def sweeping_noise(length, centre, width, seed=0):
    """Noise through a band that moves: centre(t) and width(t) in hertz, two poles, sample by sample in blocks."""
    noise = np.random.default_rng(seed).normal(size=int(length * RATE))
    out = np.zeros_like(noise)
    low = band = 0.0
    t = seconds(length)
    c, w = np.broadcast_to(centre(t), t.shape), np.broadcast_to(width(t), t.shape)
    f = 2 * np.sin(np.pi * np.minimum(c, RATE / 6.5) / RATE)
    q = np.clip(w / np.maximum(c, 1), 0.05, 1.8)
    for k in range(len(noise)):
        low += f[k] * band
        band += f[k] * (noise[k] - low - q[k] * band)
        out[k] = band
    return out


def recording(name):
    path = os.path.join(RESOURCES, "Audio", name + ".ogg")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).astype(float)


def pitched(x, by):
    """Played faster or slower."""
    at = np.arange(0, len(x) - 1, by)
    return np.interp(at, np.arange(len(x)), x)


class Mix:
    def __init__(self):
        self.dry = np.zeros((2, int(LENGTH * RATE)))
        self.wet = np.zeros_like(self.dry)

    def add(self, sound, at, gain=1.0, pan=0.0, room=0.0):
        """pan: -1 left to 1 right, one value or one per sample. room: how much goes to the reverb."""
        sound = np.atleast_2d(np.asarray(sound, float))
        start = int(at * RATE)
        n = min(sound.shape[1], self.dry.shape[1] - start)
        if n <= 0:
            return
        if sound.shape[0] == 1:
            angle = (np.broadcast_to(pan, (sound.shape[1],)) + 1) * np.pi / 4
            sound = np.vstack([sound[0] * np.cos(angle), sound[0] * np.sin(angle)]) * 1.2
        self.dry[:, start:start + n] += sound[:, :n] * gain
        self.wet[:, start:start + n] += sound[:, :n] * gain * room


def fade(x, start=0.004, end=0.02):
    x = np.array(x, float)
    a, b = int(start * RATE), int(end * RATE)
    if a:
        x[..., :a] *= np.linspace(0, 1, a)
    if b:
        x[..., -b:] *= np.linspace(1, 0, b)
    return x


def boom(length, top, bottom, drop, decay):
    t = seconds(length)
    pitch = bottom + (top - bottom) * np.exp(-t * drop)
    return np.sin(2 * np.pi * np.cumsum(pitch) / RATE) * np.exp(-t * decay)


def saw(frequency, t, voices=5, spread=0.006, seed=0):
    """Several slightly out-of-tune saws, left and right apart."""
    r = np.random.default_rng(seed)
    out = np.zeros((2, len(t)))
    for v in range(voices):
        f = frequency * (1 + spread * (v / (voices - 1) * 2 - 1) if voices > 1 else 1)
        phase = (f * t + r.random()) % 1
        wave = 2 * phase - 1
        # Rounds off the corner, so high notes do not whistle.
        dt = f / RATE
        edge = phase < dt
        wave[edge] -= 2 * (phase[edge] / dt) - (phase[edge] / dt) ** 2 - 1
        edge = phase > 1 - dt
        x = (phase[edge] - 1) / dt
        wave[edge] -= x * x + 2 * x + 1
        side = v / max(voices - 1, 1)
        out[0] += wave * (1 - 0.75 * side)
        out[1] += wave * (0.25 + 0.75 * side)
    return out / voices


def bell(frequency, length, bright=1.0):
    t = seconds(length)
    out = np.zeros_like(t)
    for ratio, level, decay in ((1, 1, 2.2), (2.0, 0.55, 3.0), (2.76, 0.32 * bright, 4.5), (5.40, 0.20 * bright, 7.0), (8.93, 0.10 * bright, 11.0)):
        out += np.sin(2 * np.pi * frequency * ratio * t) * level * np.exp(-t * decay)
    return fade(out, 0.002, 0.05)


def clang(length, seed, low=170, high=5200, count=26):
    """Struck metal: many partials that belong to no chord."""
    r = np.random.default_rng(seed)
    t = seconds(length)
    out = np.zeros_like(t)
    for _ in range(count):
        f = low * (high / low) ** r.random()
        out += np.sin(2 * np.pi * f * t + r.random() * 6.28) * np.exp(-t * (2.0 + f / 420)) * (0.4 + r.random()) * (low / f) ** 0.25
    return fade(out / count * 3, 0.0005, 0.05)


def crushed(x, bits=4, hold=9):
    held = np.repeat(x[::hold], hold)[:len(x)]
    return np.round(held * 2 ** bits) / 2 ** bits


def build(path):
    mix = Mix()

    # ---- the bits come in
    t = seconds(SLAM)
    drone = sum(np.sin(2 * np.pi * f * t + p) * a for f, p, a in ((note(-12), 0, 1.0), (note(-12) * 1.006, 1, 0.7), (note(-5), 2, 0.4)))
    mix.add(fade(drone * (t / SLAM) ** 1.3, 0.05, 0.01), 0, 0.12, 0, 0.1)
    for side in (-1, 1):
        rush = sweeping_noise(SLAM, lambda s: 260 * (26 ** (s / SLAM)), lambda s: 200 + 2600 * (s / SLAM) ** 2, seed=side + 5)
        mix.add(fade(rush * (t / SLAM) ** 3.2, 0.05, 0.004), 0, 0.13, side * (1 - 0.8 * (t / SLAM) ** 3), 0.22)
    rising = np.sin(2 * np.pi * np.cumsum(note(12) * 2 ** (1.6 * (t / SLAM) ** 2.2)) / RATE)
    mix.add(fade(rising * (t / SLAM) ** 4, 0.05, 0.004), 0, 0.07, 0, 0.4)
    # Bits: tiny square blips, thicker and higher as they gather; blue on the left, white on the right.
    scale = (0, 3, 5, 7, 10)
    at = 0.10
    while at < SLAM - 0.02:
        gather = at / SLAM
        side = -1 if rng.random() < 0.5 else 1
        pitch = note(36 + 12 * int(rng.integers(0, 3)) + scale[int(rng.integers(0, 5))] + (0 if side < 0 else 12))
        s = seconds(0.010 + 0.014 * rng.random())
        blip = np.sign(np.sin(2 * np.pi * pitch * s)) * np.exp(-s * 190)
        mix.add(fade(blip, 0.0005, 0.003), at, 0.030 + 0.055 * gather ** 2, side * (0.95 - 0.7 * gather ** 2) * (0.6 + 0.4 * rng.random()), 0.35)
        at += rng.exponential(1 / (16 + 95 * gather ** 2))
    s = seconds(0.30)
    zap = np.sin(2 * np.pi * np.cumsum(2600 * np.exp(-s * 11) + 300) / RATE) * np.exp(-s * 15) * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 63 * s)))
    mix.add(fade(zap), 0.12, 0.10, 0, 0.8)

    # ---- the two halves meet
    s = seconds(0.6)
    mix.add(np.tanh(boom(1.5, 150, note(-12), 16, 2.6) * 2.4), SLAM, 0.62, 0, 0.12)
    crack = rng.normal(size=len(s)) * np.exp(-s * 38)
    mix.add(fade(filtered(crack, 500, 9000), 0.0003), SLAM, 0.42, 0, 0.6)
    mix.add(np.vstack([clang(1.9, 4), clang(1.9, 9)]), SLAM, 0.46, room=0.7)
    crunch = crushed(filtered(rng.normal(size=int(0.30 * RATE)), 200, 5000), 2, 14) * np.exp(-seconds(0.30) * 14)
    mix.add(fade(crunch, 0.0005), SLAM + 0.012, 0.16, 0, 0.5)

    # ---- the name stands: a wide minor chord, the light passing over it
    length = OUT - SLAM + 0.05
    s = seconds(length)
    swell = np.minimum(s / 0.35, 1) * (0.72 + 0.28 * np.sin(np.pi * np.clip(s / length, 0, 1)))
    chord = sum(saw(note(k), s, seed=k + 40) * a for k, a in ((-12, 0.8), (0, 1.0), (7, 0.8), (12, 0.8), (15, 0.55), (19, 0.5), (24, 0.3)))
    chord = filtered(chord, 45, 1500, 1.4) + 0.5 * filtered(chord, 1500, 5200, 1.2) * np.exp(-((s - (2.47 - SLAM)) / 0.28) ** 2)
    pad = fade(chord * swell, 0.01, 0.01)
    mix.add(pad, SLAM + 0.02, 0.17, room=0.35)
    for k, (step, when) in enumerate(((24, 0.0), (31, 0.13), (36, 0.26))):
        mix.add(bell(note(step), 1.6), LINE + when, 0.085, (-0.4, 0.0, 0.4)[k], 0.8)
    whoosh = sweeping_noise(0.75, lambda u: 500 + 3800 * np.sin(np.pi * np.clip(u / 0.75, 0, 1)) ** 2, lambda u: 1500 + 0 * u, seed=31)
    w = seconds(0.75)
    mix.add(whoosh * np.sin(np.pi * w / 0.75) ** 2, LINE - 0.12, 0.16, 0, 0.5)
    for k in range(13):
        s = seconds(0.012)
        mix.add(fade(rng.normal(size=len(s)) * np.exp(-s * 500), 0.0002, 0.002), LINE + 0.05 + 0.04 * k, 0.07, (-1) ** k * 0.08 * k, 0.3)
    s = seconds(0.9)
    shimmer = sum(np.sin(2 * np.pi * note(48 + k) * s * (1 + 0.0007 * j) + j) for j, k in enumerate((0, 3, 7, 12, 15, 19))) * np.sin(np.pi * s / 0.9) ** 2
    mix.add(shimmer, 2.05, 0.011, np.linspace(-0.9, 0.9, len(s)), 0.7)

    # ---- it breaks up: what was playing, cut into pieces and stuttered, then the power going
    so_far = mix.dry.copy()
    cut, end = int(OUT * RATE), int(DARK * RATE)
    mix.dry[:, cut:] *= 0
    mix.wet[:, cut:] *= 0
    at, piece = cut, int(RATE / 30)
    source = int((SLAM + 0.02) * RATE)
    while at < end:
        n = min(piece * int(rng.integers(1, 3)), end - at)
        take = source + int(rng.integers(0, int(0.55 * RATE)))
        part = so_far[:, take:take + n] * (0.9 if rng.random() < 0.8 else 0.0)
        if rng.random() < 0.5:
            part = np.vstack([crushed(part[0], 4, 12), crushed(part[1], 4, 12)])
        mix.dry[:, at:at + n] += fade(part, 0.001, 0.001) * 0.60 * (1 - (at - cut) / (end - cut)) ** 0.7
        mix.wet[:, at:at + n] += part * 0.15
        at += n
    s = seconds(DARK - OUT)
    fall = np.sin(2 * np.pi * np.cumsum(1400 * np.exp(-s * 9) + 38) / RATE)
    mix.add(fade(np.tanh(fall * 2) * np.minimum(s / 0.1, 1) * (1 - (s / s[-1]) ** 6), 0.005, 0.01), OUT, 0.15, 0, 0.35)
    s = seconds(0.10)
    mix.add(fade(np.sin(2 * np.pi * 7800 * s) * np.exp(-s * 45)), DARK - 0.06, 0.05, 0, 0.5)

    # ---- a round goes home, a breath, and the shot
    mix.add(recording("Sfx/ReloadEnd1"), DARK - 0.09, 0.50, 0.15, 0.35)
    for name, gain, by, pan in (("Guns/ak47/near1", 0.75, 0.82, -0.25), ("Guns/tikka/near1", 0.85, 0.74, 0.25), ("Guns/pump/near1", 0.60, 0.80, 0.0)):
        x = pitched(recording(name), by)
        mix.add(x / np.abs(x).max(), SHOT, gain, pan, 0.55)
    x = pitched(recording("Sfx/Explosion1"), 0.8)
    mix.add(x / np.abs(x).max(), SHOT + 0.004, 0.42, 0, 0.3)
    mix.add(np.tanh(boom(2.0, 170, note(-24) * 1.0, 13, 2.0) * 3.0), SHOT, 0.62, 0, 0.1)
    mix.add(np.vstack([clang(2.4, 21, 120, 3800), clang(2.4, 22, 120, 3800)]), SHOT + 0.05, 0.40, room=0.8)

    # ---- the name of the game: low brass under it, dying away
    length = 2.1
    s = seconds(length)
    brass = sum(saw(note(k), s, 7, 0.009, seed=k + 80) * a for k, a in ((-24, 1.0), (-12, 1.0), (-5, 0.6), (0, 0.8), (7, 0.4), (12, 0.35)))
    open_ = np.exp(-s * 2.1)
    brass = filtered(brass, 30, 420, 1.3) + 0.8 * filtered(brass, 420, 3200, 1.0) * open_
    brass = np.tanh(brass * 2.2) * np.minimum(s / 0.03, 1) * np.exp(-s * 0.85)
    mix.add(fade(brass, 0.005, 0.25), SHOT + 0.07, 0.24, room=0.45)

    # ---- the crosshair locks on
    for when, step in ((-0.16, 36), (-0.08, 36), (0.0, 43)):
        s = seconds(0.09 if when < 0 else 0.22)
        tone = (np.sin(2 * np.pi * note(step) * s) + 0.35 * np.sign(np.sin(2 * np.pi * note(step) * s))) * np.exp(-s * (40 if when < 0 else 16))
        mix.add(fade(tone, 0.001, 0.01), LOCK + when, 0.055 if when < 0 else 0.11, 0.2, 0.5)
    s = seconds(0.85)
    shimmer = sum(np.sin(2 * np.pi * note(48 + k) * s * (1 + 0.0009 * j) + j) for j, k in enumerate((0, 7, 12, 14, 19))) * np.sin(np.pi * s / 0.85) ** 2
    mix.add(shimmer, 4.36, 0.010, np.linspace(-0.9, 0.9, len(s)), 0.7)

    # ---- through the O
    length = END - FLY + 0.55
    peak = END - FLY - 0.10
    u = seconds(length)
    shape = np.where(u < peak, np.clip(u / peak, 0, 1) ** 2.6, np.exp(-np.maximum(u - peak, 0) * 9))
    for side in (-1, 1):
        rush = sweeping_noise(length, lambda x: np.where(x < peak, 180 * 26 ** np.clip(x / peak, 0, 1), 4700 * np.exp(-np.maximum(x - peak, 0) * 7) + 160), lambda x: 1500 + 0 * x, seed=60 + side)
        mix.add(fade(rush * shape, 0.02, 0.05), FLY, 0.24, side * np.clip(0.2 + 0.8 * u / peak, 0, 1), 0.3)
    pull = np.sin(2 * np.pi * np.cumsum(np.where(u < peak, 45 + 75 * np.clip(u / peak, 0, 1) ** 2, 120 * np.exp(-np.maximum(u - peak, 0) * 6) + 36)) / RATE)
    mix.add(fade(np.tanh(pull * 1.6) * shape, 0.02, 0.05), FLY, 0.26)

    # ---- a hall round all of it, then as loud as it goes without breaking
    t = seconds(2.2)
    hall = np.vstack([np.random.default_rng(k).normal(size=len(t)) for k in (1, 2)]) * np.exp(-t * 3.1)
    hall = filtered(hall, 160, 5200, 1.0)
    hall[:, :int(0.012 * RATE)] = 0
    hall /= np.sqrt((hall ** 2).sum(axis=1, keepdims=True))
    size = mix.dry.shape[1]
    n = 2 ** int(np.ceil(np.log2(size + hall.shape[1])))
    reverb = np.fft.irfft(np.fft.rfft(mix.wet, n) * np.fft.rfft(hall, n), n)[:, :size]
    # The dark before the shot is dark: the hall is hushed for it.
    hush = np.ones(size)
    a, b = int((DARK - 0.05) * RATE), int(SHOT * RATE)
    hush[a:b] = np.maximum(np.linspace(1, 0.0, b - a), 0.12)
    out = filtered(mix.dry + reverb * 0.75 * hush, 28)
    out = np.tanh(out * 1.1)
    out *= 0.93 / np.abs(out).max()
    out = fade(out, 0.002, 0.5)

    raw = out.T.astype(np.float32).tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:a", "+bitexact",
                    "-c:a", "libvorbis", "-q:a", "6", path], input=raw, check=True)
    print("sound: %.1f s" % (size / RATE))


if __name__ == "__main__":
    build(os.path.join(RESOURCES, "Audio", "Intro.ogg"))
