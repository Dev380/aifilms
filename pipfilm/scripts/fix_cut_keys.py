"""Hold the camera through the shutter interval at the end of each shot.

film.blend was built with the camera keyed up to the last frame of each shot
only, so with a centred shutter the last frame sampled the camera a quarter
frame into the next shot and came out smeared.  This inserts a key a quarter
frame after each cut that repeats the shot's final camera pose (film.py now
keys the whole quarter-frame grid itself, so new builds do not need this).

  blender -b assets/film.blend --python fix_cut_keys.py
"""
import bpy

sc = bpy.context.scene
cam = bpy.data.objects["cam"]
cam_d = cam.data
CUTS = [96, 192, 300, 396]

for b in CUTS:
    sc.frame_set(b)
    loc = cam.location.copy()
    q = cam.rotation_quaternion.copy()
    lens, fd, fs = cam_d.lens, cam_d.dof.focus_distance, cam_d.dof.aperture_fstop
    sc.frame_set(b, subframe=0.25)
    cam.location = loc
    cam.rotation_quaternion = q
    cam.keyframe_insert("location", frame=b + 0.25)
    cam.keyframe_insert("rotation_quaternion", frame=b + 0.25)
    cam_d.lens = lens
    cam_d.dof.focus_distance = fd
    cam_d.dof.aperture_fstop = fs
    cam_d.keyframe_insert("lens", frame=b + 0.25)
    cam_d.dof.keyframe_insert("focus_distance", frame=b + 0.25)
    cam_d.dof.keyframe_insert("aperture_fstop", frame=b + 0.25)
    print("held camera at", b + 0.25, tuple(round(v, 3) for v in loc))

for idb in (cam, cam_d):
    act = idb.animation_data.action
    for layer in act.layers:
        for strip in layer.strips:
            for cb in strip.channelbags:
                for fc in cb.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'LINEAR'

# verify: the camera must not move between the last frame of a shot and +0.25
for b in CUTS:
    sc.frame_set(b)
    a0 = cam.matrix_world.copy()
    sc.frame_set(b, subframe=0.25)
    a1 = cam.matrix_world.copy()
    print("check", b, "delta", round((a1.translation - a0.translation).length, 6))

bpy.ops.wm.save_mainfile()
print("saved", bpy.data.filepath)
