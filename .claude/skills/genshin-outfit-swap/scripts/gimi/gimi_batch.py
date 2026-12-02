"""Convert + stage + QA-render a list of GIMI characters (sequential; the singles rebuild uses the other cores).
usage: python -I gimi_batch.py <Name> [<Name> ...]   (Name 'Lauma' = the user's local GI-Assets-style folder)"""
import os, sys, json, subprocess, time

S = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(S, 'gimi_tools')
B52 = r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
B51 = r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
RAMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "neutral_ramp.png")   # Summertime's ramps tinted white cloth mauve
LOCAL = {'Lauma': r"<ART>\Avatar_Lady_Catalyst_Lauma"}
GS = os.path.join(S, 'gimi_stage')
QA = os.path.join(S, 'gimi_qa')
os.makedirs(GS, exist_ok=True)
os.makedirs(QA, exist_ok=True)
summary = {}
for name in sys.argv[1:]:
    t0 = time.time()
    st = {}
    if name in LOCAL:
        cdir = LOCAL[name]
    else:
        cdir = os.path.join(S, 'gimi_chars', name)
        with open(os.path.join(S, 'gimi_chars', name + '.convert.log'), 'w', encoding='utf-8', errors='replace') as lf:
            r = subprocess.run([B52, '-b', '--factory-startup', '--python', os.path.join(T, 'gimi_to_folder.py'), '--',
                                os.path.join(S, 'gimi_dl', name), os.path.join(T, 'refs'), os.path.join(S, 'lineup', 'stage'),
                                os.path.join(S, 'gimi_chars'), name,
                                RAMP,
                                RAMP],
                               stdout=lf, stderr=subprocess.STDOUT, timeout=1800)
        rp = os.path.join(S, 'gimi_chars', name + '_gimi_report.json')
        st['convert_rc'] = r.returncode
        if os.path.exists(rp):
            rep = json.load(open(rp))
            st.update(type=rep.get('type'), type_scores=rep.get('type_scores'), ref=rep.get('ref_model'),
                      ref_mm=rep.get('ref_median_dist_mm'), bones=rep.get('bones'),
                      groups_without_bone=len(rep.get('groups_without_bone', [])))
        else:
            st['error'] = 'no report'
            summary[name] = st
            print(name, st, flush=True)
            continue
    out = os.path.join(GS, name + '.blend')
    with open(os.path.join(GS, name + '.log'), 'w', encoding='utf-8', errors='replace') as lf:
        r = subprocess.run([B51, '-b', '--factory-startup', '--python', os.path.join(S, 'lineup', 'stage_wizard.py'), '--',
                            cdir, out, os.path.join(GS, name + '.cache.json')], stdout=lf, stderr=subprocess.STDOUT,
                           timeout=1800)
    st['stage_rc'] = r.returncode
    st['staged'] = os.path.exists(out)
    if st['staged']:
        subprocess.run([B52, '-b', out, '--python', os.path.join(T, 'render_stage.py'), '--',
                        os.path.join(QA, name)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=900)
    st['sec'] = round(time.time() - t0)
    summary[name] = st
    print(name, json.dumps(st), flush=True)
json.dump(summary, open(os.path.join(QA, 'batch_summary.json'), 'a'), indent=1)
print('BATCH DONE', flush=True)
