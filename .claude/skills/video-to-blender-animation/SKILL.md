---
name: video-to-blender-animation
description: Port a character animation from a reference video (game cutscene / gameplay capture) onto the matching rigged model in Blender, including body poses, facial shape keys, camera moves and baked spring-bone physics (hair, skirt, ribbons, bags), verified with overlay comparison renders. Use when the user gives a .blend with a rigged character plus an .mp4 of the same character animating and asks to "port", "recreate", "match" or "copy" the animation, emotions, camera or physics into Blender.
---

# Video → Blender animation port (analysis-by-synthesis)

No pose-estimation libraries are needed. Everything runs in Blender's bundled Python
(`blender -b file.blend --python script.py -- args`). The loop is:
**extract frames → read the shots → keyframe a pose spec → render the rig from the matched camera → overlay it on the video frame → correct → repeat.**

Scripts live in `scripts/`. `barbara_lib.py` holds the solver and physics, `build.py` the pipeline, and `anim_data.py` the keyframe data, which is the file you edit.

## 1. Inspect inputs
- `inspect_blend.py`: scenes, fps, objects, armature bones (head/tail, rest axes), shape keys, constraints, materials.
- `probe_video.py`: size, frame count and fps through `bpy.data.movieclips.load`. There is no ffmpeg CLI on this machine; Blender has ffmpeg built in.
- Set the scene fps to the video fps (59.94 → `fps=60, fps_base=1.001`) so Blender frame N = video frame N.

## 2. Extract and read the video
- `extract_frames.py <video> <outdir> <w> <h> [stamp]` renders through the VSE with the frame number burned in.
  **Gotcha:** a movie strip is NOT auto-fit to the render size. Set `strip.transform.scale_x/y = res/orig`, or you get a center crop.
- `extract_crop.py <video> <outdir> cx cy cw ch ow oh [start end]` makes native-resolution crops around a small (wide-shot) character.
- `contact_sheet.py <dir> <out.jpg> start end step cols` builds grid sheets. Use about 16 tiles per sheet so the image stays under ~1930 px.
- `cut_detect.py` prints block-averaged frame differences; spikes are candidate cuts or fast moves. Confirm them visually: flashes are not cuts.
- If the user supplies a second angle (here a behind-view gameplay capture), sync it to the main clip with piecewise-linear sync points.

## 3. Calibrate cameras from the image
- Assume Genshin gameplay vfov ≈ 45° (cutscene close-ups ≈ 30°). In Blender: `lens = 10.125 / tan(vfov/2)` with 36 mm horizontal sensor fit.
- The horizon line gives the pitch: `pitch = atan(px_above_center / f_px)`, with `f_px = 540 / tan(vfov/2)` at 1080p.
- Character height in pixels (hat to feet ≈ 1.6 m here) plus the feet/head angles gives distance D and height H.
  Then refine with overlays.
- Use one camera object keyed with location, Euler rotation (`to_euler(prev)` for continuity) and lens.
  Before a hard cut, set the key's interpolation to CONSTANT.
- **Measure sizes at native resolution** (crop mode). Downscaled sheets misled me twice.

## 4. Pose solver (barbara_lib.Rig.solve)
Pose specs are written in character space (+X = her left, −Y = her front, +Z = up, root yaw applied):
- `'aim'`: direction a bone's +Y should point. Upper limbs are auto-twisted so the elbow/knee hinge stays natural: `hinge = upper_dir × lower_dir` aligned to the lower bone's local Z.
- `'palm'`: palm-normal hint for hands (hand local +X on Bip001 rigs). Forearms inherit it, so pronation lives in the forearm.
- `'r'`: Euler rotation (degrees) about armature axes relative to the parent. Used for spine, neck and head (+rx = nod down, +ry = tilt to her left, +rz = turn to her left).
- `'flat'`: foot keeps its rest orientation (level on the ground). `'lc'` / `'ls'`: finger curl/spread, curl = −Z local. Presets: `hand_preset(side, 'relaxed'|'open'|'flat'|'point'|'fist'|'soft'|'cup'|'grace')`.
- `_ground: 'L'|'R'|'both'` shifts the root so the planted foot touches z = 0.
- Root yaw (`th`) is continuous; keep consecutive keys < 180° apart (quaternion hemisphere fix is applied).
- Hand positions: compute shoulder → elbow (≈0.21 m) → wrist (≈0.18 m) explicitly, then derive aim vectors.

## 5. Face
`face_sheet.py` renders every shape key at 1.0 into a labelled-by-order grid (`face_shapekeys_sheet.jpg`).
Key all used shape keys at every face key so values never drift.

Barbara map:
- **Mouth:** Smile01 = closed smile, Smile02 = open smile, A01 = "a", Default = slight smile.
- **Eyes:** WinkA_L/R = happy ^^ (each closes that side), WinkB = soft closed / blink, Jito = half-lidded.
- **Brows:** Brow_Smily / Shy / Trouble per side.

## 6. Physics (spring bones), "follow physics"
- `bake_springs()` runs a Verlet spring-bone simulation (VRM-style) on every chain whose name starts with `+HairS`, `+SkirtB/F/S`, `+AmiceB` or `+WaistBagS`.
  It uses 4 substeps per frame, gravity, drag, stiffness toward the animated pose, and sphere colliders on thighs, spine, head and upper arms.
- The result is baked to quaternion keys in the action group "Physics", so it plays back without addons.
- `check_rest_collisions()` warns when a collider overlaps a chain at rest. Shrink that collider.
- `PHYS_RESET` frames re-settle the chains after a pose snap (the gameplay → cutscene cut), so nothing whips.
- Tune with `CHAIN_PARAMS` (k = stiffness, drag, grav, rad).

## 7. Compare and iterate (build.py)
```
blender -b "Model.blend" --python build.py -- anim_data --render 52,58,64 --res 640x360 --frames_dir frames_med --sheet sheets/cmp.jpg
blender -b "Model.blend" --python build.py -- anim_data --render 150,163 --crop 960,600,800,600 --chunk 4 --sheet sheets/w.jpg
blender -b "Model.blend" --python build.py -- anim_data --backcam --frames_dir back_med --vmap "47:170,94:220,130:254" --render 66,94 --crop 930,620,720,600
blender -b "Model.blend" --python build.py -- anim_data --save "Model - Burst.blend"
```
- Each row of a comparison sheet is video | render | 55% overlay.
- `--crop` renders a border region at full HD and compares it against the same crop of the full-res frame.
- `--backcam` checks the legs against a second (behind) video through a time map.
- `--nophys` skips the bake for speed.
- The whole build plus physics bake takes about 3 s; EEVEE renders take about 0.7 s each after a ~6 s shader compile.

## 8. Per-frame tracking (v2: hand keys become the prior, video detections correct every frame)
The pose detector runs in an isolated package folder, not inside Blender.
- Install: `"<Blender>\5.2\python\bin\python.exe" -m pip install --target <scratch>\pylibs --no-deps rtmlib onnxruntime opencv-python-headless flatbuffers protobuf coloredlogs humanfriendly sympy mpmath packaging tqdm`
- Run the scripts with `python.exe -I`. The ONNX models download on first use, into `~/.cache/rtmlib`.

Pipeline (the data from this session is in `tracking_data/`):
1. `build.py ... --save prior.blend`: the hand keys, baked per frame with segment-aware Catmull-Rom (`BODY_CUTS`, `CAM_SMOOTH`).
2. `blender -b prior.blend --python export_prior.py -- kp/prior.npz`: per-frame rig landmarks in COCO-WholeBody indices, plus camera matrices.
3. `python -I detect_all.py kp/kp.npz frames_full:1:314 back_full:100:420 side_full:150:450`: RTMW wholebody, 133 keypoints, every frame.
4. `track_fit.py kp calib3`: windowed PnP for the moving gameplay cameras of the auxiliary views. They are only trusted where the error is under 11 px.
5. `track_fit.py kp camfix`: a 3-DOF per-frame main-camera correction (image shift → pan/tilt, scale → dolly), smoothed (41) and clamped. **This is what aligned the faces.**
6. `track_fit.py kp fit`: per joint, Gauss-Newton fitting of the projections to the detections plus a prior pull. It uses a Huber loss and depth-aware gating (25 cm, then 15 cm), drops points within 30 px of the frame edge, makes two passes, then applies Savitzky-Golay (15, 3).
7. `build.py ... --fit kp/fit.npz --camfix kp/camfix.npz --save "...Burst.blend"`. Here `fit_apply.py` sets:
   - root yaw and height from the fit (yaw clamped to ±35° of the prior);
   - the trunk split over 3 spine bones (clamped to 25°);
   - limb aims, only where both joints were observed;
   - the head from eyes and nose (clamped to 30°);
   - fingers, clavicles and neck from the prior;
   - a smoothed ground snap and a final per-bone SG(9).

Diagnostics:
- `compose_cmp.py` makes video | A | B overlay sheets.
- `diag_joints.py` draws detected (red), fitted (green) and rig (blue) joints. Use it whenever "the fit looks right but the render doesn't".
- `jitter_check.py X.blend -- 47 5` gives frame-level jitter, the deviation from a 5-frame local fit.

Results:
- The main-view joint error went from about 17 px for the hand keys to 0.2 px fitted.
- Jitter mean is 9.3 mm, vs 12.3 mm for the hand-keyed v1.

## 9. Silhouette fit (v4: match the video outline frame by frame; this is what the user judges)
The user checks results in the camera view with the video background at 50%. Keypoint-only tracking plus smoothing left heads about 90 px off and gestures wrong. Fit every frame to the character's **outline**.

Pipeline (scripts in `scripts/`, data in the scratchpad `kp/`):
1. **Masks.** `seg_frames.py`: anime segmentation (skytnt ISNet `isnetis.onnx` on onnxruntime, from huggingface `skytnt/anime-seg`).
   - `sf_windows.py` computes per-frame zoom windows `(x0, y0, s)`, exactly 16:9 at `s = 60/k`. Small, far-away figures are segmented and fitted zoomed, up to 2×. At full frame the model misses a 60 px figure in sparkles.
   - `seg_fix.py`: for frames that still come back empty, do a tight portrait crop plus a grey opening (5→11 px) to remove sparkles. Accept the first mask whose area is 0.35–2.5× the model's.
2. **Mesh data.** `export_lbs.py` (in Blender) writes rest verts, top-4 weights, triangles, bone rest matrices, per-frame `matrix_basis` and camera.
   - `silcore.py` reproduces Blender's skinning in numpy: mean error 0.02 mm. Validate this first.
3. **The fit.** `silfit.py start end out.npz --warm 6 --dbg dir`, run as 7 parallel chunks with 2 BLAS threads each (~15 min for 314 frames).
   - Damped Gauss-Newton per frame over 78 + 87 parameters: root translation and rotation, spine, neck/head, clavicles, arms, hands, legs, finger curl/spread (only when the hand keypoints are confident), **plus every hair, skirt, cape and bag chain bone**.
   - Residuals:
     - 2D ICP model outline → video outline and video outline → model outline. Huber 3 px; cutoff 40 px, ×3 for hair vertices.
     - RTMW keypoints with confidence ≥ 0.5. Drop points within 12 px of the frame edge.
     - Weak regularization toward the prior pose, plus a continuity pull toward the previous solution carried forward by the prior's motion.
   - After 4 iterations, the mask is trimmed to 28 px around the model. This drops summon VFX attached to her outline.
   - **Jacobian bug to avoid:** for blended vertices, the derivative of a bone rotation must use the influence-weighted positions Σ w_k S_k v of the bones *inside* the rotated subtree, not the blended vertex. The naive version is up to 14% wrong. Check it against finite differences (`silfit_check.py`).
   - When no mask survives, fit keypoints only (needs ≥ 6 body keypoints).
4. **Merge.** `sf_merge.py out.npz chunks...`: frames with IoU < 0.5 and not trusted keypoints-only (hidden by flashes) are **bridged**. The good frames on both sides are carried by the prior's motion and cross-faded with smoothstep. Then a 3-tap tangent-space blend inside each shot (the user allowed light smoothing to avoid steppy motion).
5. **Build.** `build.py anim_data --fit ... --camfix ... --silfit kp/sf_final.npz --nophys --save ...`.
   - `--nophys` because the chains come from the fit, not the simulation.
   - Verify by re-exporting: pose diff 1e-5, camera diff 0.
6. **Evaluate.** `sf_eval.py` gives per-frame IoU against the trimmed mask, and second-difference jitter of the head, hands, twin-tail tips and feet.

Result: IoU mean went from 0.61 to 0.72, and median from 0.67 to 0.80. The median outline distance on fitted frames is 2–5 px. 19 frames are bridged (68–75, 81–82, 107–110 and a few single frames).

## Pitfalls learned
- **The user's acceptance test is the camera-view overlay.** Measure IoU and outline px for every frame, and show before/after outline overlays (`sfdbg_all2/`). Don't argue from sparse sheets.
- **Smoothing hides misfits.** Fit each frame exactly, then apply at most a 3-tap blend. Bridge occluded frames from both neighbors instead of letting the solver run unconstrained.
- **Segmentation includes summons and VFX** (the Melody Loop jellyfish touches her hat). Keep only the mask components touching the model, and trim to a band around the converging model.
- **Never use Blender AUTO/AUTO_CLAMPED handles across a cut.** AUTO overshoot through the 46→47 snap swung the camera into the character. Clamped handles stop at every key, which causes the stutter. Bake per frame with your own segment-aware spline instead.
- **When single-view fitting slides the whole body, the camera is wrong, not the body.** Correct the camera first (camfix), then fit the limbs.
- **Detector quirks on anime characters:**
  - back views mirror left/right, so pick the labeling against the prior projection;
  - joints at the frame edge are guesses;
  - VFX bursts produce junk, so gate on depth-aware distance from the prior.
- Auxiliary gameplay cameras move during a burst. A static PnP fails (18 px error, wrong side), and per-frame PnP on ~12 joints is unstable. Windowed PnP is the usable compromise.
- **Gestures need their own pass.** Body tracking doesn't produce finger poses, and overlapping hands break the detector.
  - Pose gestures (here the two-hand heart, 99–103) explicitly. Use `arm_ik()` (wrist target plus elbow hint, real limb lengths), explicit thumb aims, and palms turned to face each other.
  - Verify the fingertip positions numerically (`debug_heart.py`).
  - Then use `TRACK_LOCK` so the keyed arms override the tracking there.
- **Smoothing vs. gestures.** Apply lock windows *after* the temporal smoothing, and hold keys through short gestures (here key 103 = key 102). Otherwise SG and the spline blend in the next pose.
- **Spring hair in spins:** an unlimited low-stiffness spring flings twin-tails horizontal ("horns"). Use higher k and drag plus a per-chain `maxang` swing limit (twin-tails 55°, side locks 20°, skirt 40°).
- **Check every gesture and expression against the video frame by frame,** not just silhouette alignment. The user caught the missing heart and the eye timing that overlay checks had passed.
- **Don't extract or decrypt animation from the installed game client.** It is encrypted and against the ToS. If the user exports the clip themselves (FBX on the same Bip001 rig), import and retarget it 1:1 instead.
- Set `rotation_mode` **before** assigning `rotation_quaternion`. Changing the mode converts, and so overwrites, the value.
- Blender 5.x actions are layered: fcurves live in `action.layers[].strips[].channelbags[].fcurves` (see `iter_fcurves`).
- **Spin direction:** decide it from which shoulder or side is toward camera and where the duck bag is (left hip). Don't decide it from "which way she faces". I had it backwards once.
- **Foreshortening:** calves folded straight back look like straight legs from the front. For a tuck jump the feet must go back *and up*, and the hips rise only ~0.15 m.
- A sound-only VSE strip does not replace the 3D render, so it is safe for synced reference audio.
- Leave the user's unrelated objects alone (here the big duck `Body.008`). Only hide them in comparison renders.

---

## Session history (2026-11-19): Barbara "Shining Miracle" burst port

**Inputs:**
- `Barbara Duck Bag.blend`: Summertime costume, Bip001 rig with 93 bones, 48 face shape keys, scene originally at 25 fps.
- `Barbara Burst.mp4`: 314 frames, 59.94 fps, 1080p.
- `behnid for reference.mp4`: a behind-view gameplay capture (default costume, 60 fps), used to check the legs hidden by the close-ups.

**Output:**
- `Barbara Duck Bag - Burst.blend`: the original file is untouched.
- `Barbara Burst - side by side preview.mp4`: video | Blender render, with audio.

The new .blend contains:
- `Burst Camera`, with the video set as its viewport background;
- actions `Barbara_Burst_Body` (body keys plus baked physics), `Barbara_Burst_Face` (shape keys), `Burst_Camera` and `Burst_Camera_Lens`;
- 13 timeline markers naming the shots;
- the reference audio strip, with AUDIO_SYNC playback;
- scene at 59.94 fps, frames 1–314.

**Shot breakdown found:**

| Frames | Content |
|---|---|
| 1–46 | Gameplay idle, camera slowly dollies in. |
| 47 | Cut to the cutscene. |
| 47–66 | Right hand rises to the temple; right calf kicks back. |
| 67–84 | Finger to lips with a wink, then an open smile. |
| 86–102 | 360° counter-clockwise spin into heart hands. |
| 104–128 | Tuck jump, arms in a V. |
| 130 | Landing "ta-da". |
| 134–160 | Crouch, second CCW turn, left-leg extension, whip to front. |
| 162–170 | Arms spread, eyes closed. |
| 175–204 | Bubble shield: quarter turn right, hands at the left hip. |
| 206–314 | Back to gameplay, left palm up (final pose). |

**Iterations:**
- v1: rough poses. The arms were wrong; the gameplay camera was already close.
- v2: fixed the spin direction (CCW), camera framings and hand positions from limb lengths.
- v3: crop-mode comparisons. Fixed the jump legs (foreshortening), the dance leg extension and a wider final stance.
- v4: behind-view cross-check confirmed the kicks and the jump. Added the physics reset at the cut, the earlier kick and the gameplay dolly.
- Final: recalibrated the intro camera from the horizon line; saved; rendered the preview.

**v2, same day:** the user added `from side.mp4` and asked for per-frame keys and no stutters.
- The pose detector was installed with the user's approval.
- A first tracked build broke. AUTO handles made the camera overshoot, and the fit then ran through that bad camera.
- That was fixed with:
  - per-frame segment-aware splines;
  - the camfix camera correction;
  - per-limb trust;
  - stronger smoothing.
- The final file is per-frame tracked. The previous hand-keyed version is kept as `Barbara Duck Bag - Burst.blend1`.
- The user asked to use the original motion from the game install. I declined to extract it, for the encryption/ToS reasons above, and offered to retarget an FBX they export themselves.

**v3, same day:** the user flagged horn-like twin-tails, the missing heart gesture, and "a lot of missed details".
- Fixed the spring limits.
- Built an explicit IK heart, with the keyed arms locked over the tracking for 97–105.
- Corrected the eye timing during the heart (open and gentle; ^^ only from 105).
- The `.blend1` backup now holds the v2 tracked build. The hand-keyed v1 can be rebuilt with `build.py anim_data` without `--fit`.
- The user asked what extra data would help; the answer is in the reply (an FBX export of the clip, hand close-ups, matching costume).

**v4, same day:** the user sent viewport overlays showing the head ~90 px off, wrong arms and wrong hair ("too many issues", "like cmon"). They asked for frame-perfect silhouette matching with smoothing removed (a smooth transition between frames is allowed).
- Built the silhouette fitter (section 9). It fits body, fingers and all secondary chains per frame to anime-segmentation masks plus keypoints.
- Zoomed windows and sparkle removal recover the wide gameplay shots.
- Occluded frames are bridged; there is a light 3-tap blend.
- `Burst.blend` now holds the v4 fit (physics chains fitted, not simulated). `.blend1` holds v3.
- The user asked whether Claude learns from the session. Model weights don't change; what persists is this SKILL.md, its scripts and the project memory notes.

**Known approximations:**
- Poses are keyed every 2–8 frames and interpolated with Bezier, so the timing is hand-matched, not mocap.
- Eye direction is not animated: the Face mesh has no eye bones.
- Weapon and VFX (Melody Loop hat, bubble, stars) are not part of the model, so they are not recreated.
