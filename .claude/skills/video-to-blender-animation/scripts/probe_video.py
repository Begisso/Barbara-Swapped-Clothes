import bpy
path = r"<ART>\Claude Barbara\Barbara Burst.mp4"
clip = bpy.data.movieclips.load(path)
print("CLIP size", tuple(clip.size), "frames", clip.frame_duration, "fps", clip.fps, flush=True)
sc = bpy.data.scenes.new("probe")
if not sc.sequence_editor:
    sc.sequence_editor_create()
seqs = sc.sequence_editor.strips if hasattr(sc.sequence_editor, "strips") else sc.sequence_editor.sequences
s = seqs.new_movie("m", path, 1, 1)
print("STRIP frames", s.frame_final_duration, "fps", getattr(s, "fps", None), "elem", s.elements[0].orig_width, s.elements[0].orig_height, flush=True)
for sd in seqs:
    print("strip", sd.name, sd.type)
s2 = seqs.new_sound("snd", path, 2, 1) if hasattr(seqs, "new_sound") else None
if s2:
    print("SOUND strip duration", s2.frame_final_duration)
