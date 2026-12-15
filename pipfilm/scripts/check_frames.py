"""Sanity-check rendered frames: finds glitch frames (fireflies, failed denoise,
dropped frames) by looking at frame-to-frame statistics inside each shot.
Missing frames are skipped, so it can be run while a render is still going.

  python3 check_frames.py [frames_dir]
"""
import os, sys
import numpy as np
from PIL import Image

FR = sys.argv[1] if len(sys.argv) > 1 else "/var/tmp/pipfilm/frames"
SHOTS = [("s1", 1, 96), ("s2", 97, 192), ("s3", 193, 300), ("s4", 301, 396), ("s5", 397, 480)]
SW, SH = 304, 127          # analysis size


def load(f):
    im = Image.open(os.path.join(FR, "f%04d.png" % f)).convert("RGB").resize((SW, SH), Image.BILINEAR)
    return np.asarray(im).astype(np.float32) / 255.0


missing = [f for f in range(1, 481) if not os.path.exists(os.path.join(FR, "f%04d.png" % f))]
print("frames present: %d / 480%s" % (480 - len(missing), "" if not missing else "  missing: %d" % len(missing)))
bad = 0
for name, a, b in SHOTS:
    ids = [f for f in range(a, b + 1) if f not in set(missing)]
    fr = [load(f) for f in ids]
    lum = np.array([x.mean() for x in fr])
    d = np.array([np.abs(fr[i + 1] - fr[i]).mean() for i in range(len(fr) - 1)])
    # local spike score: a frame that differs from both neighbours far more than they differ from each other
    spikes = []
    for i in range(1, len(fr) - 1):
        nb = 0.5 * (np.abs(fr[i] - fr[i - 1]).mean() + np.abs(fr[i] - fr[i + 1]).mean())
        skip = np.abs(fr[i + 1] - fr[i - 1]).mean()
        if nb > 3.0 * max(skip, 0.002) and nb > 0.01:
            spikes.append((ids[i], round(float(nb), 4), round(float(skip), 4)))
    # luminance flicker: second difference of the mean luminance
    acc = np.abs(lum[2:] - 2 * lum[1:-1] + lum[:-2]) if len(lum) > 2 else np.zeros(1)
    k = int(acc.argmax())
    print("%s  frames %d-%d (%d present)  mean lum %.3f..%.3f  | frame diff median %.4f max %.4f (at %d)  | lum jitter max %.4f (at %d)"
          % (name, a, b, len(ids), lum.min(), lum.max(), np.median(d), d.max(), ids[int(d.argmax())], acc.max(), ids[k + 1]))
    if spikes:
        bad += len(spikes)
        print("    possible glitch frames (frame, diff to neighbours, neighbour-to-neighbour):", spikes)
print("glitch candidates:", bad)
