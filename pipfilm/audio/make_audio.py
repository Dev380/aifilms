"""Original score + sound design for "Pip", synthesised from scratch.

  nix-shell -p fluidsynth --run 'python3 make_audio.py'

Music: written note by note below, rendered with FluidSynth + the FluidR3 GM2
soundfont (sampled instruments), one stem per instrument.
Sound effects: synthesised here with numpy (noise, sine sweeps, FM bells).
Mix: stereo placement, convolution reverb with a synthesised hall impulse
response, loudness normalisation and a look-ahead limiter.
Output: audio/pip_mix.wav (48 kHz, 24-bit stereo, exactly 20.000 s)
"""
import os, sys, struct, subprocess, math
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48000
DUR = 20.0
N = int(SR * DUR)
HERE = os.path.dirname(os.path.abspath(__file__))
SF2 = "/nix/store/hr983rrvg3y57acsqc7y43p3gc76m4ml-Fluid-3/share/soundfonts/FluidR3_GM2-2.sf2"
MIDI_DIR = os.path.join(HERE, "midi")
STEM_DIR = os.path.join(HERE, "stems")
os.makedirs(MIDI_DIR, exist_ok=True)
os.makedirs(STEM_DIR, exist_ok=True)
rng = np.random.default_rng(2026)

# ----------------------------------------------------------------------------
# MIDI writing
# ----------------------------------------------------------------------------
TPQ = 480


def vlq(n):
    if n < 0:
        raise ValueError("negative delta time %d" % n)
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def write_midi(path, program, notes, ccs=(), bank=0):
    """notes: (t, dur, pitch, vel); ccs: (t, controller, value).  60 BPM."""
    ev = [(0, 0, b'\xff\x51\x03' + struct.pack('>I', 1000000)[1:]),     # 60 BPM
          (0, 0, bytes([0xC0, program]))]
    if bank:
        ev.append((0, 0, bytes([0xB0, 0, bank])))
    for (t, c, v) in ccs:
        ev.append((int(round(t * TPQ)), 2, bytes([0xB0, c, int(max(0, min(127, v)))])))
    for (t, d, p, v) in notes:
        on = int(round(t * TPQ))
        off = int(round((t + d) * TPQ))
        ev.append((on, 3, bytes([0x90, p, int(max(1, min(127, v)))])))
        ev.append((off, 1, bytes([0x80, p, 0])))
    ev.sort(key=lambda e: (e[0], e[1]))
    trk = b''
    last = 0
    for (tick, _, data) in ev:
        trk += vlq(tick - last) + data
        last = tick
    # end of track far enough out that every release tail is rendered
    trk += vlq(int(26.0 * TPQ) - last) + b'\xff\x2f\x00'
    hdr = b'MThd' + struct.pack('>IHHH', 6, 0, 1, TPQ)
    with open(path, 'wb') as f:
        f.write(hdr + b'MTrk' + struct.pack('>I', len(trk)) + trk)


def render_stem(name, program, notes, ccs=()):
    mid = os.path.join(MIDI_DIR, name + ".mid")
    wav = os.path.join(STEM_DIR, name + ".wav")
    write_midi(mid, program, notes, ccs)
    cmd = ["fluidsynth", "-ni", "-F", wav, "-T", "wav", "-O", "float", "-r", str(SR), "-g", "0.5",
           "-R", "0", "-C", "0", "-o", "synth.polyphony=512", SF2, mid]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if not os.path.exists(wav):
        print(r.stdout[-800:], r.stderr[-800:])
        raise RuntimeError("fluidsynth failed for " + name)
    sr, x = wavfile.read(wav)
    assert sr == SR
    x = x.astype(np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    out = np.zeros((N + SR * 6, 2))
    n = min(len(x), len(out))
    out[:n] = x[:n]
    return out


def hum(t, lo=0.006, hi=0.006):
    return t + rng.uniform(-lo, hi)


def nv(v, j=5):
    return int(max(1, min(127, v + rng.integers(-j, j + 1))))


def cc_curve(points, step=0.05):
    """piecewise-linear CC automation from [(t, value), ...]"""
    out = []
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        t = t0
        while t < t1:
            u = (t - t0) / (t1 - t0)
            out.append((t, 11, v0 + (v1 - v0) * u))
            t += step
    out.append((points[-1][0], 11, points[-1][1]))
    return out


# ----------------------------------------------------------------------------
# the score  (60 BPM, one beat = one second)
# ----------------------------------------------------------------------------
def build_score():
    S = {}
    # --- string ensemble pads ---------------------------------------------------
    st = []
    for p in (47, 54, 59, 61, 62):
        st.append((0.0, 4.0, p, 50))
    for p in (43, 50, 55, 59, 66):
        st.append((4.0, 2.0, p, 48))
    for p in (45, 52, 57, 61, 64):
        st.append((6.0, 2.0, p, 50))
    for p in (43, 50, 55, 59, 66):
        st.append((12.5, 1.7, p, 40))
    for p in (45, 52, 57, 62, 64):
        st.append((14.2, 1.0, p, 55))
    for p in (45, 52, 57, 61, 64, 69):
        st.append((15.2, 1.3, p, 64))
    for p in (38, 45, 50, 54, 57, 62, 66, 69):
        st.append((16.5, 2.05, p, 78))
    for p in (38, 50, 55, 59, 62, 67, 71):
        st.append((18.5, 0.85, p, 76))
    for p in (38, 45, 50, 54, 57, 62, 66, 69, 74):
        st.append((19.3, 1.5, p, 80))
    # the catch: a short, dark tutti stab
    for p in (40, 52, 55, 59, 64):
        st.append((9.85, 0.22, p, 104))
    cc = cc_curve([(0.0, 34), (2.0, 66), (4.0, 78), (6.0, 76), (8.2, 70), (8.3, 30), (12.4, 30), (12.5, 44), (14.2, 58),
                   (15.2, 86), (16.4, 116), (16.5, 120), (19.3, 122), (19.7, 104), (20.6, 60), (22.0, 40)])
    S['strings'] = (48, st, cc)

    # --- violins: the theme ------------------------------------------------------
    th = [(16.5, 0.7, 78), (17.2, 0.7, 81), (17.9, 0.6, 86), (18.5, 0.4, 83), (18.9, 0.4, 81), (19.3, 1.3, 78)]
    vn = [(t, d, p, 92) for (t, d, p) in th] + [(t, d, p - 12, 80) for (t, d, p) in th]
    S['violins'] = (48, vn, cc_curve([(16.4, 100), (16.5, 118), (19.3, 124), (19.8, 104), (20.6, 60)]))

    # --- tremolo strings: the wind ------------------------------------------------
    tr = [(8.0, 1.87, p, 62) for p in (40, 47, 52, 55, 59, 64)]
    tr += [(10.0, 2.55, p, 56) for p in (42, 49, 54, 57, 61, 63)]
    S['trem'] = (44, tr, cc_curve([(8.0, 46), (8.3, 54), (9.8, 122), (9.9, 100), (10.0, 108), (11.0, 78), (12.3, 40), (12.6, 20)]))

    # --- pizzicato ------------------------------------------------------------------
    pz = [(0.62, 0.3, 47, 58), (0.62, 0.3, 59, 62), (1.20, 0.3, 50, 60), (1.20, 0.3, 62, 66), (1.82, 0.3, 54, 62), (1.82, 0.3, 66, 70)]
    for i, p in enumerate((55, 59, 62, 66, 57, 61, 64, 69)):
        pz.append((4.0 + 0.5 * i, 0.3, p, 64 + (i % 2) * 4))
    for i, p in enumerate((74, 79, 83, 76, 81, 85, 88)):
        pz.append((4.25 + 0.5 * i, 0.25, p, 46))
    pz.append((7.78, 0.3, 64, 66))
    pz.append((7.78, 0.3, 76, 72))
    S['pizz'] = (45, pz, [])

    # --- harp ------------------------------------------------------------------------
    hp = []

    def arp(t0, pitches, dt, v0, v1):
        for i, p in enumerate(pitches):
            hp.append((hum(t0 + i * dt, 0.004, 0.004), 1.6, p, nv(v0 + (v1 - v0) * i / max(1, len(pitches) - 1), 3)))
    arp(2.3, (59, 62, 66, 71, 73), 0.11, 48, 62)
    arp(7.3, (57, 61, 64, 69, 73, 76), 0.06, 54, 70)
    arp(13.3, (55, 59, 62, 66, 71, 74), 0.18, 40, 54)
    arp(14.2, (57, 62, 64, 69, 74, 76), 0.15, 46, 60)
    arp(15.3, (57, 64, 69, 73, 76, 81), 0.12, 52, 70)
    scale = [50, 52, 54, 55, 57, 59, 61]
    gl = [p + 12 * o for o in range(3) for p in scale] + [86]
    for i, p in enumerate(gl):
        hp.append((16.9 + i * 0.039, 1.2, p, nv(44 + 42 * i / len(gl), 3)))
    arp(17.5, (50, 57, 62, 66, 69, 74), 0.07, 60, 78)
    arp(18.0, (50, 57, 62, 66, 69, 74), 0.07, 58, 76)
    arp(18.5, (50, 55, 59, 62, 67, 71), 0.07, 60, 78)
    arp(19.3, (50, 57, 62, 66, 69, 74, 78, 81, 86), 0.06, 62, 90)
    S['harp'] = (46, hp, [])

    # --- celesta ----------------------------------------------------------------------
    ce = [(0.5, 1.2, 78, 52), (1.0, 1.2, 83, 56), (1.75, 1.2, 85, 52), (2.5, 1.4, 86, 58), (3.4, 1.4, 90, 46)]
    for i, p in enumerate((83, 86, 90, 93)):
        ce.append((4.25 + 0.15 * i, 0.8, p, 50 + 4 * i))
    for i, p in enumerate((91, 93, 95, 98, 95, 93, 91, 93)):
        ce.append((5.95 + 0.1 * i, 0.5, p, 50))
    for p in (81, 85, 88):
        ce.append((7.3, 1.2, p, 64))
    ce += [(12.6, 1.0, 90, 30), (13.3, 1.0, 79, 34), (14.2, 1.0, 74, 40), (14.7, 1.0, 78, 46), (15.2, 1.2, 81, 54), (15.45, 1.2, 86, 60)]
    for i, p in enumerate((81, 85, 88)):
        ce.append((15.0 + 0.08 * i, 1.0, p, 58))
    for i, p in enumerate((76, 78, 81, 83, 85, 88)):
        ce.append((15.9 + 0.1 * i, 0.8, p, 52 + 3 * i))
    for (t, d, p) in th:
        ce.append((t, 1.2, p + 12, 74))
    for p in (90, 93, 98):
        ce.append((19.3, 1.6, p, 80))
    S['celesta'] = (8, ce, [])

    # --- flute ---------------------------------------------------------------------------
    fl = [(4.2, 0.38, 71, 62), (4.6, 0.38, 74, 64), (5.0, 0.42, 76, 66), (5.45, 0.12, 78, 80)]
    for i, p in enumerate((79, 81, 83, 86, 83, 81, 79, 81)):
        fl.append((5.95 + 0.1 * i, 0.1, p, 62))
    fl += [(6.8, 0.45, 76, 62), (7.3, 0.12, 78, 64), (7.3, 0.42, 81, 66), (7.45, 0.15, 81, 68), (7.6, 0.3, 86, 72)]
    S['flute'] = (73, fl, cc_curve([(4.0, 80), (5.4, 100), (6.0, 104), (8.0, 96)]))

    # --- french horn --------------------------------------------------------------------
    hn = [(8.6, 1.25, 52, 70), (8.6, 1.25, 55, 70), (9.85, 0.25, 52, 104), (9.85, 0.25, 55, 104), (9.85, 0.25, 59, 104)]
    hn += [(15.0, 0.5, 64, 60), (15.5, 0.95, 69, 72)]
    for (t, d, p) in th:
        hn.append((t, d, p - 12, 86))
    hn += [(16.5, 2.0, 62, 70), (16.5, 2.0, 57, 66), (18.5, 0.8, 62, 68), (18.5, 0.8, 55, 64), (19.3, 1.4, 62, 72), (19.3, 1.4, 57, 68)]
    S['horn'] = (60, hn, cc_curve([(8.5, 36), (9.8, 116), (9.9, 110), (10.1, 60), (14.9, 56), (15.5, 84), (16.4, 108), (16.5, 118),
                                   (19.3, 122), (19.8, 100), (20.6, 60)]))

    # --- solo cello ----------------------------------------------------------------------
    vc = [(10.0, 0.5, 61, 72), (10.5, 0.5, 59, 68), (11.0, 0.5, 57, 64), (11.5, 0.5, 56, 58), (12.0, 0.5, 54, 52)]
    vc += [(12.5, 0.8, 59, 58), (13.3, 0.9, 62, 62), (14.2, 1.0, 64, 66), (15.2, 1.3, 61, 70), (16.5, 2.0, 62, 80), (18.5, 0.8, 59, 76), (19.3, 1.4, 57, 78)]
    S['cello'] = (42, vc, cc_curve([(10.0, 100), (12.0, 70), (12.5, 78), (14.2, 90), (16.5, 112), (19.3, 116), (20.5, 70)]))

    # --- timpani ---------------------------------------------------------------------------
    tp = []
    t = 9.0
    while t < 9.84:
        tp.append((t, 0.2, 40, nv(38 + 58 * (t - 9.0) / 0.85, 3)))
        t += 0.07
    tp.append((9.85, 1.2, 40, 118))
    t = 10.0
    while t < 11.2:
        tp.append((t, 0.2, 42, nv(70 - 35 * (t - 10.0) / 1.2, 3)))
        t += 0.08
    t = 15.6
    while t < 16.48:
        tp.append((t, 0.2, 45, nv(38 + 52 * (t - 15.6) / 0.9, 3)))
        t += 0.07
    tp.append((16.5, 1.5, 38, 112))
    t = 18.85
    while t < 19.28:
        tp.append((t, 0.2, 38, nv(58 + 38 * (t - 18.85) / 0.45, 3)))
        t += 0.07
    tp.append((19.3, 1.6, 38, 114))
    S['timp'] = (47, tp, [])

    # --- contrabass -------------------------------------------------------------------------
    cb = [(0.0, 4.2, 35, 55), (4.0, 2.0, 31, 55), (6.0, 2.2, 33, 56), (8.0, 1.85, 28, 72), (10.0, 2.5, 30, 66),
          (12.5, 1.7, 31, 50), (14.2, 2.3, 33, 60), (16.5, 2.0, 38, 82), (18.5, 0.8, 31, 78), (19.3, 1.4, 38, 84)]
    S['bass'] = (43, cb, cc_curve([(0.0, 60), (4.0, 80), (8.0, 90), (12.5, 70), (16.5, 116), (20.5, 70)]))

    # --- glockenspiel: one chime per mushroom as the glow wave reaches it ----------------------
    import json
    mush = json.load(open(os.path.join(HERE, "..", "assets", "mush_lights.json")))
    penta = [74, 76, 78, 81, 83, 86, 88, 90, 93, 95, 98]
    order = []
    for (p, ms) in mush:
        d = math.hypot(p[0] + 0.30, p[1] + 0.20)
        order.append((16.9 + 2.4 * d / 5.2, p[0], ms))
    order.sort()
    gl = []
    seq = [5, 3, 6, 4, 7, 5, 8, 6, 9, 4, 7, 5, 10, 8, 6, 9, 7, 10, 8, 9, 10]
    for i, (t, x, ms) in enumerate(order):
        if t < 19.45:
            gl.append((t, 0.9, penta[seq[i % len(seq)]], nv(52 + 18 * min(1.0, ms), 4)))
    S['glock'] = (9, gl, [])
    return S, order


# ----------------------------------------------------------------------------
# DSP helpers
# ----------------------------------------------------------------------------
def bp(x, lo, hi, order=2):
    sos = signal.butter(order, [lo, hi], btype='band', fs=SR, output='sos')
    return signal.sosfilt(sos, x, axis=0)


def lp(x, fc, order=2):
    return signal.sosfilt(signal.butter(order, fc, btype='low', fs=SR, output='sos'), x, axis=0)


def hp(x, fc, order=2):
    return signal.sosfilt(signal.butter(order, fc, btype='high', fs=SR, output='sos'), x, axis=0)


def pink(n, seed):
    r = np.random.default_rng(seed)
    w = r.standard_normal(n)
    b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
    a = [1, -2.494956002, 2.017265875, -0.522189400]
    return signal.lfilter(b, a, w)


def place(buf, x, t0, gain=1.0, pan=0.0):
    """mix mono (or stereo) x into stereo buf at time t0 with constant-power pan (-1..1)"""
    i0 = int(round(t0 * SR))
    if i0 >= len(buf):
        return
    if i0 < 0:
        x = x[-i0:]
        i0 = 0
    n = min(len(x), len(buf) - i0)
    if n <= 0:
        return
    if x.ndim == 1:
        a = (pan + 1.0) * math.pi / 4.0
        buf[i0:i0 + n, 0] += x[:n] * gain * math.cos(a)
        buf[i0:i0 + n, 1] += x[:n] * gain * math.sin(a)
    else:
        buf[i0:i0 + n] += x[:n] * gain


def gust(t):
    pts = [(8.15, 0.0), (8.85, 1.0), (9.4, 0.78), (10.2, 1.0), (11.0, 0.85), (12.2, 0.22), (13.0, 0.0)]
    return np.interp(t, [p[0] for p in pts], [p[1] for p in pts])


# ----------------------------------------------------------------------------
# sound effects
# ----------------------------------------------------------------------------
def sfx_ambience():
    n = N
    t = np.arange(n) / SR
    out = np.zeros((n, 2))
    for ch, seed in ((0, 1), (1, 2)):
        air = bp(pink(n, 10 + seed), 140, 900)
        lfo = 0.6 + 0.4 * np.interp(t, np.linspace(0, DUR, 60), np.random.default_rng(20 + seed).uniform(0, 1, 60))
        out[:, ch] = air * lfo
    out *= 0.0025 / (np.sqrt(np.mean(out ** 2)) + 1e-12)
    # crickets: quiet pulse trains, they fall silent when the wind rises
    cr = np.zeros((n, 2))
    for k, (f, pan, period, ph) in enumerate(((4350, -0.6, 0.71, 0.10), (4720, 0.5, 0.93, 0.45), (5050, 0.1, 1.27, 0.80))):
        r = np.random.default_rng(40 + k)
        tt = ph
        while tt < DUR - 0.2:
            g = float(gust(tt))
            if g < 0.15:
                for j in range(3):
                    d = 0.013
                    m = int(d * SR)
                    e = np.hanning(m)
                    tone = np.sin(2 * math.pi * f * np.arange(m) / SR) * e
                    place(cr, tone, tt + j * 0.017, 0.9 + 0.2 * r.uniform(), pan)
            tt += period * r.uniform(0.9, 1.25)
    cr = hp(cr, 3000)
    mask = 1.0 - np.clip(gust(t) * 4.0, 0, 1)
    cr *= mask[:, None]
    return out, cr * 0.004


def sfx_hops():
    out = np.zeros((N, 2))
    hops = [(0.15, 0.62, 0.7, -0.1), (0.72, 1.20, 0.75, 0.0), (1.30, 1.82, 0.8, 0.1), (7.45, 7.78, 0.6, 0.0),
            (9.25, 9.85, 1.2, -0.1), (10.15, 10.55, 0.5, -0.1), (17.5, 17.85, 0.7, 0.0), (18.1, 18.45, 0.8, 0.0)]
    for (t0, t1, amp, pan) in hops:
        # take-off: a small airy "whff"
        m = int(0.13 * SR)
        e = np.sin(np.linspace(0, math.pi, m)) ** 2
        w = bp(np.random.default_rng(int(t0 * 100)).standard_normal(m), 500, 3200) * e
        place(out, w, t0 - 0.02, 0.045 * amp, pan)
        # landing: soft low thump + a puff of fur
        m = int(0.22 * SR)
        tt = np.arange(m) / SR
        f = 58 + 60 * np.exp(-tt / 0.025)
        th = np.sin(2 * math.pi * np.cumsum(f) / SR) * np.exp(-tt / 0.055)
        pf = bp(np.random.default_rng(int(t1 * 100)).standard_normal(m), 250, 1800) * np.exp(-tt / 0.035)
        place(out, th + 0.35 * pf, t1, 0.20 * amp, pan)
    return out


def peep(dur, f0, f1, trem=0.0, curve=1.0):
    m = int(dur * SR)
    tt = np.arange(m) / SR
    u = (tt / dur) ** curve
    f = f0 + (f1 - f0) * u
    f = f * (1.0 + 0.012 * np.sin(2 * math.pi * 28.0 * tt))
    ph = 2 * math.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.32 * np.sin(2 * ph) + 0.10 * np.sin(3 * ph)
    a = np.minimum(tt / 0.014, 1.0) * np.minimum((dur - tt) / (0.45 * dur), 1.0) ** 1.3
    if trem > 0:
        a = a * (1.0 - 0.45 * (0.5 + 0.5 * np.sin(2 * math.pi * trem * tt)))
    return x * a


def sfx_peeps():
    out = np.zeros((N, 2))
    ev = [(2.25, 0.11, 1850, 2050, 0, 0.50, -0.1), (2.38, 0.17, 2050, 2650, 0, 0.55, -0.1),
          (5.50, 0.14, 2250, 2850, 0, 0.55, 0.05), (6.35, 0.07, 2550, 2750, 0, 0.40, 0.0), (6.50, 0.07, 2750, 2950, 0, 0.42, 0.0),
          (6.65, 0.09, 2950, 3250, 0, 0.45, 0.0), (7.40, 0.20, 2400, 3150, 0, 0.50, 0.0),
          (8.95, 0.22, 3000, 2500, 26, 0.60, 0.0), (10.05, 0.36, 2550, 2050, 19, 0.36, -0.1),
          (12.70, 0.30, 1950, 1750, 0, 0.28, -0.05), (14.05, 0.60, 1700, 1580, 0, 0.26, -0.05),
          (15.25, 0.45, 1950, 2650, 0, 0.42, -0.05), (16.55, 0.14, 2550, 3250, 0, 0.48, 0.0),
          (17.52, 0.12, 2750, 3350, 0, 0.44, 0.0), (18.12, 0.12, 2850, 3450, 0, 0.44, 0.0), (18.80, 0.22, 2950, 3550, 0, 0.44, 0.0)]
    for (t0, d, f0, f1, trem, amp, pan) in ev:
        x = peep(d, f0, f1, trem)
        x = bp(x, 1200, 7000)
        place(out, x, t0, 0.085 * amp, pan)
    return out


def bell(dur, f, wob=0.0, bright=1.0):
    m = int(dur * SR)
    tt = np.arange(m) / SR
    fm = f * (1.0 + wob * 0.03 * np.sin(2 * math.pi * 11.0 * tt))
    ph = 2 * math.pi * np.cumsum(fm) / SR
    idx = 2.2 * bright * np.exp(-tt / 0.09)
    x = np.sin(ph + idx * np.sin(3.51 * ph)) + 0.35 * np.sin(2.76 * ph) * np.exp(-tt / 0.15)
    a = np.minimum(tt / 0.003, 1.0) * np.exp(-tt / (0.28 * dur / 0.9))
    return x * a


def sfx_wisp(order):
    out = np.zeros((N, 2))
    t = np.arange(N) / SR
    # boop
    m = int(0.09 * SR)
    tt = np.arange(m) / SR
    f = 900 + 520 * (tt / 0.09) ** 0.6
    x = np.sin(2 * math.pi * np.cumsum(f) / SR) * np.hanning(m) ** 0.7
    place(out, x, 5.44, 0.16, 0.25)
    # touch: warm bell chord
    for p in (81, 85, 88):
        place(out, bell(1.6, 440.0 * 2 ** ((p - 69) / 12.0), 0.0, 0.7), 7.3, 0.045, 0.2)
    # distress in the wind: detuned, wobbling bells sinking in pitch
    for i, p in enumerate((83, 81, 79, 78, 76, 75)):
        x = bell(0.7, 440.0 * 2 ** ((p - 69) / 12.0), 1.0, 1.3)
        x *= 1.0 - 0.5 * (0.5 + 0.5 * np.sin(2 * math.pi * 23.0 * np.arange(len(x)) / SR))
        place(out, x, 8.6 + 0.2 * i, 0.07 * (1.0 - 0.11 * i), 0.3 - 0.15 * i)
    # the faint pulse of a nearly-extinguished light: slow, soft, growing warmer
    for i, t0 in enumerate((12.6, 12.98, 13.34, 13.70, 14.05, 14.38, 14.70, 15.00, 15.28, 15.54)):
        f = 196.0 * 2 ** (i / 12.0 * 1.5)
        for k, dt in enumerate((0.0, 0.14)):
            m = int(0.22 * SR)
            tt = np.arange(m) / SR
            x = np.sin(2 * math.pi * f * tt) * np.minimum(tt / 0.02, 1.0) * np.exp(-tt / 0.07) * (1.0 if k == 0 else 0.6)
            place(out, x, t0 + dt, 0.035 + 0.010 * i, -0.05)
    # shimmer when the wisp lifts off and when it rises for the finale
    sh = np.zeros(N)
    r = np.random.default_rng(77)
    w = r.standard_normal(N)
    for (t0, t1, g) in ((4.2, 5.1, 0.5), (15.3, 17.7, 1.0)):
        e = np.interp(t, [t0, t0 + 0.35 * (t1 - t0), t1 - 0.2 * (t1 - t0), t1], [0, 1, 0.8, 0], left=0, right=0)
        sh += bp(w, 5200, 12500) * e * g
    place(out, sh, 0.0, 0.030, 0.1)
    # mushrooms popping into light
    for i, (tm, x, ms) in enumerate(order):
        if tm < 19.45:
            m = int(0.05 * SR)
            tt = np.arange(m) / SR
            f = 520 + 500 * ms
            x_ = np.sin(2 * math.pi * (f + 900 * tt / 0.05) * tt) * np.exp(-tt / 0.014)
            place(out, x_, tm, 0.045, max(-0.8, min(0.8, x / 2.5)))
    # fireflies: tiny glassy blips
    r = np.random.default_rng(99)
    for i in range(18):
        t0 = r.uniform(17.4, 19.8)
        f = r.choice([2349.3, 2637.0, 2960.0, 3520.0, 3951.1])
        m = int(0.16 * SR)
        tt = np.arange(m) / SR
        x = np.sin(2 * math.pi * f * tt) * np.minimum(tt / 0.004, 1.0) * np.exp(-tt / 0.04)
        place(out, x, t0, 0.014, r.uniform(-0.9, 0.9))
    return out


def sfx_wind():
    n = N
    t = np.arange(n) / SR
    g = gust(t)
    r = np.random.default_rng(5)
    out = np.zeros((n, 2))
    # broadband body
    for ch in (0, 1):
        body = bp(pink(n, 60 + ch), 180, 1500)
        wob = 0.75 + 0.25 * np.interp(t, np.linspace(0, DUR, 90), r.uniform(0, 1, 90))
        out[:, ch] = body * g ** 1.3 * wob
    out *= 0.030 / (np.sqrt(np.mean(out[int(9.0 * SR):int(10.5 * SR)] ** 2)) + 1e-12)
    # howl: narrow bands that take over from one another as the gust rises and falls
    howl = np.zeros(n)
    w = r.standard_normal(n)
    centres = (330, 420, 540, 690, 880)
    ctr = 330 + 520 * g ** 1.5 + 60 * np.interp(t, np.linspace(0, DUR, 40), r.uniform(-1, 1, 40))
    for c in centres:
        band = bp(w, c / 1.07, c * 1.07, 2)
        wgt = np.exp(-((ctr - c) / (0.32 * c)) ** 2)
        howl += band * wgt
    howl *= g ** 1.6 * (0.8 + 0.2 * np.interp(t, np.linspace(0, DUR, 70), r.uniform(0, 1, 70)))
    pan = np.interp(t, [8.2, 12.5], [0.55, -0.45])            # the gust crosses the frame right to left
    a = (pan + 1.0) * math.pi / 4.0
    out[:, 0] += howl * 0.018 * np.cos(a)
    out[:, 1] += howl * 0.018 * np.sin(a)
    # leaves
    lv = np.zeros(n)
    w2 = hp(r.standard_normal(n), 2600)
    w2 = lp(w2, 9500)
    env = np.zeros(n)
    tt = 8.4
    while tt < 12.6:
        c0 = int(tt * SR)
        m = int(r.uniform(0.03, 0.09) * SR)
        env[c0:c0 + m] += np.hanning(m)[:max(0, min(m, n - c0))] * r.uniform(0.3, 1.0)
        tt += r.exponential(0.045)
    lv = w2 * env * g
    out[:, 0] += lv * 0.012 * np.cos(a)
    out[:, 1] += lv * 0.012 * np.sin(a)
    # low rumble
    rm = lp(r.standard_normal(n), 85, 4)
    rm = hp(rm, 28)
    rm *= g ** 1.5
    rm *= 0.040 / (np.sqrt(np.mean(rm[int(9.0 * SR):int(10.5 * SR)] ** 2)) + 1e-12)
    out[:, 0] += rm
    out[:, 1] += rm
    # airy swell into the theme
    sw = bp(r.standard_normal(n), 900, 6500) * np.interp(t, [15.9, 16.5, 17.6], [0, 1, 0], left=0, right=0) ** 1.5
    out[:, 0] += sw * 0.012
    out[:, 1] += sw * 0.012
    return out


def hall_ir(rt60=2.1, length=2.8, seed=3):
    m = int(length * SR)
    t = np.arange(m) / SR
    r = np.random.default_rng(seed)
    ir = np.zeros((m, 2))
    for ch in (0, 1):
        lo = r.standard_normal(m)
        hi = r.standard_normal(m)
        tail = lp(lo, 2200) * np.exp(-6.91 * t / rt60) + 0.7 * hp(hi, 2200) * np.exp(-6.91 * t / (0.55 * rt60))
        tail *= np.minimum(t / 0.03, 1.0) ** 1.5                     # diffuse build-up
        ir[:, ch] = tail
    pre = int(0.018 * SR)
    ir = np.concatenate([np.zeros((pre, 2)), ir])[:m]
    for k, (d, g) in enumerate(((0.011, 0.50), (0.017, 0.42), (0.023, 0.36), (0.031, 0.30), (0.041, 0.24), (0.053, 0.20))):
        i = int(d * SR)
        ir[i, k % 2] += g * 6.0
        ir[i + 7, (k + 1) % 2] += g * 3.0
    ir = hp(ir, 160)
    ir /= np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True))
    return ir


def pan_stereo(x, pan):
    """re-balance a stereo stem toward a position (-1..1)"""
    mid = x.mean(axis=1)
    side = (x[:, 0] - x[:, 1]) * 0.5
    a = (pan + 1.0) * math.pi / 4.0
    return np.stack([mid * math.cos(a) * 1.414 + side, mid * math.sin(a) * 1.414 - side], axis=1)


def limiter(x, ceiling_db=-1.5, look=0.004, release=0.09):
    c = 10 ** (ceiling_db / 20.0)
    pk = np.max(np.abs(x), axis=1)
    w = int(look * SR)
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    env = maximum_filter1d(pk, size=2 * w + 1)
    gain = np.minimum(1.0, c / np.maximum(env, 1e-9))
    # smooth: instant attack (already looked ahead), exponential release
    out = np.empty_like(gain)
    a = math.exp(-1.0 / (release * SR))
    g = 1.0
    for i in range(len(gain)):
        g = gain[i] if gain[i] < g else a * g + (1 - a) * gain[i]
        out[i] = g
    out = uniform_filter1d(out, size=w)
    out = np.minimum(out, gain)
    return x * out[:, None]


def rms_db(x):
    return 20 * math.log10(math.sqrt(float(np.mean(x ** 2))) + 1e-12)


# ----------------------------------------------------------------------------
# mix
# ----------------------------------------------------------------------------
def main():
    score, order = build_score()
    stems = {}
    for name, (prog, notes, ccs) in score.items():
        stems[name] = render_stem(name, prog, [(max(0.0, hum(t)), d, p, nv(v)) for (t, d, p, v) in notes], ccs)
        print("stem %-8s peak %.3f rms %.1f dB" % (name, np.abs(stems[name]).max(), rms_db(stems[name][:N])), flush=True)

    # gain (dB), pan, reverb send for each stem
    mixcfg = {
        'strings': (-5.5, -0.15, 0.34), 'violins': (-5.0, -0.35, 0.36), 'trem': (-1.5, 0.10, 0.30), 'pizz': (-4.5, 0.30, 0.24),
        'harp': (-3.0, -0.40, 0.34), 'celesta': (-5.5, 0.32, 0.40), 'flute': (-6.0, -0.10, 0.36), 'horn': (-3.5, -0.25, 0.34),
        'cello': (-4.0, 0.22, 0.34), 'timp': (-3.0, 0.15, 0.26), 'bass': (-4.0, 0.25, 0.20), 'glock': (-8.0, 0.20, 0.42),
    }
    music_dry = np.zeros((N + SR * 6, 2))
    music_send = np.zeros((N + SR * 6, 2))
    for name, x in stems.items():
        g, pan, send = mixcfg[name]
        y = pan_stereo(x, pan) * 10 ** (g / 20.0)
        music_dry += y
        music_send += y * send

    # section dynamics: lift the quiet opening and the hushed moment before the swell
    tt = np.arange(len(music_dry)) / SR
    gdb = np.interp(tt, [0, 7.8, 8.2, 12.2, 12.5, 14.0, 14.3, 16.4, 16.6, 26], [4, 4, 0, 0, 5, 5, 2, 2, 0, 0])
    music_dry *= (10 ** (gdb / 20.0))[:, None]
    music_send *= (10 ** (gdb / 20.0))[:, None]
    amb, cr = sfx_ambience()
    hops = sfx_hops()
    peeps = sfx_peeps()
    wisp = sfx_wisp(order)
    wind = sfx_wind()
    sfx_dry = np.zeros((N + SR * 6, 2))
    sfx_send = np.zeros((N + SR * 6, 2))
    for x, g, send in ((amb, 0.0, 0.0), (cr, 0.0, 0.25), (hops, -2.0, 0.22), (peeps, -3.0, 0.45), (wisp, -2.0, 0.55), (wind, 0.0, 0.18)):
        xx = np.zeros((N + SR * 6, 2))
        xx[:len(x)] = x * 10 ** (g / 20.0)
        sfx_dry += xx
        sfx_send += xx * send

    ir = hall_ir()
    wet = np.zeros_like(music_send)
    for ch in (0, 1):
        wet[:, ch] = signal.fftconvolve(music_send[:, ch] + sfx_send[:, ch], ir[:, ch])[:len(wet)]
    wet = hp(wet, 180)
    mix = music_dry + sfx_dry + wet * 0.55
    mix = mix[:N]
    mix = hp(mix, 26)
    # edges
    t = np.arange(N) / SR
    fade = np.minimum(t / 0.12, 1.0) * np.clip((DUR - t) / 0.55, 0.0, 1.0) ** 1.5
    mix *= fade[:, None]
    # loudness: bring the programme to about -17 LUFS, then limit to -1.5 dBFS
    tmp = os.path.join(HERE, "premaster.wav")
    pk = np.abs(mix).max()
    sc = 0.5 / pk if pk > 0.5 else 1.0
    wavfile.write(tmp, SR, (mix * sc).astype(np.float32))

    def measure(path):
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True)
        txt = r.stderr[r.stderr.rfind("Summary:"):]
        I = float(txt.split("I:")[1].split("LUFS")[0])
        tp = float(txt.split("Peak:")[1].split("dBFS")[0])
        lra = float(txt.split("LRA:")[1].split("LU")[0])
        return I, tp, lra

    I, tp, lra = measure(tmp)
    print("premaster: I %.1f LUFS, true peak %.1f dBFS, LRA %.1f" % (I, tp, lra))
    gain_db = -16.0 - I
    out = mix * sc * 10 ** (gain_db / 20.0)
    out = limiter(out, ceiling_db=-1.8)
    final = os.path.join(HERE, "pip_mix.wav")
    wavfile.write(final, SR, out.astype(np.float32))
    I2, tp2, lra2 = measure(final)
    print("final: I %.1f LUFS, true peak %.1f dBFS, LRA %.1f, samples %d (%.3f s), max |x| %.3f" % (I2, tp2, lra2, len(out), len(out) / SR, np.abs(out).max()))
    # stems for inspection
    for name, x in (("music", music_dry[:N] + wet[:N] * 0.55), ("sfx", sfx_dry[:N] + wet[:N] * 0.2)):
        wavfile.write(os.path.join(HERE, name + "_bus.wav"), SR, (x / max(1.0, np.abs(x).max()) * 0.7).astype(np.float32))


if __name__ == "__main__":
    main()
