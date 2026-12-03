import json, subprocess, os, sys, glob
from concurrent.futures import ThreadPoolExecutor
L = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
files = sorted(glob.glob(os.path.join(SRC, '*.blend')))
def run(f):
    n = os.path.basename(f)[:3]
    if os.path.exists(os.path.join(OUT, n + '_top.png')): return
    subprocess.run([r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe", '-b', f, '--python', os.path.join(L, 'hand_score.py'), '--', os.path.join(OUT, n), os.path.join(L, 'profiles7.json')], capture_output=True, timeout=300)
with ThreadPoolExecutor(8) as ex: list(ex.map(run, files))
print('rendered', len(files))
