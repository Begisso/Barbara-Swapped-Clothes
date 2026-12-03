"""Scrub private paths from every release .blend, verify content is unchanged and no private string is left.
usage: python -I run_scrub.py <release_root> <out_root (neutral path, e.g. a subst drive)>"""
import os, sys, json, subprocess, shutil
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = sys.argv[1:3]
PY = sys.executable
B = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
TMP = os.path.join(OUT, '_tmp')
os.makedirs(TMP, exist_ok=True)
jobs = [os.path.join('Barbara Swaps', f) for f in sorted(os.listdir(os.path.join(SRC, 'Barbara Swaps'))) if f.endswith('.blend')]
jobs += [f for f in os.listdir(SRC) if f.endswith('.blend')]


def run(rel):
    src, dst = os.path.join(SRC, rel), os.path.join(OUT, rel)
    key = rel.replace(os.sep, '_')
    raw, fa, fb = (os.path.join(TMP, key + x) for x in ('.raw.blend', '.a.json', '.b.json'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    q = dict(stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', timeout=900)
    p = subprocess.run([PY, '-I', os.path.join(HERE, 'patch_private.py'), src, raw], **q).stdout.strip()
    r = subprocess.run([B, '-b', raw, '--python', os.path.join(HERE, 'resave.py'), '--', dst], **q).stdout
    subprocess.run([B, '-b', src, '--python', os.path.join(HERE, 'fingerprint.py'), '--', fa], **q)
    subprocess.run([B, '-b', dst, '--python', os.path.join(HERE, 'fingerprint.py'), '--', fb], **q)
    a, b = json.load(open(fa)), json.load(open(fb))
    same = a == b
    v = subprocess.run([PY, '-I', os.path.join(HERE, 'verify_private.py'), dst], **q).stdout.strip().splitlines()[-1]
    unpacked = 'unpacked []' in r and 'libraries []' in r
    for f in (raw, fa, fb):
        os.remove(f)
    ok = same and v.endswith('private strings 0') and unpacked
    return rel, ok, p.splitlines()[-1] if p else '', 'same' if same else [k for k in set(a) | set(b) if a.get(k) != b.get(k)][:5], v, unpacked


bad = 0
with ThreadPoolExecutor(6) as ex:
    for rel, ok, p, same, v, unp in ex.map(run, jobs):
        if not ok:
            bad += 1
        print(('OK  ' if ok else 'BAD ') + rel, '|', p, '|', same, '|', v, '| self-contained' if unp else '| EXTERNAL', flush=True)
print('DONE', len(jobs), 'bad', bad, flush=True)
