"""Compose side-by-side MP4 (original video | Blender render PNGs) with audio.
usage: blender -b --factory-startup --python compose_preview.py -- <png_dir> <out_mp4> <video>
"""
import bpy, sys, os, glob
argv = sys.argv[sys.argv.index("--") + 1:]
fdir, out_mp4, video = argv[0], argv[1], argv[2]
comp = bpy.context.scene
comp.render.fps, comp.render.fps_base = 60, 1.001
files = sorted(glob.glob(os.path.join(fdir, 'b_*.png')))
comp.frame_start, comp.frame_end = 1, len(files)
comp.render.resolution_x, comp.render.resolution_y, comp.render.resolution_percentage = 1920, 540, 100
comp.sequence_editor_create()
seqs = comp.sequence_editor.strips
mv = seqs.new_movie('video', video, 2, 1)
mv.transform.scale_x = mv.transform.scale_y = 0.5
mv.transform.offset_x = -480
img = seqs.new_image('blender', files[0], 3, 1)
for f in files[1:]:
    img.elements.append(os.path.basename(f))
img.transform.offset_x = 480
seqs.new_sound('audio', video, 1, 1)
s = comp.render.image_settings
if hasattr(s, 'media_type'):
    s.media_type = 'VIDEO'
s.file_format = 'FFMPEG'
comp.render.ffmpeg.format = 'MPEG4'
comp.render.ffmpeg.codec = 'H264'
comp.render.ffmpeg.constant_rate_factor = 'HIGH'
comp.render.ffmpeg.audio_codec = 'AAC'
comp.render.use_sequencer = True
comp.render.filepath = out_mp4
bpy.ops.render.render(animation=True)
print("PREVIEW_DONE", out_mp4, flush=True)
