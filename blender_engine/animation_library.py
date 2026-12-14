"""Shared IK motion clips for ASN fixed characters (17-bone + 8-IK standard, see characters/README.md).

Coordinates: armature space, X forward (screen right), Z up, camera at -Y. Pose values are in "Volt units"
(rest head height 2.3) and are scaled by the rig's own head height, so the clips transfer between characters.

v1.1 fixes over V1 (see outputs/blender/animations/Volt_Animation_Library_report.md):
  * leg-reach fit: hips are lowered just enough that planted feet stay reachable (no foot lift / locked knees)
  * hand targets clamped to arm reach; fists turn with the forearm instead of staying at rest rotation
  * re-tuned guard / punch / cross / kick / uppercut / block poses (strikes land at shoulder height, kick balanced)
  * backflip really flips (360 deg about the hips), teleport vanishes and reappears, dash-type clips travel
  * quaternion keys are kept sign-continuous (no flips while interpolating)
  * clips are baked one key per frame from a monotone cubic through the poses (feet no longer dip between keys)
  * walk/run/sprint poses mirrored correctly; kick shifts weight onto the support foot before and after
"""
import math
from mathutils import Matrix, Vector
import bpy

CONTROLS = ('root', 'spine', 'head', 'hand_IK.L', 'hand_IK.R', 'foot_IK.L', 'foot_IK.R')
# Each pose: root X/Z, spine lean, left/right hand X/Z offsets (relative to root), left/right foot X/Z offsets.
P = {
    'idle':    (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    'guard':   (0, -.12, .12, .05, .82, .65, .77, .25, 0, -.25, 0),
    'crouch':  (0, -.35, .30, .10, .75, .65, .70, .25, 0, -.25, 0),
    'wind':    (-.12, -.16, -.25, .25, .65, -.40, .55, .25, 0, -.25, 0),
    'punch':   (.24, -.10, .35, -.19, .80, 1.59, .94, .35, 0, -.25, 0),
    'cross':   (.22, -.10, .30, .63, .93, .73, .80, .35, 0, -.25, 0),
    'kick_load': (-.30, -.25, -.05, .05, .80, .55, .72, .25, 0, -.25, 0),  # weight onto the rear foot first
    'kick':    (-.42, -.08, -.10, .04, .73, .04, .53, .48, .92, -.25, 0),  # hips over the planted support foot
    'upper':   (.18, .05, .15, -.18, .55, .92, 1.80, .30, 0, -.20, 0),
    'block':   (0, -.16, -.10, .05, 1.11, .85, 1.01, .25, 0, -.25, 0),
    'parry':   (.05, -.10, .12, .65, .65, .25, .45, .25, 0, -.25, 0),
    'dodge_step': (-.38, -.20, -.15, .10, .70, .60, .65, .05, .15, -.25, 0),  # hips over rear foot, front lifts
    'dodge':   (-.28, -.28, -.40, .25, .40, .25, .45, -.15, 0, -.25, 0),
    'hit':     (-.18, -.12, -.55, -.25, .25, -.35, .30, .15, 0, -.35, 0),
    'air':     (.20, .85, .15, .35, .45, .25, .55, .35, 1.05, -.15, 1.15),
    'air_kick': (.25, .85, -.20, .05, .75, .55, .70, .98, 1.37, .05, 1.00),  # front leg ~95% extended mid-air
    'fall':    (-.65, -.65, -1.4, -.35, .10, -.25, .10, .15, 0, -.40, 0),
    'power':   (0, -.18, .05, -.20, .20, -.20, .20, .35, 0, -.35, 0),
    'victory': (0, 0, 0, .15, 1.10, -.15, 1.10, 0, 0, 0, 0),
    # Gait: offsets are from the rest stance (feet at x=+-0.27, hands at +-0.5), so mirrored poses need
    # mirrored absolute positions: contact = feet at +-0.5, passing = support foot under the hips.
    'step_l':  (0, 0, .12, -.80, .25, .80, .32, .23, 0, -.23, 0),
    'step_r':  (0, 0, .12, -.20, .32, .20, .25, -.77, 0, .77, 0),
    'pass_l':  (0, .06, .12, -.45, .25, .45, .25, -.27, .18, .27, 0),
    'pass_r':  (0, .06, .12, -.45, .25, .45, .25, -.27, 0, .27, .18),
}
# Frame offsets at 30 fps. Events are metadata (impact frames), not sound/VFX playback.
CLIPS = {
    'idle': [(0, 'idle'), (15, 'guard'), (30, 'idle')],
    'walk': [(0, 'step_l'), (8, 'pass_r'), (16, 'step_r'), (24, 'pass_l'), (32, 'step_l')],
    'run': [(0, 'step_l'), (4, 'pass_r'), (8, 'step_r'), (12, 'pass_l'), (16, 'step_l')],
    'sprint': [(0, 'step_l'), (3, 'pass_r'), (6, 'step_r'), (9, 'pass_l'), (12, 'step_l')],
    'jump': [(0, 'guard'), (5, 'crouch'), (13, 'air'), (23, 'guard')],
    'land': [(0, 'air'), (6, 'crouch'), (15, 'guard')],
    'punch': [(0, 'guard'), (5, 'wind'), (8, 'punch'), (10, 'punch'), (18, 'guard')],
    'heavy_punch': [(0, 'guard'), (10, 'wind'), (13, 'punch'), (17, 'punch'), (28, 'guard')],
    'kick': [(0, 'guard'), (6, 'kick_load'), (10, 'kick'), (13, 'kick'), (19, 'kick_load'), (25, 'guard')],
    'uppercut': [(0, 'guard'), (7, 'crouch'), (10, 'upper'), (13, 'upper'), (22, 'guard')],
    'combo': [(0, 'guard'), (4, 'wind'), (7, 'punch'), (11, 'guard'), (14, 'cross'), (18, 'kick_load'), (22, 'kick'),
              (27, 'kick_load'), (32, 'guard')],
    'air_attack': [(0, 'guard'), (5, 'crouch'), (12, 'air'), (15, 'air_kick'), (18, 'air_kick'), (25, 'guard')],
    'block': [(0, 'guard'), (4, 'block'), (14, 'block'), (20, 'guard')],
    'dodge': [(0, 'guard'), (3, 'dodge_step'), (5, 'dodge'), (10, 'dodge'), (14, 'dodge_step'), (18, 'guard')],
    'parry': [(0, 'guard'), (4, 'parry'), (7, 'parry'), (15, 'guard')],
    'hit_reaction': [(0, 'guard'), (3, 'hit'), (7, 'hit'), (17, 'guard')],
    'knockback': [(0, 'guard'), (3, 'hit'), (12, 'fall'), (22, 'fall')],
    'fall': [(0, 'guard'), (5, 'hit'), (15, 'fall'), (22, 'fall')],
    'get_up': [(0, 'fall'), (12, 'crouch'), (24, 'guard')],
    'dash': [(0, 'guard'), (4, 'crouch'), (8, 'punch'), (15, 'guard')],
    'air_dash': [(0, 'air'), (5, 'air'), (12, 'guard')],
    'teleport': [(0, 'guard'), (4, 'crouch'), (8, 'crouch'), (12, 'guard')],
    'power_up': [(0, 'guard'), (10, 'crouch'), (18, 'power'), (40, 'power'), (48, 'guard')],
    'victory': [(0, 'guard'), (12, 'victory'), (40, 'victory')],
    'backflip': [(0, 'guard'), (5, 'crouch'), (12, 'air'), (20, 'air'), (28, 'guard')],
}
EVENTS = {'punch': [8], 'heavy_punch': [13], 'kick': [10], 'uppercut': [10], 'combo': [7, 14, 22], 'parry': [4],
          'land': [6], 'air_attack': [15], 'teleport': [5, 6]}
# Root motion baked into the clip when apply_clip(travel=None); pass travel=0 for an in-place version.
DEFAULT_TRAVEL = {'dash': 1.4, 'air_dash': 1.6, 'teleport': 1.8, 'knockback': -1.2, 'backflip': -0.9}
SPIN = {'backflip': (6, 21, -360.0)}   # (t0, t1, degrees about +Y; negative = head goes backwards)
VANISH = {'teleport': (5, 6)}           # root scaled to ~0 on these offsets; travel jumps while hidden
LEG_REACH, ARM_REACH = 0.97, 0.98       # fraction of chain length the IK targets may use


def validate_rig(arm):
    missing = [n for n in CONTROLS if n not in arm.pose.bones]
    if missing:
        raise ValueError(f'{arm.name}: missing IK controls {missing}')


def _ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


CYCLIC = {'idle', 'walk', 'run', 'sprint'}  # first pose == last pose: tangents wrap so the loop is seamless


def _pchip_tangents(ts, ys, cyclic):
    """Monotone cubic (Fritsch-Carlson) slopes: no overshoot, flat on holds/extremes, like auto-clamped Bezier."""
    n = len(ts)
    h = [ts[i + 1] - ts[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] if h[i] else 0.0 for i in range(n - 1)]

    def blend(i0, i1, h0, h1):
        if d[i0] * d[i1] <= 0:
            return 0.0
        w1, w2 = 2 * h1 + h0, h1 + 2 * h0
        return (w1 + w2) / (w1 / d[i0] + w2 / d[i1])
    m = [0.0] * n
    for i in range(1, n - 1):
        m[i] = blend(i - 1, i, h[i - 1], h[i])
    if cyclic and n > 2:
        m[0] = m[-1] = blend(n - 2, 0, h[-1], h[0])
    return m


def _pose_at(keys, t, cyclic=False):
    """Pose tuple at clip offset t: exact on keys, smooth monotone cubic between them (per channel)."""
    ts = [k[0] for k in keys]
    if t <= ts[0]:
        return P[keys[0][1]]
    if t >= ts[-1]:
        return P[keys[-1][1]]
    i = max(j for j in range(len(ts) - 1) if ts[j] <= t)
    h = ts[i + 1] - ts[i]
    u = (t - ts[i]) / h
    h00, h10, h01, h11 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u, -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
    out = []
    for c in range(len(P[keys[0][1]])):
        ys = [P[k[1]][c] for k in keys]
        m = _pchip_tangents(ts, ys, cyclic)
        out.append(h00 * ys[i] + h10 * h * m[i] + h01 * ys[i + 1] + h11 * h * m[i + 1])
    return tuple(out)


def _channelbag_fcurves(arm):
    act = arm.animation_data.action if arm.animation_data else None
    if act is None:
        return []
    if getattr(act, 'layers', None):
        return [fc for ly in act.layers for st in ly.strips for cb in st.channelbags for fc in cb.fcurves]
    return list(getattr(act, 'fcurves', []))


def _previous_quats(arm, frame):
    """Rotation of each control at `frame` in the active action (for sign continuity when chaining clips)."""
    out = {}
    for fc in _channelbag_fcurves(arm):
        if fc.data_path.endswith('.rotation_quaternion') and fc.keyframe_points and fc.keyframe_points[0].co.x < frame:
            bone = fc.data_path.split('"')[1]
            out.setdefault(bone, [1.0, 0.0, 0.0, 0.0])[fc.array_index] = fc.evaluate(frame)
    return {k: Vector(v) for k, v in out.items()}


def apply_clip(arm, name, start=1, speed=1.0, travel=None, offset=0.0):
    """Key clip `name` into the active action of `arm`, starting at frame `start`.

    travel: root motion along +X over the clip (None = DEFAULT_TRAVEL for that clip, 0 = in place).
    offset: constant X offset. Does not clear existing animation; use a fresh action for standalone assets.
    Returns {'end', 'events', 'travel', 'notes'}; notes list any reach corrections that were applied.
    """
    validate_rig(arm)
    if speed <= 0:
        raise ValueError('speed must be positive')
    if name not in CLIPS:
        raise KeyError(f'unknown clip {name!r}; available: {sorted(CLIPS)}')
    keys = CLIPS[name]
    duration = keys[-1][0]
    travel = DEFAULT_TRAVEL.get(name, 0.0) if travel is None else travel
    bones, pb = arm.data.bones, arm.pose.bones
    rest = {n: bones[n].matrix_local.copy() for n in CONTROLS}
    unit = bones['head'].head_local.z / 2.3
    leg_reach = LEG_REACH * min(bones['thigh' + s].length + bones['shin' + s].length for s in ('.L', '.R'))
    arm_reach = ARM_REACH * min(bones['upper_arm' + s].length + bones['forearm' + s].length for s in ('.L', '.R'))
    spine_h, head_h, hips_h = (bones[n].head_local.copy() for n in ('spine', 'head', 'hips'))
    shoulder0 = {s: bones['upper_arm' + s].head_local.copy() for s in ('.L', '.R')}
    arm_dir0 = {s: (rest['hand_IK' + s].translation - shoulder0[s]).normalized() for s in ('.L', '.R')}
    spin, vanish = SPIN.get(name), VANISH.get(name)

    # Bake one key per clip frame: the IK controls are children of `root`, so keying only the poses lets
    # Blender interpolate root and controls separately and planted feet dip/slide between keys.
    times = set(range(0, duration + 1)) | {t for t, _ in keys}
    cyclic = name in CYCLIC
    update = bpy.context.view_layer.update
    for n in CONTROLS:
        pb[n].rotation_mode = 'QUATERNION'
    last_q = _previous_quats(arm, start)
    notes = []

    for t in sorted(times):
        f = start + t / speed
        x, z, lean, hlx, hlz, hrx, hrz, flx, flz, frx, frz = _pose_at(keys, t, cyclic)
        frac = (0.0 if t < vanish[1] else 1.0) if vanish else (t / duration if duration else 0.0)
        shift = offset + travel * frac
        root_t = Vector((shift + x * unit, 0.0, z * unit))
        feet = {s: rest['foot_IK' + s].translation + Vector((shift + dx * unit, 0.0, dz * unit))
                for s, dx, dz in (('.L', flx, flz), ('.R', frx, frz))}

        # Leg-reach fit: drop the hips until both feet are reachable (keeps feet planted, knees unlocked).
        for s in ('.L', '.R'):
            hip, foot = bones['thigh' + s].head_local + root_t, feet[s]
            dx = foot.x - hip.x
            if abs(dx) > 0.98 * leg_reach:
                foot.x = hip.x + math.copysign(0.98 * leg_reach, dx)
                notes.append(f't{t}: foot{s} pulled in')
                dx = foot.x - hip.x
            max_v = math.sqrt(leg_reach ** 2 - dx ** 2)
            if hip.z - foot.z > max_v:
                drop = hip.z - foot.z - max_v
                root_t.z -= drop
                notes.append(f't{t}: hips -{drop:.3f}')

        # Whole-body transform (backflip spin / teleport vanish) about the pelvis.
        pivot = hips_h + root_t + Vector((0, 0, 0.2 * unit))
        ang = math.radians(spin[2]) * _ease((t - spin[0]) / (spin[1] - spin[0])) if spin else 0.0
        s_ = 0.001 if vanish and vanish[0] <= t <= vanish[1] else 1.0
        B = (Matrix.Translation(pivot) @ Matrix.Rotation(ang, 4, 'Y') @ Matrix.Diagonal((s_, s_, s_, 1.0))
             @ Matrix.Translation(-pivot))

        for n in ('root', 'spine', 'head'):
            pb[n].matrix_basis = Matrix.Identity(4)
        update()
        pb['root'].matrix = B @ Matrix.Translation(root_t) @ rest['root']
        update()
        q_lean = Vector((0, 0, 1)).rotation_difference(Vector((lean, 0, 1)).normalized())
        spine_now = spine_h + root_t
        pb['spine'].matrix = (B @ Matrix.Translation(spine_now) @ q_lean.to_matrix().to_4x4()
                              @ Matrix.Translation(-spine_h) @ rest['spine'])
        update()
        head_now = spine_now + q_lean @ (head_h - spine_h)
        pb['head'].matrix = B @ Matrix.Translation(head_now - head_h) @ rest['head']
        update()

        for s, dx, dz in (('.L', hlx, hlz), ('.R', hrx, hrz)):
            n = 'hand_IK' + s
            shoulder = spine_now + q_lean @ (shoulder0[s] - spine_h)
            target = rest[n].translation + Vector((root_t.x + dx * unit, 0.0, root_t.z + dz * unit))
            v = target - shoulder
            if v.length > arm_reach:
                target = shoulder + v.normalized() * arm_reach
                notes.append(f't{t}: hand{s} clamped')
                v = target - shoulder
            q = arm_dir0[s].rotation_difference(v.normalized()) if v.length > 1e-4 else Matrix.Identity(3).to_quaternion()
            pb[n].matrix = B @ Matrix.Translation(target) @ (q.to_matrix() @ rest[n].to_3x3()).to_4x4()
        for s in ('.L', '.R'):
            pb['foot_IK' + s].matrix = B @ Matrix.Translation(feet[s]) @ rest['foot_IK' + s].to_3x3().to_4x4()
        update()

        for n in CONTROLS:
            q = pb[n].rotation_quaternion.copy()
            prev = last_q.get(n)
            if prev is not None and Vector(q).dot(prev) < 0:
                q.negate()
                pb[n].rotation_quaternion = q
            last_q[n] = Vector(q)
            pb[n].keyframe_insert('location', frame=f, group=n)
            pb[n].keyframe_insert('rotation_quaternion', frame=f, group=n)
            if vanish and n == 'root':
                pb[n].keyframe_insert('scale', frame=f, group=n)
    if vanish:  # leave the rig at full scale for whatever is keyed next
        pb['root'].scale = (1, 1, 1)
    return {'end': start + duration / speed, 'events': [start + t / speed for t in EVENTS.get(name, [])],
            'travel': travel, 'notes': notes}
