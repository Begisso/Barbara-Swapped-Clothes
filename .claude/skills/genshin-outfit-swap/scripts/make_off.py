import sys, os, json, types
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
for m in ('mathutils', 'mathutils.bvhtree'): sys.modules[m] = types.ModuleType(m)
sys.modules['mathutils'].Vector = None; sys.modules['mathutils.bvhtree'].BVHTree = None
import numpy as np, bodyfit4 as bf4
p6 = json.load(open(os.path.join(HERE, 'profiles6.json')))
zc = p6['v4']['zc']
F = bf4.frames(p6['BJ'], zc)
R = np.array(p6['v4']['R']['torso'])
off = bf4.torso_centre_offset(R, F['torso'])
fr = F['torso']
for i in range(0, 64, 6):
    t = fr['t0'] + (i + 0.5) / 64 * (fr['t1'] - fr['t0'])
    print(f'z {fr["a"][2] + t * fr["L"] * fr["u"][2]:.3f} off {off[i]*100:.1f} cm   front {R[i,36]*100:.1f} back {R[i,0]*100:.1f}')
p5 = json.load(open(os.path.join(HERE, 'profiles5.json')))
p5['v4'] = dict(zc=zc, off=off.tolist())
json.dump(p5, open(os.path.join(HERE, 'profiles5.json'), 'w'))
print('SAVED profiles5 with off')
