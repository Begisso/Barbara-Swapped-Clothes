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
- **2026-12-03**: every file browsable in the repository (`Barbara Swaps/`), like GI-Assets; the .blend files no longer carry
  paths of the PC they were made on (packed-texture source paths, appended-data references), content unchanged byte for byte.
