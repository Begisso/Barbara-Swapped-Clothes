"""Test builds of selected singles (4 parallel).
usage: python run_test.py <out_dir> <tex_dir> "NNN Display" ["NNN Display" ...]"""
import os, sys, subprocess, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
OUTD, TEX = sys.argv[1:3]
ITEMS = [a.split(' ', 1) for a in sys.argv[3:]]
B52 = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
BARB = r"<ART>\Barbara Genshin Shaded\Barbara.blend"
os.makedirs(OUTD, exist_ok=True)
os.makedirs(TEX, exist_ok=True)


def run(t):
    num, disp = t
    out = os.path.join(OUTD, f'{num} {disp}.blend')
    t0 = time.time()
    with open(os.path.join(OUTD, f'{num}.log'), 'w', encoding='utf-8', errors='replace') as lf:
        r = subprocess.run([B52, '-b', BARB, '--python', os.path.join(HERE, 'build_lineup.py'), '--',
                            os.path.join(HERE, 'jobs2.json'), out, os.path.join(OUTD, f'{num}.json'), f'tex={TEX}',
                            'reuse_tex=1', f"profiles={os.path.join(HERE, 'profiles7.json')}", f'single={disp}',
                            f'number={int(num)}'] + os.environ.get('EXTRA', '').split(), stdout=lf, stderr=subprocess.STDOUT, timeout=1500)
    ok = os.path.exists(out) and os.path.exists(out[:-6] + '.png')
    return num, disp, ('ok' if ok and r.returncode == 0 else f'FAIL rc={r.returncode}'), round(time.time() - t0)


with ThreadPoolExecutor(max_workers=4) as ex:
    for num, disp, st, dt in ex.map(run, ITEMS):
        print(f'{num} {disp}: {st} {dt}s', flush=True)
print('ALL DONE', flush=True)



