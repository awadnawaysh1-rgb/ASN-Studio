"""ASN Animation Library V2 - combat-grade IK clips for the 17-bone + 8-IK ASN rigs (Volt / LightningStickman).

V1 (blender_engine/animation_library.py) is kept unchanged; V2 is a separate module with the same 25 clip names.

Space: armature space, X forward (screen right), Z up, camera at -Y. Distances in "Volt units" (rest head height
2.3), scaled by the rig's own head height. Time in 30 fps frames; apply_clip() resamples to any fps (default 60).

Pose fields (see `pose()`):
  hips  (x, dz)        pelvis offset from the key's travel origin `tx`; dz < 0 crouches
  lean  deg            spine lean, + = forward      head  deg   head tilt, + = chin forward/down
  hl/hr (dx, dz)       hand offset from ITS shoulder (interpolated in polar form -> hand paths follow arcs)
  fl/fr (x, z, roll)   foot x from `tx`, height above ground, toe-down roll in degrees
Key fields (see `K()`): t, pose, ease (into this key), tx (travel origin), lock ('L'/'R'/'LR' = foot keeps its
previous ground position -> no sliding), rot (body spin deg about Y; - = backwards), scale (sx, sz squash/stretch,
pivot on the ground), mark ('impact', 'land', 'vanish', 'appear', 'skid', ...).

Principles built into the solver: overlapping action (`lag`: arms trail the body, head trails further), foot locks,
leg/arm reach fitting, ballistic easing for airborne phases, sign-continuous quaternions, one key per frame.
Optional FX (off by default): hit_stop=N frames held at each impact, smear=True (1-frame limb stretch before impact),
impact markers in every result + add_impact_frames() helper for a 1-2 frame anime impact flash.
"""
import math
from mathutils import Matrix, Vector
import bpy

VERSION = '2.0.0'
BASE_FPS = 30
CONTROLS = ('root', 'hips', 'spine', 'head', 'hand_IK.L', 'hand_IK.R', 'foot_IK.L', 'foot_IK.R')
HIPS_SHARE = 0.55   # share of the torso lean taken by the lower torso (hips bone); the rest bends at the chest
LIMBS = {'hand.L': ('upper_arm.L', 'forearm.L'), 'hand.R': ('upper_arm.R', 'forearm.R'),
         'foot.L': ('thigh.L', 'shin.L'), 'foot.R': ('thigh.R', 'shin.R')}
LEG_REACH, ARM_REACH = 0.97, 0.98
STRETCH_CLIPS = {'teleport'}            # clips that key body scale (uniform) and head squash/stretch
POLES = ('knee_pole.L', 'knee_pole.R')   # keyed (location only) so knees keep their bend height in deep drops
POLE_FOLLOW = 0.85                       # fraction of a hip drop the knee poles do NOT follow


# ------------------------------------------------------------------------------------------------ poses
REST = dict(hips=(0.0, 0.0), lean=0.0, head=0.0, hl=(0.47, -1.0), hr=(-0.47, -1.0),
            fl=(0.27, 0.0, 0.0), fr=(-0.27, 0.0, 0.0))


def pose(base=None, **kw):
    d = dict(REST if base is None else base)
    d.update(kw)
    for k in ('fl', 'fr'):
        if len(d[k]) == 2:
            d[k] = (d[k][0], d[k][1], 0.0)
    return d


G = pose(hips=(-0.02, -0.12), lean=6, hl=(0.45, -0.30), hr=(0.28, -0.40), fl=(0.40, 0, 0), fr=(-0.42, 0, 0))
P = {
    'rest': pose(),
    'guard': G,
    'guard_dn': pose(G, hips=(-0.02, -0.21), lean=8, head=2, hl=(0.44, -0.36), hr=(0.27, -0.46)),
    'crouch': pose(G, hips=(-0.02, -0.42), lean=18, head=8, hl=(0.42, -0.42), hr=(0.25, -0.50)),
    # jump / land
    'jump_load': pose(G, hips=(-0.04, -0.48), lean=24, head=10, hl=(-0.30, -0.80), hr=(-0.45, -0.75)),
    'jump_drive': pose(G, hips=(-0.01, -0.30), lean=16, head=4, hl=(0.45, -0.72), hr=(0.30, -0.78), fl=(0.40, 0, 15), fr=(-0.42, 0, 20)),
    'jump_push': pose(G, hips=(0.02, 0.06), lean=4, head=-6, hl=(0.25, 0.85), hr=(0.10, 0.90), fl=(0.40, 0, 40), fr=(-0.42, 0, 45)),
    'jump_rise': pose(G, hips=(0.0, 0.55), lean=0, head=-4, hl=(0.30, 0.70), hr=(0.15, 0.75), fl=(0.38, 0.45, 30), fr=(-0.40, 0.40, 35)),
    'jump_apex': pose(G, hips=(0.0, 0.95), lean=8, head=4, hl=(0.42, -0.12), hr=(0.26, -0.22), fl=(0.32, 1.30, 10), fr=(-0.28, 1.20, 15)),
    'jump_fall': pose(G, hips=(0.0, 0.40), lean=4, hl=(0.52, 0.10), hr=(0.30, 0.05), fl=(0.40, 0.14, 25), fr=(-0.42, 0.12, 25)),
    'land_hit': pose(G, hips=(-0.02, -0.08), lean=8, hl=(0.50, -0.08), hr=(0.30, -0.12)),
    'land_squash': pose(G, hips=(0.0, -0.55), lean=26, head=14, hl=(0.60, -0.70), hr=(0.40, -0.75)),
    'land_air': pose(G, hips=(0.0, 0.65), lean=-4, head=-6, hl=(0.45, 0.45), hr=(-0.30, 0.40), fl=(0.45, 0.60, 25), fr=(-0.40, 0.55, 25)),
    'land_super': pose(G, hips=(0.04, -0.62), lean=34, head=-8, hl=(0.70, -1.0), hr=(-0.35, -0.40)),
    'land_look': pose(G, hips=(0.04, -0.60), lean=30, head=-18, hl=(0.70, -1.0), hr=(-0.30, -0.42)),
    # strikes
    'jab_load': pose(G, hips=(-0.07, -0.16), lean=3, hl=(0.32, -0.28)),
    'jab': pose(G, hips=(0.12, -0.14), lean=13, head=4, hl=(1.04, -0.06), hr=(0.30, -0.36)),
    'jab_ft': pose(G, hips=(0.15, -0.15), lean=15, head=5, hl=(1.07, -0.10), hr=(0.30, -0.36)),
    'cross_load': pose(G, hips=(-0.20, -0.24), lean=-6, head=4, hl=(0.58, -0.22), hr=(-0.22, -0.42), fl=(0.40, 0.08, 0), fr=(-0.42, 0, 10)),
    'cross': pose(G, hips=(-0.02, -0.24), lean=22, head=6, hl=(0.12, -0.42), hr=(1.07, -0.04), fr=(-0.42, 0, 30)),
    'cross_ft': pose(G, hips=(0.03, -0.25), lean=26, head=7, hl=(0.10, -0.45), hr=(1.08, -0.08), fr=(-0.42, 0, 32)),
    'kick_load': pose(G, hips=(-0.32, -0.22), lean=-4, hl=(0.40, -0.20), hr=(0.25, -0.30)),
    'kick_chamber': pose(G, hips=(-0.40, -0.14), lean=-12, head=4, hl=(0.35, -0.25), hr=(-0.10, -0.45), fl=(0.10, 0.75, -10), fr=(-0.42, 0, 10)),
    'kick': pose(G, hips=(-0.30, -0.10), lean=-28, head=8, hl=(0.30, -0.45), hr=(-0.55, -0.55), fl=(0.78, 1.45, 20), fr=(-0.42, 0, 15)),
    'kick_ft': pose(G, hips=(-0.28, -0.10), lean=-31, head=9, hl=(0.28, -0.48), hr=(-0.58, -0.55), fl=(0.84, 1.50, 25), fr=(-0.42, 0, 15)),
    'upper_load': pose(G, hips=(-0.04, -0.45), lean=16, head=10, hl=(0.42, -0.30), hr=(0.15, -0.85)),
    'upper': pose(G, hips=(0.10, 0.04), lean=-10, head=-10, hl=(0.35, -0.45), hr=(0.32, 0.60), fr=(-0.42, 0, 35)),
    'upper_ft': pose(G, hips=(0.12, 0.06), lean=-14, head=-14, hl=(0.35, -0.48), hr=(0.18, 0.78), fr=(-0.42, 0, 38)),
    # defence
    'block': pose(G, hips=(-0.04, -0.26), lean=-4, head=14, hl=(0.36, 0.02), hr=(0.46, -0.06)),
    'block_hit': pose(G, hips=(-0.14, -0.28), lean=-12, head=16, hl=(0.30, 0.04), hr=(0.40, -0.04)),
    'sway': pose(G, hips=(-0.22, -0.28), lean=-34, head=-12, hl=(0.40, -0.20), hr=(0.30, -0.30)),
    'sway_ret': pose(G, hips=(0.02, -0.16), lean=10, head=2),
    'parry_load': pose(G, hl=(0.30, -0.12)),
    'parry': pose(G, hips=(0.05, -0.14), lean=7, hl=(0.78, -0.55)),
    'parry_ft': pose(G, hips=(0.06, -0.15), lean=8, hl=(0.80, -0.68)),
    'riposte': pose(G, hips=(0.04, -0.16), lean=9, hl=(0.55, -0.32), hr=(0.40, -0.30)),
    # reactions
    'hit': pose(G, hips=(-0.16, -0.10), lean=-22, head=-28, hl=(0.55, -0.10), hr=(0.40, -0.05)),
    'hit_max': pose(G, hips=(-0.24, -0.16), lean=-28, head=-32, hl=(0.62, -0.15), hr=(0.45, -0.10), fl=(0.20, 0.10, 0)),
    'stagger': pose(G, hips=(-0.20, -0.22), lean=-6, head=-6, fl=(0.15, 0, 0)),
    'kb_hit': pose(G, hips=(-0.20, -0.12), lean=-35, head=-35, hl=(0.62, 0.05), hr=(0.50, 0.10)),
    'kb_fly': pose(G, hips=(0.0, 0.25), lean=-40, head=-30, hl=(0.70, 0.10), hr=(0.55, 0.20), fl=(0.45, 0.35, 30), fr=(0.20, 0.45, 30)),
    'kb_drop': pose(G, hips=(-0.20, -0.10), lean=-48, head=-24, hl=(0.40, 0.20), hr=(0.20, 0.30), fl=(0.55, 0.18, 20), fr=(0.25, 0.25, 20)),
    'slump': pose(G, hips=(-0.65, -0.68), lean=-54, head=-15, hl=(-0.30, -1.0), hr=(-0.45, -0.95), fl=(0.40, 0, -10), fr=(-0.05, 0, -10)),
    'slump_up': pose(G, hips=(-0.62, -0.58), lean=-48, head=-18, hl=(-0.20, -0.90), hr=(-0.35, -0.85), fl=(0.40, 0, -10), fr=(-0.05, 0, -10)),
    'buckle': pose(G, hips=(0.05, -0.40), lean=22, head=28, hl=(0.30, -0.80), hr=(0.15, -0.85)),
    'kneel': pose(G, hips=(0.0, -0.85), lean=15, head=20, hl=(0.35, -0.85), hr=(0.20, -0.88), fr=(-0.42, 0, 40)),
    'gu_tuck': pose(G, hips=(-0.62, -0.72), lean=-70, head=-10, hl=(-0.55, -0.85), hr=(-0.65, -0.80), fl=(-0.30, 0.75, 0), fr=(-0.38, 0.65, 0)),
    'gu_kip': pose(G, hips=(-0.30, -0.55), lean=30, head=10, hl=(0.50, -0.60), hr=(0.30, -0.70), fl=(-0.05, 0, 0), fr=(-0.55, 0, 0)),
    # movement specials
    'dash_load': pose(G, hips=(-0.18, -0.36), lean=-4, head=6, hl=(0.10, -0.60), hr=(-0.30, -0.60), fr=(-0.42, 0, 20)),
    'dash_launch': pose(G, hips=(0.20, -0.38), lean=50, head=-20, hl=(-0.55, -0.55), hr=(-0.70, -0.45), fl=(0.65, 0.10, 10), fr=(-0.70, 0, 50)),
    'dash_glide': pose(G, hips=(0.10, -0.34), lean=64, head=-30, hl=(-0.75, -0.35), hr=(-0.85, -0.25), fl=(0.45, 0.22, 10), fr=(-0.85, 0.32, 45)),
    'dash_skid': pose(G, hips=(-0.10, -0.40), lean=-10, head=6, hl=(0.50, -0.35), hr=(0.25, -0.45), fl=(0.65, 0, -15), fr=(-0.35, 0, 10)),
    'dash_brake': pose(G, hips=(-0.12, -0.34), lean=-14, head=8, hl=(0.48, -0.30), hr=(0.26, -0.40), fl=(0.65, 0, 0), fr=(-0.35, 0, 0)),
    'ad_air': pose(G, hips=(0.0, 0.80), lean=6, hl=(0.42, -0.12), hr=(0.26, -0.22), fl=(0.30, 1.15, 10), fr=(-0.26, 1.05, 15)),
    'ad_load': pose(G, hips=(-0.08, 0.78), lean=-14, head=6, hl=(0.20, -0.40), hr=(0.05, -0.45), fl=(0.20, 1.35, 0), fr=(-0.15, 1.30, 0)),
    'ad_dash': pose(G, hips=(0.10, 0.75), lean=66, head=-30, hl=(-0.80, -0.20), hr=(-0.90, -0.10), fl=(-0.55, 1.05, 50), fr=(-0.75, 0.95, 50)),
    'tp_charge': pose(G, hips=(-0.02, -0.30), lean=14, head=10, hl=(0.40, -0.48), hr=(0.55, -0.42)),
    'tp_rise': pose(G, hips=(0.0, 0.05), lean=-2, head=-10, hl=(0.05, 1.0), hr=(-0.05, 1.0), fl=(0.40, 0, 45), fr=(-0.42, 0, 45)),
    'tp_land': pose(G, hips=(0.0, -0.36), lean=18, head=12, hl=(0.55, -0.62), hr=(0.30, -0.70)),
    'pu_gather': pose(G, hips=(0.0, -0.38), lean=22, head=24, hl=(0.05, -0.90), hr=(-0.10, -0.92)),
    'pu_shake_a': pose(G, hips=(0.0, -0.41), lean=21, head=23, hl=(0.07, -0.91), hr=(-0.08, -0.93)),
    'pu_shake_b': pose(G, hips=(0.0, -0.36), lean=23, head=25, hl=(0.03, -0.89), hr=(-0.12, -0.91)),
    'pu_release': pose(G, hips=(0.0, -0.20), lean=-12, head=-22, hl=(0.55, -0.75), hr=(-0.65, -0.70)),
    'pu_hold': pose(G, hips=(0.0, -0.18), lean=-10, head=-18, hl=(0.52, -0.78), hr=(-0.62, -0.73)),
    'v_relax': pose(hips=(0.0, -0.02), lean=0, head=0, hl=(0.35, -0.95), hr=(-0.30, -0.95), fl=(0.22, 0, 0), fr=(-0.22, 0, 0)),
    'v_dip': pose(hips=(0.0, -0.14), lean=8, head=10, hl=(0.30, -0.70), hr=(-0.20, -0.85), fl=(0.22, 0, 0), fr=(-0.22, 0, 0)),
    'v_pump': pose(hips=(0.0, 0.0), lean=-4, head=-14, hl=(0.25, 0.95), hr=(-0.15, -0.60), fl=(0.22, 0, 0), fr=(-0.22, 0, 20)),
    'v_pump_ft': pose(hips=(0.0, 0.0), lean=-6, head=-16, hl=(0.20, 1.0), hr=(-0.15, -0.62), fl=(0.22, 0, 0), fr=(-0.22, 0, 20)),
    'v_breath': pose(hips=(0.0, -0.03), lean=-3, head=-12, hl=(0.24, 0.94), hr=(-0.15, -0.63), fl=(0.22, 0, 0), fr=(-0.22, 0, 20)),
    'bf_load': pose(G, hips=(-0.04, -0.45), lean=22, head=10, hl=(-0.40, -0.80), hr=(-0.55, -0.75)),
    'bf_drive': pose(G, hips=(-0.03, -0.30), lean=12, head=0, hl=(0.42, -0.70), hr=(0.28, -0.75), fl=(0.40, 0, 15), fr=(-0.42, 0, 20)),
    'bf_push': pose(G, hips=(-0.02, 0.06), lean=-6, head=-20, hl=(-0.05, 0.95), hr=(-0.15, 0.92), fl=(0.40, 0, 45), fr=(-0.42, 0, 45)),
    'bf_rise': pose(G, hips=(0.0, 0.55), lean=-4, head=-16, hl=(0.10, 0.80), hr=(0.0, 0.80), fl=(0.38, 0.45, 35), fr=(-0.40, 0.42, 35)),
    'bf_tuck': pose(G, hips=(0.0, 0.95), lean=10, head=6, hl=(0.40, -0.45), hr=(0.30, -0.50), fl=(0.25, 1.65, 10), fr=(0.10, 1.55, 10)),
    'bf_tuck2': pose(G, hips=(0.0, 1.0), lean=12, head=6, hl=(0.42, -0.45), hr=(0.32, -0.50), fl=(0.25, 1.70, 10), fr=(0.10, 1.60, 10)),
    'bf_open': pose(G, hips=(0.0, 0.55), lean=2, head=-4, hl=(0.40, 0.30), hr=(-0.40, 0.35), fl=(0.40, 0.55, 20), fr=(-0.40, 0.50, 20)),
    'fk_tuck': pose(G, hips=(0.0, 0.75), lean=-8, head=4, hl=(0.42, 0.05), hr=(0.30, 0.15), fl=(0.25, 1.15, 0), fr=(-0.15, 1.05, 0)),
    'fk_kick': pose(G, hips=(0.0, 0.85), lean=-28, head=8, hl=(0.30, -0.40), hr=(-0.55, -0.40), fl=(0.92, 1.30, 25), fr=(-0.20, 1.25, 0)),
    'fk_kick_ft': pose(G, hips=(0.0, 0.83), lean=-30, head=9, hl=(0.28, -0.42), hr=(-0.58, -0.40), fl=(0.96, 1.28, 28), fr=(-0.20, 1.22, 0)),
}


# ------------------------------------------------------------------------------------------------ keys / clips
def K(t, p, ease='smooth', tx=None, lock='', rot=None, scale=None, mark=None, **ovr):
    d = dict(P[p] if isinstance(p, str) else p)
    d.update(ovr)
    for k in ('fl', 'fr'):
        if len(d[k]) == 2:
            d[k] = (d[k][0], d[k][1], 0.0)
    return dict(t=float(t), pose=d, name=p if isinstance(p, str) else 'custom', ease=ease, tx=tx, lock=lock,
                rot=rot, scale=scale, mark=mark)


def _gait(T, step, hip, lean, head, arm_f, arm_b, arm_mid, swing, flight):
    """Two-step locomotion cycle with root motion; planted feet are fixed in clip space (no slide)."""
    keys, h = [], T / 2.0
    for n, (lead, trail) in enumerate((('fl', 'fr'), ('fr', 'fl'))):
        t0, tx0 = n * h, n * step
        a_lead = 'hr' if lead == 'fl' else 'hl'   # opposite arm swings forward
        a_trail = 'hl' if lead == 'fl' else 'hr'
        plant, prev = tx0 + step / 2, tx0 - step / 2
        phases = (
            (0.0, hip[0], {lead: (plant, 0, -10), trail: (prev, swing['c'][0], swing['c'][1])}, arm_f, arm_b),
            (0.25, hip[1], {lead: (plant, 0, 0), trail: (prev + swing['d'][0], swing['d'][1], swing['d'][2])}, arm_f, arm_b),
            (0.5, hip[2], {lead: (plant, 0, 0) if not flight else (plant, 0, 15),
                           trail: (tx0 + step / 2 + swing['p'][0], swing['p'][1], swing['p'][2])}, arm_mid, arm_mid),
            (0.75, hip[3], {lead: (plant, 0, 25) if not flight else (plant, 0.14, 45),
                            trail: (tx0 + step * 1.5 + swing['u'][0], swing['u'][1], swing['u'][2])}, arm_b, arm_f),
        )
        for frac, dz, feet, af, ab in phases:
            tx = tx0 + frac * step
            ovr = dict(hips=(0.0, dz), lean=lean, head=head, **{a_lead: af, a_trail: ab})
            for side, (x, z, roll) in feet.items():
                ovr[side] = (x - tx, z, roll)
            keys.append(K(t0 + frac * h, 'guard', tx=tx, mark='contact' if frac == 0.0 else None, **ovr))
    first = keys[0]
    last = K(T, first['pose'], tx=2 * step, mark='contact')
    keys.append(last)
    return keys


def _gait_clip(**kw):
    return dict(keys=_gait(**kw), lag=(1.5, 2.0), cyclic=True)


CLIPS = {
    'idle': dict(cyclic=True, lag=(2.0, 3.0), keys=[
        K(0, 'guard'), K(10, 'guard_dn', lock='LR'), K(20, 'guard', lock='LR'), K(30, 'guard_dn', lock='LR'),
        K(40, 'guard', lock='LR')]),
    'walk': _gait_clip(T=32, step=0.85, hip=(-0.06, -0.13, 0.0, -0.03), lean=5, head=0,
                       arm_f=(0.32, -0.95), arm_b=(-0.38, -0.92), arm_mid=(0.0, -1.02),
                       swing=dict(c=(0, 25), d=(0.0, 0.12, 40), p=(0.0, 0.18, 10), u=(-0.10, 0.06, -10)), flight=False),
    'run': _gait_clip(T=20, step=1.25, hip=(-0.10, -0.24, -0.06, 0.04), lean=13, head=-4,
                      arm_f=(0.40, -0.40), arm_b=(-0.32, -0.68), arm_mid=(0.05, -0.62),
                      swing=dict(c=(0.15, 30), d=(0.10, 0.38, 50), p=(0.12, 0.55, 20), u=(-0.05, 0.20, -5)), flight=True),
    'sprint': _gait_clip(T=14, step=1.6, hip=(-0.12, -0.26, -0.06, 0.04), lean=26, head=-12,
                         arm_f=(0.55, -0.25), arm_b=(-0.50, -0.55), arm_mid=(0.05, -0.55),
                         swing=dict(c=(0.25, 35), d=(0.15, 0.50, 55), p=(0.18, 0.70, 25), u=(-0.05, 0.22, -5)), flight=True),
    'jump': dict(lag=(1.5, 2.0), keys=[
        K(0, 'guard'), K(6, 'jump_load', lock='LR'), K(8, 'jump_drive', lock='LR'),
        K(10.5, 'jump_push', 'smooth', lock='LR', mark='takeoff'), K(13, 'jump_rise', 'out'),
        K(18, 'jump_apex', 'out'), K(25, 'jump_fall', 'in'), K(27, 'land_hit', 'in', mark='land'),
        K(30, 'land_squash', 'out', lock='LR'), K(39, 'guard', lock='LR')]),
    'land': dict(lag=(1.5, 2.5), keys=[
        K(0, 'land_air'), K(4, 'land_hit', 'in', mark='land'), K(8, 'land_super', 'out', lock='LR'),
        K(14, 'land_look', lock='LR'), K(20, 'crouch', lock='LR'), K(28, 'guard', lock='LR')]),
    'punch': dict(lag=(1.0, 2.0), keys=[
        K(0, 'guard'), K(3, 'jab_load', lock='LR'), K(5, 'jab', 'snap', lock='LR', mark='impact'),
        K(7, 'jab_ft', 'out', lock='LR'), K(10, 'guard', 'whip', lock='LR'), K(16, 'guard', lock='LR')]),
    'heavy_punch': dict(lag=(1.5, 2.5), keys=[
        K(0, 'guard'), K(6, 'cross_load', lock='LR'), K(8, 'cross_load', lock='LR', hips=(-0.22, -0.26)),
        K(9.5, 'cross_load', 'whip', lock='R', hips=(-0.08, -0.26), lean=6, fl=(0.52, 0.07, 0)),
        K(11, 'cross', 'snap', tx=0.35, lock='R', mark='impact'), K(14, 'cross_ft', 'out', lock='LR'),
        K(18, 'guard', 'whip', lock='LR', hips=(-0.08, -0.18), lean=10),
        K(23, 'guard', lock='L', fr=(-0.60, 0.08, 10)), K(30, 'guard', lock='L')]),
    'kick': dict(lag=(1.5, 2.0), lag_foot=1.0, keys=[
        K(0, 'guard'), K(5, 'kick_load', lock='LR'), K(8, 'kick_chamber', lock='R'),
        K(11, 'kick', 'snap', lock='R', mark='impact'), K(14, 'kick_ft', 'out', lock='R'),
        K(17, 'kick_chamber', 'whip', lock='R'), K(22, 'kick_load', lock='R'), K(28, 'guard', lock='LR')]),
    'uppercut': dict(lag=(1.5, 2.5), keys=[
        K(0, 'guard'), K(6, 'upper_load', lock='LR'), K(9, 'upper', 'snap', lock='LR', mark='impact'),
        K(12, 'upper_ft', 'out', lock='LR'), K(16, 'crouch', 'smooth', lock='LR', hips=(0.0, -0.22)),
        K(26, 'guard', lock='LR')]),
    'combo': dict(lag=(1.0, 2.0), lag_foot=1.0, keys=[
        K(0, 'guard'), K(3, 'jab_load', lock='LR'), K(5, 'jab', 'snap', lock='LR', mark='impact'),
        K(7, 'jab_ft', 'out', lock='LR'), K(10, 'cross_load', 'whip', lock='LR'),
        K(11.5, 'cross_load', 'whip', lock='R', hips=(-0.08, -0.26), lean=6, fl=(0.50, 0.07, 0)),
        K(13, 'cross', 'snap', tx=0.30, lock='R', mark='impact'), K(15, 'cross_ft', 'out', lock='LR'),
        K(16, 'guard', lock='L', fr=(-0.72, 0.09, 10), hips=(-0.02, -0.18)),           # rear foot lifts in place,
        K(17, 'guard', lock='L', fr=(0.0, 0.12, 10), hips=(0.05, -0.18)),             # then steps up past
        K(19, 'kick_load', tx=0.90, lock='L'),                                          # ... the lunge (+0.6)
        K(22, 'kick_chamber', lock='R'), K(25, 'kick', 'snap', lock='R', mark='impact'),
        K(27, 'kick_ft', 'out', lock='R'), K(30, 'kick_chamber', 'whip', lock='R'), K(35, 'kick_load', lock='R'),
        K(37, 'guard', lock='LR'), K(44, 'guard', lock='LR')]),
    'air_attack': dict(lag=(1.5, 2.0), lag_foot=1.0, keys=[
        K(0, 'guard'), K(5, 'jump_load', lock='LR'), K(7, 'jump_drive', lock='LR'),
        K(9.5, 'jump_push', 'smooth', tx=0.10, lock='LR', mark='takeoff'), K(12.5, 'fk_tuck', 'out', tx=0.45), K(15, 'fk_kick', 'snap', tx=0.80, mark='impact'),
        K(18, 'fk_kick_ft', 'linear', tx=0.92), K(21, 'fk_tuck', 'whip', tx=1.0, hips=(0.0, 0.55)),
        K(26, 'land_hit', 'in', tx=1.05, mark='land'), K(29, 'land_squash', 'out', lock='LR'), K(36, 'guard', lock='LR')]),
    'air_dash': dict(lag=(1.5, 2.0), keys=[
        K(0, 'ad_air'), K(3, 'ad_load', mark='dash'), K(6, 'ad_dash', 'whip', tx=1.5),
        K(10, 'ad_dash', 'out', tx=1.95, lean=40, hips=(0.0, 0.62)), K(14, 'jump_fall', 'in', tx=2.05),
        K(16, 'land_hit', 'in', tx=2.10, mark='land'), K(18, 'land_squash', 'out', lock='LR'), K(25, 'guard', lock='LR')]),
    'block': dict(lag=(1.0, 2.0), keys=[
        K(0, 'guard'), K(3, 'block', 'whip', lock='LR'), K(5, 'block_hit', 'whip', lock='LR', mark='impact'),
        K(8, 'block', 'out', lock='LR'), K(14, 'block', lock='LR', head=12), K(20, 'guard', lock='LR')]),
    'dodge': dict(lag=(1.5, 3.0), keys=[
        K(0, 'guard'), K(3, 'sway', 'whip', lock='LR'), K(9, 'sway', lock='LR', lean=-36, head=-14),
        K(13, 'sway_ret', lock='LR'), K(18, 'guard', lock='LR')]),
    'parry': dict(lag=(1.0, 2.0), keys=[
        K(0, 'guard'), K(2, 'parry_load', lock='LR'), K(4, 'parry', 'snap', lock='LR', mark='impact'),
        K(6, 'parry_ft', 'out', lock='LR'), K(9, 'riposte', lock='LR'), K(16, 'guard', lock='LR')]),
    'hit_reaction': dict(lag=(2.0, 1.0), keys=[
        K(0, 'guard', mark='impact'), K(2, 'hit', 'whip', lock='LR'), K(5, 'hit_max', 'out', lock='R'),
        K(9, 'stagger', lock='R'), K(14, 'guard', lock='L', tx=-0.25, lean=4, fr=(-0.25, 0.08, 10)),
        K(20, 'guard', lock='L')]),
    'knockback': dict(lag=(2.0, 1.5), keys=[
        K(0, 'guard', mark='impact'), K(2, 'kb_hit', 'whip', lock='LR'), K(4, 'kb_fly', 'out', tx=-0.55),
        K(9, 'kb_drop', 'in', tx=-1.15), K(12, 'slump', 'in', tx=-1.40, mark='land'),
        K(15, 'slump_up', 'out', tx=-1.55, mark='skid'), K(19, 'slump', 'in', tx=-1.60, lock='LR'),
        K(30, 'slump', lock='LR', head=-10)]),
    'fall': dict(lag=(2.0, 2.0), keys=[
        K(0, 'guard'), K(4, 'buckle', 'whip', lock='LR', mark='impact'), K(10, 'kneel', 'in', lock='LR'),
        K(17, 'slump', 'in', lock='LR', mark='land'), K(21, 'slump_up', 'out', lock='LR'),
        K(25, 'slump', 'in', lock='LR'), K(32, 'slump', lock='LR', head=-10)]),
    'get_up': dict(lag=(1.5, 2.0), keys=[
        K(0, 'slump'), K(6, 'gu_tuck', 'smooth'), K(10, 'gu_kip', 'whip', mark='land'),
        K(16, 'crouch', 'out', tx=-0.45, lock='L', fr=(-0.75, 0.08, 10)), K(22, 'crouch', lock='L', tx=-0.45),
        K(30, 'guard', tx=-0.45, lock='LR')]),
    'dash': dict(lag=(1.5, 2.0), keys=[
        K(0, 'guard'), K(5, 'dash_load', lock='LR'), K(7, 'dash_launch', 'smooth', tx=0.25, lock='R', mark='dash'),
        K(10, 'dash_glide', 'whip', tx=1.55), K(14, 'dash_glide', 'out', tx=2.15),
        K(16, 'dash_skid', 'out', tx=2.35, mark='skid'), K(19, 'dash_brake', 'out', tx=2.45, lock='LR'),
        K(26, 'guard', tx=2.45, lock='R', fl=(0.40, 0.06, 0)), K(30, 'guard', tx=2.45, lock='LR')]),
    'teleport': dict(lag=(1.0, 1.5), keys=[
        # scale = (uniform body scale, head stretch): squash -> stretch tall -> shrink to a point -> reappear
        K(0, 'guard', scale=(1, 1)), K(4, 'tp_charge', lock='LR'),
        K(6, 'tp_charge', 'out', lock='LR', hips=(-0.02, -0.40), scale=(1.0, 0.80)),
        K(7.5, 'tp_rise', 'whip', lock='LR', scale=(1.0, 1.45), mark='vanish'),
        K(8.5, 'tp_rise', 'in', lock='LR', scale=(0.25, 1.7)),
        K(9, 'tp_rise', 'linear', lock='LR', scale=(0.0, 1.7)),
        K(9.5, 'tp_rise', 'hold', tx=2.2, scale=(0.0, 1.7)),
        K(10, 'tp_rise', 'linear', tx=2.2, lock='LR', scale=(0.30, 1.6), mark='appear'),
        K(11, 'tp_land', 'out', lock='LR', scale=(1.10, 0.82)), K(13, 'tp_land', lock='LR', scale=(0.97, 1.06)),
        K(15, 'tp_land', lock='LR', scale=(1, 1)), K(24, 'guard', lock='LR')]),
    'power_up': dict(lag=(2.0, 3.0), keys=[
        K(0, 'guard'), K(10, 'pu_gather', lock='LR'), K(20, 'pu_shake_a', lock='LR'),
        *[K(20 + 2 * i, 'pu_shake_b' if i % 2 else 'pu_shake_a', 'linear', lock='LR') for i in range(1, 11)],
        K(44, 'pu_release', 'whip', lock='LR', mark='impact'), K(52, 'pu_hold', 'out', lock='LR'),
        K(62, 'guard', lock='LR')]),
    'victory': dict(lag=(2.0, 3.0), keys=[
        K(0, 'guard'), K(5, 'guard', lock='R', fl=(0.30, 0.10, 0), lean=2), K(9, 'v_relax', lock='R', fr=(-0.42, 0, 0)),
        K(12, 'v_relax', lock='L', fr=(-0.30, 0.08, 0)), K(16, 'v_relax', lock='L'), K(20, 'v_dip', lock='LR'),
        K(24, 'v_pump', 'whip', lock='LR', mark='impact'), K(27, 'v_pump_ft', 'out', lock='LR'),
        K(38, 'v_breath', lock='LR'), K(50, 'v_pump_ft', lock='LR')]),
    'backflip': dict(lag=(1.5, 1.5), keys=[
        K(0, 'guard', rot=0), K(6, 'bf_load', lock='LR'), K(7.5, 'bf_drive', lock='LR'),
        K(10, 'bf_push', 'smooth', tx=-0.05, lock='LR', mark='takeoff'), K(12, 'bf_rise', 'out', tx=-0.20, rot=-35), K(14, 'bf_tuck', 'linear', tx=-0.45, rot=-125),
        K(18, 'bf_tuck2', 'linear', tx=-0.65, rot=-235), K(22, 'bf_open', 'linear', tx=-0.85, rot=-320),
        K(25, 'land_hit', 'in', tx=-1.0, rot=-360, mark='land'), K(28, 'land_squash', 'out', lock='LR'),
        K(36, 'guard', lock='LR')]),
}
# Utility moves for choreography (not part of the 25): a short guard shuffle forward / back.
UTILITY = {
    # every step lifts the foot in place first, then moves it (no toe drag)
    'step_fwd': dict(lag=(1.5, 2.0), keys=[
        K(0, 'guard'), K(2, 'guard', lock='R', fl=(0.40, 0.08, 0)), K(4, 'guard', lock='R', fl=(0.62, 0.09, 0), hips=(0.05, -0.15)),
        K(6, 'guard', tx=0.40, lock='R', hips=(0.0, -0.14)), K(8, 'guard', lock='L', fr=(-0.82, 0.08, 10)),
        K(10, 'guard', lock='L', fr=(-0.55, 0.09, 10)), K(12, 'guard', lock='L'), K(16, 'guard', lock='LR')]),
    'step_back': dict(lag=(1.5, 2.0), keys=[
        K(0, 'guard'), K(2, 'guard', lock='L', fr=(-0.42, 0.08, 10)), K(4, 'guard', lock='L', fr=(-0.66, 0.09, 10), hips=(-0.08, -0.15)),
        K(6, 'guard', tx=-0.40, lock='L', hips=(-0.04, -0.14)), K(8, 'guard', lock='R', fl=(0.80, 0.08, 0)),
        K(10, 'guard', lock='R', fl=(0.56, 0.09, 0)), K(12, 'guard', lock='R'), K(16, 'guard', lock='LR')]),
}
CLIP_NAMES = tuple(CLIPS)          # the 25 library moves
CLIPS.update(UTILITY)
# Root motion baked into each clip (clip-space X of the pelvis at the last key); in_place=True removes it.
TRAVEL = {}
for _n, _c in CLIPS.items():
    _tx = 0.0
    for _k in _c['keys']:
        _tx = _k['tx'] if _k['tx'] is not None else _tx
    TRAVEL[_n] = _tx


# ------------------------------------------------------------------------------------------------ solver
_CH = ('hx', 'hz', 'lean', 'head', 'hlA', 'hlR', 'hrA', 'hrR', 'flx', 'flz', 'flr', 'frx', 'frz', 'frr', 'rot', 'sx', 'sz')
_X = (0, 8, 11)                 # channels in clip-space X (shifted by travel for cyclic padding / in-place)
_FEET = (8, 9, 10, 11, 12, 13)


def _ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)
_HANDS = (4, 5, 6, 7)
_HEAD = (3,)


def _swing(a0, a1):
    """Unwrap hand angle a1 next to a0. Shortest arc, unless it sweeps through the anatomically awkward
    'behind and above the shoulder' sector (100..180 deg); then the other way round is used."""
    d = math.remainder(a1 - a0, math.tau)

    def awkward(delta):
        steps = 24
        for i in range(1, steps):
            a = math.degrees(a0 + delta * i / steps) % 360.0
            if 100.0 < a < 180.0:
                return True
        return False
    alt = d - math.copysign(math.tau, d)
    if abs(d) > math.radians(90) and awkward(d) and not awkward(alt):
        d = alt
    return a0 + d


def _resolve(clip):
    """Key list -> (times, channel rows, eases, marks). Foot locks and travel resolved in clip space."""
    rows, times, eases, marks = [], [], [], []
    tx, rot, sc, prev = 0.0, 0.0, (1.0, 1.0), None
    for k in clip['keys']:
        p = k['pose']
        tx = k['tx'] if k['tx'] is not None else tx
        rot = k['rot'] if k['rot'] is not None else rot
        sc = k['scale'] if k['scale'] is not None else sc
        hl = (math.atan2(p['hl'][1], p['hl'][0]), math.hypot(*p['hl']))
        hr = (math.atan2(p['hr'][1], p['hr'][0]), math.hypot(*p['hr']))
        fl = [tx + p['fl'][0], p['fl'][1], p['fl'][2]]
        fr = [tx + p['fr'][0], p['fr'][1], p['fr'][2]]
        if prev is not None:
            if 'L' in k['lock']:
                fl[0], fl[1] = prev[8], 0.0
            if 'R' in k['lock']:
                fr[0], fr[1] = prev[11], 0.0
            hl = (_swing(prev[4], hl[0]), hl[1])
            hr = (_swing(prev[6], hr[0]), hr[1])
        row = [tx + p['hips'][0], p['hips'][1], p['lean'], p['head'], hl[0], hl[1], hr[0], hr[1],
               fl[0], fl[1], fl[2], fr[0], fr[1], fr[2], rot, sc[0], sc[1]]
        rows.append(row); times.append(k['t']); eases.append(k['ease']); marks.append(k['mark'])
        prev = row
    if clip.get('cyclic'):
        T, trav = times[-1] - times[0], rows[-1][0] - rows[0][0]
        pre = list(rows[-2]); post = list(rows[1])
        for i in _X:
            pre[i] -= trav; post[i] += trav
        rows = [pre] + rows + [post]
        times = [times[-2] - T] + times + [times[1] + T]
        eases = ['smooth'] + eases + [eases[1]]
        marks = [None] + marks + [None]
    return times, rows, eases, marks


def _tangents(times, ys):
    n = len(ys)
    h = [times[i + 1] - times[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] if h[i] else 0.0 for i in range(n - 1)]
    m = [0.0] * n
    for i in range(1, n - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    return m


_EASE = {
    'linear': lambda u: u,
    'in': lambda u: u * u,                       # accelerate (falling)
    'out': lambda u: 1 - (1 - u) ** 2,           # decelerate (rising / settling)
    'snap': lambda u: u ** 3,                    # wide spacing into the impact
    'whip': lambda u: 1 - (1 - u) ** 3,          # explosive start
    'hold': lambda u: 1.0 if u >= 1.0 else 0.0,
}


class _Curve:
    def __init__(self, clip):
        self.t, self.rows, self.ease, self.marks = _resolve(clip)
        cols = list(zip(*self.rows))
        self.m = [_tangents(self.t, list(c)) for c in cols]

    def __call__(self, t, channels):
        ts = self.t
        t = min(max(t, ts[0]), ts[-1])
        i = max(j for j in range(len(ts) - 1) if ts[j] <= t) if t < ts[-1] else len(ts) - 2
        h = ts[i + 1] - ts[i]
        u = (t - ts[i]) / h if h else 1.0
        e = self.ease[i + 1]
        out = {}
        for c in channels:
            y0, y1 = self.rows[i][c], self.rows[i + 1][c]
            if e == 'smooth':
                m0, m1 = self.m[c][i], self.m[c][i + 1]
                out[c] = ((2 * u ** 3 - 3 * u ** 2 + 1) * y0 + (u ** 3 - 2 * u ** 2 + u) * h * m0
                          + (-2 * u ** 3 + 3 * u ** 2) * y1 + (u ** 3 - u ** 2) * h * m1)
            else:
                out[c] = y0 + (y1 - y0) * _EASE[e](u)
        return out


def validate_rig(arm):
    need = CONTROLS + POLES + tuple(b for pair in LIMBS.values() for b in pair)
    missing = [n for n in need if n not in arm.pose.bones]
    if missing:
        raise ValueError(f'{arm.name}: missing bones {missing}')


def clip_info(name):
    """Static facts about a clip: duration (30 fps frames), impact/other marks, travel."""
    c = _Curve(CLIPS[name])
    lo = 1 if CLIPS[name].get('cyclic') else 0
    hi = len(c.t) - 1 if CLIPS[name].get('cyclic') else len(c.t)
    marks = [(c.t[i], c.marks[i]) for i in range(lo, hi) if c.marks[i]]
    return {'duration': CLIPS[name]['keys'][-1]['t'], 'marks': marks, 'travel': TRAVEL[name],
            'cyclic': bool(CLIPS[name].get('cyclic')), 'lag': CLIPS[name].get('lag', (0, 0))}


def _channelbag_fcurves(arm):
    act = arm.animation_data.action if arm.animation_data else None
    if act is None:
        return []
    if getattr(act, 'layers', None):
        return [fc for ly in act.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]
    return list(getattr(act, 'fcurves', []))


def _previous_quats(arm, frame):
    out = {}
    for fc in _channelbag_fcurves(arm):
        if fc.data_path.endswith('.rotation_quaternion') and fc.keyframe_points and fc.keyframe_points[0].co.x < frame:
            out.setdefault(fc.data_path.split('"')[1], [1.0, 0.0, 0.0, 0.0])[fc.array_index] = fc.evaluate(frame)
    return {k: Vector(v) for k, v in out.items()}

class _Clip:
    """Time-resampled channel sampler for one clip (no rig access)."""

    def __init__(self, name, fps=60, speed=1.0, in_place=False, hit_stop=0, smear=False, smear_amount=0.45,
                 start_at=0.0, end_at=None):
        if speed <= 0 or fps <= 0:
            raise ValueError('speed and fps must be positive')
        if name not in CLIPS:
            raise KeyError(f'unknown clip {name!r}; available: {sorted(CLIPS)}')
        self.name, self.fps, self.speed, self.in_place, self.hit_stop = name, fps, speed, in_place, hit_stop
        clip = CLIPS[name]
        self.cur = cur = _Curve(clip)
        self.info = info = clip_info(name)
        self.full_T = info['duration']
        self.t0 = float(start_at or 0.0)                       # optional sub-range of the clip (30 fps frames)
        self.t1 = float(end_at) if end_at is not None else self.full_T
        self.T = T = self.t1 - self.t0
        self.travel = 0.0 if in_place else TRAVEL[name]
        self.lag_h, self.lag_head = clip.get('lag', (0.0, 0.0))
        self.lag_foot = clip.get('lag_foot', 0.0)
        impacts_out = [t + self.lag_h - self.t0 for t, m in info['marks']
                       if m == 'impact' and self.t0 <= t + self.lag_h <= self.t1]  # limb arrives `lag` after body
        self.holds = sorted(impacts_out) if hit_stop else []
        self.T_out = T + hit_stop * len(self.holds)
        self.step = BASE_FPS / fps * speed
        self.n = int(math.ceil(self.T_out / self.step - 1e-6))
        self.body_ch = [i for i in range(len(_CH)) if i not in _HANDS and i not in _HEAD
                        and (not self.lag_foot or i not in _FEET)]
        self.smear_frames = {}
        if smear:   # output frames just before each impact; limb = largest end-effector travel
            for e in impacts_out:
                a = cur(e + self.t0 - 1.5 - self.lag_h, range(len(_CH)))
                b = cur(e + self.t0 - self.lag_h, range(len(_CH)))
                d = {'hand.L': abs(b[5] - a[5]) + abs(b[4] - a[4]), 'hand.R': abs(b[7] - a[7]) + abs(b[6] - a[6]),
                     'foot.L': abs(b[8] - a[8]) + abs(b[9] - a[9]), 'foot.R': abs(b[11] - a[11]) + abs(b[12] - a[12])}
                limb = max(d, key=d.get)
                fe = self.out_of(e)
                for kk in range(self.n + 1):
                    t_out = kk * self.step
                    if fe - 1.6 <= t_out < fe - 0.05:
                        self.smear_frames[kk] = (limb, 1.0 + smear_amount * (1.0 - (fe - t_out) / 1.6) ** 0.5)

    def t_in_of(self, t_out):
        acc = 0.0
        for e in self.holds:
            if t_out < e + acc:
                break
            if t_out <= e + acc + self.hit_stop:
                return e
            acc += self.hit_stop
        return t_out - acc

    def out_of(self, t_in):
        return t_in + self.hit_stop * sum(1 for e in self.holds if e < t_in)

    def v(self, kk):
        """Channel vector (Volt units, clip space) at output frame index kk."""
        tc = self.t_in_of(min(kk * self.step, self.T_out)) + self.t0
        cur = self.cur
        v = cur(tc, self.body_ch)
        v.update(cur(tc - self.lag_h, _HANDS))
        v.update(cur(tc - self.lag_head, _HEAD))
        if self.lag_foot:   # kicks: the striking foot trails the hip thrust (planted feet are constant)
            v.update(cur(tc - self.lag_foot, _FEET))
        if self.in_place:
            line = TRAVEL[self.name] * tc / self.full_T if self.full_T else 0.0
            for i in _X:
                v[i] -= line
        return [v[i] for i in range(len(_CH))]

    def marks(self, start):
        to_frame = lambda t_in: start + self.out_of(t_in) / self.step
        out = []
        for t, m in self.info['marks']:
            tt = t + (self.lag_h if m == 'impact' else 0.0)
            if self.t0 <= tt <= self.t1:
                out.append((round(to_frame(tt - self.t0), 2), m))
        return out


class _Rig:
    """Rest data of one ASN rig + the pose writer (channel vector -> keyed pose bones)."""

    def __init__(self, arm, start=1, knees_forward=False):
        validate_rig(arm)
        self.arm, self.knees_forward = arm, knees_forward
        bones, pb = arm.data.bones, arm.pose.bones
        self.rest = {k: bones[k].matrix_local.copy() for k in CONTROLS}
        self.unit = bones['head'].head_local.z / 2.3
        self.leg_reach = LEG_REACH * min(bones['thigh' + s].length + bones['shin' + s].length for s in ('.L', '.R'))
        self.arm_reach = ARM_REACH * min(bones['upper_arm' + s].length + bones['forearm' + s].length for s in ('.L', '.R'))
        self.spine_h, self.head_h, self.hips_h = (bones[k].head_local.copy() for k in ('spine', 'head', 'hips'))
        self.shoulder0 = {s: bones['upper_arm' + s].head_local.copy() for s in ('.L', '.R')}
        self.arm_dir0 = {s: (self.rest['hand_IK' + s].translation - self.shoulder0[s]).normalized() for s in ('.L', '.R')}
        self.foot_z0 = self.rest['foot_IK.L'].translation.z
        self.thigh_h = {s: bones['thigh' + s].head_local.copy() for s in ('.L', '.R')}
        self.pole_rest = {k: bones[k].matrix_local.copy() for k in POLES}
        self.foot_vec = {s: bones['foot' + s].tail_local - bones['foot' + s].head_local for s in ('.L', '.R')}
        self.hand_len = max(bones['hand' + s].length for s in ('.L', '.R'))
        for k in CONTROLS + POLES:
            pb[k].rotation_mode = 'QUATERNION'
        self.last_q = _previous_quats(arm, start)
        self.notes = []

    def write(self, v, f, offset=0.0, stretch=False, smear=None, key_smear=False):
        arm, pb, unit, rest = self.arm, self.arm.pose.bones, self.unit, self.rest
        update = bpy.context.view_layer.update
        foot_z0, leg_reach = self.foot_z0, self.leg_reach
        root_t = Vector((v[0] * unit + offset, 0.0, v[1] * unit))
        feet = {'.L': [Vector((v[8] * unit + offset, 0.0, foot_z0 + max(v[9], 0.0) * unit)), v[10]],
                '.R': [Vector((v[11] * unit + offset, 0.0, foot_z0 + max(v[12], 0.0) * unit)), v[13]]}
        # reach fit: grounded feet lower the hips, airborne feet are pulled toward the hip. Hip joints are taken
        # after the pelvis lean (they hang off the hips bone; on some rigs they are offset from its pivot).
        q_h3 = Matrix.Rotation(math.radians(v[2] * HIPS_SHARE), 3, 'Y')
        hip_off = {s: q_h3 @ (self.thigh_h[s] - self.hips_h) for s in ('.L', '.R')}
        for s in ('.L', '.R'):
            hip = self.hips_h + hip_off[s] + root_t
            foot = feet[s][0]
            if foot.z - foot_z0 > 0.01:
                dv = foot - hip
                if dv.length > leg_reach:
                    feet[s][0] = hip + dv.normalized() * leg_reach
                continue
            dx = foot.x - hip.x
            if abs(dx) > 0.98 * leg_reach:
                foot.x = hip.x + math.copysign(0.98 * leg_reach, dx)
                self.notes.append(f'f{f}: foot{s} pulled in')
                dx = foot.x - hip.x
            max_v = math.sqrt(leg_reach ** 2 - dx ** 2)
            if hip.z - foot.z > max_v:
                root_t.z -= hip.z - foot.z - max_v
        # toe-down roll pivots on the ball of a planted foot (heel lifts), fading out over the first 8 cm of lift
        for s in ('.L', '.R'):
            fv = self.foot_vec[s]
            rolled = Matrix.Rotation(math.radians((1.0 if s == '.L' else -1.0) * feet[s][1]), 3, 'Y') @ fv
            lift = feet[s][0].z - foot_z0
            if lift < 0.08 * unit and rolled.z < fv.z:
                w = 1.0 - lift / (0.08 * unit)
                feet[s][0] = feet[s][0].lerp(feet[s][0] + fv - rolled, w)

        hips_h, spine_h, head_h = self.hips_h, self.spine_h, self.head_h
        pivot = hips_h + root_t + Vector((0, 0, 0.2 * unit))
        s_body = max(v[15], 1e-3)          # uniform body scale (vanish/appear): uniform, so IK limbs never shear
        # scale pivot: on the ground at full size / pop (feet stay on the floor), rising to the pelvis as the
        # body shrinks to a point (vanish into the body centre)
        sp = Vector((pivot.x, 0.0, pivot.z * min(max(1.0 - s_body, 0.0), 1.0)))
        B = (Matrix.Translation(sp) @ Matrix.Diagonal((s_body, s_body, s_body, 1.0)) @ Matrix.Translation(-sp)
             @ Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(v[14]), 4, 'Y') @ Matrix.Translation(-pivot))
        for k in ('root', 'hips', 'spine', 'head'):
            pb[k].matrix_basis = Matrix.Identity(4)
        for limb in LIMBS.values():
            for bn in limb:
                pb[bn].scale = (1.0, 1.0, 1.0)
        update()
        pb['root'].matrix = B @ Matrix.Translation(root_t) @ rest['root']
        update()
        # knee poles are children of root: keep them near knee height when the hips drop (else knees dive)
        for k in POLES:
            pr = self.pole_rest[k]
            flip = Vector((-2.0 * pr.translation.x, 0, 0)) if self.knees_forward and pr.translation.x < 0 else Vector()
            pb[k].matrix = B @ Matrix.Translation(Vector((root_t.x, 0.0, root_t.z * (1.0 - POLE_FOLLOW))) + flip) @ pr
        q_lean = Matrix.Rotation(math.radians(v[2]), 3, 'Y').to_quaternion()
        q_hips = Matrix.Rotation(math.radians(v[2] * HIPS_SHARE), 4, 'Y')   # lower torso takes part of the lean
        hips_now = hips_h + root_t
        pb['hips'].matrix = B @ Matrix.Translation(hips_now) @ q_hips @ Matrix.Translation(-hips_h) @ rest['hips']
        update()
        spine_now = hips_now + q_hips.to_3x3() @ (spine_h - hips_h)
        pb['spine'].matrix = (B @ Matrix.Translation(spine_now) @ q_lean.to_matrix().to_4x4()
                              @ Matrix.Translation(-spine_h) @ rest['spine'])
        update()
        head_now = spine_now + q_lean @ (head_h - spine_h)
        pb['head'].matrix = (B @ Matrix.Translation(head_now) @ Matrix.Rotation(math.radians(v[3]), 4, 'Y')
                             @ Matrix.Translation(-head_h) @ rest['head'])
        if stretch:     # head squash/stretch (leaf bone: only meshes follow, no shear)
            hs = max(v[16], 0.2)
            sc = pb['head'].scale
            pb['head'].scale = (sc.x / math.sqrt(hs), sc.y * hs, sc.z / math.sqrt(hs))
        update()
        for s, ia, ir in (('.L', 4, 5), ('.R', 6, 7)):
            key = 'hand_IK' + s
            shoulder = spine_now + q_lean @ (self.shoulder0[s] - spine_h)
            vec = Vector((math.cos(v[ia]), 0.0, math.sin(v[ia]))) * v[ir] * unit
            if vec.length > self.arm_reach:
                vec = vec.normalized() * self.arm_reach
            target = shoulder + vec
            floor = self.hand_len + 0.03 * unit          # keep the fist above the ground
            if (B @ target).z < floor and abs(v[14]) < 1e-3:
                target.z += floor - (B @ target).z
                vec = target - shoulder
            q = self.arm_dir0[s].rotation_difference(vec.normalized()) if vec.length > 1e-4 else Matrix.Identity(3).to_quaternion()
            pb[key].matrix = B @ Matrix.Translation(target) @ (q.to_matrix() @ rest[key].to_3x3()).to_4x4()
        for s, sign in (('.L', 1.0), ('.R', -1.0)):
            roll = Matrix.Rotation(math.radians(sign * feet[s][1]), 3, 'Y')
            pb['foot_IK' + s].matrix = B @ Matrix.Translation(feet[s][0]) @ (roll @ rest['foot_IK' + s].to_3x3()).to_4x4()
        update()
        for k in CONTROLS:
            q = pb[k].rotation_quaternion.copy()
            prev = self.last_q.get(k)
            if prev is not None and Vector(q).dot(prev) < 0:
                q.negate(); pb[k].rotation_quaternion = q
            self.last_q[k] = Vector(q)
            pb[k].keyframe_insert('location', frame=f, group=k)
            pb[k].keyframe_insert('rotation_quaternion', frame=f, group=k)
            if k in ('root', 'head') and stretch:
                pb[k].keyframe_insert('scale', frame=f, group=k)
        for k in POLES:
            pb[k].keyframe_insert('location', frame=f, group=k)
        if key_smear:
            for limb, pair in LIMBS.items():
                s_y = smear[1] if smear and smear[0] == limb else 1.0
                for bn in pair:
                    pb[bn].scale = (1.0, s_y, 1.0)
                    pb[bn].keyframe_insert('scale', frame=f, group=bn)

    def finish(self):
        pb = self.arm.pose.bones
        pb['root'].scale = (1, 1, 1); pb['head'].scale = (1, 1, 1)
        for limb in LIMBS.values():
            for bn in limb:
                pb[bn].scale = (1, 1, 1)


def apply_clip(arm, name, start=1, fps=60, speed=1.0, offset=0.0, in_place=False,
               hit_stop=0, smear=False, smear_amount=0.45, knees_forward=False):
    """Bake clip `name` into the active action of `arm`, one key per output frame, starting at `start`.

    fps: output frame rate (clip timing is authored at 30 fps). speed: playback rate (0.25 = 4x slow motion).
    offset: X offset in armature units. in_place: remove root motion (cycles become treadmills).
    hit_stop: frames (at 30 fps) to freeze on each impact mark. smear: stretch the striking limb on the frame(s)
    just before each impact. knees_forward: mirror the rear knee pole to the front (side-view knees; the
    original Volt rig bends the right knee backwards, which is kept by default).
    Returns {'end', 'events', 'marks', 'travel', 'notes', ...} with frames in the output timeline.
    Facing: actions are authored facing +X; use set_facing(arm, -1) to mirror a fighter at object level.
    """
    clip = _Clip(name, fps, speed, in_place, hit_stop, smear, smear_amount)
    rig = _Rig(arm, start, knees_forward)
    for kk in range(clip.n + 1):
        rig.write(clip.v(kk), start + kk, offset=offset, stretch=name in STRETCH_CLIPS,
                  smear=clip.smear_frames.get(kk), key_smear=smear)
    rig.finish()
    marks = clip.marks(start)
    return {'end': start + clip.n, 'events': [fr for fr, m in marks if m == 'impact'], 'marks': marks,
            'travel': clip.travel, 'fps': fps, 'speed': speed, 'hit_stop': hit_stop,
            'smear_frames': sorted(start + k for k in clip.smear_frames), 'notes': rig.notes[:20]}


def _lerp_v(a, b, w):
    out = list(a)
    for i in range(len(a)):
        bi = b[i]
        if i in (4, 6):                                   # hand angles: blend along the short way round
            bi = a[i] + math.remainder(b[i] - a[i], math.tau)
        elif i == 14:                                     # body spin: -360 after a flip == 0
            bi = a[i] + math.remainder(b[i] - a[i], 360.0)
        out[i] = a[i] + (bi - a[i]) * w
    return out


def apply_sequence(arm, steps, start=1, fps=60, blend=6, offset=0.0, knees_forward=False):
    """Bake a list of clips back to back into the active action with root-motion continuity and blending.

    steps: clip names, or dicts {'clip': name, 'speed', 'hit_stop', 'smear', 'in_place', 'blend'} or
    {'hold': frames} (keep the last pose). Each clip starts where the previous one ended (its travel is
    accumulated) and its first `blend` frames are eased from the previous final pose (channel-space crossfade,
    hands along their arcs, planted feet stay put when both poses plant them in the same place).
    Returns {'end', 'steps': [{'clip', 'start', 'end', 'events', 'marks', 'travel', 'x0'}], 'events', 'travel'}.
    """
    rig = _Rig(arm, start, knees_forward)
    unit = rig.unit
    f, x_off, prev, out = start, offset / unit, None, []
    for st in steps:
        st = {'clip': st} if isinstance(st, str) else dict(st)
        if 'hold' in st:
            if prev is None:
                raise ValueError('a sequence cannot start with a hold')
            for _ in range(int(st['hold'])):
                rig.write(prev, f)
                f += 1
            out.append({'clip': 'hold', 'start': f - int(st['hold']), 'end': f - 1, 'events': [], 'marks': [],
                        'travel': 0.0, 'x0': x_off})
            continue
        name = st['clip']
        clip = _Clip(name, fps, st.get('speed', 1.0), st.get('in_place', False), st.get('hit_stop', 0),
                     st.get('smear', False), start_at=st.get('start_at', 0.0), end_at=st.get('end_at'))
        nb = int(st.get('blend', blend)) if prev is not None else 0
        if prev is not None:    # root-motion continuity: the pelvis carries on from where the last clip left it
            x_off = prev[0] - clip.v(0)[0]
            if prev[14] != 0.0:  # finished flips end at -360: continue from the equivalent angle
                prev = list(prev); prev[14] = math.remainder(prev[14], 360.0)
        f0 = f
        for kk in range(clip.n + 1):
            v = clip.v(kk)
            for i in _X:
                v[i] += x_off
            if kk < nb:
                w = _ease((kk + 1) / (nb + 1))
                target = v
                v = _lerp_v(prev, target, w)
                for ix, iz in ((8, 9), (11, 12)):   # auto-step: a planted foot that must move is lifted, not slid
                    dx = target[ix] - prev[ix]
                    if prev[iz] < 0.01 and target[iz] < 0.01 and abs(dx) > 0.04:
                        v[iz] = max(v[iz], min(0.16, 0.35 * abs(dx) + 0.04) * math.sin(math.pi * (kk + 1) / (nb + 1)))
            rig.write(v, f, stretch=name in STRETCH_CLIPS, smear=clip.smear_frames.get(kk),
                      key_smear=bool(st.get('smear')))
            prev, f = v, f + 1
        marks = clip.marks(f0)
        out.append({'clip': name, 'start': f0, 'end': f - 1, 'marks': marks, 'travel': clip.travel, 'x0': x_off,
                    'events': [fr for fr, m in marks if m == 'impact']})
    rig.finish()
    return {'end': f - 1, 'steps': out, 'events': [e for s in out for e in s['events']],
            'travel': (prev[0] - out[0]['x0'] - _Clip(out[0]['clip']).v(0)[0]) if prev else 0.0,
            'notes': rig.notes[:20]}


def set_facing(arm, facing):
    """Face a fighter right (+1, authoring direction) or left (-1) by mirroring the armature object in X.
    Actions stay identical, so one asset serves both sides; the eyes stay on the camera side."""
    sx = abs(arm.scale.x) or 1.0
    arm.scale.x = sx if facing >= 0 else -sx
    return arm.scale.x


# ------------------------------------------------------------------------------------------------ optional FX
def add_impact_frames(scene, frames, camera=None, color=(0.0, 0.0, 0.0), length=2, name='ASN_ImpactFrame'):
    """Optional anime impact frame: a camera-locked backdrop behind the fighters that flashes for `length` frames
    at each frame in `frames` (black by default, so the glowing edges/eyes of the rig read as a silhouette)."""
    cam = camera or scene.camera
    me = bpy.data.meshes.get(name) or bpy.data.meshes.new(name)
    if not me.vertices:
        me.from_pydata([(-50, -50, 0), (50, -50, 0), (50, 50, 0), (-50, 50, 0)], [], [(0, 1, 2, 3)])
    ob = bpy.data.objects.get(name) or bpy.data.objects.new(name, me)
    if ob.name not in scene.collection.objects:
        scene.collection.objects.link(ob)
    ob.parent = cam
    ob.location = (0, 0, -(abs(cam.location.y) + 8.0))   # behind the fighters (camera looks down -Z)
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree; nt.nodes.clear()
    em = nt.nodes.new('ShaderNodeEmission'); em.inputs['Color'].default_value = (*color, 1)
    out = nt.nodes.new('ShaderNodeOutputMaterial'); nt.links.new(em.outputs[0], out.inputs[0])
    if not me.materials:
        me.materials.append(mat)
    keys = {}
    for f0 in frames:
        f0 = int(round(f0))
        keys[f0 - 1] = keys.get(f0 - 1, True)
        for f in range(f0, f0 + length):
            keys[f] = False
        keys.setdefault(f0 + length, True)
    for f, hidden in sorted(keys.items()):
        ob.hide_render = ob.hide_viewport = hidden
        ob.keyframe_insert('hide_render', frame=f); ob.keyframe_insert('hide_viewport', frame=f)
    return ob


def write_markers(action, result):
    """Store a result's marks on an Action as pose markers (IMPACT / LAND / ...) + custom props."""
    try:
        for fr, m in result['marks']:
            pm = action.pose_markers.new(m.upper())
            pm.frame = int(round(fr))
    except AttributeError:
        pass
    action['asn_events'] = list(result['events'])
    action['asn_marks'] = [f'{fr}:{m}' for fr, m in result['marks']]
