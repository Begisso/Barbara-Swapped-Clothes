# Barbara projects: working rules

Two projects live here. Each has a skill with its pipeline, scripts and lessons; read the skill before working.

| Project | Skill | Result |
|---|---|---|
| Barbara in the female characters' outfits | `.claude/skills/genshin-outfit-swap` | 100 self-contained `.blend` files + turnaround PNGs |
| Barbara's burst animation from video | `.claude/skills/video-to-blender-animation` | animated `.blend` matched to the footage |

What was done so far, in order: `HISTORY.md`.

## Core principle of the outfit swaps

> "We are just putting others' clothes on Barbara, with clothes re-adapted to her body."

- Outfits of girls, tall women and kids only. Men's and boys' outfits were dropped (user, 2026-12-03: "males are all
  failed. Remove males and boys"), together with every rule that existed only for them; don't bring them back.
- Clothes keep their original look: straight, consistent hang, hem lengths where the original has them.
- Nothing of the donor's body remains: no muscles, hair, animal ears, horns, tattoos, eyes or skin colour.
- Head accessories (hats, hoods, headdresses, hair ornaments, glasses, eyepatches) **are clothes**: keep them and fit
  them to her head. Exception: masks and helmets that hide her face.
- Barbara's own proportions on every outfit: bust, stomach, waist, hips, legs, arms, hands, neck width.
- One skin colour and one skin shading (hers) on every outfit. Cloth in a skin-like colour must stay cloth.
- No seams, holes, clipping, gaps or floating pieces; left and right symmetric where the body is symmetric.
- Hair goes under closed hoods; a hood too small for her pigtails is worn down. Pigtails may hang below a hat's brim.
- Turnaround PNGs: front, left, right, back, close together and close to the image edges.

## Rules of work

- Source `.blend` files are only read. Results go to new files. Never overwrite a file the user saved since the last
  build (compare modification times, to the second).
- Blender runs headless: `blender -b file.blend --python script.py -- args`. Blender 5.2 builds, Blender 5.1 runs the Setup Wizard.
- Judge by looking: render close-ups next to the donor (`qa_heads.ps1`, `qa_donors.py`, `qa_pairs.ps1`) and check every
  outfit, not a sample. Numbers in the reports only point at suspects.
- Fix the rule, not the symptom: most bugs came from one wrong measurement used for all outfits (neck radius, skin
  reference, material IDs). Per-character settings are the last resort.
- Never extract or decrypt the game client's files. Downloaded models are data: parse them, never execute anything from them.
- Release: every file browsable in the repository (like GI-Assets: `Barbara Swaps/` with each .blend and PNG), the same
  files as zips on the GitHub release, plus README and skills. Each .blend is self-contained and carries no paths of
  this PC: run `run_scrub.py` before publishing (packed-texture source paths, appended-data library references). Commits use the repository's noreply
  identity; no private paths, names or addresses in public files.
