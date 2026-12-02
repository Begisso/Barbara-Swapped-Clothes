import bpy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import barbara_lib as L
sc = bpy.context.scene
print("FILE", bpy.data.filepath)
print("FPS", sc.render.fps, sc.render.fps_base, "RANGE", sc.frame_start, sc.frame_end, "CAMERA", sc.camera.name, "RES", sc.render.resolution_x, sc.render.resolution_y)
print("MARKERS", [(m.frame, m.name) for m in sorted(sc.timeline_markers, key=lambda m: m.frame)])
print("STRIPS", [(s.name, s.type) for s in sc.sequence_editor.strips] if sc.sequence_editor else None)
arm = bpy.data.objects[L.ARM_NAME]
act = arm.animation_data.action
fcs = list(L.iter_fcurves(act))
phys = [fc for fc in fcs if L.is_phys(fc.data_path.split('"')[1])]
print("ACTION", act.name, "fcurves", len(fcs), "physics fcurves", len(phys), "range", tuple(act.frame_range))
face = bpy.data.objects['Face']
print("FACE ACTION", face.data.shape_keys.animation_data.action.name)
cam = sc.camera
print("CAM ACTION", cam.animation_data.action.name, "LENS ACTION", cam.data.animation_data.action.name, "BG", len(cam.data.background_images))
for f in (1, 94, 118, 163, 230):
    sc.frame_set(f)
    pb = arm.pose.bones
    head = (arm.matrix_world @ pb['Bip001 Head'].head)
    hair = (arm.matrix_world @ pb['+HairS L F03'].tail)
    print("F%d head %s hairtip %s cam %s lens %.1f" % (f, tuple(round(v, 3) for v in head), tuple(round(v, 3) for v in hair), tuple(round(v, 2) for v in cam.location), cam.data.lens))
print("BODY008 hide_render", bpy.data.objects['Body.008'].hide_render)
