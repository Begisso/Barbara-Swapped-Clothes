"""Zip the release folder into parts below the GitHub release-asset limit (each part extracts into the same root).
usage: python package_release.py <release_root> <out_dir> [max_bytes]"""
import os, sys, zipfile

ROOT, OUTD = sys.argv[1], sys.argv[2]
LIMIT = int(sys.argv[3]) if len(sys.argv) > 3 else 1_900_000_000
TOP = os.path.basename(os.path.normpath(ROOT))
os.makedirs(OUTD, exist_ok=True)
files = []
for d, _, fs in os.walk(ROOT):
    for f in sorted(fs):
        p = os.path.join(d, f)
        files.append((os.path.relpath(p, ROOT), os.path.getsize(p)))
# readme / lineup / swap first, then the numbered files in order
files.sort(key=lambda t: (t[0].startswith('Barbara Swaps'), t[0]))
parts, cur, size = [], [], 0
for rel, sz in files:
    if cur and size + sz > LIMIT:
        parts.append(cur)
        cur, size = [], 0
    cur.append(rel)
    size += sz
if cur:
    parts.append(cur)
for i, part in enumerate(parts, 1):
    zp = os.path.join(OUTD, f'{TOP}-Part{i}-of-{len(parts)}.zip')
    with zipfile.ZipFile(zp, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as z:
        for rel in part:
            z.write(os.path.join(ROOT, rel), arcname=os.path.join(TOP, rel))
    print(f'{os.path.basename(zp)}: {len(part)} files, {os.path.getsize(zp) / 1e9:.2f} GB', flush=True)
