# History

## Burst animation (`video-to-blender-animation`)

- **2026-11-19, v1**: "Shining Miracle" ported from video by hand keys: poses, face shape keys, cameras, spring-bone physics.
  Shots identified frame by frame, checked against a behind-view capture.
- **2026-11-19, v2**: per-frame pose tracking from three views (RTMW keypoints), camera correction per frame, no more stutters.
- **2026-11-19, v3**: limits on the spring hair (no more horn-like twin-tails), the two-hand heart gesture solved explicitly,
  eye timing corrected.
- **2026-11-19, v4**: silhouette fit of body, fingers and every hair / skirt / cape chain to the video outline, frame by
  frame (median outline distance 2–5 px). Only light smoothing.

## Outfit swaps (`genshin-outfit-swap`)

- **2026-11-30**: Barbara (Summertime) and Noelle swap outfits, hats and roses included; neck-skin rule; painted hat
  shadows adapted in the hair textures. All 130 models of the asset collection staged with the Setup Wizard, refit for
  tall, male, boy and kid bodies, one file and one turnaround PNG per outfit, public repository and release.
  "No male muscle details on Barbara": Barbara's skin and a smooth torso on men's outfits.
- **2026-12-01**: four rounds on body proportions ("make sure Barbara's body proportions are preserved, for all swaps"):
  median profiles → her own profile → her whole body surface (first-hit rays) → spatial fields without gaps, clipping,
  flattened busts or asymmetry. Painted and sculpted abs removed from tight shirts. Necks: seams, missing necks, neck
  thickness. Skill objects, stowed weapons and donor hair removed. 19 newer characters rebuilt from 3DMigoto dumps
  (skeletons recovered from vertex groups). 147 outfits released.
- **2026-12-02 / 03**: head accessories, skin, necks:
  - Hats, hoods, headdresses, ornaments and glasses detected, kept and fitted (`headacc.py`): whole hats seated as one
    piece, hoods resized or worn down (Razor), hair tucked under hoods, bands wrapped round the pigtails (Columbina),
    glasses aligned to her eyes, stiff ornaments kept rigid, painted hat shadows. Ears, horns, hair and face-covering masks stay off.
  - Skin: Barbara's own skin material and colour on every outfit. The face reference now ignores painted shadows, and
    cloth in skin-like colours is recognised by its distance to her body (Sethos' cape, Kazuha's sleeves, Thoma's rope, Sayu's cloak and
    Venti's trim had been turned into skin). Itto's, Ororon's and Cyno's body paint removed.
  - Necks and chokers: her neck is measured around its real axis (the wedge under her chin had scaled collars up to 3x);
    chokers pushed out of the neck, covered neck tucked under collars (Gaming, Nefer, Zhongli).
  - Outlines: every material gets its outline (Columbina, Varka, Nicole and Sandrone were drawn over by their outline shell);
    neutral shadow ramp for the rebuilt characters; IlCapitano's lost textures restored.
  - Animal tails removed (body, not clothes); Sayu's costume tail stays. Aino's broken stowed arm removed.
  - Layer order kept through the body fit (`layers.py`): Nicole's thigh no longer comes through her skirt, nor Venti's
    lining through his cape. Itto's painted chest straps kept. Belts and straps a wrong bone-name rule had dropped are back.
  - Turnaround PNGs with the views closer to each other and to the edges.
  - All 147 outfits rebuilt and checked head by head against the originals.
- **2026-12-03**: men's and boys' outfits refitted: Barbara's body under them (the fit had been capped at 10 % size
  difference and left broad shoulders, chest and thick arms male), her thumbs and palm angle (men's rigs keep the thumb on
  other bones). 48 outfits rebuilt.
- **2026-12-03**: Barbara's hand pose checked on all 147 outfits with a fixed camera; Varka's arm and hand fixed (his rebuilt rig hung the upper arm on collarbone bones and had the
  palm on a finger bone and an extra fingertip bone). Head accessories keep their true size relative to the head (kids'
  hats had been held ~11 % too big); Klee's cap made smaller still.
- **2026-12-03**: every file browsable in the repository (`Barbara Swaps/`), like GI-Assets; the .blend files no longer carry
  paths of the PC they were made on (packed-texture source paths, appended-data references), content unchanged byte for byte.
- **2026-12-03**: clothes placed from the hip joints on every rig (each rig puts its root/pelvis joint somewhere else; on
  boys' rigs coat skirts and shorts tops had landed ~3 cm off against the legs), coat tails below the waist no longer
  squeezed up by the shorter spine (Freminet's coat was 5 cm short), the groin of men's, boys', kids' and tall women's
  outfits filled out to Barbara's body (it had dipped up to 2.4 cm inside her thighs), visible skin of men's outfits
  exactly on her body, and loose coats, capes and tails smoothed along the garment (the fit had printed ripples and her
  hip/shoulder-blade bumps into them). Built for review, not published.
- **2026-12-03**: the men's and boys' outfits are out (user: "males are all failed. Remove males and boys"): 48 outfits
  removed, every rule that existed only for them removed from the pipeline, the remaining 99 (girls, tall women, kids,
  Barbara's own two) renumbered 001-099 and rebuilt. Sandrone now has a neck: her own was on the face part of the dump,
  and her high collar had made the build think a neck was there.
- **2026-12-04**: fixes from the user's review document (one note per character):
  - Barbara's back hair whole again on Aloy, Amber, Charlotte, Collei, Keqing, Kokomi and the others: the neck-coverage
    rule of the day before had added her neck on top of the donor's and pushed a skin patch over her lower back hair.
  - Heels and shoes keep their own shape and angle (toes were bent up on ~30 outfits; Sara's geta split in two).
  - The torso is mapped as one piece from the hips to the neck: kids' dresses and coats no longer fold at one height
    (Nahida, Qiqi, Dori), tall women's chests are no longer squashed under the bust; everything below the waist hangs
    from the hips.
  - Big busts get Barbara's size like the others (the biggest had been left alone as "loose cloth": Lauma, Nefer, ...).
  - Eye patches and the monocle sit on her face and eyes, under her bangs (Beidou, Chevreuse, Fischl, Charlotte).
  - Kids' hats smaller (never enlarged when seated; Diona's cap tilted back like hers, Klee's cap smaller); the painted
    hat shadow stays right under the hat.
  - Twintails keep their shape under hats (Klee, Yanfei); Nilou's veil hangs behind them.
  - Furina's hat seated whole (its brim had been bent into her hair); Kachina's emblem triangle kept; bow tails and
    ribbons lie on her hair instead of sinking in (Jean (Summer), Yoimiya); Columbina's bands wrap outside her curls;
    Chiori's bun kept with the hairpin, in Barbara's hair colour; Ningguang's white dress no longer turned into skin.
- **2026-12-04 (round 2)**: close-up pass across the remaining review items and full 99-outfit rebuild:
  - Eyepatches: Chevreuse's full patch + gold rivets kept while excluding donor eye-bone islands (`f_body <= 0.5`);
    reverse-ray eyelash check in `face_piece` stops Barbara's lashes poking through patch faces (Chevreuse, Fischl
    (Highness)); Beidou's wide red eyepatch routed through `face_piece` (never hijacked by `hat_clusters`), scaled for
    Barbara's eye, and tucked cleanly underneath her bangs (`bang_bvh`); native diagonal forehead + temple straps
    synthesised on both **Fischl** and **Fischl (Highness)** (`add_eyepatch_straps`, matched to each eyepatch's dark
    cloth UV, vertex colour and `Bip001 Head` weights).
  - Head accessories: `push_out` upgraded to multi-pass with triangle-centroid checks and a per-vertex push floor (fixes
    Ningguang (Floral)'s blue forehead ribbon and Ganyu (Yu)'s back hair ornament); `drop_loose` drops tiny orphaned
    nape remnants below back hair (Ganyu (Yu)); `push_hat_straps` after `tuck_hair` lifts Emilie's forehead headband onto
    her bangs; `tails_front` guarded to `y > hc.y - 0.01` so Emilie's back bow sits behind her pigtail without pulling
    her glasses; Columbina's pigtail bands fitted to directional curl radii (`wrap_ties`); Klee's upper tie ribbon tucked
    under her cap; Sandrone's `ribbons_up` reach widened to 20 cm.
  - Body fit & outlines: raised `BUST_Q` (2.3/3.0) and tightened leg `SIGMA_T` (0.85) in `bodyfit4.py`; `fix_outlines_alpha_and_color`
    syncs alpha-cutout masks onto outline materials (removes black boxes around Lauma's arm leaves) and sets per-ID
    darkened linear-average outline colours while keeping Barbara's skin outline (`[0.51, 0.26, 0.24]`), using `foreach_get`.
  - All 99 outfits rebuilt (`99/99 ok`), visually checked front and back, scrubbed of private paths, and re-published.
  - **Nahida waist seam** (058 Nahida): stitched the 87 coincident donor vertex pairs where the upper white bodice met
    the lower petal skirt (with a C1 smoothstep blend up the bodice) so the top part adapts seamlessly to the skirt.
- **2026-12-14**: **100 Aemeath** (Wuthering Waves cross-game outfit swap):
  - Converted Aemeath's UE4 FBX and PBR/toon textures (`_D`, `_FTM`, `_RGID`, `_N`) into HoYoverse/Festivity v3.4
    Diffuse / Lightmap / Normalmap sets (`stage_aemeath.py`) with a neutral shadow ramp: `RGID == 0` bare skin on both
    `Up01` and `Down01` mapped to Lightmap Alpha `1.0` (peach skin row, handed off to Barbara's skin shading via `skinfix`),
    white cloth/stocking/gloves mapped to `0.0` (cool lilac shadow row), gold metallics (`LM.R > 0.9`) to Festivity matcap,
    emissive cyan/pink accents via diffuse alpha emission, and `Fx01` crystal/hologram pieces via alpha cutout.
  - Remapped UE4 `Bip001*` core bones and vertex groups to Genshin `Bip001 ...` names, dropped 16 unweighted prop/camera/case
    bones, preserved 186 extra cloth/skirt/ribbon/accessory bones, replaced WuWa vertex colour `PSKVTXCOL_0` with Genshin
    `Col`, and fitted the outfit onto Barbara (`scale 0.9759`, `Lady` hip-fill profile, `RIGID` head accessories).
  - Post-build polish (`polish_aemeath.py`): removed Aemeath's asymmetric 17-vert 3D shoulder mole island and the
    disconnected floating V-notch bare-skin scrap behind the choker gem, reassigned ground-truth `RGID == 0` skin faces
    on `Dress` (+651 groin/inner-thigh faces while preserving all 26 `Body` lapel-underside cloth faces), cleaned WuWa's
    baked grey back/groin anatomical diffuse dirt and normalized bare-skin lightmaps, welded coincident bare-skin
    UV-seam vertices (spine, armholes, groin) before bust-rim-guarded clamped Taubin + region-split spatial Gaussian
    normal smoothing (L/R legs separated), rigidly shifted all 268 `Fx` chest-heart vertices along the sternum normal
    (`+2.80 mm` min clearance, `0` overlaps, unbroken crystal rim), lifted the front collar apron (pendants + outer
    lapels + lower brooch) and back collar V-tip with continuous X-symmetric C1 spatial fields (`0` island splits),
    tucked covered upper-collar/brooch bare skin strictly inward along the torso-axis direction (eliminating all 122
    brooch/bow/skin piercings), erased residual cap-shadow inpaint lines on Barbara's hair crown via dilated harmonic
    inpainting + Lightmap.G fringe cleanup, cleaned Barbara's Neck diffuse/lightmap, tucked lower covered neck vertices
    strictly inside the choker (`0` overlaps), extruded a watertight 4-ring capped neck sleeve down into the torso
    (`z = 1.202`, blended `Bip001 Neck` → `Bip001 Spine2` weights, closing the throat gap behind the V-notch gem),
    seated the halo and crystal wing behind her twin drills, deduplicated packed textures (49.1 MB), scrubbed all
    private paths (`0` hits), and verified portability + posed rig.
- **2026-12-17**: **101 Anastasya** through **107 Vodyanitsa** (6 Genshin Impact 6.x FBX models + La Signora Crimson Witch Phase 2 PMX → 107 total):
  - Built `stage_hiragara.py` for Genshin 6.x FBX + Material JSON + authentic 256×20 Shadow Ramp models: splits
    cross-material edges and welds strictly per `(material_index, bone_class)` so hair never fuses with cloth/accessories;
    maps `Bone_Hair*` / `Bone_Ear0*` / `Bone_Plume*` / `Bone_Hat*` / `Bone_HeadFabric*` / `Bone_Tail*` to standard Genshin
    `+` conventions while preserving character-specific head-accessory and cape/veil chains (Danica's back Vision hairpin,
    Rhinedottir's hood lining & floating golden sun halo, Ronova's scalloped back veil & crimson back head crest, Vesna's
    teal hair bow & ribbons, Anastasya's earrings & outfit-scaled back ribbons); removes elf/fin ears and Vodyanitsa's
    mermaid tail/hip fins; wires Unity `SrcAlpha`/`OneMinusSrcAlpha` translucent gauzes, veils and musical-note ribbons
    as smooth alpha-blend Festivity materials without outlines; duplicates Vesna's 428 single-sided stained-glass wing
    triangles with flipped normals for clean double-sided rainbow back views.
  - Built `stage_cwof.py` for **103 La Signora (Crimson Witch)** (PMX 2.0): parses PMX geometry/bones/weights directly,
    splits donor face/hair/moth-mask/horns before welding, maps upper-body bones to `Bip001` with synthetic Lady leg bones
    and deduplicated wing chains, C1-compresses the floor-length gown below `z = 1.0` to touch `z = 0.0`, swaps Body
    lightmap alpha `0.31 ↔ 1.0` for peach skin shading, and excludes weapon/skill props (`whip.pmx`, `butterfly.pmx`).
  - General pipeline upgrades: guarded `headacc.lower_back_collar` so wings, floating halos, and veils are never squashed
    down to collar height (fixing La Signora's moth wings, Rhinedottir's golden sun halo, Ronova's crimson wings, and
    Vesna's fairy wings); added Genshin 6.x partial-`Face` height check (`dsz[2] < 0.12`) in `fit_head_accessories` so
    head accessories keep true anime head scale (`1/s`) instead of clamping to `1.45×`; updated `headacc.drop_loose` to
    seat mirror-twin hairpins onto hair rather than deleting one side on asymmetrical bangs (restoring both of Ronova's
    crimson temple clips); extended `skinfix.py` to `Body01`/`Dress01` (matching Vodyanitsa's shoulders, back, hands, and
    bare legs to Barbara's skin) with `STOCKINGS['Vesna'] = 0.85` to preserve Vesna's white stockings; auto-zoomed
    `render_turnaround` for wide wings and tall halos/cloaks.
  - Post-build polish (`polish_new7.py`): removed Vodyanitsa's two floating cyan floral tattoo decal overlay islands
    (left shoulder 46v, left thigh 29v — continuous Barbara skin beneath), lifted her right-front white flower `+11 mm`
    above Barbara's eyebrow, deduplicated packed textures across all 7 blends (19.3–23.9 MB), verified posed rig
    deformation across all 7, scrubbed all private paths (`0` hits, exact fingerprint match), and verified isolated
    `--factory-startup` open+append portability (`7/7 PORTABLE OK`).
- **2026-12-19**: **108 Alice** through **114 Xiangling (New Year's Cheer)** (7 new outfits → 114 total, completing
  all playable Genshin Impact female characters through Version 7.3):
  - Extended `stage_hiragara.py` to support split-channel Models Resource PNGs (`_Diffuse + _a`, `_Lightmap_r/g/b/a`,
    `_Normalmap + _b`) and `.txt` Unity Material JSONs (**108 Alice**, with elf-ear removal and pre-weld UV-island
    separation of her 15-island soaring white witch-hat feather plume `HatPlume`), auto-drop `Eff_001`/`Eff_002` and
    `SkillObj_*` meshes (**110 Citlali (Stars and Smoke)**, **113 Odette**), preserve `Bone_EarDrop*` as `+Earring`,
    and split alpha-blended material faces (such as `Mat_Glass` on **109 Charlotte (Hurlock Variations)**) out of mixed
    opaque meshes so Barbara's skin always keeps a free Outlines GN slot (`unmapped_outlines = []`).
  - Built `stage_lumine_cwxr.py` for **112 Lumine (Heaven and Earth)** (*As Heaven and Earth Are Made Anew*): remaps
    Unity Humanoid bones to Genshin `Bip001` while preserving all skirt/ribbon/hair chains, wires authentic Diffuse /
    Lightmap / Normal / 256×20 Shadow Ramps + emissive `GlowyParts`, and splits skin (`LM.A > 0.85`) vs cloth edges
    before welding so `bb_neckskin` never bleeds onto her white celestial dress.
  - Built `stage_mmd_pmx.py` for Japanese-rigged MMD PMX models: **111 La Signora** (base Fatui diplomat form paired
    with flipped-V authentic GIMI lightmaps & ramps with Barbara-matched peach skin rows 6/7/16/17 to prevent clavicle
    patching, plus `+Crown 01` Harbinger crown & red earring) and **114 Xiangling (New Year's Cheer)** (unified Body +
    Dress mesh with synthesized per-material 2K lightmaps and her `+Hat 01` Guoba beret).
  - General pipeline upgrades: guarded `headacc.py`'s `flesh` rejection with `f_acc <= 0.5` so explicit `+Hat`/`+Crown`
    champagne/white feathers are never dropped as flesh; added `FORCE` entries for `Odette` (`('Hair', 0.3)` golden
    swan-neck crest & earring studs) and `La Signora` (`+Crown`/`+Earring`, added to `RIGID`).
  - Post-build polish (`polish_new7_wave2.py`): raised La Signora's Harbinger crown `(+22 mm Y, +30 mm Z)` cleanly
    above Barbara's brow and C1-leveled her trailing rear silk train to shoe-sole height, deduplicated packed textures
    across all 7 blends (17.5–24.4 MB), verified posed-rig deformation, scrubbed all private paths (`0` hits, exact
    fingerprint match), and verified isolated `--factory-startup` open+append portability (`7/7 PORTABLE OK`).
