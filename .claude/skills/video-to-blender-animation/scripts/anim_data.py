"""Keyframe data for Barbara Burst (frames match the video 1:1 at 59.94 fps).
Character space: +X = her LEFT, -Y = her FRONT, +Z = up (root yaw applied).
Root yaw 'th' (deg, about Z, + = turn to her left / counter-clockwise from above).
"""
import math
import barbara_lib as L

FRAME_END = 314
PHYS_RESET = (47,)   # gameplay -> cinematic pose snap
BODY_CUTS = (47,)    # no interpolation across the gameplay -> cinematic snap
CAM_SMOOTH = [(1, 46, 21), (47, 101, 25), (111, 314, 31)]   # (start, end, window) camera path smoothing
MARKERS = [
    (1, 'Gameplay idle'), (47, 'Burst: cut-in / hand rise'), (67, 'Finger to lips + wink'), (86, 'Spin 360'),
    (102, 'Heart hands'), (104, 'Jump'), (130, 'Landing ta-da'), (134, 'Crouch + spin'), (150, 'Leg extension'),
    (162, 'Arms spread'), (175, 'Bubble shield'), (206, 'Turn back'), (216, 'Final pose (palm up)'),
]


def mx(v):
    return (-v[0], v[1], v[2])


def lens_from_vfov(vfov):
    return 10.125 / math.tan(math.radians(vfov) / 2.0)


def arm(side, ua, fa, hand=None, palm=None, shape='relaxed', mix=None, t=0.0, clav=None):
    s = 'Bip001 %s ' % side
    spec = {s + 'UpperArm': {'aim': ua}, s + 'Forearm': {'aim': fa}}
    h = {'aim': hand if hand is not None else fa}
    if palm is not None:
        h['palm'] = palm
    spec[s + 'Hand'] = h
    n = math.sqrt(sum(c * c for c in ua))
    elev = math.degrees(math.acos(max(-1, min(1, -ua[2] / n))))
    lift = max(0.0, (elev - 70.0) * 0.30) if clav is None else clav
    spec[s + 'Clavicle'] = {'r': (0, -lift if side == 'L' else lift, 0)}
    spec.update(L.hand_preset(side, shape, mix, t))
    return spec


def arm_ik(side, wrist, hint, hand_target=None, palm=None, shape='relaxed', upper=0.212, fore=0.181):
    """two-bone IK in character space from the rest shoulder: wrist position + elbow hint -> arm() spec.
    Give coordinates for the LEFT side; the right side is mirrored automatically."""
    sgn = 1.0 if side == 'L' else -1.0
    S = (0.101 * sgn, 0.005, 1.196)
    T = (wrist[0] * sgn, wrist[1], wrist[2])
    Hn = (hint[0] * sgn, hint[1], hint[2])
    dv = [T[i] - S[i] for i in range(3)]
    d = math.sqrt(sum(c * c for c in dv))
    d = min(d, upper + fore - 1e-4)
    u = [c / d for c in dv]
    x = (upper ** 2 - fore ** 2 + d ** 2) / (2 * d)
    h = math.sqrt(max(0.0, upper ** 2 - x ** 2))
    hu = sum(Hn[i] * u[i] for i in range(3))
    v = [Hn[i] - hu * u[i] for i in range(3)]
    vn = math.sqrt(sum(c * c for c in v))
    v = [c / vn for c in v]
    E = [S[i] + x * u[i] + h * v[i] for i in range(3)]
    ua = norm([E[i] - S[i] for i in range(3)])
    fa = norm([T[i] - E[i] for i in range(3)])
    hand = None
    if hand_target is not None:
        Ht = (hand_target[0] * sgn, hand_target[1], hand_target[2])
        hand = norm([Ht[i] - T[i] for i in range(3)])
    if palm is not None:
        palm = (palm[0] * sgn, palm[1], palm[2])
    return arm(side, ua, fa, hand=hand, palm=palm, shape=shape)


def leg(side, th, ca, foot='flat'):
    s = 'Bip001 %s ' % side
    spec = {s + 'Thigh': {'aim': th}, s + 'Calf': {'aim': ca}}
    if foot == 'flat':
        spec[s + 'Foot'] = {'flat': True}
    elif foot is not None:
        spec[s + 'Foot'] = {'r': foot}
    return spec


def pose(th=0.0, loc=(0, 0, 0), pelvis=(0, 0, 0), spine=(0, 0, 0), chest=(0, 0, 0), head=(0, 0, 0),
         larm=None, rarm=None, lleg=None, rleg=None, ground='both', root_tilt=(0, 0)):
    spec = {
        'Bip001': {'r': (root_tilt[0], root_tilt[1], th), 'loc': loc},
        'Bip001 Pelvis': {'r': pelvis},
        'Bip001 Spine': {'r': tuple(v * 0.5 for v in spine)},
        'Bip001 Spine1': {'r': tuple(v * 0.5 for v in spine)},
        'Bip001 Spine2': {'r': chest},
        'Bip001 Neck': {'r': tuple(v * 0.4 for v in head)},
        'Bip001 Head': {'r': tuple(v * 0.6 for v in head)},
    }
    spec = L.merge(spec, larm or IDLE_LARM, rarm or IDLE_RARM, lleg or STAND_L, rleg or STAND_R)
    if ground:
        spec['_ground'] = ground
    return spec


def norm(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


# ------------------------------------------------------------------ building blocks
IDLE_LARM = arm('L', (0.30, 0.03, -1), (0.30, -0.22, -1), hand=(0.28, -0.25, -1), palm=(-1, 0.1, 0.1), shape='relaxed')
IDLE_RARM = arm('R', mx((0.30, 0.03, -1)), mx((0.30, -0.22, -1)), hand=mx((0.28, -0.25, -1)), palm=mx((-1, 0.1, 0.1)), shape='relaxed')
STAND_L = leg('L', (0.02, 0.0, -1), (0.0, 0.05, -1))
STAND_R = leg('R', (-0.02, 0.0, -1), (0.0, 0.05, -1))
LDOWN_OPEN = arm('L', (0.5, 0.05, -1), (0.6, -0.12, -1), hand=(0.7, -0.05, -0.9), palm=(-0.4, 0.8, -0.2), shape='open')
LDOWN = arm('L', (0.4, 0.05, -1), (0.45, -0.15, -1), hand=(0.5, -0.1, -1), palm=(-0.8, 0.3, 0), shape='relaxed')
RKICK = leg('R', (-0.04, 0.12, -1), (-0.04, 1, -0.35), foot=(35, 0, 0))
LSUP = leg('L', (0.03, -0.02, -1), (0.02, 0.05, -1))
LIPS_R = arm('R', norm((-0.44, -0.79, -0.44)), norm((0.73, 0.1, 0.68)), hand=(0.15, 0.05, 1), palm=(0.3, 1, 0), shape='point')
JUMPLEGS_L = leg('L', (0.06, -0.22, -1), (0.08, 0.9, 0.3), foot=(50, 0, 0))
JUMPLEGS_R = leg('R', (-0.06, -0.22, -1), (-0.08, 0.9, 0.3), foot=(50, 0, 0))
CROUCH_L = leg('L', (0.12, -0.75, -0.65), (0.05, 0.6, -0.8))
CROUCH_R = leg('R', (-0.12, -0.75, -0.65), (-0.05, 0.6, -0.8))
ARMS_UP_R = arm('R', (-0.5, -0.1, 0.9), (-0.45, -0.1, 1), palm=(0.2, -1, 0), shape='open')
ARMS_UP_L = arm('L', (0.5, -0.1, 0.9), (0.45, -0.1, 1), palm=(-0.2, -1, 0), shape='open')
SPREAD_R = arm('R', (-1, -0.2, 0.05), (-1, -0.3, 0.12), palm=(0, -0.6, 0.8), shape='grace')
SPREAD_L = arm('L', (1, -0.2, 0.05), (1, -0.3, 0.12), palm=(0, -0.6, 0.8), shape='grace')
HOLD_R = arm('R', norm((-0.09, -0.55, -0.83)), norm((0.88, -0.35, -0.31)), hand=(0.9, -0.3, -0.3), palm=(0.2, 0.3, -1), shape='soft')
HOLD_L = arm('L', norm((0.44, 0.22, -0.87)), norm((-0.28, -0.94, -0.19)), hand=(-0.3, -0.9, -0.3), palm=(-0.2, 0.2, 1), shape='soft')
FINAL_L = arm('L', (0.75, -0.2, -0.6), (0.45, -0.9, -0.02), hand=(0.35, -0.95, 0.05), palm=(0, 0, 1), shape='cup')
FINAL_R = arm('R', (-0.45, 0.05, -1), (-0.55, -0.1, -0.9), hand=(-0.6, -0.1, -0.85), palm=(0.6, 0.6, 0.2), shape='grace')

# ------------------------------------------------------------------ poses
P = {}
P['idle'] = pose(head=(2, 0, 0))
P['idle_b'] = pose(spine=(1, 1, 0), head=(3, 2, 0), loc=(0.005, 0, 0))
# --- burst cinematic: hand rises to the face
P['c47'] = pose(th=8, spine=(0, 0, 3), head=(-4, -6, -6),
                rarm=arm('R', (-0.3, -0.4, -1), (-0.15, -1, -0.2), hand=(-0.1, -0.9, -0.4), palm=(0, 0, -1), shape='soft'),
                larm=LDOWN_OPEN)
P['c52'] = pose(th=8, spine=(0, 0, 3), head=(-4, -6, -6),
                rarm=arm('R', (-0.3, -0.6, -0.75), (-0.1, -0.95, 0.3), hand=(-0.05, -0.95, -0.1), palm=(0, 0.1, -1), shape='soft'),
                larm=LDOWN_OPEN)
P['c55'] = pose(th=8, spine=(0, 0, 2), head=(-3, -3, -5),
                rarm=arm('R', (-0.66, -0.61, -0.44), (0.59, -0.2, 0.78), hand=(0, -0.2, 1), palm=(0.1, -1, 0.1), shape='open'),
                larm=LDOWN_OPEN)
P['c58'] = pose(th=6, spine=(0, -2, 0), head=(-2, 4, -4),
                rarm=arm('R', norm((-0.75, -0.6, -0.28)), norm((0.8, 0.0, 0.6)), hand=(0.2, -0.05, 1), palm=(0.1, -1, 0), shape='flat'),
                larm=LDOWN_OPEN, lleg=LSUP, rleg=leg('R', (-0.04, 0.08, -1), (-0.04, 0.8, -0.6), foot=(30, 0, 0)), ground='L')
P['c63'] = pose(th=10, spine=(0, -3, 0), head=(-2, 8, -2), loc=(0.03, 0, 0),
                rarm=arm('R', norm((-0.89, -0.45, 0.09)), norm((0.83, 0.0, 0.55)), hand=(0.1, -0.1, 1), palm=(0.7, -0.7, 0), shape='point'),
                larm=LDOWN, lleg=LSUP, rleg=RKICK, ground='L')
# --- finger to lips + wink
P['c70'] = pose(th=16, spine=(0, -2, -2), head=(-2, 9, -6), loc=(0.03, 0, 0),
                rarm=LIPS_R, larm=LDOWN, lleg=LSUP, rleg=RKICK, ground='L')
P['c78'] = pose(th=22, spine=(0, -2, -4), head=(-3, 10, -12), loc=(0.03, 0, 0),
                rarm=LIPS_R, larm=LDOWN, lleg=LSUP, rleg=RKICK, ground='L')
P['c84'] = pose(th=36, spine=(0, -2, -4), head=(-3, 12, -6), loc=(0.03, 0, 0),
                rarm=LIPS_R, larm=LDOWN, lleg=LSUP, rleg=RKICK, ground='L')
# --- spin to her left (counter-clockwise), 360 deg
CHEST_R = arm('R', norm((-0.3, -0.6, -0.75)), norm((0.65, -0.55, 0.5)), hand=(0.4, -0.3, 0.85), palm=(0.4, 0.9, 0), shape='soft')
CHEST_L = arm('L', norm((0.3, -0.45, -0.85)), norm((-0.6, -0.7, 0.3)), hand=(-0.5, -0.5, 0.6), palm=(-0.3, 0.9, 0), shape='soft')
P['c88'] = pose(th=95, spine=(0, -2, -10), head=(-2, 8, -55), rarm=CHEST_R, larm=CHEST_L,
                lleg=LSUP, rleg=RKICK, ground='L')
P['c91'] = pose(th=150, spine=(0, 0, -12), head=(-2, 6, -62), rarm=CHEST_R, larm=CHEST_L,
                lleg=LSUP, rleg=leg('R', (-0.05, 0.05, -1), (-0.05, 0.7, -0.75), foot=(25, 0, 0)), ground='L')
P['c94'] = pose(th=180, spine=(0, 0, 0), head=(0, -4, 0),
                rarm=arm('R', (-0.65, 0.25, -0.65), (-0.15, 0.3, 0.95), hand=(-0.15, 0.3, 0.95), palm=(-0.2, 1, 0), shape='grace'),
                larm=arm('L', (0.65, 0.1, -0.75), (0.7, 0.15, -0.7), palm=(0, 0.3, -1), shape='grace'))
CLASP_R = arm('R', norm((-0.55, -0.5, -0.65)), norm((0.8, -0.55, 0.2)), hand=(0.7, -0.3, 0.6), palm=(1, 0, 0), shape='soft')
CLASP_L = arm('L', norm((0.55, -0.5, -0.65)), norm((-0.8, -0.55, 0.2)), hand=(-0.7, -0.3, 0.6), palm=(-1, 0, 0), shape='soft')
# two-hand heart under the chin: elbows out, wrists ~10 cm apart at upper chest, fingers curving to meet at centre
# shoulder (0.10,0,1.20) -> elbow (0.22,-0.10,1.08) -> wrist (0.05,-0.20,1.20); fingers curl back toward the chin
HEART_WRIST = (0.06, -0.19, 1.20)      # left-side values, right mirrored (heart top just under the chin)
HEART_AIM_AT = (0.03, -0.20, 1.31)      # fingers rise slightly inward
HEART_PALM = (-1.0, 0.35, 0.0)          # palms face each other -> fingers curl across the front (heart lobes)
HEART_THUMB = (-0.72, -0.05, -0.69)     # thumbs point down/in to meet at the heart's point


def heart_arm(side):
    sg_ = 1.0 if side == 'L' else -1.0
    spec = arm_ik(side, wrist=HEART_WRIST, hint=(1.0, 0.0, -0.6), hand_target=HEART_AIM_AT, palm=HEART_PALM, shape='heart')
    th = (HEART_THUMB[0] * sg_, HEART_THUMB[1], HEART_THUMB[2])
    for b in ('Finger0', 'Finger01', 'Finger02'):
        spec['Bip001 %s %s' % (side, b)] = {'aim': th}
    return spec


HEART_L = heart_arm('L')
HEART_R = heart_arm('R')
HAND_OVERRIDE = []                      # (start, end, 'heart') -> aim tracked hands at a shared point
TRACK_LOCK = [(97, 105, 'arms')]       # hands overlap -> detections unreliable: use the keyed arms (ramped 3 frames)
P['c96'] = pose(th=225, spine=(0, 0, 6), head=(0, 0, 30), rarm=CLASP_R, larm=CLASP_L)
P['c98'] = pose(th=268, spine=(0, 2, 12), head=(2, 4, 45), rarm=CLASP_R, larm=CLASP_L)
P['c100'] = pose(th=318, spine=(2, 0, 6), head=(4, 0, 20), rarm=HEART_R, larm=HEART_L,
                 lleg=leg('L', (0.04, -0.15, -1), (0.02, 0.15, -1)), rleg=leg('R', (-0.04, -0.15, -1), (-0.02, 0.15, -1)))
P['c102'] = pose(th=360, spine=(4, 0, 0), head=(6, -6, 0), rarm=HEART_R, larm=HEART_L,
                 lleg=leg('L', (0.04, -0.25, -1), (0.02, 0.2, -1)), rleg=leg('R', (-0.04, -0.25, -1), (-0.02, 0.2, -1)))
# --- jump
P['c104'] = pose(th=360, spine=(-4, 3, 0), head=(-6, 6, 0),
                 rarm=arm('R', (-0.55, -0.2, 0.85), (-0.35, -0.2, 1), palm=(0, -1, 0), shape='open'),
                 larm=arm('L', (0.85, -0.3, 0.35), (-0.55, -0.25, 0.8), hand=(-0.6, 0, 0.7), palm=(0, 0, -1), shape='soft'),
                 rleg=leg('R', (-0.04, -0.1, -1), (-0.02, 0.15, -1)),
                 lleg=leg('L', (0.05, -0.2, -1), (0.05, 0.8, -0.6), foot=(30, 0, 0)), ground='R')
P['c106'] = pose(th=360, spine=(-8, 0, 0), head=(-8, 4, 0), loc=(0, 0, 0.03), rarm=ARMS_UP_R, larm=ARMS_UP_L,
                 rleg=leg('R', (-0.03, 0.0, -1), (-0.02, 0.1, -1), foot=(30, 0, 0)),
                 lleg=leg('L', (0.05, -0.25, -1), (0.05, 1, -0.4), foot=(35, 0, 0)), ground=None)
P['c112'] = pose(th=360, spine=(-6, 0, 0), head=(-8, 0, 0), loc=(0, 0, 0.14), rarm=ARMS_UP_R, larm=ARMS_UP_L,
                 lleg=JUMPLEGS_L, rleg=JUMPLEGS_R, ground=None)
P['c118'] = pose(th=360, spine=(-6, 0, 0), head=(-10, 0, 0), loc=(0, 0, 0.17),
                 rarm=arm('R', (-0.7, -0.1, 0.75), (-0.65, -0.1, 0.8), palm=(0.2, -1, 0.2), shape='open'),
                 larm=arm('L', (0.7, -0.1, 0.75), (0.65, -0.1, 0.8), palm=(-0.2, -1, 0.2), shape='open'),
                 lleg=JUMPLEGS_L, rleg=JUMPLEGS_R, ground=None)
P['c124'] = pose(th=360, spine=(-4, 0, 0), head=(-8, 0, 0), loc=(0, 0, 0.10),
                 rarm=arm('R', (-0.8, -0.1, 0.6), (-0.75, -0.1, 0.65), palm=(0.2, -1, 0.2), shape='open'),
                 larm=arm('L', (0.8, -0.1, 0.6), (0.75, -0.1, 0.65), palm=(-0.2, -1, 0.2), shape='open'),
                 lleg=leg('L', (0.06, -0.25, -1), (0.06, 0.85, 0.1), foot=(40, 0, 0)),
                 rleg=leg('R', (-0.06, -0.25, -1), (-0.06, 0.85, 0.1), foot=(40, 0, 0)), ground=None)
TADA_R = arm('R', (-0.9, -0.15, -0.35), (-0.45, -0.3, 0.85), palm=(0, -1, 0), shape='open')
TADA_L = arm('L', (0.9, -0.15, -0.35), (0.45, -0.3, 0.85), palm=(0, -1, 0), shape='open')
P['c128'] = pose(th=360, spine=(2, 0, 0), rarm=TADA_R, larm=TADA_L,
                 lleg=leg('L', (0.05, -0.25, -1), (0.03, 0.2, -1)), rleg=leg('R', (-0.05, -0.25, -1), (-0.03, 0.2, -1)))
P['c131'] = pose(th=362, spine=(0, 2, 0), head=(-2, 6, 0), rarm=TADA_R, larm=TADA_L)
# --- crouch + second spin (counter-clockwise)
CR_R = arm('R', (-0.3, -0.7, -0.6), (0.4, -0.8, 0.2), palm=(0.5, 0, -1), shape='soft')
CR_L = arm('L', (0.3, -0.7, -0.6), (-0.4, -0.8, 0.2), palm=(-0.5, 0, -1), shape='soft')
P['c135'] = pose(th=440, spine=(25, 0, 0), head=(5, 0, 0), rarm=CR_R, larm=CR_L, lleg=CROUCH_L, rleg=CROUCH_R)
P['c140'] = pose(th=525, spine=(28, 0, 0), head=(5, 0, 0), rarm=CR_R, larm=CR_L, lleg=CROUCH_L, rleg=CROUCH_R)
P['c146'] = pose(th=540, spine=(4, 0, 0), head=(0, 6, 0),
                 rarm=arm('R', (-0.75, -0.2, 0.45), (0.4, -0.3, 0.85), hand=(0.5, 0, 0.8), palm=(0, 0, -1), shape='soft'),
                 larm=arm('L', (0.6, 0.0, -0.8), (0.7, -0.2, -0.5), palm=(-0.3, 0.3, -1), shape='grace'))
LOWOUT_R = arm('R', (-0.9, 0.1, -0.45), (-0.95, 0.0, -0.3), palm=(0, 0.2, -1), shape='grace')
LOWOUT_L = arm('L', (0.9, 0.1, -0.45), (0.95, 0.0, -0.3), palm=(0, 0.2, -1), shape='grace')
LEXT = leg('L', (0.5, 0.12, -0.85), (0.55, 0.12, -0.83), foot=(45, 0, 0))
RSUP = leg('R', (-0.03, 0.0, -1), (-0.02, 0.05, -1))
P['c150'] = pose(th=545, spine=(0, -4, 0), head=(0, -4, 0), rarm=LOWOUT_R, larm=LOWOUT_L, lleg=LEXT, rleg=RSUP, ground='R', loc=(-0.03, 0, 0))
P['c155'] = pose(th=570, spine=(0, -4, 0), head=(0, -4, 0), rarm=LOWOUT_R, larm=LOWOUT_L, lleg=LEXT, rleg=RSUP, ground='R', loc=(-0.03, 0, 0))
P['c158'] = pose(th=610, spine=(0, -3, 0), head=(0, -6, 0),
                 rarm=arm('R', (-0.95, -0.05, -0.25), (-1, -0.1, -0.1), palm=(0, -0.3, -1), shape='grace'),
                 larm=arm('L', (0.95, -0.05, -0.25), (1, -0.1, -0.1), palm=(0, -0.3, -1), shape='grace'),
                 lleg=leg('L', (0.35, 0.05, -0.93), (0.38, 0.06, -0.92), foot=(35, 0, 0)), rleg=RSUP, ground='R', loc=(-0.02, 0, 0))
P['c160'] = pose(th=690, spine=(-2, -2, 0), head=(-3, -8, 0), rarm=SPREAD_R, larm=SPREAD_L)
P['c163'] = pose(th=718, spine=(-3, -2, 0), head=(-4, -10, 0), rarm=SPREAD_R, larm=SPREAD_L)
P['c170'] = pose(th=716, spine=(-3, -2, -3), head=(-2, -10, -4), rarm=arm('R', (-1, -0.3, 0.0), (-1, -0.4, 0.08), palm=(0, -0.6, 0.8), shape='grace'),
                 larm=arm('L', (1, -0.3, 0.0), (1, -0.4, 0.08), palm=(0, -0.6, 0.8), shape='grace'))
# --- bubble: quarter turn to her right, hands together at left hip
P['c178'] = pose(th=684, spine=(8, 0, -4), head=(18, 0, -14), rarm=HOLD_R, larm=HOLD_L,
                 rleg=leg('R', (0.08, -0.12, -1), (0.06, 0.05, -1)))
P['c190'] = pose(th=680, spine=(10, 0, -5), head=(22, 0, -15), rarm=HOLD_R, larm=HOLD_L,
                 rleg=leg('R', (0.10, -0.14, -1), (0.08, 0.05, -1)))
P['c201'] = pose(th=682, spine=(10, 0, -5), head=(20, 0, -12), rarm=HOLD_R, larm=HOLD_L,
                 rleg=leg('R', (0.10, -0.14, -1), (0.08, 0.05, -1)))
P['c209'] = pose(th=700, spine=(4, 0, -3), head=(4, 0, -6),
                 larm=arm('L', (0.65, -0.3, -0.7), (0.3, -0.95, -0.15), palm=(0, 0.3, 1), shape='cup'),
                 rarm=arm('R', (-0.2, -0.3, -1), (0.2, -0.6, -0.8), palm=(0.5, 0.5, -0.5), shape='soft'))
FIN_LL = leg('L', (0.13, -0.03, -1), (0.1, 0.06, -1))
FIN_RL = leg('R', (-0.08, 0.0, -1), (-0.06, 0.05, -1))
P['c216'] = pose(th=718, head=(2, 2, 0), larm=FINAL_L, rarm=FINAL_R, lleg=FIN_LL, rleg=FIN_RL)
P['final'] = pose(th=720, spine=(0, 1, 0), head=(3, 4, 0), larm=FINAL_L, rarm=FINAL_R, lleg=FIN_LL, rleg=FIN_RL)
P['final_b'] = pose(th=720, spine=(1, 0, 0), head=(4, 2, 0), larm=FINAL_L, rarm=FINAL_R, loc=(0.004, 0, 0), lleg=FIN_LL, rleg=FIN_RL)

POSE_KEYS = [
    (1, P['idle']), (24, P['idle_b']), (46, P['idle'], 'CONSTANT'),
    (47, P['c47']), (52, P['c52']), (55, P['c55']), (58, P['c58']), (63, P['c63']),
    (70, P['c70']), (78, P['c78']), (84, P['c84']),
    (88, P['c88']), (91, P['c91']), (94, P['c94']), (96, P['c96']), (98, P['c98']), (100, P['c100']), (102, P['c102']), (103, P['c102']),
    (104, P['c104']), (106, P['c106']), (112, P['c112']), (118, P['c118']), (124, P['c124']), (128, P['c128']), (131, P['c131']),
    (135, P['c135']), (140, P['c140']), (146, P['c146']), (150, P['c150']), (155, P['c155']), (158, P['c158']), (160, P['c160']),
    (163, P['c163']), (170, P['c170']),
    (178, P['c178']), (190, P['c190']), (201, P['c201']), (209, P['c209']), (216, P['c216']),
    (230, P['final']), (270, P['final_b']), (314, P['final']),
]

# ------------------------------------------------------------------ face
SMILE = {'Mouth_Smile01': 0.6, 'Brow_Smily_L': 0.35, 'Brow_Smily_R': 0.35}
SMILE_OPEN = {'Mouth_Smile02': 0.75, 'Brow_Smily_L': 0.5, 'Brow_Smily_R': 0.5}
HAPPY_CLOSED = {'Mouth_Smile01': 0.7, 'Eye_WinkA_L': 1.0, 'Eye_WinkA_R': 1.0, 'Brow_Smily_L': 0.6, 'Brow_Smily_R': 0.6}
HAPPY_OPEN_MOUTH = {'Mouth_Smile02': 0.85, 'Eye_WinkA_L': 1.0, 'Eye_WinkA_R': 1.0, 'Brow_Smily_L': 0.6, 'Brow_Smily_R': 0.6}
SERENE_CLOSED = {'Mouth_Smile01': 0.45, 'Eye_WinkB_L': 1.0, 'Eye_WinkB_R': 1.0, 'Brow_Smily_L': 0.3, 'Brow_Smily_R': 0.3}
BLINK = {'Eye_WinkB_L': 1.0, 'Eye_WinkB_R': 1.0}
IDLE_FACE = {'Mouth_Default': 0.5}


def fx(*ds):
    o = {}
    for d in ds:
        o.update(d)
    return o


FACE_KEYS = [
    (1, IDLE_FACE), (11, IDLE_FACE), (14, fx(IDLE_FACE, BLINK)), (18, fx(IDLE_FACE, BLINK)), (21, IDLE_FACE), (46, IDLE_FACE),
    (47, SMILE), (64, SMILE), (69, fx(SMILE, {'Eye_WinkA_R': 1.0})), (79, fx(SMILE, {'Eye_WinkA_R': 1.0})),
    (83, SMILE_OPEN), (87, SMILE_OPEN), (90, SMILE), (98, SMILE),
    (101, fx(SMILE, {'Eye_Jito': 0.35})), (103, fx(SMILE_OPEN, {'Mouth_Smile02': 0.45, 'Eye_Jito': 0.2})),
    (105, HAPPY_OPEN_MOUTH), (127, HAPPY_OPEN_MOUTH), (130, SMILE_OPEN), (133, HAPPY_CLOSED),
    (158, HAPPY_CLOSED), (163, SERENE_CLOSED), (204, SERENE_CLOSED), (210, {'Mouth_Smile01': 0.3}), (228, IDLE_FACE),
    (262, IDLE_FACE), (265, fx(IDLE_FACE, BLINK)), (268, IDLE_FACE), (300, IDLE_FACE), (303, fx(IDLE_FACE, BLINK)), (306, IDLE_FACE),
    (314, IDLE_FACE),
]

# ------------------------------------------------------------------ camera
def cam(f, pos, tgt, vfov, roll=0.0, cut=False, interp=None):
    d = {'f': f, 'pos': pos, 'tgt': tgt, 'lens': lens_from_vfov(vfov), 'roll': roll}
    if cut:
        d['cut'] = True
    if interp:
        d['interp'] = interp
    return d


CAM_KEYS = [
    cam(1, (0, -5.63, 1.895), (0, 0, 1.164), 45),
    cam(16, (0, -5.197, 1.839), (0, 0, 1.164), 45),
    cam(30, (0, -4.358, 1.730), (0, 0, 1.164), 45),
    cam(46, (0, -4.605, 1.762), (0, 0, 1.164), 45),
    cam(47, (0.11, -1.6, 1.30), (0.11, 0, 1.19), 30, cut=True),
    cam(66, (0.09, -1.5, 1.33), (0.09, 0, 1.23), 30),
    cam(76, (0.06, -1.3, 1.36), (0.06, 0, 1.31), 30),
    cam(84, (0.11, -1.55, 1.34), (0.12, 0, 1.29), 30),
    cam(90, (0.03, -1.92, 1.35), (0.05, 0, 1.20), 30),
    cam(94, (0.075, -1.68, 1.355), (0.075, 0, 1.255), 30),
    cam(98, (0.08, -1.85, 1.325), (0.08, 0, 1.215), 30),
    cam(102, (0.07, -1.85, 1.25), (0.07, 0, 1.14), 30),
    cam(106, (0.05, -3.2, 1.3), (0.05, 0, 1.0), 30),
    cam(108, (0.0, -9.0, 1.6), (0.0, 0, 0.97), 30),
    cam(130, (0.0, -8.9, 1.65), (0.0, 0, 1.0), 30),
    cam(140, (0.0, -5.85, 1.78), (0.0, 0, 1.15), 45),
    cam(200, (0.0, -5.85, 1.78), (0.0, 0, 1.15), 45),
    cam(229, (0.0, -6.22, 1.48), (0.0, 0, 1.15), 45),
    cam(314, (0.0, -6.22, 1.48), (0.0, 0, 1.15), 45),
]
