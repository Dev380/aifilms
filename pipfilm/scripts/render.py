"""Render frames of film.blend.

  blender -b assets/film.blend --python render.py -- --frames 1-96 --out DIR
          [--res W H] [--spp N] [--threads N] [--step K] [--list a,b,c] [--no-mblur]
          [--order interleave] [--part i/n]

--order interleave renders a coarse pass of the whole film first (every 8th
frame, then every 4th, ...) so problems show up early; --part i/n lets several
processes share the same ordered list.  Existing frames are skipped and frames
are written atomically, so the job can be resumed at any time.
"""
import bpy, sys, os, time

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, n=1, default=None):
    if name in argv:
        i = argv.index(name)
        vals = argv[i + 1:i + 1 + n]
        return vals[0] if n == 1 else vals
    return default


sc = bpy.context.scene
frames = []
if arg("--list"):
    frames = [int(x) for x in arg("--list").split(",")]
else:
    spec = arg("--frames", 1, "1-480")
    step = int(arg("--step", 1, "1"))
    if "-" in spec:
        a, b = [int(x) for x in spec.split("-")]
        frames = list(range(a, b + 1, step))
    else:
        frames = [int(x) for x in spec.split(",")]
if arg("--order") == "interleave":
    def prio(f):
        k = f - 1
        p = 0
        while k % 2 == 0 and k > 0:
            k //= 2
            p += 1
        return -p
    frames.sort(key=lambda f: (prio(f), f))
if arg("--part"):
    i, n = [int(x) for x in arg("--part").split("/")]
    frames = [f for k, f in enumerate(frames) if k % n == i]
out = arg("--out", 1, "/var/tmp/pipfilm/frames")
os.makedirs(out, exist_ok=True)
res = arg("--res", 2)
if res:
    sc.render.resolution_x, sc.render.resolution_y = int(res[0]), int(res[1])
spp = arg("--spp")
if spp:
    sc.cycles.samples = int(spp)
th = arg("--threads")
if th:
    sc.render.threads_mode = 'FIXED'
    sc.render.threads = int(th)
if "--no-mblur" in argv:
    sc.render.use_motion_blur = False
if "--no-adaptive" in argv:
    sc.cycles.use_adaptive_sampling = False
if "--no-dof" in argv:
    sc.camera.data.dof.use_dof = False
if "--no-fur" in argv:
    bpy.data.objects["pip_body"].modifiers["Fur"].show_render = False
tag = arg("--tag", 1, "")
t_all = time.time()
done = 0
for f in frames:
    path = os.path.join(out, "f%04d%s.png" % (f, tag))
    if os.path.exists(path) and "--force" not in argv:
        continue
    tmp = os.path.join(out, ".part_%d_f%04d%s.png" % (os.getpid(), f, tag))
    t0 = time.time()
    sc.frame_set(f)
    sc.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    os.replace(tmp, path)
    done += 1
    print("FRAME %d done in %.1fs (total %d frames, %.0fs)" % (f, time.time() - t0, done, time.time() - t_all), flush=True)
print("RENDER_DONE", flush=True)
