"""Synthesised sound effects (no downloads): whoosh, pop, ding, tick, riser, drain tone, timed to each scene type."""
import numpy as np

SR = 24000
RNG = np.random.default_rng(11)


def _env(n, a=0.01, r=0.1):
    e = np.ones(n, np.float32)
    na, nr = max(1, int(a * SR)), max(1, int(r * SR))
    e[:na] = np.linspace(0, 1, na)
    e[-nr:] *= np.linspace(1, 0, nr)
    return e


def whoosh(dur=0.55, vol=0.20):
    n = int(dur * SR)
    noise = RNG.standard_normal(n).astype(np.float32)
    out = np.zeros(n, np.float32)
    y = 0.0
    for i in range(n):                                   # one-pole low-pass whose cutoff sweeps up then down
        x = i / n
        a = 0.02 + 0.30 * np.sin(np.pi * x) ** 1.5
        y += a * (noise[i] - y)
        out[i] = y
    out *= np.sin(np.pi * np.linspace(0, 1, n)) ** 1.6
    return out / (np.abs(out).max() + 1e-9) * vol


def pop(f0=950, vol=0.22):
    n = int(0.12 * SR)
    t = np.arange(n) / SR
    f = 380 + (f0 - 380) * np.exp(-t * 40)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 32) * vol).astype(np.float32)


def ding(f=880, vol=0.22, dur=0.9):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * d) for r, a, d in ((1, 1, 4.0), (2.76, .35, 7.0), (5.4, .15, 11.0)))
    return (out / 1.5 * vol * _env(n, 0.002, 0.05)).astype(np.float32)


def tick(vol=0.22):
    n = int(0.28 * SR)
    t = np.arange(n) / SR
    click = RNG.standard_normal(n) * np.exp(-t * 600) * 0.5
    chime = np.sin(2 * np.pi * (1100 + 500 * np.minimum(t * 12, 1)) * t) * np.exp(-t * 14)
    return ((click + chime) * vol).astype(np.float32)


def riser(dur=1.4, vol=0.11):
    n = int(dur * SR)
    t = np.arange(n) / SR
    tone = np.sin(2 * np.pi * np.cumsum(180 + 700 * (t / dur) ** 2) / SR)
    noise = np.convolve(RNG.standard_normal(n), np.ones(6) / 6, mode="same")
    out = (tone * 0.6 + noise * 0.4) * (t / dur) ** 1.5
    return (out * vol * _env(n, 0.05, 0.08)).astype(np.float32)


def drain_tone(dur=4.0, vol=0.07):
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = np.sin(2 * np.pi * np.cumsum(520 - 380 * (t / dur)) / SR) * 0.7 + np.sin(2 * np.pi * 2 * np.cumsum(520 - 380 * (t / dur)) / SR) * 0.15
    return (out * vol * _env(n, 0.3, 0.5)).astype(np.float32)


def thud(vol=0.13):
    n = int(0.22 * SR)
    t = np.arange(n) / SR
    body = np.sin(2 * np.pi * (90 - 40 * np.minimum(t * 8, 1)) * t) * np.exp(-t * 22)
    nz = np.convolve(RNG.standard_normal(n), np.ones(12) / 12, mode="same") * np.exp(-t * 60) * 0.6
    return ((body + nz) * vol * 2.2).astype(np.float32)


def sparkle(vol=0.16):
    out = np.zeros(int(1.2 * SR), np.float32)
    for k, f in enumerate((1047, 1319, 1568, 2093, 2637)):
        d = ding(f, vol * (1 - 0.12 * k), 0.6)
        i = int(k * 0.07 * SR)
        out[i:i + len(d)] += d
    return out


def confetti(vol=0.16):
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    nz = RNG.standard_normal(n).astype(np.float32)
    hp = nz - np.convolve(nz, np.ones(5) / 5, mode="same")
    crackle = hp * np.exp(-t * 9) * (RNG.random(n) > 0.55)
    return (crackle * vol * 1.6).astype(np.float32)


def boom(vol=0.22):
    n = int(0.7 * SR)
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * (70 - 30 * np.minimum(t * 3, 1)) * t) * np.exp(-t * 6) * vol).astype(np.float32)


def key(vol=0.05):
    n = int(0.03 * SR)
    t = np.arange(n) / SR
    return ((RNG.standard_normal(n) * np.exp(-t * 300) * 0.6 + np.sin(2 * np.pi * (1800 + RNG.integers(-200, 200)) * t) * np.exp(-t * 200)) * vol * 3).astype(np.float32)


def crack(vol=0.22):
    n = int(0.5 * SR)
    t = np.arange(n) / SR
    nz = RNG.standard_normal(n).astype(np.float32)
    hp = nz - np.convolve(nz, np.ones(4) / 4, mode="same")
    return (hp * np.exp(-t * 14) * (RNG.random(n) > 0.4) * vol * 1.5).astype(np.float32)


def drip(vol=0.12):
    n = int(0.15 * SR)
    t = np.arange(n) / SR
    return (np.sin(2 * np.pi * (1500 - 900 * np.minimum(t * 9, 1)) * t) * np.exp(-t * 26) * vol).astype(np.float32)


def notify(vol=0.2):
    a, b = ding(1319, vol, 0.5), ding(1760, vol * 0.9, 0.7)
    out = np.zeros(int(0.95 * SR), np.float32)
    out[:len(a)] += a
    i = int(0.16 * SR)
    out[i:i + len(b)] += b
    return out


def buzz(vol=0.16, dur=0.22):
    n = int(dur * SR)
    t = np.arange(n) / SR
    carrier = np.sign(np.sin(2 * np.pi * 150 * t)) * 0.5 + np.sin(2 * np.pi * 300 * t) * 0.3
    return (carrier * (0.6 + 0.4 * np.sign(np.sin(2 * np.pi * 38 * t))) * vol * _env(n, 0.005, 0.03)).astype(np.float32)


def shimmer(dur=1.0, vol=0.06):
    n = int(dur * SR)
    out = np.zeros(n, np.float32)
    for _ in range(int(dur * 22)):
        i = int(RNG.random() * (n - 2000))
        f = RNG.choice([3136, 3951, 4699, 5588, 6272])
        t = np.arange(1800) / SR
        out[i:i + 1800] += np.sin(2 * np.pi * f * t) * np.exp(-t * 55) * RNG.random()
    return (out * vol * _env(n, 0.1, 0.2)).astype(np.float32)


def glitch(vol=0.14, dur=0.35):
    n = int(dur * SR)
    nz = RNG.standard_normal(n).astype(np.float32)
    hold = 1 + (RNG.random(n // 40 + 1) * 30).astype(int)
    crushed = np.repeat(nz[::40][: len(hold)], 40)[:n]
    crushed = np.pad(crushed, (0, n - len(crushed)))
    return (crushed * (RNG.random(n) > 0.35) * vol * _env(n, 0.004, 0.12)).astype(np.float32)


def clock_tick(alt=0, vol=0.13):
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    f1, f2 = (950, 1500) if alt == 0 else (780, 1250)
    return ((np.sin(2 * np.pi * f1 * t) * 0.7 + np.sin(2 * np.pi * f2 * t) * 0.4) * np.exp(-t * 85) + RNG.standard_normal(n) * np.exp(-t * 600) * 0.3).astype(np.float32) * vol
