"""Download one GIMI PlayerCharacterData folder (txt dumps, dds, hash.json) into <dest>/<Name>/.
Only ONE vb0 per vertex-buffer hash is fetched (the per-part vb0 files of a component are the same buffer).
usage: python -I gimi_fetch.py <Name> <dest_root>"""
import json, os, sys, urllib.request

NAME, DEST = sys.argv[1], sys.argv[2]
API = f'https://api.github.com/repos/SilentNightSound/GI-Model-Importer-Assets/contents/PlayerCharacterData/{NAME}'
RAW = f'https://raw.githubusercontent.com/SilentNightSound/GI-Model-Importer-Assets/main/PlayerCharacterData/{NAME}/'
HDR = {'User-Agent': 'asset-fetch'}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=120) as r:
        return r.read()


def listing(api):
    out = []
    for e in json.loads(get(api)):
        if e['type'] == 'file':
            out.append((e['path'].split(f'PlayerCharacterData/{NAME}/', 1)[1], e['size']))
        elif e['type'] == 'dir':
            out += listing(e['url'].split('?')[0])
    return out


files = listing(API)
d = os.path.join(DEST, NAME)
os.makedirs(d, exist_ok=True)
seen_vb = set()
n = tot = 0
for rel, size in files:
    base = os.path.basename(rel)
    low = base.lower()
    if not (low.endswith('.txt') or low.endswith('.dds') or low.endswith('.json')):
        continue
    if '-vb0=' in low:
        h = low.split('-vb0=')[1]
        key = (os.path.dirname(rel), h)
        if key in seen_vb:
            continue
        seen_vb.add(key)
    out = os.path.join(d, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out) and os.path.getsize(out) == size:
        continue
    data = get(RAW + urllib.request.quote(rel))
    with open(out, 'wb') as f:
        f.write(data)
    n += 1
    tot += len(data)
print(f'{NAME}: {n} files, {tot / 1e6:.1f} MB')
