"""Body deviation from Barbara before/after the v2 fit, per entry (median ratio per region; 1.00 = Barbara)."""
import json, sys
rep = json.load(open(sys.argv[1]))
REG = ['Bip001 Spine2', 'Bip001 Spine1', 'Bip001 Spine', 'Bip001 Pelvis', 'Bip001 L Thigh', 'Bip001 L Calf',
       'Bip001 L UpperArm', 'Bip001 L Forearm']
short = {r: r.replace('Bip001 ', '').replace('L ', '') for r in REG}
print(f"{'entry':24s} " + ' '.join(f'{short[r]:>13s}' for r in REG))
worst = []
for e in rep['entries']:
    b, a = e.get('body_dev_before') or {}, e.get('body_dev_after') or {}
    if not b:
        continue
    cells = []
    for r in REG:
        if r in b and r in a:
            cells.append(f'{b[r][0]:.2f}->{a[r][0]:.2f}'.rjust(13))
            worst.append((abs(a[r][0] - 1), e['display'], r, a[r][0]))
        else:
            cells.append('-'.rjust(13))
    print(f"{e['display'][:24]:24s} " + ' '.join(cells))
    if e.get('classified_head_v2'):
        print('    head v2:', e['classified_head_v2'])
worst.sort(reverse=True)
print('WORST after:', worst[:8])
