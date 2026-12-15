"""Profile where render time goes on one frame (toggle features, time each run)."""
import bpy, sys, time

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
frame = int(argv[0]) if argv else 150
spp = int(argv[1]) if len(argv) > 1 else 32
sc = bpy.context.scene
sc.render.use_persistent_data = False
sc.frame_set(frame)
sc.render.filepath = "/var/tmp/pipfilm/test/prof.png"
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_depth = '8'


def run(label):
    t = time.time()
    bpy.ops.render.render(write_still=False)
    print("PROFILE %-28s %.1fs" % (label, time.time() - t), flush=True)


run("baseline")
sc.render.use_compositing = False
run("no compositor")
bpy.data.objects["gobo"].hide_render = True
run("+ no gobo")
bpy.data.objects["fog"].hide_render = True
run("+ no fog")
bpy.data.objects["grass"].modifiers["wind"].show_render = False
bpy.data.objects["grass"].cycles.use_deform_motion = False
run("+ grass static, no deform mb")
bpy.data.objects["pip_body"].modifiers["Fur"].show_render = False
run("+ no fur")
sc.render.use_motion_blur = False
run("+ no motion blur")
bpy.data.materials["pip_skin"].node_tree.nodes["Principled BSDF"].inputs["Subsurface Weight"].default_value = 0.0
run("+ no skin SSS")
sc.cycles.use_denoising = False
run("+ no denoise")
sc.camera.data.dof.use_dof = False
run("+ no DOF")
