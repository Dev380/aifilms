"""Post-production for "Pip": motion-adaptive temporal clean-up, upscale to
1920x804, gentle grade, vignette, fine grain (also acts as dither against
banding), fades, then H.264 encode with the sound mix.

  python3 post.py [--frames a-b] [--out file.mp4] [--crf 15] [--no-temporal]
"""
import os, sys, subprocess, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

argv = sys.argv[1:]


def arg(name, n=1, default=None):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if n == 1 else argv[i + 1:i + 1 + n]
    return default


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, ".."))
FR = arg("--frames-dir", 1, "/var/tmp/pipfilm/frames")
AUDIO = arg("--audio", 1, os.path.join(ROOT, "audio", "pip_mix.wav"))
OUT = arg("--out", 1, os.path.join(ROOT, "out", "pip_film.mp4"))
CRF = arg("--crf", 1, "15")
W, H = 1920, 804
NF = 480
a, b = (1, NF)
if arg("--range"):
    a, b = [int(x) for x in arg("--range").split("-")]


def load(f):
    """16-bit PNG -> float32 RGB (PIL silently drops 16-bit RGB to 8 bits, so
    the frames are decoded with ffmpeg instead)"""
    path = os.path.join(FR, "f%04d.png" % f)
    w, h = Image.open(path).size
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "rgb48le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, dtype=np.uint16).reshape(h, w, 3)
    return a.astype(np.float32) / 65535.0


def temporal(cur, prev, nxt, sigma=0.030):
    """average neighbours only where they agree with the current frame
    (kills residual denoiser shimmer, never ghosts moving edges)"""
    if prev is None and nxt is None:
        return cur
    acc = cur.copy()
    wsum = np.ones(cur.shape[:2] + (1,), np.float32)
    for o in (prev, nxt):
        if o is None:
            continue
        d = np.abs(o - cur).mean(axis=2, keepdims=True)
        w = np.exp(-(d / sigma) ** 2)
        acc += o * w
        wsum += w
    return acc / wsum


yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / math.sqrt(2.0)
VIG = (1.0 - 0.26 * r ** 2.4)[..., None].astype(np.float32)
rng = np.random.default_rng(1234)

# end title: "Pip", set in an italic serif, fading in over the last shot
FONT_CANDIDATES = ["/nix/store/3qfl1pnqf19k34zh13k4jl3ix0fgb2x6-freefont-ttf-20120503/share/fonts/truetype/FreeSerifItalic.ttf",
                   "/nix/store/kp5lps9p6rz35cqqgjxm39qgb0bfdzf7-liberation-fonts-2.1.5/share/fonts/truetype/LiberationSerif-Italic.ttf"]
TITLE_ON = 436


def make_title():
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    font = None
    for fp in FONT_CANDIDATES:
        if os.path.exists(fp):
            font = ImageFont.truetype(fp, 92)
            break
    if font is None:
        return None, None
    x, y = int(0.062 * W), int(0.262 * H)
    for ch in "Pip":
        d.text((x, y), ch, font=font, fill=255)
        x += d.textlength(ch, font=font) + 12
    a = np.asarray(img).astype(np.float32) / 255.0
    glow = ndimage.gaussian_filter(a, 10.0) * 0.9 + ndimage.gaussian_filter(a, 3.0) * 0.5
    return a[..., None], glow[..., None]


TITLE_A, TITLE_GLOW = make_title()
TITLE_COL = np.array([1.0, 0.94, 0.82], np.float32)


def process(f, cur):
    h, w = cur.shape[:2]
    if (w, h) != (W, H):
        cur = ndimage.zoom(cur, (H / h, W / w, 1), order=3, mode='nearest', grid_mode=True)
    cur = np.clip(cur, 0.0, 1.0)
    # unsharp mask: recover some crispness after the upscale
    blur = ndimage.gaussian_filter(cur, sigma=(1.1, 1.1, 0))
    cur = np.clip(cur + 0.45 * (cur - blur), 0.0, 1.0)
    # grade: mild S-curve, cool shadows / warm highlights
    cur = cur - 0.035 * np.sin(2.0 * math.pi * cur) / (2.0 * math.pi) * 2.0
    lum = (cur * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(axis=2, keepdims=True)
    sh = (1.0 - lum) ** 2
    hi = lum ** 2
    cur = cur * (1.0 + sh * np.array([-0.030, 0.000, 0.045], np.float32) + hi * np.array([0.035, 0.005, -0.030], np.float32))
    cur = cur * VIG
    # end title
    if TITLE_A is not None and f >= TITLE_ON:
        u = min(1.0, (f - TITLE_ON) / 20.0)
        al = u * u * (3.0 - 2.0 * u)
        cur = cur * (1.0 - 0.90 * al * TITLE_A) + TITLE_COL * (0.90 * al * TITLE_A)
        cur = cur + TITLE_COL * (0.30 * al * TITLE_GLOW)
    # fades
    k = 1.0
    if f <= 6:
        k = ((f - 1) / 6.0) ** 1.5
    if f >= NF - 13:
        k = min(k, max(0.0, (NF - f) / 13.0) ** 1.3)
    cur = cur * k
    # fine grain (luma only), a touch stronger in the mid-tones
    g = rng.standard_normal((H, W, 1)).astype(np.float32)
    g = ndimage.gaussian_filter(g, sigma=(0.6, 0.6, 0)) * 1.6
    amp = 0.0075 * (0.55 + 1.2 * lum * (1.0 - lum) * 2.0) * (0.35 + 0.65 * min(1.0, k * 2.0))
    cur = cur + g * amp
    return np.clip(cur, 0.0, 1.0)


os.makedirs(os.path.dirname(OUT), exist_ok=True)
cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
       "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", "%dx%d" % (W, H), "-r", "24", "-i", "-"]
if a == 1 and b == NF:
    cmd += ["-i", AUDIO]
cmd += ["-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p",
        "-c:v", "libx264", "-preset", "slow", "-crf", CRF, "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
        "-movflags", "+faststart"]
if a == 1 and b == NF:
    cmd += ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-shortest"]
cmd += [OUT]
p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
cache = {}
for f in range(a, b + 1):
    cur = load(f)
    prev = cache.get(f - 1)
    if prev is None and f - 1 >= a and os.path.exists(os.path.join(FR, "f%04d.png" % (f - 1))):
        prev = load(f - 1)
    nxt = load(f + 1) if (f + 1 <= b and os.path.exists(os.path.join(FR, "f%04d.png" % (f + 1)))) else None
    if "--no-temporal" not in argv:
        cur = temporal(cur, prev, nxt)
    cache[f] = cur
    cache.pop(f - 2, None)
    out = process(f, cur)
    raw = (out * 65535.0 + 0.5).astype(np.uint16)
    if f == a or f % 24 == 0:
        print("post frame %d  mean %.4f  bytes %d" % (f, float(out.mean()), raw.nbytes), flush=True)
    p.stdin.write(raw.tobytes())
p.stdin.close()
p.wait()
print("wrote", OUT)
