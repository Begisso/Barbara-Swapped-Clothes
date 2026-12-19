---
name: genshin-outfit-swap
description: Swap outfits between Genshin Impact character models in Blender (HoYoverse/Festivity shader setup), put one character's head on another character's outfit (girls', tall women's and kids' outfits: Girl, Lady, Loli; men's and boys' outfits are not done), refitting tall and kid outfits to the target's proportions. Build lineups and per-outfit .blend files with turnaround renders, and adapt hand-painted hat shadows in the hair textures. Use when the user asks for a clothes/outfit/costume swap, "put X in Y's clothes", a lineup of a character in all outfits, or head-accessory shadow fixes.
---

# Genshin outfit swap / Barbara lineup

**Scope (user, 2026-12-03): girls', tall women's and kids' outfits only.** Men's and boys' outfits were removed
after many rounds of fixes ("males are all failed. Remove males and boys"), and every rule that existed only for
them went too: men's fit passes and size cap, the unsmoothed men's fit and torso flattening, the men's skin mask and
muscle-texture flattening, skin projection onto her surface, palm roll, men's thumb bones, palm/fingertip repairs,
per-character tables for men. Don't build Male/Boy donors (types in `profiles7.json`) unless the user asks again.
What is said about men below is history. The 100 outfits are numbered 001-100 (`numbering99.json`).

All Blender work is headless: `blender -b file.blend --python script.py -- args`. The source `.blend` files are **only read**.
Results are always saved to new files. Never overwrite a file the user has saved since our last build: compare
the LastWriteTime at **seconds** precision (sub-second compares falsely fail). If it changed, apply the change to their
version and save a copy.

Scripts are in `scripts/`. Machine facts (2026-11): Blender 5.1, 5.2 and 5.3 (Steam) are installed; the user works in **5.2**.
Characters come from `<ASSETS>\GI-Assets-main\GI-Assets-main\Models\Characters` (FBX + textures + material JSON).
The shader is Festivity's v3.4 (`<ART>\Genshin Shader Festivities\Blender-miHoYo-Shaders-main`).

## 1. Shading new characters = the user's own Setup Wizard, headless (`stage_wizard.py`, `run_stage_all.py`)
- The user's HoYoverse Setup Wizard add-on lives in `%APPDATA%\Blender Foundation\Blender\5.0\scripts\addons\setup_wizard`.
  Import it via `sys.path` (`sys.dont_write_bytecode = True`), then call `setup_wizard.register()`.
- **It must run in Blender 5.1.** It sets geometry-node inputs with `modifier["Input_x"] = ...`, which 5.2/5.3 reject.
- Point `import_order.BLENDER_ADDON_CONFIG_FILEPATH` at a scratch JSON, so the user's wizard cache is untouched.
- Run the steps one by one with `EXEC_DEFAULT`, `invoker_type='none'` and explicit paths, following the UI order in `config_ui.json`
  (import_model … import_material_data, fix_transformations, setup_head_driver, color mgmt, delete_specific_objects,
  **rename_shader_materials**, **join_meshes_on_armature**).
- material_data: give an explicit `files=[...]` + `filepath`. Without them, the importer re-invokes itself as a file
  dialog, which recurses forever headless. The JSONs sit in `<char>/Material(s)` or the parent's (skins share it).
  Choose the JSONs whose stem equals an imported FBX material name, so a skin never gets the default outfit's data.
- About 6 s per character, run 4 in parallel. Of 130 models, 129 stage cleanly (Asmoday, a monster, fails on textures).

## 2. Head / outfit split (per loose mesh part)
- Head side = an island whose dominant bones are `Bip001 Head` or its descendants (frac ≥ 0.98, or ≥ 0.5 with no Neck-dominant vertex).
  Groups pointing at hair/ear bones that the rig lacks (`+Hair*`, `+Ear*`, `+Eardrop*` …) count as head too.
- v2 (user spotted a dark blob behind Barbara's head on Tighnari, also Sethos): the donor's own back hair/hood often
  carries a few Neck-weighted verts, which defeated the rule above. Also head side: islands with head frac ≥ 0.5 that
  are hair-textured (`... Hair` material) or whose median z is at/above the head joint; and hair-textured nape bits
  weighted only to Neck/Head with median z ≥ neck joint + 3 cm. Moved islands are listed as `classified_head_v2`.
  Also: `+Hair…` chains count as head even when the rig parents them to the spine (Wriothesley/Razor/Lisa back hair,
  'hairchain'); `Eff_*` effect shells reaching the neck are dropped (Gaming's lion-hat glow, 'effect'); pieces on
  arm-chain extra bones lying > 0.7 m from the arm AND > 1 m below the neck are stowed combat gear (Wriothesley's
  gauntlets on the floor, 'stowed'). Sleeve tassels of Raiden/Scaramouche/Wanderer hang 0.5–0.8 m low and must stay.
- QA that found these: `back_heads_sheet.py` (back-view head crops of all turnarounds in one grid, number dots).
- IlCapitano's textures live in a `Textures/` subfolder the wizard ignores → everything rendered black. Re-stage from
  a flattened copy (FBX + textures + Materials in one folder), then `fix_clothes_mat.py` (5.1): his raw `_Mat_Clothes`
  slot gets a toon material (copy of Body with the Clothes textures) and the unused Outlines GN pair on that object.
- **'Body' material ≠ skin.** Many costumes texture hair, earrings or hat strings on the body atlas.
- **Neck skin** = a skin piece that starts below the jaw AND touches the face mesh's open lower boundary (within 6 mm).
  It belongs to the outfit side. The models split the neck differently, e.g. Noelle's nape and under-chin pieces are
  head-weighted, and missing them leaves a visible gap.
- Hats/headdresses: per-character island rules in `hatsel.py` (Barbara's cap = the unmirrored head-top islands;
  Noelle's headdress = top-of-head behind the bangs; roses = hair-material pieces off to the side at temple height).
  Always verify by rendering the selection isolated.

## 3. Refit tall-woman and kid outfits to the target body (`conform.py`)
- Uniform scale = target head-joint height / donor head-joint height. Then, per core Bip001 segment, stretch along the
  segment only (girth kept) and rotate it onto the target segment. Non-core bones (skirts, capes, bags, twist) follow their
  nearest core ancestor rigidly. Blend with LBS using the outfit's own weights; shape keys too.
- New rig per entry = target skeleton (core + its hair/eye/tooth + twist bones) + the donor's extra bones, transformed
  (`align_roll` with the transformed z-axis).
- Same-body donors (scale 1, all k = 1) are exact: keep the donor's neck. Refit donors: drop the donor's face-to-neck
  connector and use the target's own (Barbara Summertime's 163-vert neck piece, with her painted choker inpainted out).
- **Root and pelvis are placed from the hip joints** (`hip_align`, every rig). 'Bip001' and 'Bip001 Pelvis' heads
  are rig-construction points, not anatomy, and the same per body type: boys' rigs 2.9 cm to the side, 1.8 cm in
  front, 1.2 cm below the hip-joint midpoint; Barbara's 1.2 cm behind it; Klee/Aether exactly on it. Mapping them
  onto each other put everything hanging from them (the hip helper '+PelvisTwist CF A01' is a child of the ROOT,
  4k verts on Freminet) ~3 cm off against the thigh-weighted legs: lumpy shorts, a round "bloomer" crotch, short
  coats ("what is that with freminet"). Offset logged as `hip_align_mm` (0 for Barbara-layout rigs); > 6 cm = a
  broken rig measurement, not applied.
- **The torso is ONE piece** (`torso_k` in the report): Spine, Spine1, Spine2 share one matrix, anchored at the
  hip-joint midpoint: one rotation (hip→neck direction) and one stretch (her hip→neck length / the donor's scaled
  one). Per spine segment the rigs' joint SPACING set the stretch, not anatomy: a kid's rig scaled to her height was
  squashed to 0.66 at the waist but 1.0 at the chest - one fold round Nahida's, Qiqi's, Dori's dresses ("dress and
  coat weirdly bent on same height") - and Eula's rig 0.74 just under the bust, 1.08 above it. Uniform: kid 0.90,
  Eula 0.975, Barbara-layout girls 1.0. The neck joint still lands exactly on hers.
- **Below the waist everything hanging from the torso follows the hips** (`low_torso` → `lbs_positions(low=...)`):
  spine-following bones (skirt bones on Spine1 included) blend into the hip-anchored pelvis matrix between the
  donor's Spine1 and Spine joints (smoothstep), fully below Spine. A handover band reaching below the waist left a
  skirt on Spine1 and the hip cloth bone '+PelvisTwist' beside it (root child) up to 4 cm apart (Nahida).
  Debug switches: `dbg_nofit=1`, `dbg_nolow=1`, `dbg_nohip=1` (build options).
- **Shoes are rigid on the foot**: Foot keeps the donor's angle and length (RA = identity), Toe bones use the Foot's
  matrix. Rotating the donor's foot onto Barbara's flat one, and pinning the toe joints on hers (higher ball than a
  heeled foot), bent every heel's front up ("toes bent up for some reason ... heels"; ~30 outfits, Sara's geta
  split in two).
- Check with `render_hips.py` (camera on the hip-joint midpoint, donors scaled by s) + `ovl_compose.py`
  (donor | build | build with the donor's silhouette in cyan): hem heights, gaps between the legs, straight hang.

### 3b-v4. CURRENT (`bodyfit4.py`, `compute_ref4.py`, `make_off.py`, `compute_ref4b.py` → `profiles6.json`)
User feedback on v3, each a rule now:
- **Hips/buttocks unfitted** → measure against ALL outfit triangles (each axis is inside the body, first hit = skin).
  Torso axis stops at the crotch (`crotch_z`: ray up between the legs); leg rays pointing medially above the crotch
  are dropped; arms start at t = 0.1 (shoulder cap = torso).
- **Gaps / clipping between pieces** (collar vs shirt, shoulder armour vs deltoid) → displacement is a SPATIAL
  field, never per bone weight. Membership torso/leg/arm from position (crotch band ±4 cm, side of x, arm tube),
  then the memberships (scalars!) are smoothed in 3-D (voxel normalized convolution, 2 cm cells, 3 passes).
  Smoothing the displacement itself cancels on thin limbs (front/back move opposite) — don't.
- Outer layers follow fully up to 6 cm from the body, fade to 0 at 20 cm (absolute, not r/D: a rigid collar
  3–4 cm off the chest lagged behind the skin and opened a see-through gap).
- **"What happened to front"** (busts flattened) → Delta = R − D is low-passed (gaussian σ ≈ 20°, 3–4 rows):
  match Barbara's size and large shape, keep the outfit's own bust shape/cleavage. Her Summertime chest is one
  smooth swimsuit front — never copy it exactly.
- **Asymmetry** → soft body weights w(q) (no hard thresholds) and mirror-averaged R and Delta (L leg = R leg,
  torso symmetric about the midline).
- **Big busts** (`BUST_T` rows 0.45–0.88 of hip→neck, `BUST_ANG` ±75° from the front, `BUST_Q` 2.0/2.6): the innermost
  surface in front of the chest is the bust however far out. With the torso's QMAX 1.65 a bust beyond it counted as
  loose cloth and kept its size - so the biggest busts were the ones never fitted ("inconsistency for big booba
  characters, especially tall mommies", "Lauma boob size too big").
- **Sides of Mavuika's back opening** → torso centre line shifted forward (`off` per row = area centroid of
  Barbara's cross-section, up to 4.5 cm): the spine joints run only 1.6 cm inside the back at the waist.
- End fades: neckline t 0.84–0.97, ankles 0.86–0.98, wrists 0.9–1.02.
- R: Summertime where within 10 % of the Girl median (torso 95 %, legs 93 %), else Default, else Girl median
  (arms 76 %: her sleeves). Girl legs are the same base body on every girl model (within 1 mm).
Other fixes in this round (`build_lineup.py`, `skinfix.py`, `neckseam.py`):
- Neck: the donor's neck connector is cut at its Neck joint + 2 cm (not removed whole: Cyno's ran under the
  collar → hole); `neckseam.stitch` pulls Barbara's neck rim onto the outfit (≤ 3 cm), blends normals both
  sides, and sets `Col` alpha = 0 on open edges at the join (Outlines GN scales hull thickness by Col alpha).
- Hair rules: 'hairhigh' (hair material, reaches above the head joint, zmed ≥ neck − 5 cm, head weight ≥ 5 %,
  top bones not +Cape/Coat/Skirt/Collar…; Ororon, Cyno, Razor, Dehya) and 'hairlock' (other hair-textured pieces
  on the same + bones further down: Kaeya's front lock on +AmiceF). Scans: `scan_hairrule.py`.
- Skill/weapon objects dropped (`SkillObj_*`, `AvatarItem_*`, `*_Eff_Model`, `EffectHair`).
- Raw `_Mat_Leather` slots (Mavuika, Chasca) → Body toon material (`fix_leather_mat.py`, stage files).
- Stowed rule distance 0.35 m (Wriothesley's gauntlet plates were 0.5–0.64 m from the forearm).
- skinfix: all toon materials (skin is often on the Hair atlas: Ororon), male mask grows into darker painted
  muscle shading, lightmap G = 0.5 fixed (per-material medians made shadow lines jump), Laplacian smoothing keeps
  open edges pinned (it pulled the chest's cut edge down → hole).
- QA: `overlay_png.py` (Barbara's 002 silhouette edge on any turnaround PNG — same camera), `chest_single.py` /
  `neck_single.py` close-ups per single, `sym_check.py`, contact sheets `contact.py`. Full-lineup renders run out
  of GPU memory — render singles.
- The user dropped the lineup .blend (2026-12-01): release = singles + PNGs + Noelle swap only.
(Men's/boys' rules - unsmoothed fit, torso offset smoothing, muscle-texture flattening - removed 2026-12-03.)
- Skin on Hair/Dress atlases: normal skin rules but only on faces lying on the body (POINT attr `bb_onbody` from
  bodyfit4: any chain membership > 0.3, gap −3…+1.2 cm). Colour-only strict thresholds lost Ororon's thigh skin
  (5k texels); colour-only loose ones turned Alhaitham's gold cape trims and Zhongli's beige shirt into skin.
- Close-up QA: `stomach_single.py <single.blend> <out.png>` (front/low/side/back of the stomach) — compare old/new.
- **Groin** (`bodyskin.fill_inside`, Lady/Loli = `HIP_TYPES`): the fit cannot see the inner thigh tops
  (medial leg rays above the crotch are dropped, the torso table starts at the crotch), so a narrower donor crotch
  stayed up to 2.4 cm INSIDE her thighs ("is between-legs still bent?"). In the hip band (crotch −20…+12 cm)
  every point inside her surface (nearest chain) moves out onto it; a point of another mesh island within 1.2 cm
  over it keeps min(old gap, 2 mm) above it (skin never comes through the shorts); leg pushes never cross the
  midline. `dev_color.py` colours a build by distance from her surface (blue = inside) — the check for this.
- **Loose layers are smoothed along the garment** (`bodyfit4.LOOSE_GAP` 0.8→2.5 cm, `LOOSE_ITERS` 40): the field
  pushes each point by its own 5° × 1.3 cm body cell, which printed ripples and her hip/shoulder-blade bumps into
  every coat, cape and tail ("outfits are still wavey. Like... all of them"). Off the body the displacement is
  Jacobi-smoothed along mesh edges (vector field, not positions); on the body the exact field stays; hand-weighted
  points excluded. Judge in Workbench geometry (`render_hips.py` / `render_bone.py` with env `WB=1`) next to the
  donor — toon shading hides the waves at turnaround size.
Necks ("neck is missing again. Sometimes neck thickness inconsistency" — Nilou screenshot, Navia vs Summertime):
- Same-body (exact) outfits keep the donor's neck when the kept outfit still touches the jaw seam (any vertex within
  1 cm; `neck_cover` is logged only); otherwise Barbara's neck piece is added and stitched like on refit bodies
  (`barbara_neck`). Nilou, Furina, Furina (Funingna), Ayaka (Fruhling) had NO neck: their neck island went to the
  head side. Rebuilt (`+GIMI`) rigs always get Barbara's neck: their neck skin is on the dump's face part (never
  imported), only a collar can touch the jaw ("Sandrone neck does not exist").
- A 70 %-coverage test was tried and dropped: real donor necks cover < 10 % of the (mostly jaw-line) seam, so 39
  outfits got her neck ON TOP of their own, and `fit_neckwear` scaled the donor's neck skin out through her back
  hair - a skin patch over the lower back hair ("Barbara's hair behind removed partially": Aloy, Amber, Keqing...).
- `neckseam.fit_neckwear(neck, outfit)` on every entry: per height slice of Barbara's neck piece, her radius vs the
  outfit's innermost radius per angular sector (vertices + triangle centres + edge midpoints: lace bands are sparse).
  Hugging all round (>= 60 % of sectors) but 1.03–1.6x wider -> radial scale onto her neck (+2 mm); wide open
  collars (Jean) untouched; fades over the lowest 15 % of the neck and 4 cm above it. Report key `neckwear`.
- QA: neck width at fixed rows of every front panel (skin run around x=400, rows 244–252 of the 3200x1100 PNG;
  Barbara = 30–31 px) + alpha check at the neck (transparent = missing neck). Light collars/hoods read as "skin".

### 3b-v3. (superseded) Barbara's whole body SURFACE on every outfit (`bodyfit3.py`; "breasts size, stomach, hands, legs… entire body")
- v2 (below) still left busts/thighs/hands different: coarse low-percentile bins, and any bin "too big for the type"
  was treated as loose clothing and replaced by a type prior, so big busts (Varesa) were barely touched. No hands.
- Chains with one straight axis each on Barbara's skeleton: torso (hip-joint midpoint → Neck, incl. Clavicles),
  each leg (Thigh → Foot), each arm (UpperArm → Hand). Extra bones (skirt, coat, sleeve, twist) join the chain of
  their nearest core ancestor; Neck/Head/Hand/Foot subtrees are excluded.
- Measure = 64 × 72 rays cast outward from the axis against that chain's own triangles (BVH); first hit = innermost
  surface = skin, or the tightest garment where the body was deleted. **Do not skip 'Hair' materials**: stockings and
  legs are often on the hair atlas (Furina, Chiori legs were invisible to the rays).
- R = Barbara Summertime's first hits (fallback Default, then 20th pct of all Girl outfits where both of hers are
  loose: arms 78 %). Her chest is one smooth swimsuit front (no cleavage), so all fitted busts take that shape.
- D = outfit's first hits; bins with D/R outside [0.6, QMAX] (torso 1.5, legs 1.35, arms 1.4) are not body
  (gaps, puffy sleeves, wide trousers) → D = R × own thinness factor (no change). Δ = smooth(R − D).
  Vertex moves radially by Δ·min(r/D, 1)·fade(r/D: 1 up to 1.35, 0 at 2.0)·t-fade. Shape keys too.
- Hands: palm REGION (by position along the hand axis, t < ~1, not by bone weight: palm edges are finger-weighted)
  scaled across width/thickness to Barbara's 5–95 % extents and re-centred on her palm (clamp 0.55–1.25; men's palms
  are ~1.7× hers after the refit); each finger segment radially to her finger thickness (clamp 0.7–1.25). Palm
  stats ignore verts > 7.5 cm from the axis (Lan Yan's hand accessory).
- Pipeline: `compute_ref3.py` (Barbara.blend → ref3.json) + measuring pass (`measure=1 part=k/4`, now also dumps
  `fh0`/`hand0`) → `compute_ref3b.py` → `profiles4.json` (key `v3`). Report: `fit3_plan`, `fit3_dev_before/after`
  (median |D/R−1| went from 4–25 % to 1–2 %), `fit3_hand_stats`.
- Checks: `overlay_render.py ... views=front,side,top scale=0.2 xc=0.36 zc=0.83` (hands from the top),
  `scale=0.5 zc=1.1` (chest); `dbg_front2.py` prints angular first-hit profiles vs R at bust height.

### 3b-v2. (superseded by v3) Barbara's own body on EVERY outfit (`bodyfit2.py`; "make sure Barbara's body proportions are preserved, for all swaps")
- v1 below fitted only refit types and only toward the Girl *median*; turnarounds still showed different busts, legs
  and arms. v2 fits all outfits (Girl too) to Barbara herself:
  1. `compute_barbara_ref.py`: R = 10th-percentile profile of her Default + Summertime outfits (min of both).
  2. Measuring pass: `build_lineup.py ... measure=1 part=k/4` (4 parallel, ~8 min) dumps every outfit's unfitted,
     conformed 20th-percentile profile. `compute_priors.py`: per type, the 25th percentile over its outfits of q = p/R
     = that type's bare body (the median is inflated by sleeves/gloves/coats). Where the Girl prior disagrees with R by
     >10 % (her sleeves hide both forearms: R was 0.84x too thin), R takes the Girl body. → `profiles3.json`.
  3. Per outfit: D = own profile where plausible (0.75–1.15 x type prior x own thinness factor), else the prior.
     Vertex move along its radial direction = (R − D)·min(r/D, 1)·fade(r/D, 1.6→2.3): skin lands exactly on R,
     clothing keeps its offset, loose cloth fades. Bilinear lookup (no steps), shape keys moved too, ratio clamp 0.6–1.5.
- Result: tight-area deviation from Barbara within ~5 % (was up to ±27 %). Verify with `overlay_render.py`
  (ortho front/side/back of each entry with Barbara Summertime's silhouette as a red outline) + `dev_summary.py`.
- The Pelvis bone carries almost no weight in these rigs; hips are fitted through the thigh and spine regions.

### 3b. Body-shape fit v1 (`bodyfit.py`, `compute_profiles.py`)
- Measure each body type's shape from the unfitted lineup. Each core region (Spine…Spine2, Pelvis, Thigh, Calf,
  UpperArm, Forearm) gets a cylindrical frame on Barbara's bone axis with 10 bins along the bone × 24 around it. Per
  outfit, take the 20th-percentile radius in each bin (skin or the tightest layer); the median over outfits of a type
  gives that type's profile (Girl = 46 outfits → Barbara's body).
- Fit = per-bin ratio Girl/type, clamped to [0.75, 1.45] and smoothed. Push each vertex radially by its weighted region
  ratio; full effect up to 1.6× the type radius, fading to 0 at 2.3× (capes, big sleeves). Donor-only bones (skirts,
  capes, accessories) are never fitted. Typical moves are 17–39 mm (kids'/men's limbs and torso slimmed).
- Body type comes from the model name token (`Avatar_Girl/Lady/Male/Boy/Loli`). Monsters without a token are not fitted.

### 3b-2. Barbara's skin on the outfit (`skinfix.py`, "no male muscle details on Barbara")
- Exposed skin is painted on the outfit's `... Body` material. Skin texels = texels of that slot (UV0+UV1 rasterised)
  that are close to the character's **face skin colour** (median face diffuse over the face mesh), in the same hue
  family (Δh < 22°), not too dark, with a saturation floor (white bandages/fabric excluded), AND share the skin's
  material ID (the mode of lightmap alpha among near-skin texels). The ID test also keeps the darker painted muscle lines.
  Without the face reference, leather/fur with the same ID (0) was misread as skin.
- (Men's/boys' flat skin + smooth torso: removed with the men's outfits.)
- Faces that go to her skin material get her lightmap on EVERY texel of their UV footprint (not only the texels
  the colour test calls skin): the leftovers kept the donor's 'always shadow' values (Sandrone's back).
- Other outfits: skin tone × clip(Barbara / donor median, 0.6–1.8); painted detail kept (Mualani's tan → Barbara's tone).
- New textures go to `Generated Textures/skin/{name}_o{k}_{Diffuse,Lightmap,Normalmap}.png` on a material copy
  `"<mat> (Barbara skin)"`. Singles reuse them (`reuse_tex=1`), so build the lineup first.

### 3c. Broken exports
- Some staged rigs lie along Y or sit far from the origin (Kaveh: upside down along Y). `normalize_donor` builds a frame
  (up = feet→head, right = R→L upper arm) and stands the rig upright, facing -Y, before measuring joints.
- A stray root/pelvis joint more than 0.3 m from the spine (La Signora) is moved next to the spine.
- Skip an outfit if its mesh does not sit on its skeleton (Asmoday: meshes 168 m away), or if the refit outfit is not
  finite and person-sized. Use the **raw** world positions at rest for that check; evaluated bounding boxes read
  zero inside the build.
- Non-humanoid rigs are skipped: Dvalin, Paimon.

## 4. Shader plumbing after moving parts between rigs
- Light Vectors GN modifier inputs: `mod.properties.inputs.Input_3..6.value` (Light Direction, Head Origin/Forward/Up).
  Use one shared Light Direction; each character gets its own head empties.
- Head Origin has a Child Of to the head bone. When re-targeting it to another rig, set
  `inverse = Tnew⁻¹ · Told · Iold`, because the head bone rest orientation differs between rigs (27.6° Barbara↔Noelle).
- When a material is copied, also update the Outlines GN modifier's material inputs that pointed at the old one.
- Barbara default in Barbara.blend has no material data (placeholder neon outlines). Copy the outline materials' input
  values from a fresh wizard staging of `Barbara\Default` ("use original outlines").

## 5. Hand-painted hat shadows (`hairshadow.py`)
- Genshin paints headwear shadows into the **hair lightmap green channel (0 = always shadow) plus a darker diffuse**
  (Barbara: lightmap G 0.0 vs 0.5 lit; diffuse ×(0.89, 0.84, 0.77)). Vertex colours are unaffected.
- Map each texel to 3D by UV rasterisation, then cast a ray along normal+up (tilt 1.0, reach 10 cm) against the headwear
  (calibrated on Barbara's cap: precision 0.98). Old headwear: grow 12 px into painted-dark texels, then push-pull inpaint
  diffuse+G from the surrounding lit hair. New headwear: G = 0 and diffuse × the character's own measured ratio.
- Write the new PNGs to `Generated Textures/` and use a material copy (other users keep the original).

## 6. Outputs and checks
- `build_lineup.py`: lineup mode (12 columns, 1.0 m × 1.7 m, viewport-only labels) or `single=<display> number=<NNN>`,
  which saves one `.blend` plus one PNG (front | left | right | back) per Barbara. `run_singles.py` runs 4 in parallel.
- Checks that caught real bugs: neck renders with the hair hidden on a green background (`neck_entries.py`); a posed
  test (head turned); and "unresolved groups" (weighted groups with no bone in the new rig) in the report.
- Pitfalls: `bpy.data.libraries.load` replaces the list assigned to `dst.objects` in place, so pass a copy. Call
  `view_layer.update()` before reading `matrix_world` of appended or copied objects (the wizard's meshes are Y-up local).
  `bpy.path.relpath` fails across drives (scratch on C:, art on D:). PowerShell `$r` and `$R` are the same variable.

## 7. Sharing without data loss / release
- Single files: put the Light Direction empty inside the character's collection, so appending that one collection
  brings everything. Run `bpy.ops.file.pack_all()` and save with `compress=True`. Check with `verify_portable.py` on a
  copy in an unrelated folder, using `--factory-startup`: open + append into an empty file must leave no missing or
  unpacked images, no empty Light Vectors inputs and no armature modifier without a rig.
- The packed lineup would exceed GitHub's 2 GB release-asset limit and duplicate every texture. The release lineup
  (`make_linked_lineup.py`) instead links each `Barbara Swaps/NNN.blend` collection with relative paths, as collection
  instances on the grid.
- `package_release.py` writes stored (uncompressed) zip parts of at most 1.9 GB that all extract into one root folder. The
  repo holds the README and 10 previews; the zips go on a GitHub Release. Commits use the repository's noreply identity.
- `make_linked_lineup.py` first saves itself as the lineup file (Blender refuses to link from the file that is open),
  then links, writes library paths with `/`, and saves. Check it with `verify_linked.py` (`--factory-startup`).
- Images whose source file exists nowhere (IlCapitano's FBX references `Avatar_Tex_Specular_Ramp.png` on its raw import
  material) make `pack_all` fail; the single build drops them first (`dropped_missing_images` in the report).
- Size: a packed, compressed single is ~27 MB; the release is 4.06 GB = 3 zip parts. `test_zips.py` checks CRCs and
  that every file is in exactly one part.

- No alternative GI-Assets fork is newer than zeroruka's (May 2025). For characters GI-Assets lacks (Aino, Columbina,
  Escoffier, …) the user pointed to `SilentNightSound/GI-Model-Importer-Assets` → `PlayerCharacterData/<Name>/`:
  3DMigoto txt dumps (ib/vb0 with POSITION/NORMAL/TANGENT/BLENDWEIGHT/BLENDINDICES/COLOR/TEXCOORD0-2), DDS
  textures, `hash.json` (components Head/Body/Dress/Extra). No skeleton: rebuild bones from the vertex groups, set up
  toon materials, then stage. Download each into its own folder; parse only, never execute anything from it. Never
  extract from the game client yourself.
- GIMI -> GI-Assets-style folder (`scripts/gimi/`): `gimi_fetch.py <Name> <dest>` (one vb0 per buffer hash) ->
  `gimi_to_folder.py` (Blender 5.2) -> `stage_wizard.py` (5.1) like any character. Verified facts:
  - axes Unity -> Blender (x, y, z) -> (-x, -z, y) (Lynette in both sources: 0.003 mm); triangle winding REVERSED
    (dumped normals disagree with every triangle otherwise); UVs RAW (no v flip); DDS (BC7) loads in Blender and,
    flipped vertically, is bit-identical to the GI-Assets PNG. Parts of one component share one vertex buffer.
  - bone names: blend indices are per-renderer palettes; core Bip001 bones are matched by weighted centroids to the
    median of every staged model of each body type (`ref_tables.py` -> refs/*.json; Hungarian with an 'extra' option;
    type = lowest cost). Blind tests Lynette/Alhaitham/Ningguang Orchid: all core bones right, types right by a wide
    margin. Core bone positions/rolls copied from the closest staged model of the type; extra bones parented by
    shared weights (BFS from the core), head at the shared-weight joint.
  - FBX must look like GI-Assets: armature+mesh DATA Y-up, armature object rot X +90 (the wizard's
    fix_transformations clears rotation, sets X 90 and applies). Compose a library-appended object's world matrix
    explicitly (its stored matrix_world isn't evaluated).
  - Face: the reference model's Face mesh with this character's face diffuse (skinfix reads the skin colour there).
  - Material JSON (else the wizard leaves debug outline colours red/lime/green/blue/purple): reference model's JSONs
    (dict or [{"Key","Value"}] layouts) + outline colours from the character's own textures: lightmap alpha ->
    material ID 0.0->1, 1.0->2, 0.5->3, 0.3->4, 0.7->5 (verified on Lynette), outline = 0.45 x mean base colour;
    `_MainTexAlphaUse` = 1 if diffuse alpha is mostly 1 (opacity) else 0 (no false glow). No ramps in GIMI ->
    Barbara Summertime's ramps.
  - QA: `render_stage.py` (rest + posed), `render_flat.py` (raw UV0 diffuse: tells UV bugs from shading).
  - Newer dumps: 'BLENDWEIGHTS' (plural); parts are lettered (BodyA/B/C, BangsA, TailA...). One material per distinct
    diffuse hash: hair atlas = Bangs/FrontHair hash (else old 'Head', else BodyA) -> Hair; most used other -> Body;
    further sets -> Body2, Body1 (wizard GI >= 5.7 slots; no Body1/2 normal maps - the wizard would put them on
    Body). Skipped components: Eyes, Face, effect meshes (NatlanFX, CapeGlow, Transparencies), Lantern, Mask
    (Columbina's would hide Barbara's face).
  - A secondary component (own palette, e.g. Lohen's bangs) may match no core bone: its heaviest group hangs on
    the nearest core bone segment (Head for bangs), the rest follow by shared weights.
  - Oversized rigs (Varka ~2 m): if the best type scores > 3, search a uniform scale, then refine per-axis scale
    from matched bones (`gs.refine_axes`); reference bones and the reference Face are scaled by it.
  - build_lineup classify on '+GIMI' rigs (no '+Hair' names): hair-textured islands reaching >= 4 cm above the
    head joint = donor hair (Aino's front locks hang on chains parented to the clavicles); 'hairlock' extends down
    the chain's '+GIMI' ancestors and to islands with >= 30 % verts on those bones.
  - Integration without touching the running inputs: `make_integration.py <names>` -> jobs2.json, profiles7.json,
    lineup_report_numbering2.json (new characters numbered 129+ alphabetically); `run_singles.py` with those builds
    only what's missing. `merge_reports.py` + `make_readme.py ... jobs2.json` for the README.
  - No ramps in GIMI dumps: a NEUTRAL ramp (Citlali's lilac rows, rows 1 and 6 peach for skin) replaces Barbara
    Summertime's ramps, which turned every white cloth mauve (Columbina). Skipped meshes must not stay unmapped, see
    "outlines" in section 8.
- The user also has `<ART>\Avatar_Lady_Catalyst_Lauma\` (GI-Assets-style FBX + JSONs): use it
  instead of the GIMI dump for Lauma.

## 8. Head accessories, hats, hoods (`headacc.py`, `fit_head_accessories` in `build_lineup.py`)
User: hats, headdresses, hair ornaments and glasses are clothes: keep them, fitted to Barbara's head, no gap, no hair
through a hood. Ears, horns, tattoos, eyes and hair of the donor are body: they go.
**Detection** (`accessory_mask`, per loose island of the head side; every decision is logged in the report `head_acc`):
- Donor hair = the (material, lightmap-alpha ID) group with the most vertices in islands within 1.5 cm of the face.
  Colour alone fails (two-tone hair, hair-coloured hats). On the hair texture an accessory needs ANOTHER material ID,
  unless it is clearly not hair (`STRICT_ID` donors excepted).
- Rejected: skin colour, flesh at ear/neck height, pupils/eye parts lying on the face, ear/horn/eye bones, `BODY_ACC`
  colours per character (horns, inner ears, streaks). `FORCE` per character: keep / drop / drop_col / max_z / high /
  none / same_id_hl / no_contact. Hair strands on `+Hat…` bones are hair (Dori).
- Contact growth: a rejected piece with another ID that touches a kept one belongs to it (half a hat is worse than none).
- Kept pieces weighted to neck/spine go to the outfit. Hair scraps in the outfit: `HAIR_SCRAPS`.
- Check with `scanacc=1 scanrender=<dir> part=k/n` (flat-colour head sheets, `scan_all.ps1`), then head sheets of
  the built singles next to the donors (`qa_heads.ps1`, `qa_donors.py`).
**Fit**:
- Scale by the face-box ratio k (0.8–1.25). `hat_clusters` (pieces < 2 cm apart covering >= 25 % of the dome;
  `MIN_COVER` per character) are seated as ONE similarity (`seat_hat`): seating parts separately tore hats apart.
  There is no donor contact to copy, because the donor's hair is cut away under hats.
- Hoods (`is_hood`) scale 0.8–1.35; too small for the pigtails -> `hood_back`, or worn down and flattened on the back
  (`HOOD_DOWN`: Razor). Loose kids' caps: `NO_SEAT`, `HAT_POSE` (scale, pitch, move; try values on a built single with
  `dbg_pose.py`).
- Everything else: `fit_groups` (contact field conform onto hair + face + neck), glasses `align_to_eyes`, hair bands
  wrapped round Barbara's pigtails (`wrap_ties`: Columbina), floaters > 2 cm from everything dropped (`drop_loose`).
- `tuck_hair`: hair that would poke through a hat/hood is pulled inside, smoothed over the mesh; for hats only above
  eye level + 5 cm (a ribbon dented Emilie's pigtail), hoods also the pigtail tips. Hat shadows are painted as in
  section 5 into `Generated Textures/hats`, reaching 5 cm under the hat (10 cm coloured hair well below a small
  cap's edge in a skin-like band: "what is it between hair and hat" - Klee).
- **A hat is no hood**: under non-hood hats her pigtails keep their shape; only pokes up to 1.2 cm are tucked
  (`tail_pull`). Pulled up to 16 cm towards the head they were squashed ("please, return twintails to old shape" -
  Klee; "Oh no, Yanfei twin tails"). Hoods unchanged (Yun Jin: "I love them").
- **Veils** (`VEIL_TAILS`: Nilou): the side panels go BEHIND her pigtails (`tails_front`, pushed back +y past them,
  Gaussian 3 cm), tucking as for a hat - the donor's own hair hangs in front of the panels ("poor twintails").
- **Kids' hats never grow when seated** (`seat_hat(grow=1.0)` for Loli): k already puts them at her head size; her
  fuller hair pushed Dori's to x1.12, Diona's to x1.06 ("kid hats are still oversized"). Diona's cap keeps its own
  backward tilt (`HAT_POSE` pitch 4, not 16: tipped forward it showed its whole crown). Klee `HAT_POSE` scale 0.78.
- **Small tilted top hats** (`MIN_COVER` 0.06: Furina, Furina (Funingna)) are seated whole; as ornaments they were
  fitted vertex by vertex and the brim bent into her hair ("hat corners missing and seeing through").
- **Eye patches, monocles** (`face_group`: in front of the face below the brows, or mostly in front at eye height -
  Beidou's patch runs up to her hairline) are aligned to her eyes, then placed with `face_piece` on her FACE + EYES
  (her eyes are part of the hair mesh, 5 mm in front of the face skin): one translation keeping the donor's face gap
  (attribute `bb_facegap`, measured against the donor's face alone), then only outward pushes where her face is
  rounder. Measured against hair they sat on top of her bangs (Beidou) or, where the donor's bangs had covered them,
  1 cm inside her face (Chevreuse, Fischl); per-vertex moves bent Charlotte's monocle ring.
- **Small pieces resting on a bigger accessory follow it** (`_follow`, groups fitted biggest first): under 100 verts,
  within 1.5 cm of the bigger group and closer to it than to the donor's hair. Fitted alone, Kachina's triangle on her
  emblem drifted off and was dropped as a floater ("did she lose triangle in process?").
- **Soft pieces never sink into her hair** (`push_out` after `conform`): bow tails and ribbon ends that never touched
  the donor's hair only rode along (Jean (Summer)'s bow, Yoimiya's ribbons) -> pushed out onto the hair, Gaussian 1 cm.
- `wrap_ties` wraps at the pigtail's outer radius (100th percentile): her drill curls are not round, at the 90th the
  bands cut through the curls ("Columbina white lent clipping").
- **A bun the kept hairpin goes through stays** (`KEEP_BUN`: Chiori, "missing tri-circular hair behind head on top of
  accessory"): `keep_bun` takes small head-side islands behind/above the head joint within 1 cm of an accessory (then
  of islands already taken; the scalp hair is too big to qualify); `recolour_hair` gives them a copy of their material
  with the diffuse recoloured to her median hair colour (per channel, shading kept), `Generated Textures/bun`.
- **Ribbons whose start the donor's hair hid** (`RIBBONS_UP`: Sandrone, "red lents are detached"): long narrow outfit
  strips ending at jaw height get their top 10 cm stretched up to the underside of the headdress above (`ribbons_up`).
**Necks and chokers** (`neckseam.py`):
- Measure Barbara's neck with rays from its vertical axis (`neck_profile`). Her neck piece includes the wedge under the
  chin: slice bounding boxes were off-centre and scaled chokers and collars up to 3x (Gaming, Zhongli, Cyno).
- Hidden interior surfaces (< 0.6 R) are not neckwear; scale clipped to 0.7–1.35; then `push_out` (non-skin vertices still
  inside the neck) and, after `stitch`, `tuck_neck` (neck under clothing goes 3.5 mm inside, no outline there).
- Skin islands vs chokers: only skin-coloured islands count as neck connector; chokers never become skin (`nonskin_islands`).
**Skin vs skin-coloured cloth** (`skinfix.py`):
- The face reference of a character with a large painted shadow (Thoma, Zhongli, Kazuha, Childe, Itto) is the SHADOW
  colour when taken as the median: `face_skin_ref(lit=True)` uses the 65-92 % luminance band instead.
- The skin's material ID is read on faces lying on Barbara's body (`body_faces`, her Summertime mesh); then `veto_cloth`
  removes loose pieces whose skin faces mostly do not lie on her body, whose hue is > 16 degrees off (cream/white
  cloth: Ayato's trousers, Kinich's lining) or whose colour is far from the face / hand tone (Thoma's rope).
- Pale donors (reference saturation < 0.2): the mask is grown over light texels of the same material ID, or their legs
  stay blotchy (Aino, Prune, Linnea, Nicole, Lauma). Sheer white stockings: `STOCKINGS` (Escoffier).
- On a Hair/Dress atlas the white cloth can share the skin's ID: the growth took Ningguang's white dress at the hips
  and turned it pink ("hip clothes clipping"). Skin found there whose median saturation is < 0.06 and < half the face
  skin's is cloth (report key `<material> grey, not skin`); real skin on those atlases measured 0.07–0.36.
- Body paint on the mirrored UV seam: `enclosed_faces` (`TATTOO`: Itto, Ororon, Cyno).
**Tails** are body: islands on `+Tail` bones are dropped (`TAIL_KEEP`: Sayu's costume tail, Yelan's fur; `TAIL_EXTRA`
for rebuilt rigs: Durin; also Aino's stowed mechanical arm). Face masks and helmets (Dottore, Dainsleif, IlCapitano, Freminet, Varesa, Columbina) are dropped.
`LAYER_IN`: belts/trousers pulled in under a coat (Razor).
(Men's and boys' fit passes, thumb aliasing, palm roll, palm-group merge and fingertip length: removed with the
men's outfits on 2026-12-03.)

**Rebuilt rigs' limb skin on the wrong bones** (user: "how can you say this monstrosity is fixed" - Varka's bare arm broke at
the elbow): his upper arm was weighted to two `+GIMI0 LClavicle` bones, which followed the clavicle in the refit while
the forearm followed Barbara's -> `limb_follow`: a `+GIMI` bone whose vertices mostly (> 70 %) wrap a limb segment
(upper arm, forearm, thigh, calf: within 8 cm of the segment line) follows that segment, its children too (sleeve hem),
and the rig parents it there (posing the arm moves it). Find such cases with `dbg_armq.py` (radius ratio along the arm:
0.3 at Varka's elbow = mesh off Barbara's arm axis) and `dbg_armgroups.py`. Look at the whole arm, not only the hand.
**Head accessory scale** `k` = her face box / the donor's: the clamp 0.8-1.25 held every kid outfit at 0.8 (true 0.72,
hats ~11 % too big) and men at 1.25 -> 0.65-1.45. Klee's cap (not seated: it hangs off the back) still looked too big to
the user ("hat still toooooo big") -> `HAT_POSE` scale 0.85, then 0.78 ("still too big"). Measure hat sizes from the
mesh: `render_head.py` frames to the content and hides size changes.
**QA tools added 2026-12-04**: `pair_shots.py` (donor / old build (env `OLD`) / new build close-ups around a bone, same
framing; `NODONOR=1`), `compose_pairs.ps1` (rows per outfit; `-Sets dor`), `render_bone.py` / `render_hips.py` env
`ARMSUP=<deg>` (arms raised sideways so the sides of a dress show), `ovl_run.py` (hip-aligned donor silhouette over
builds), `tiles.ps1`, `crop.ps1`, `render_cut.py` (cross-section by the camera's near clip), `probe_ray.py` (every
surface along a ray through the eyes), `probe_groups.py` (accessory groups vs `face_group`), `probe_weights.py`
(dominant bones of the outfit front per 1 cm band), `probe_side.py`, `dump_joints.py`.
**Small floating pieces**: under 100 vertices and more than 8 mm off her head = remnant of the donor's own hair (Kachina's
ponytail holder came within the 2 cm floater limit once her crown was scaled right).
**Published .blend files remember the machine**: packed images keep their source path, appended data keeps a
library reference to its source file (stage files, the shader file), file browsers keep their folder: user name and
folders were in every release file until 2026-12-03. `run_scrub.py` (`patch_private.py` on the decompressed file:
absolute paths blanked, image paths -> `//textures/<name>`, embedded PNG/JPEG bytes untouched; `resave.py`;
`fingerprint.py` before/after must match; `verify_private.py` byte scan) writes them under a neutral `subst` drive
so the saved file path is neutral too. The repository holds every file (`Barbara Swaps/`), pushed in batches < 2 GB.
**Counts** live in three places: README (`make_readme.py`), release notes and the repository description
(`gh repo edit --description`; it said 126 long after 147 were out). Update all three on every release.
**Staged files must be self-contained**: IlCapitano's textures sat in a temp folder that vanished and he was all black
for two releases; `pack_stage` them.
**Outlines**: an unmapped material slot makes the Outlines modifier draw its shell over the surface (Body2 of Columbina,
Varka, Nicole, Sandrone). `map_outlines` gives every used material an outline pair; report key `unmapped_outlines` must be empty.
**Turnaround PNGs**: views cropped to their content, 60 px between views, 40 px margin (`pack_tiles`).
**Tattoos** (Itto, Ororon) are painted out in skinfix (`TATTOO`, `EXTRA_SKIN` for Cyno's chest). Dark straps painted on the same
skin are clothes (`TATTOO_STRAPS`: Itto's chest straps were erased with his body paint).
**Bone names are not a test for body parts**: `+LetF` = leather. Treating it as facial bones (for Dottore's mask) removed
the belts and straps of 16 outfits (Itto's buckle, Charlotte's bag, Eula's garters). Compare `outfit_verts` of every
outfit with the previous build's logs before releasing; every drop must be explained.
**Layer order** (`layers.py`): the fit is weaker away from the body, so a skirt moves less than the thigh under it and two
shells of a cape can cross (Nicole's skirt, Venti's lining). `remember` stores the donor's own positions before the refit,
`snapshot` finds hidden points (vertices, edge midpoints, triangle centres) under another layer, `restore` pushes those
that came through back toward the body. Only hidden points, only as far as the fit itself can have moved them
(pushing both layers, or visible points, diverges). Log key `layers`.

## Session history
- **2026-11-30**: Barbara (Summertime) ↔ Noelle clothes swap, including hats, then roses. Eye stars hidden.
  The neck-gap bug the user spotted led to the neck-skin rule.
- **2026-11-30**: wizard staging of all 130 GI-Assets characters. Barbara lineup with tall/kid refit. Separate files plus
  turnaround PNGs in `Barbara Swaps/`. Hat-shadow adaptation (lineup: cap shadow removed; swap: headdress/roses ↔ cap).
  Default Barbara's outlines fixed from the game material data. The hat-shadow update to the swap file was saved as
  `Barbara Noelle Clothes Swap (hat shadows).blend`, because the user had saved the original in the meantime.
- **2026-11-30 (cont.)**: body-shape fit added on request; Kaveh/La Signora/Asmoday handling; per-Barbara files moved
  to `<ART>\Barbara-Swapped-Clothes\Barbara Swaps`; public GitHub repo `Begisso/Barbara-Swapped-Clothes`
  with the zips on a Release (user chose public + release). Columbina's local pack (diffuse-only) was offered but not chosen.
- **2026-11-30 (late)**: "no male muscle details on Barbara" → skinfix (Barbara's skin and a smooth torso on men's/boys'
  outfits, skin tone matched on all others). Lineup and singles rebuilt with it.
- **2026-12-01**: user: body proportions inconsistent (Yelan/Zhongli/Nahida turnarounds) → bodyfit v2 on all outfits;
  Tighnari's/Sethos's back hair kept as clothing → classifier v2. Everything rebuilt and re-released.
- **2026-12-01 (later)**: user (Varesa screenshot): "doesn't seem like you kept body consistency at all… breasts size,
  stomach, hands, legs… entire body" → bodyfit v3 (first-hit body surface + hands). v2 had barely fitted Varesa
  (max 10 mm) and never touched hands. Everything rebuilt and re-released again.
- **2026-12-01 (evening)**: rounds of turnaround feedback on v3 → bodyfit v4 (section 3b-v4): hips inconsistent,
  Zhongli asymmetric, Nahida "out of touch", gaps between pieces, clothes clipping, flattened busts ("what happened
  to front"), sides of Mavuika's back opening, "seams and abrupt connections" at the neck (neckseam), male muscle
  shadows (Ororon's thigh), Kaeya's hair lock, skill objects, then "abs? on Barbara? Seriously?" on Alhaitham's
  shirt (male torso smoothing, normal rotation, texture flattening). Core principle from the user: "we are just
  putting others clothes on Barbara, with clothes re-adapted to her body". Lineup .blend dropped from the release;
  singles land in `Barbara Swaps/` one by one as they finish. Re-upload ALL release assets (an interrupted upload
  left v1.0 with Part3 only).
- **2026-12-01 (night)**: "neck is missing again. Sometimes neck thickness inconsistency" -> exact outfits without a
  surviving donor neck get Barbara's neck, `fit_neckwear` on all. 19 newer characters added (GIMI pipeline above;
  Lauma from the user's local folder) -> 147 singles. Released (3 zips, v1.0 assets replaced).
- **2026-12-02**: user: skin colour differs between outfits, Varka "god awful", Columbina's shading, asymmetry, Itto's and
  Ororon's tattoos, Cyno's chest, Nefer's choker clipping, **head accessories missing**, PNG views too far apart, gaps
  between accessory and head, hair through hoods, floating hood ears (Sayu), Xianyun's glasses, Qiqi's hat, Gaming's
  choker, Razor's hood -> section 8. All 147 rebuilt and checked head by head next to the donors. Skills, CLAUDE.md and
  HISTORY.md pushed to the public repo with `sync_public.py` (paths and personal details scrubbed).
- **2026-12-03**: final check of all turnarounds found belts/straps dropped by the +LetF rule, Nicole's thigh through her
  skirt, Venti's lining through his cape, Aino's arm in floating pieces -> fixed (above), all 147 rebuilt again.
- **2026-12-03 (later)**: user: all files browsable on GitHub like GI-Assets, and the .blend files independent -> private paths
  scrubbed from all .blend files, every file pushed to the repository, README links each one, zips re-uploaded.
- **2026-12-03 (night)**: user: Barbara's hands still bent (Varka), keep her pose on every outfit; Klee's hat too big ->
  hand pose checked on all 147 (only Varka off: mislabelled palm, extra fingertip bones), head accessory clamp, small
  floating pieces, Klee's cap 0.85. Full rebuild.
- **2026-12-04 (round 2)**: follow-up fixes from close-up audit + user requests:
  - Eyepatches (`headacc.py`): exclude `f_body > 0.5` from `face` contact-growth candidates so donor `+EyeBone` meshes
    never leak onto eyepatches; require `>= 200` verts in `hat_clusters` and widen `face_group` (`front > 0.5`,
    `z_min < head_z + 0.055`, `z_max < head_z + 0.18`, `len < 350`) so Beidou's diagonal eyepatch enters `face_piece`
    instead of `seat_hat`; tuck wide forehead-wrapping eyepatches cleanly under Barbara's bangs via `bang_bvh` (Beidou);
    reverse-ray `face_pts` check inside `face_piece` prevents Barbara's curved eyelashes poking through eyepatch triangles;
    `add_eyepatch_straps` (`EYEPATCH_STRAPS`: Fischl, Fischl (Highness)) builds native diagonal forehead + temple straps
    in the eyepatch's own mesh, material, darkest cloth UV, `Col`, and `Bip001 Head` weights.
  - Ribbons, headbands & wraps (`headacc.py`): `push_out` runs multi-pass with triangle-centroid checks and a per-vertex
    minimum push floor (also invoked on non-rigid `< 40`-vert strips like Ningguang (Floral)'s forehead ribbon);
    `push_hat_straps` runs after `tuck_hair` on sunken forehead straps (Emilie); `tails_front` restricts `sel_`/`area` to
    `y > hc.y - 0.01/-0.03` so Emilie's back bow wraps behind her pigtail without touching her glasses; `drop_loose` drops
    small `< 50`-vert nape remnants below her back hair (Ganyu (Yu)); `wrap_ties` uses directional raycast radii on
    Barbara's drill curls (Columbina); `tuck_hair` allows up to 2.8 cm above the tie height (Klee cap speck);
    `ribbons_up` uses `reach=0.20` (Sandrone).
  - Body fit & outlines (`bodyfit4.py`, `build_lineup.py`): `BUST_Q` raised to 2.3/3.0, leg `SIGMA_T` tightened to 0.85;
    `fix_outlines_alpha_and_color` syncs alpha-cutout masks from toon materials onto their outline pairs (Lauma arm
    leaves) and computes darkened linear-average outline colours per lightmap-alpha ID using `foreach_get` (avoiding the
    `pixels[:]` float-tuple memory blow-up), preserving Barbara's skin outline `[0.51, 0.26, 0.24]`.
  - Full 99-outfit rebuild, 99-outfit front/back visual QA, path scrub (`run_scrub.py`), release zips + GitHub push.
  - Nahida waist seam (`build_lineup.py`): Nahida-only stitch pinning the 87 coincident donor vertex pairs between upper
    white bodice and lower petal skirt (`bb_p0`) with a C1 upward blend so the top adapts seamlessly to the skirt.
- **2026-12-14**: **100 Aemeath** (Wuthering Waves UE4 FBX → Festivity v3.4 shader pipeline, `stage_aemeath.py` + `polish_aemeath.py`):
  - WuWa texture channel mapping: `_D.A` on cloth (`Up01`/`Down01`) is NOT opacity (`> 0.70` = cyan/pink emission); only
    `Fx01_D.A` is alpha-cutout (`Transparency Cutoff = 0.3333`). `_FTM` encodes translucency (`R`), metallic/specular (`G`),
    and shadow AO centered at `0.49` (`B` → Genshin Lightmap `G`). `_N` is DirectX tangent XY (`flip_y=True`, reconstruct Z)
    with roughness in `A`. `_RGID == 0` marks bare skin on both `Up01` and `Down01`.
  - `neutral_ramp.png` Lightmap Alpha bands: `1.0` = peach skin (rows 6/16), `0.0 / 0.3 / 0.5 / 0.7` = cool lilac-grey.
    Always keep white cloth off `1.0` so white fabric shadows stay crisp cool lilac rather than peach.
  - High-poly WuWa bare skin needs ground-truth `RGID == 0` material assignment (colour-only `skinfix` misses shadowed
    groin/armhole triangles), Diffuse dirt cleaning on `RGID == 0` texels, bare-skin UV-seam welding (`remove_doubles`
    `2 mm`, preserving loop UVs) before clamped Taubin + region-split spatial Gaussian custom normals (split L/R legs so
    inner thighs never cross-bleed normals), and dilated harmonic inpainting on `No Cap` hair crown to remove push-pull
    cap-shadow boundary lines.
  - Added `'Aemeath'` to `RIGID` in `build_lineup.py` and `"Aemeath": "Lady"` to `profiles7.json` / `"100"` to `numbering99.json`.
- **2026-12-17**: **101 Anastasya** through **107 Vodyanitsa** (`stage_hiragara.py`, `stage_cwof.py`, `polish_new7.py`):
  - Genshin 6.x hiragara FBX quirks: raw meshes have split vertices (`remove_doubles` MUST split cross-material edges first
    and weld strictly within `(material_index, bone_class)` buckets so `Hair` never fuses into `Body`/`Dress`), vertex
    colours named `Attribute` (rename to `Col`), only `UV0` (duplicate to `UV1`), and partial `Face` masks (~6–9 cm tall
    instead of ~20 cm full head). In `fit_head_accessories`, `dsz[2] < 0.12` triggers `k = clamp(1/s, 0.85, 1.20)` so 6.x
    head accessories aren't blown up to `1.45×`.
  - Unity Material JSONs (`_SrcBlendMode == 5, _DstBlendMode == 10`, `_UseShadowRamp == 0`): smooth alpha-blended
    gauzes/veils/ribbons (`MixShader(Transparent, BSDF, Diffuse.Alpha)`, `Use Vertex Color AO = 0` on flat-lightmap
    shadowless ribbons, no Outlines GN) prevent peach shadow-ramp tinting and jagged outline speckles on wispy ribbons.
  - `headacc.lower_back_collar` now excludes wing/halo/sun/veil/cape bones and collar-exceeding extents (`top > 24 cm`,
    `|x| > 28 cm`, `y_min > neck_y + 14 cm`) so soaring wings and floating halos are never squashed down to neck height.
  - `headacc.drop_loose` detects symmetric L/R mirror-twin clusters (< 100 verts) and seats them down onto Barbara's hair
    instead of dropping one half due to Barbara's asymmetric bangs (Ronova's 97-vert crimson temple clips).
  - `skinfix.py` now checks `Body01` and `Dress01` alongside `Body`/`Hair`/`Dress` (Vodyanitsa's bare skin lives on
    `Body01`); `STOCKINGS['Vesna'] = 0.85` keeps Vesna's white stockings white all the way under her skirt hem.
  - Single-sided stained-glass wings (Vesna's 428 `Mat_Wing` front-only triangles) must be duplicated with flipped normals
    and transparent outlines so back views render bright stained glass instead of black.
  - Added `101..107` to `profiles7.json` and `numbering99.json`; `build_lineup.py` `render_turnaround` auto-zooms for
    wide wingspans / tall halos / floating cloaks (`1500`–`2200` px square frames when `w_span > 1.85` or `z` exceeds bounds).
- **2026-12-19**: **108 Alice** through **114 Xiangling (New Year's Cheer)** (`stage_hiragara.py`,
  `stage_lumine_cwxr.py`, `stage_mmd_pmx.py`, `polish_new7_wave2.py`):
  - Models Resource split-channel PNGs (`_Diffuse + _a`, `_Lightmap_r/g/b/a`, `_Normalmap + _b`) and `.txt` Unity
    Material JSONs assemble losslessly inside `stage_hiragara.py`; on Alice, UV-connected `Bone_Hat*` white feather
    plume islands must be separated (`HatPlume`, suffix `HatTrim`) BEFORE `remove_doubles` or their `Bip001 Head` base
    welds into the scalp Hair island and gets dropped.
  - Mixed opaque + alpha-blended meshes (Charlotte *Hurlock Variations*' `Mat_Glass` on a 5-slot `Body`) must split
    alpha-blend faces into `<obj>_Alpha` (no Outlines GN) at staging time so Barbara's skin material always finds a
    free slot in the 5-slot Outlines GN modifier (`unmapped_outlines == []`).
  - Unity Humanoid FBXs (`stage_lumine_cwxr.py`) whose neck skin is welded directly to a white dress must split edges
    across `Lightmap.A > 0.85` (skin vs cloth) before welding, otherwise `bb_neckskin` tags the entire connected torso
    dress island as skin.
  - Japanese-rigged MMD PMX models (`stage_mmd_pmx.py`) carry vertex weights on `D` deformation leg bones (`左足D`,
    `左ひざD`, `左足首D`, `左足先EX`) and arm twist chains (`腕捩1..3`, `手捩1..3`), and must keep a `Hair` mesh so
    `headacc` can contact-fit hats/crowns; monster shadow ramps with blank-white skin rows (Signora rows 6/7/16/17)
    must copy warm peach skin rows from `neutral_ramp.png` so mixed strap+skin faces match Barbara's skin seamlessly.
  - `headacc.py`: `flesh` rejection now checks `f_acc <= 0.5` so `+Hat`/`+Crown` ivory/champagne feathers never drop.
