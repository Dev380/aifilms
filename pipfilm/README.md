# Pip

A 20-second animated short. Everything in it was built from scratch by the scripts in this folder: models, materials, fur, rig, animation, lighting, cameras, sound effects and score.

## Deliverable

`out/pip_film.mp4`: 1920×804 (2.39:1), 24 fps, 20.0 s, H.264 video with AAC stereo sound at 48 kHz.

## Story

A small round night creature, Pip, hops into a moonlit forest clearing and finds a tiny glowing wisp on the ground.

| Shot | Time | What happens |
|---|---|---|
| 1 | 0.0–4.0 s | Wide. Pip hops in from behind a mossy rock, spots the wisp and hops over to it. |
| 2 | 4.0–8.0 s | Close-up. The wisp rises, boops Pip's nose and loops away. Pip lights up with delight. |
| 3 | 8.0–12.5 s | Medium. A wind gust snatches the wisp. Pip lunges, catches it and huddles around it, ears flattened. |
| 4 | 12.5–16.5 s | Close-up. Pip kneels with eyes shut, then opens them. The wisp glows brighter, touches Pip's cheek and rises. |
| 5 | 16.5–20.0 s | Wide pull-back. Mushrooms light up one by one, fireflies drift in and Pip hops for joy. The title appears. |

The mood moves from cool and tentative, through tense, to warm.

## How it was made

Tools: Blender 5.2.3 (Cycles, CPU only on a 16-core machine with no GPU), Python with numpy, scipy, scikit-image and Pillow, FluidSynth with the FluidR3 GM2 soundfont, and ffmpeg.

### Character

- `scripts/pip_def.py` defines Pip as a signed-distance field (smooth blends of ellipsoids, capsules and rounded cones, with eye sockets and paw pads carved in).
- `scripts/build_pip_base.py` meshes that field with marching cubes and remeshes it with QuadriFlow into an even all-quad base.
- `scripts/build_pip.py` subdivides the base, builds the layered eyes (sclera, iris, cornea), paints the colour attributes, creates the fur as particle hair with interpolated children, builds the armature with automatic weights plus corrective smooth weights and saves `assets/pip.blend`.

### Environment

`scripts/build_env.py` builds the clearing: displaced soil, grass blades with a geometry-nodes wind sway, mossy rocks, 21 mushrooms that light up as a wave passes them, tall trees, fireflies and a volumetric fog volume. It saves `assets/env.blend`.

### Animation, cameras and lighting

`scripts/film.py` (with helpers in `scripts/anim_core.py`) assembles the film:

- All motion is keyframed from code: hops with anticipation, squash and stretch, ear follow-through, blinks, eye darts, breathing, the wind gust and the wisp's path.
- Five camera set-ups with eased moves, depth of field and focus pulls. One camera object is re-keyed for each shot on a quarter-frame grid that covers exactly the shutter interval, so motion blur never smears across a cut.
- Lighting: cool moonlight as key and rim, the wisp and the mushrooms as warm practicals, and fog for light shafts and depth.
- Render settings: 28 samples with adaptive sampling, OpenImageDenoise, motion blur at half shutter, 1216×508 in 16-bit PNG.

### Rendering and post

- `scripts/render.py` renders frames in an interleaved order (a coarse pass of the whole film first) so problems show up early. It is resumable and supports several processes sharing one list.
- `scripts/check_frames.py` looks for glitch frames, flicker and dropped frames.
- `scripts/fix_cut_keys.py` patches a `film.blend` built before the camera grid was widened. The first full render smeared the last frame of each of the first four shots (96, 192, 300, 396) across the cut, so those four frames were re-rendered after the fix.
- `scripts/post.py` does motion-adaptive temporal clean-up, upscales to 1920×804, applies a mild grade, vignette, grain, fades and the end title, then encodes with the sound mix.

### Sound

`audio/make_audio.py` writes the score note by note (strings, pizzicato, celesta, harp, flute, horns, timpani, glockenspiel), renders each part with FluidSynth and synthesises the sound effects with numpy (wind, hops, chimes, sparkles, the wisp's purr). It mixes with stereo placement, a convolution reverb using a synthesised hall impulse, loudness normalisation to −16 LUFS and a look-ahead limiter. The result is `audio/pip_mix.wav`.

## Rebuild

```sh
cd scripts
python3 pip_def.py
python3 build_pip_base.py
blender -b --python build_pip.py
blender -b --python build_env.py
blender -b --python film.py
blender -b ../assets/film.blend --python render.py -- --frames 1-480 --order interleave
python3 check_frames.py
python3 post.py
cd ../audio && nix-shell -p fluidsynth --run 'python3 make_audio.py'
```

The build scripts expect Blender 5.2 and the Python packages listed above. `pip_mix.wav` is muxed by `post.py` only when it encodes the full range 1–480.

## Known limits

- The frames were rendered at 1216×508 and upscaled, not rendered at native 1080p.
- With 28 samples per pixel, fine fur detail is smoothed by the denoiser. The temporal clean-up and grain in post hide most of the remaining shimmer.
- A frame renders identically when it follows the same frame as before, but Pip's fur shifts slightly depending on which frame was rendered before it (strand-level differences, about one grey level on average). A re-rendered frame is therefore not bit-identical to the original.
- The animation is procedural. It has arcs, squash and stretch and follow-through, but no hand-polished secondary motion of the kind a studio would add.
- This is a small, self-contained piece. It does not match the finish of a feature-film pipeline.
