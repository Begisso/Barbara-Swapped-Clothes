import bpy, sys, os
# usage: -- video outdir cx cy cw ch outw outh [start end]
argv = sys.argv[sys.argv.index("--") + 1:]
path, outdir = argv[0], argv[1]
cx, cy, cw, ch, ow, oh = [int(v) for v in argv[2:8]]
clip = bpy.data.movieclips.load(path)
W, H = clip.size
start = int(argv[8]) if len(argv) > 8 else 1
end = int(argv[9]) if len(argv) > 9 else clip.frame_duration
sc = bpy.context.scene
fps = clip.fps
if abs(fps - 59.94) < 0.05:
    sc.render.fps, sc.render.fps_base = 60, 1.001
else:
    sc.render.fps, sc.render.fps_base = int(round(fps)), 1.0
sc.sequence_editor_create()
s = sc.sequence_editor.strips.new_movie("m", path, 1, 1)
scale = ow / float(cw)
s.transform.scale_x = scale
s.transform.scale_y = scale
# move crop centre (cx, cy) [pixels from top-left] to the render centre
s.transform.offset_x = (W / 2.0 - cx) * scale
s.transform.offset_y = (cy - H / 2.0) * scale
sc.frame_start, sc.frame_end = start, end
sc.render.resolution_x, sc.render.resolution_y = ow, oh
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'JPEG'
sc.render.image_settings.quality = 90
sc.render.use_sequencer = True
sc.render.use_compositing = False
sc.render.use_stamp = True
for a in dir(sc.render):
    if a.startswith("use_stamp_") and a not in ("use_stamp_note", "use_stamp_labels"):
        try: setattr(sc.render, a, False)
        except Exception: pass
sc.render.use_stamp_frame = True
sc.render.stamp_font_size = 16
sc.render.filepath = os.path.join(outdir, "f_")
bpy.ops.render.render(animation=True)
print("DONE", flush=True)
