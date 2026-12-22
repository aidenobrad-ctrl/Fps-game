"""
The start-up film's sound, made from nothing but arithmetic and the game's own gun recordings
(Resources/Audio, all CC0: see art/audio/README.md), and cut to the moments in build_intro.py.
Key of D minor, like the menu music that follows it.
"""
import os
import subprocess

import numpy as np

from build_intro import RAKE, SLAM, LINE, OUT, DARK, COCK, SHOT, LOCK, FLY, END, RESOURCES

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

    def heart(at, gain):
        """Two dull knocks, felt more than heard."""
        for after, level, top in ((0.0, 1.0, 74), (0.235, 0.62, 62)):
            thump = np.tanh(boom(0.42, top, 41, 26, 11) * 1.7)
            mix.add(fade(thump, 0.006, 0.08), at + after, gain * level, 0, 0.18)
            s = seconds(0.09)
            mix.add(fade(filtered(rng.normal(size=len(s)) * np.exp(-s * 60), 90, 420), 0.002, 0.02), at + after, gain * level * 0.5, 0, 0.15)

    # ---- in the dark: something low, a heart, and a thin light along cold metal
    hold = SLAM - 0.17                 # it all stops just short of the blow
    t = seconds(hold)
    grow = (t / hold)
    drone = sum(np.sin(2 * np.pi * f * t + p) * a for f, p, a in ((note(-12), 0, 1.0), (note(-12) * 1.008, 1, 0.8), (note(-5), 2, 0.30), (note(0) * 1.003, 3, 0.35), (note(1), 4, 0.22)))
    mix.add(fade(np.tanh(drone * 0.9) * (0.25 + 0.75 * grow ** 1.4), 0.5, 0.05), 0, 0.20, 0, 0.25)
    wind = filtered(rng.normal(size=(2, len(t))), 90, 520, 1.6)
    mix.add(fade(wind * (0.3 + 0.7 * grow ** 1.2) * (1 + 0.35 * np.sin(2 * np.pi * 0.7 * t)), 0.6, 0.06), 0, 0.10, room=0.3)
    for at, gain in ((0.45, 0.34), (1.42, 0.42), (2.32, 0.52)):
        heart(at, gain)
    # Bowed metal, following the light from left to right: notes that rub against each other.
    length = hold - RAKE
    u = seconds(length)
    along = u / length
    bowed = np.zeros_like(u)
    r = np.random.default_rng(77)
    for f in (note(24), note(25) * 1.004, note(31) * 0.997, note(36) * 1.01, note(43) * 1.004):
        waver = 1 + 0.0035 * np.sin(2 * np.pi * (3.1 + r.random() * 2) * u + r.random() * 6)
        glide = 2 ** (along ** 2.4 / 12 * 1.5)
        bowed += np.sin(2 * np.pi * np.cumsum(f * waver * glide) / RATE + r.random() * 6) * (0.5 + 0.5 * np.sin(2 * np.pi * (0.5 + r.random()) * u + r.random() * 6)) * (note(24) / f) ** 0.8
    mix.add(fade(bowed * along ** 1.6, 0.3, 0.05), RAKE, 0.050, -0.75 + 1.5 * along, 0.9)
    strings = saw(note(12) * 1.0, u, 7, 0.008, seed=5) + 0.8 * saw(note(13), u, 7, 0.008, seed=6)
    mix.add(fade(filtered(strings, 180, 1500, 1.3) * (0.10 + 0.90 * along ** 2.6) * (0.75 + 0.25 * np.sin(2 * np.pi * (5 + 4 * along) * u)), 0.4, 0.035), RAKE, 0.115, room=0.45)

    # ---- struck: one blow, like a steel door
    mix.add(np.tanh(boom(2.6, 118, note(-24) * 1.0, 9, 1.55) * 2.8), SLAM, 0.52, 0, 0.12)
    s = seconds(0.7)
    mix.add(fade(filtered(rng.normal(size=len(s)) * np.exp(-s * 26), 70, 1500), 0.0004, 0.05), SLAM, 0.50, 0, 0.55)
    mix.add(np.vstack([clang(3.0, 4, 82, 1900, 30), clang(3.0, 9, 82, 1900, 30)]), SLAM, 0.50, room=0.8)

    # ---- the name stands under the lamp: low, open, and not in a hurry
    length = OUT - SLAM + 0.30
    s = seconds(length)
    chord = sum(saw(note(k), s, seed=k + 60) * a for k, a in ((-24, 0.9), (-12, 1.0), (-5, 0.55), (0, 0.65), (7, 0.28), (12, 0.16)))
    chord = filtered(chord, 32, 520, 1.5)
    hum = np.sin(2 * np.pi * 100 * s) * 0.05 + np.sin(2 * np.pi * 200 * s) * 0.02        # the lamp's
    gone = np.where(s < OUT - SLAM, 1.0, np.exp(-np.maximum(s - (OUT - SLAM), 0) * 22))
    mix.add(fade((chord * np.minimum(s / 0.9, 1) * (0.85 + 0.15 * np.sin(2 * np.pi * 0.35 * s)) + hum) * gone, 0.02, 0.05), SLAM + 0.02, 0.24, room=0.3)
    for step, gain in ((-12, 0.20), (0, 0.13), (12, 0.055), (15, 0.030)):
        mix.add(bell(note(step), 2.6, 0.4), LINE, gain, 0.1, 0.6)

    # ---- the lamp is cut
    x = pitched(recording("Sfx/ReloadStart1"), 0.55)
    mix.add(x / np.abs(x).max(), OUT - 0.02, 0.42, 0, 0.6)
    s = seconds(0.8)
    mix.add(fade(np.tanh(np.sin(2 * np.pi * np.cumsum(118 * np.exp(-s * 3.4) + 24) / RATE) * 2) * np.exp(-s * 4.0), 0.004, 0.1), OUT, 0.30, 0, 0.35)

    # ---- the wait: a heart, a round going home, a breath held, and nothing at all
    still = SHOT - 0.20
    u = seconds(still - DARK)
    low = np.sin(2 * np.pi * note(-12) * u) + 0.8 * np.sin(2 * np.pi * note(-12) * 1.012 * u)
    mix.add(fade(low * (0.35 + 0.65 * u / u[-1]), 0.3, 0.05), DARK, 0.10, 0, 0.1)
    thin = np.sin(2 * np.pi * note(37) * u) + np.sin(2 * np.pi * note(38) * 1.003 * u)
    mix.add(fade(thin * (u / u[-1]) ** 2.2, 0.2, 0.012), DARK, 0.020, np.linspace(-0.4, 0.5, len(u)), 0.5)
    heart(DARK + 0.06, 0.40)
    heart(DARK + 0.92, 0.50)
    mix.add(recording("Sfx/ReloadEnd1"), COCK - 0.09, 0.62, 0.12, 0.55)
    s = seconds(0.46)
    breath = filtered(rng.normal(size=len(s)), 420, 2600, 1.4) * np.sin(np.pi * np.clip(s / 0.46, 0, 1) ** 0.75) ** 2
    mix.add(fade(breath, 0.03, 0.03), still - 0.48, 0.050, -0.1, 0.12)

    # ---- the shot
    for name, gain, by, pan in (("Guns/ak47/near1", 0.75, 0.82, -0.25), ("Guns/tikka/near1", 0.85, 0.74, 0.25), ("Guns/pump/near1", 0.60, 0.80, 0.0)):
        x = pitched(recording(name), by)
        mix.add(x / np.abs(x).max(), SHOT, gain, pan, 0.55)
    x = pitched(recording("Sfx/Explosion1"), 0.8)
    mix.add(x / np.abs(x).max(), SHOT + 0.004, 0.42, 0, 0.3)
    mix.add(np.tanh(boom(2.0, 170, note(-24) * 1.0, 13, 2.0) * 3.0), SHOT, 0.62, 0, 0.1)
    mix.add(np.vstack([clang(2.4, 21, 120, 3800), clang(2.4, 22, 120, 3800)]), SHOT + 0.05, 0.40, room=0.8)

    # ---- the name of the game: low brass under it, dying away
    length = 2.6
    s = seconds(length)
    brass = sum(saw(note(k), s, 7, 0.009, seed=k + 80) * a for k, a in ((-24, 1.0), (-12, 1.0), (-5, 0.6), (0, 0.8), (7, 0.4), (12, 0.35)))
    open_ = np.exp(-s * 2.1)
    brass = filtered(brass, 30, 420, 1.3) + 0.8 * filtered(brass, 420, 3200, 1.0) * open_
    brass = np.tanh(brass * 2.2) * np.minimum(s / 0.03, 1) * np.exp(-s * 0.75)
    mix.add(fade(brass, 0.005, 0.25), SHOT + 0.07, 0.24, room=0.45)

    # ---- the crosshair locks on
    for when, step in ((-0.16, 36), (-0.08, 36), (0.0, 43)):
        s = seconds(0.09 if when < 0 else 0.22)
        tone = (np.sin(2 * np.pi * note(step) * s) + 0.35 * np.sign(np.sin(2 * np.pi * note(step) * s))) * np.exp(-s * (40 if when < 0 else 16))
        mix.add(fade(tone, 0.001, 0.01), LOCK + when, 0.055 if when < 0 else 0.11, 0.2, 0.5)
    s = seconds(0.85)
    shimmer = sum(np.sin(2 * np.pi * note(48 + k) * s * (1 + 0.0009 * j) + j) for j, k in enumerate((0, 7, 12, 14, 19))) * np.sin(np.pi * s / 0.85) ** 2
    mix.add(shimmer, LOCK + 0.15, 0.006, np.linspace(-0.9, 0.9, len(s)), 0.7)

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
    # Nothing at all, just before the shot: the hall is hushed for it.
    hush = np.ones(size)
    a, b = int((SHOT - 0.24) * RATE), int(SHOT * RATE)
    hush[a:b] = np.maximum(np.linspace(1, 0.0, b - a), 0.05)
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
