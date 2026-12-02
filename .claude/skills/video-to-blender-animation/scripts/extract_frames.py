import bpy, sys, os
argv = sys.argv[sys.argv.index("--") + 1:]
path, outdir, resx, resy = argv[0], argv[1], int(argv[2]), int(argv[3])
stamp = len(argv) > 4 and argv[4] == "stamp"
clip = bpy.data.movieclips.load(path)
nframes = clip.frame_duration
fps = clip.fps
sc = bpy.context.scene
if abs(fps - 59.94) < 0.05:
    sc.render.fps, sc.render.fps_base = 60, 1.001
else:
    sc.render.fps, sc.render.fps_base = int(round(fps)), 1.0
sc.sequence_editor_create()
seqs = sc.sequence_editor.strips
s = seqs.new_movie("m", path, 1, 1)
s.transform.scale_x = resx / float(clip.size[0])
s.transform.scale_y = resy / float(clip.size[1])
sc.frame_start = 1
sc.frame_end = nframes
sc.render.resolution_x = resx
sc.render.resolution_y = resy
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'JPEG'
sc.render.image_settings.quality = 88
sc.render.use_sequencer = True
sc.render.use_compositing = False
sc.render.use_stamp = stamp
if stamp:
    for a in dir(sc.render):
        if a.startswith("use_stamp_") and a not in ("use_stamp_note", "use_stamp_labels"):
            try: setattr(sc.render, a, False)
            except Exception: pass
    sc.render.use_stamp_frame = True
    sc.render.stamp_font_size = max(14, int(22 * resy / 270.0 * 0.5))
sc.render.filepath = os.path.join(outdir, "f_")
bpy.ops.render.render(animation=True)
print("DONE", nframes, fps, flush=True)
