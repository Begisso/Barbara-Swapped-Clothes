"""Write the GitHub repo README + copy 10 preview renders.
usage: python make_readme.py <lineup_report.json> <release_root> <repo_dir> <release_tag> <n_parts>"""
import json, os, sys, shutil
from urllib.parse import quote

REPORT, ROOT, REPO, TAG, NPARTS = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5])
# optional jobs file: entries staged from GI-Model-Importer dumps (rebuilt rigs) are marked in the table
GIMI = set()
if len(sys.argv) > 6:
    GIMI = {j['display'] for j in json.load(open(sys.argv[6])) if 'gimi_chars' in j['dir']}
SW = os.path.join(ROOT, 'Barbara Swaps')
rep = json.load(open(REPORT))
num = rep['numbering']                                   # display -> 'NNN'
info = {e['display']: e for e in rep['entries']}
PREVIEWS = ['Barbara (Default)', 'Barbara (Summertime)', 'Noelle', 'Raiden Shogun', 'Zhongli', 'Klee', 'Hu Tao',
            'Furina', 'Venti', 'Nahida']
LABEL = {'Lady': 'tall woman → refit + body fit', 'Male': 'tall man → refit + body fit',
         'Boy': 'boy → refit + body fit', 'Loli': 'kid → refit + body fit'}
pngs = {f[:3]: f for f in os.listdir(SW) if f.lower().endswith('.png')}
blends = {f[:3]: f for f in os.listdir(SW) if f.lower().endswith('.blend')}


def link(f):
    return quote('Barbara Swaps/' + f)


prev_md = []
for d in PREVIEWS:
    n = num.get(d)
    if n and n in pngs:
        prev_md.append(f'**{n} — {d}** ([.blend]({link(blends[n])}))\n\n![{d}]({link(pngs[n])})\n')
rows = []
for d, n in sorted(num.items(), key=lambda t: t[1]):
    e = info.get(d, {})
    if d.startswith('Barbara ('):
        kind = "Barbara's own outfit"
    elif e.get('exact_body'):
        kind = 'same body type as Barbara (exact skeleton) → body fit'
    else:
        kind = LABEL.get(e.get('body_type'), 'same body type, own skeleton → refit + body fit')
    if d in GIMI:
        kind += ' (GIMI dump, rebuilt rig)'
    files = f'[.blend]({link(blends[n])}) · [turnaround]({link(pngs[n])})' if n in blends and n in pngs else ''
    rows.append(f'| {n} | {d} | {files} | {kind} |')
def why(r):
    r = r.lower()
    if 'humanoid' in r:
        return 'not a humanoid rig'
    if 'skeleton' in r or 'degenerate' in r:
        return 'model files broken (mesh and rig do not match)'
    return 'could not be built'


skipped = '; '.join(f"{s['display']} ({why(s['reason'])})" for s in rep.get('skipped', []))
parts = ' '.join(f'`Barbara-Swapped-Clothes-Part{i}-of-{NPARTS}.zip`' for i in range(1, NPARTS + 1))
md = f"""# Barbara Swapped Clothes

Barbara (Genshin Impact, Summertime Sparkle head) wearing the outfits of **{len(num) - 2} other characters**, plus her own two
outfits, as ready-to-use Blender files with the HoYoverse/Festivity toon shader set up.

- Tall, male, boy and kid outfits are refitted to Barbara's skeleton. **Every** outfit (same body type too) is then
  reshaped to Barbara's own body surface, measured on her Summertime model: bust, stomach, waist, hips, legs, arms and
  hands match hers, so all Barbaras share the same body. Clothing keeps its distance from the body; capes, skirt hems,
  wide trousers and big sleeves are left loose.
- Every `.blend` is **self-contained**: all textures are packed, nothing points to files outside it, and each character's collection holds everything it needs (rig, meshes,
  head and light-direction helpers). Open it, or **File → Append → `NNN Name.blend` → Collection → `NNN Name`** into your own scene.
- Exposed skin uses Barbara's own skin colour and skin shading on every outfit. Men's and boys' outfits also get a
  smooth torso (no painted or sculpted muscles).
- **Head accessories come along**: hats, hoods, headdresses, hair ornaments and glasses are fitted to Barbara's head. Hair
  goes under closed hoods, hats paint their shadow into her hair. What belongs to the other character's body stays off:
  hair, animal ears, horns, tails, eyes; so do masks that would hide her face.
- Barbara's hair has her cap's hand-painted shadow removed; her Summertime choker is painted out on refit necks.
- Every Barbara has a neck of her own width, blended into the outfit; chokers and high collars made for a thicker
  neck are tightened to hers.

## Download

Every file is in this repository, laid out as below: browse [Barbara Swaps](Barbara%20Swaps), open a file and use
**Download raw file** to get just that one, or take everything with `git clone` / **Code → Download ZIP**.
The same files come as three zips on the [Releases page](../../releases/tag/{TAG}): {parts}
(extract **all parts into the same folder**).


| Path | What it is |
|---|---|
| `Barbara Swaps/NNN Name.blend` | one Barbara per file (self-contained) |
| `Barbara Swaps/NNN Name.png` | turnaround render: front, left, right, back |
| `Barbara Noelle Clothes Swap.blend` | Barbara and Noelle with swapped outfits, hats and roses |

**Requires Blender 5.2 LTS or newer.** Older versions may not open these files correctly.

## Previews

{chr(10).join(prev_md)}
## All outfits

| # | Outfit from | Files | Fit |
|---|---|---|---|
{chr(10).join(rows)}

Not included: {skipped or '—'}.

Characters newer than the GI-Assets collection come from GI-Model-Importer-Assets dumps (marked "GIMI dump" above).
Those dumps have no skeleton: bone names were recovered by matching each bone's weighted vertex centre to the shared
Genshin skeleton of its body type, then rebuilt. They also have no shadow ramps, so a neutral ramp is used.
Columbina's face mask, Aino's mechanical arm and the characters' effect meshes are left out.

## How it was made

- [HISTORY.md](HISTORY.md): what was built and fixed, in order.
- [CLAUDE.md](CLAUDE.md): the working rules of the project.
- [.claude/skills](.claude/skills): the two Claude Code skills with all scripts: `genshin-outfit-swap` (this pack) and
  `video-to-blender-animation` (Barbara's burst animation ported from video).

## Credits

- Genshin Impact characters and assets © HoYoverse / miHoYo. This is a non-commercial fan project.
- Character models and textures: [GI-Assets](https://github.com/zeroruka/GI-Assets) by zeroruka; newer characters
  from [GI-Model-Importer-Assets](https://github.com/SilentNightSound/GI-Model-Importer-Assets) by SilentNightSound.
- Toon shader: [Festivity's Blender miHoYo shaders](https://github.com/festivize/Blender-miHoYo-Shaders); setup via
  [HoYoverse Setup Wizard](https://github.com/michael-gh1/Addons-And-Tools-For-Blender-miHoYo-Shaders).
"""
open(os.path.join(REPO, 'README.md'), 'w', encoding='utf-8').write(md)
print('README written,', len(prev_md), 'previews,', len(rows), 'outfits')
