"""Render the Burst Camera animation and build a side-by-side MP4 (video | blender).
usage: blender -b "Barbara Duck Bag - Burst.blend" --python render_preview.py -- <frames_dir> <out_mp4> <video>
"""
import bpy, sys, os, glob
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:]
fdir, out_mp4, video = argv[0], argv[1], argv[2]
os.makedirs(fdir, exist_ok=True)
sc = bpy.context.scene
cam = sc.camera
print("CAMERA", cam.name if cam else None, "use_sequencer", sc.render.use_sequencer,
      "strips", [s.type for s in sc.sequence_editor.strips] if sc.sequence_editor else None, flush=True)
for o in bpy.data.objects:
    if o.name.startswith('Body.008'):
        o.hide_render = True          # preview only (file is not saved)
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 960, 540, 100
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.image_settings.color_mode = 'RGB'
try:
    sc.eevee.taa_render_samples = 16
except Exception:
    pass
# sanity: the reference audio strip must not replace the 3D render
sc.frame_set(120)
sc.render.filepath = os.path.join(fdir, 'check.png')
bpy.ops.render.render(write_still=True)
im = bpy.data.images.load(os.path.join(fdir, 'check.png'))
a = np.array(im.pixels[:]).reshape(540, 960, 4)
print("CHECK std", float(a[:, :, :3].std()), flush=True)
sc.render.filepath = os.path.join(fdir, 'b_')
sc.frame_start, sc.frame_end = 1, 314
bpy.ops.render.render(animation=True)
print("RENDERED SEQUENCE", flush=True)
