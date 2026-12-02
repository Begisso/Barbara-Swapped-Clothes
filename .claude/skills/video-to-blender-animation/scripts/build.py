"""Build Barbara burst animation into the Duck Bag scene.
usage: blender -b "Barbara Duck Bag.blend" --python build.py -- <data_module> [--save PATH] [--render f1,f2,..] [--sheet OUT] [--nophys] [--res 480x270] [--cam NAME]
"""
import bpy, sys, os, math, importlib, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mathutils import Vector, Matrix, Quaternion, Euler
import barbara_lib as L

argv = sys.argv[sys.argv.index("--") + 1:]
data_name = argv[0]
opts = {}
i = 1
while i < len(argv):
    a = argv[i]
    if a in ('--save', '--render', '--sheet', '--res', '--frames_dir', '--view', '--crop', '--chunk', '--vmap', '--fit', '--rdir', '--camfix', '--silfit', '--silblend'):
        opts[a] = argv[i + 1]; i += 2
    else:
        opts[a] = True; i += 1
D = importlib.import_module(data_name)
VIDEO = r"<ART>\Claude Barbara\Barbara Burst.mp4"
t0 = time.time()

sc = bpy.context.scene
sc.render.fps = 60
sc.render.fps_base = 1.001
sc.frame_start = 1
sc.frame_end = D.FRAME_END
arm = bpy.data.objects[L.ARM_NAME]
face = bpy.data.objects['Face']
rig = L.Rig(arm)

# ------------------------------------------------------------ clear old anim
if arm.animation_data and arm.animation_data.action:
    arm.animation_data.action = None
for pb in arm.pose.bones:
    pb.rotation_mode = 'QUATERNION'
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.location = (0, 0, 0)
    pb.scale = (1, 1, 1)

act = bpy.data.actions.new("Barbara_Burst_Body")
arm.animation_data_create()
arm.animation_data.action = act
if hasattr(act, 'id_root'):
    pass

# ------------------------------------------------------------ body keys -> smooth per-frame bake
import numpy as _np
prevq = {}
key_frames, key_vals = [], []          # per key: {bone: [qw,qx,qy,qz] (+ loc for root)}
for key in D.POSE_KEYS:
    f = key[0]
    bases = rig.solve(key[1])
    vals = {}
    for n, (loc, q) in bases.items():
        if L.is_phys(n):
            continue
        pq = prevq.get(n)
        if pq is not None and pq.dot(q) < 0:
            q = -q
        prevq[n] = q.copy()
        vals[n] = list(q) + (list(loc) if n == L.ROOT else [])
    key_frames.append(f)
    key_vals.append(vals)
BODY_CUTS = getattr(D, 'BODY_CUTS', (47,))
segs = L.segments_from_cuts(BODY_CUTS, D.FRAME_END)
bone_names = list(key_vals[0].keys())
per_frame = {n: _np.zeros((D.FRAME_END, len(key_vals[0][n]))) for n in bone_names}
for s, e in segs:
    ks = [i for i, f in enumerate(key_frames) if s <= f <= e]
    if not ks:
        continue
    ts = [key_frames[i] for i in ks]
    tq = list(range(s, e + 1))
    for n in bone_names:
        ys = [key_vals[i][n] for i in ks]
        per_frame[n][s - 1:e] = L.catmull_rom(ts, ys, tq)
for f in range(1, D.FRAME_END + 1):
    for n in bone_names:
        v = per_frame[n][f - 1]
        q = Quaternion(v[:4]).normalized()
        pb = arm.pose.bones[n]
        pb.rotation_quaternion = q
        pb.keyframe_insert('rotation_quaternion', frame=f, group=n)
        if n == L.ROOT:
            pb.location = Vector(v[4:7])
            pb.keyframe_insert('location', frame=f, group=n)
fmap = L.fcurve_map(act)
for fc in fmap.values():
    for kp in fc.keyframe_points:
        kp.interpolation = 'CONSTANT' if int(round(kp.co[0])) + 1 in BODY_CUTS else 'LINEAR'
print("BODY KEYS", len(D.POSE_KEYS), "-> per-frame bake", D.FRAME_END, "segments", segs, "t=%.1f" % (time.time() - t0), flush=True)

# ------------------------------------------------------------ per-frame tracked body (optional)
if '--fit' in opts:
    import fit_apply
    fit_apply.apply(arm, rig, opts['--fit'], D.FRAME_END, hand_overrides=getattr(D, 'HAND_OVERRIDE', ()),
                    track_lock=getattr(D, 'TRACK_LOCK', ()))
    print("FIT applied t=%.1f" % (time.time() - t0), flush=True)

# ------------------------------------------------------------ per-frame silhouette fit (optional, overrides body)
if '--silfit' in opts:
    import silfit_apply
    _blend = tuple(float(x) for x in opts['--silblend'].split(',')) if '--silblend' in opts else None
    silfit_apply.apply(arm, opts['--silfit'].split(';'), D.FRAME_END, cuts=getattr(D, 'BODY_CUTS', (47,)), blend=_blend,
                       include_phys='--nophys' in opts)
    print("SILFIT applied t=%.1f" % (time.time() - t0), flush=True)

# ------------------------------------------------------------ physics
L.check_rest_collisions(arm, rig)
if '--nophys' not in opts:
    L.bake_springs(arm, rig, 1, D.FRAME_END, substeps=4, reset_frames=getattr(D, 'PHYS_RESET', ()))
    print("PHYS done t=%.1f" % (time.time() - t0), flush=True)

# ------------------------------------------------------------ face keys
sk = face.data.shape_keys
if sk.animation_data and sk.animation_data.action:
    sk.animation_data.action = None
used = set()
for f, vals in D.FACE_KEYS:
    used |= set(vals.keys())
used = sorted(used)
for kb in sk.key_blocks[1:]:
    kb.value = 0.0
for f, vals in D.FACE_KEYS:
    for n in used:
        kb = sk.key_blocks[n]
        kb.value = vals.get(n, 0.0)
        kb.keyframe_insert('value', frame=f)
if sk.animation_data and sk.animation_data.action:
    sk.animation_data.action.name = "Barbara_Burst_Face"
print("FACE KEYS", len(D.FACE_KEYS), "shapes", used, flush=True)

# ------------------------------------------------------------ eyes look (optional)
# ------------------------------------------------------------ camera
cam = bpy.data.objects.get('Burst Camera')
if cam is None:
    cd = bpy.data.cameras.new('Burst Camera')
    cam = bpy.data.objects.new('Burst Camera', cd)
    sc.collection.objects.link(cam)
cd = cam.data
cd.sensor_fit = 'HORIZONTAL'
cd.sensor_width = 36.0
cd.clip_start = 0.02
cd.clip_end = 200
cam.rotation_mode = 'XYZ'
if cam.animation_data:
    cam.animation_data_clear()
if cd.animation_data:
    cd.animation_data_clear()
prev_e = None
cam_cuts = [ck['f'] for ck in D.CAM_KEYS if ck.get('cut')]
for s, e_ in L.segments_from_cuts(cam_cuts, D.FRAME_END):
    ks = [ck for ck in D.CAM_KEYS if s <= ck['f'] <= e_]
    ts = [ck['f'] for ck in ks]
    ys = [list(ck['pos']) + list(ck['tgt']) + [ck['lens'], ck.get('roll', 0.0)] for ck in ks]
    vals = L.catmull_rom(ts, ys, list(range(s, e_ + 1)))
    # optional extra smoothing of the camera path inside sub-ranges (removes key-to-key wobble)
    for a, b, win in getattr(D, 'CAM_SMOOTH', []):
        lo, hi = max(a, s), min(b, e_)
        if hi - lo + 1 < win:
            continue
        seg = vals[lo - s:hi - s + 1].copy()
        half = win // 2
        x = _np.arange(-half, half + 1)
        cfs = _np.linalg.pinv(_np.vander(x, 3, increasing=True))[0]
        pad = _np.concatenate([seg[:1].repeat(half, 0), seg, seg[-1:].repeat(half, 0)], 0)
        sm = _np.array([cfs @ pad[i:i + win] for i in range(len(seg))])
        # blend in/out over 6 frames at the range ends to stay continuous
        w = _np.ones(len(seg))
        ramp = min(6, len(seg) // 2)
        w[:ramp] = _np.linspace(0, 1, ramp)
        w[-ramp:] = _np.linspace(1, 0, ramp)
        vals[lo - s:hi - s + 1] = seg * (1 - w[:, None]) + sm * w[:, None]
    for i, f in enumerate(range(s, e_ + 1)):
        v = vals[i]
        q = L.look_at_quat(v[0:3], v[3:6], v[7])
        e = q.to_euler('XYZ', prev_e) if prev_e is not None else q.to_euler('XYZ')
        prev_e = e
        cam.location = v[0:3]
        cam.rotation_euler = e
        cd.lens = v[6]
        cam.keyframe_insert('location', frame=f)
        cam.keyframe_insert('rotation_euler', frame=f)
        cd.keyframe_insert('lens', frame=f)
if '--camfix' in opts:
    # per-frame camera correction solved from the video (track_fit.py camfix)
    CF = _np.load(opts['--camfix'])['CAMM']
    prev_e = None
    LE = _np.zeros((D.FRAME_END, 6))
    for f in range(1, D.FRAME_END + 1):
        Mf = Matrix([list(r) for r in CF[f - 1]])
        loc_, rot_, _sc = Mf.decompose()
        e = rot_.to_euler('XYZ', prev_e) if prev_e is not None else rot_.to_euler('XYZ')
        prev_e = e
        LE[f - 1] = list(loc_) + list(e)
    # final smoothing of the corrected camera path inside each shot (no smoothing across cuts / the pull-back)
    for a, b, _w in getattr(D, 'CAM_SMOOTH', []):
        win = 15
        seg = LE[a - 1:b].copy()
        if len(seg) < win + 4:
            continue
        half = win // 2
        x = _np.arange(-half, half + 1)
        cfs = _np.linalg.pinv(_np.vander(x, 3, increasing=True))[0]
        pad = _np.concatenate([seg[:1].repeat(half, 0), seg, seg[-1:].repeat(half, 0)], 0)
        sm = _np.array([cfs @ pad[i:i + win] for i in range(len(seg))])
        w = _np.ones(len(seg)); ramp = 4
        w[:ramp] = _np.linspace(0, 1, ramp); w[-ramp:] = _np.linspace(1, 0, ramp)
        LE[a - 1:b] = seg * (1 - w[:, None]) + sm * w[:, None]
    for f in range(1, D.FRAME_END + 1):
        cam.location = LE[f - 1, :3]
        cam.rotation_euler = LE[f - 1, 3:]
        cam.keyframe_insert('location', frame=f)
        cam.keyframe_insert('rotation_euler', frame=f)
    print("CAMFIX applied", flush=True)
if cam.animation_data.action == cd.animation_data.action:
    cam.animation_data.action.name = "Burst_Camera"          # one slotted action (object + lens)
else:
    cam.animation_data.action.name = "Burst_Camera"
    cd.animation_data.action.name = "Burst_Camera_Lens"
cmap = L.fcurve_map(cam.animation_data.action)
lmap = L.fcurve_map(cd.animation_data.action)
for fc in list(cmap.values()) + list(lmap.values()):
    for kp in fc.keyframe_points:
        kp.interpolation = 'CONSTANT' if int(round(kp.co[0])) + 1 in cam_cuts else 'LINEAR'
    fc.update()
sc.camera = cam

# video as camera background (viewport reference only)
clip = None
for c in bpy.data.movieclips:
    if c.filepath and os.path.basename(bpy.path.abspath(c.filepath)) == os.path.basename(VIDEO):
        clip = c
if clip is None:
    clip = bpy.data.movieclips.load(VIDEO)
cd.background_images.clear()
bg = cd.background_images.new()
bg.source = 'MOVIE_CLIP'
bg.clip = clip
bg.alpha = 0.5
bg.display_depth = 'FRONT'
bg.clip_user.proxy_render_size = 'FULL'
cd.show_background_images = True
print("CAMERA keys", len(D.CAM_KEYS), flush=True)

# ------------------------------------------------------------ save
if '--save' in opts:
    # shot markers + reference audio for synced playback
    sc.timeline_markers.clear()
    for f, name in getattr(D, 'MARKERS', []):
        sc.timeline_markers.new(name, frame=f)
    sc.sequence_editor_create()
    seqs = sc.sequence_editor.strips
    for s in list(seqs):
        if s.name == 'Burst reference audio':
            seqs.remove(s)
    snd = seqs.new_sound('Burst reference audio', VIDEO, 1, 1)
    sc.sync_mode = 'AUDIO_SYNC'
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=opts['--save'], copy=False)
    print("SAVED", opts['--save'], flush=True)

# ------------------------------------------------------------ comparison renders
if '--render' in opts:
    frames = [int(v) for v in opts['--render'].split(',')]
    rx, ry = [int(v) for v in opts.get('--res', '480x270').split('x')]
    crop = None
    if '--crop' in opts:
        cx, cy, cw, chh = [int(v) for v in opts['--crop'].split(',')]
        crop = (cx, cy, cw, chh)
        sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
        sc.render.use_border = True
        sc.render.use_crop_to_border = True
        sc.render.border_min_x = (cx - cw / 2) / 1920.0
        sc.render.border_max_x = (cx + cw / 2) / 1920.0
        sc.render.border_min_y = 1.0 - (cy + chh / 2) / 1080.0
        sc.render.border_max_y = 1.0 - (cy - chh / 2) / 1080.0
        rx, ry = cw, chh
        opts.setdefault('--frames_dir', os.path.join(HERE, 'frames_full'))
    else:
        sc.render.resolution_x, sc.render.resolution_y = rx, ry
    sc.render.resolution_percentage = 100
    for o in bpy.data.objects:
        if o.name.startswith('Body.008'):
            o.hide_render = True   # comparison renders only (not saved)
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGBA'
    sc.render.use_sequencer = False
    try:
        sc.eevee.taa_render_samples = 8
    except Exception:
        pass
    if '--backcam' in opts:
        bc_d = bpy.data.cameras.new('BackCheck')
        bc = bpy.data.objects.new('BackCheck', bc_d)
        sc.collection.objects.link(bc)
        bc.rotation_mode = 'QUATERNION'
        bc.location = (0.0, 6.2, 1.5)
        bc.rotation_quaternion = L.look_at_quat(bc.location, (0.0, 0.0, 1.12))
        bc_d.sensor_fit = 'HORIZONTAL'
        bc_d.sensor_width = 36
        bc_d.lens = 24.44
        sc.camera = bc
    vmap = None
    if '--vmap' in opts:
        vmap = [tuple(int(x) for x in p.split(':')) for p in opts['--vmap'].split(',')]
    fdir = opts.get('--frames_dir', os.path.join(HERE, 'frames_small'))
    rdir = opts.get('--rdir', os.path.join(HERE, 'renders'))
    os.makedirs(rdir, exist_ok=True)
    rows = []
    for f in frames:
        sc.frame_set(f)
        p = os.path.join(rdir, 'r_%04d.png' % f)
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(p)
        r = np.array(im.pixels[:], dtype=np.float32).reshape(ry, rx, 4)
        bpy.data.images.remove(im)
        vf = f
        if vmap:
            for (m0, b0), (m1, b1) in zip(vmap[:-1], vmap[1:]):
                if m0 <= f <= m1:
                    vf = int(round(b0 + (f - m0) * (b1 - b0) / float(m1 - m0)))
                    break
        vp = os.path.join(fdir, 'f_%04d.jpg' % vf)
        vi = bpy.data.images.load(vp)
        vw, vh = vi.size
        v = np.array(vi.pixels[:], dtype=np.float32).reshape(vh, vw, 4)
        bpy.data.images.remove(vi)
        if crop:
            cx, cy, cw, chh = crop
            s = vw / 1920.0
            # numpy rows are bottom-up
            y0 = vh - int((cy + chh / 2) * s)
            x0 = int((cx - cw / 2) * s)
            v = v[y0:y0 + int(chh * s), x0:x0 + int(cw * s)]
            vh, vw = v.shape[:2]
        if r.shape[0] != ry or r.shape[1] != rx:
            ry2, rx2 = r.shape[:2]
            ys = (np.arange(ry) * ry2 / ry).astype(int)
            xs = (np.arange(rx) * rx2 / rx).astype(int)
            r = r[ys][:, xs]
        if (vw, vh) != (rx, ry):
            ys = (np.arange(ry) * vh / ry).astype(int)
            xs = (np.arange(rx) * vw / rx).astype(int)
            v = v[ys][:, xs]
        a = r[:, :, 3:4]
        rend = r.copy()
        rend[:, :, :3] = r[:, :, :3] * a + 0.15 * (1 - a)
        rend[:, :, 3] = 1
        ov = v.copy()
        ov[:, :, :3] = v[:, :, :3] * (1 - 0.55 * a) + r[:, :, :3] * 0.55 * a
        rows.append(np.concatenate([v, rend, ov], axis=1))
        print("RENDERED", f, flush=True)
    base = opts.get('--sheet', os.path.join(HERE, 'sheets', 'cmp.jpg'))
    chunk = int(opts.get('--chunk', 5))
    for ci in range(0, len(rows), chunk):
        part = rows[ci:ci + chunk]
        sheet = np.concatenate(part[::-1], axis=0)
        out = bpy.data.images.new("sheet%d" % ci, sheet.shape[1], sheet.shape[0], alpha=True)
        out.pixels[:] = sheet.ravel()
        out.filepath_raw = base.replace('.jpg', '_%d.jpg' % (ci // chunk))
        out.file_format = 'JPEG'
        out.save()
        print("SHEET", out.filepath_raw, flush=True)
print("TOTAL %.1f s" % (time.time() - t0))
