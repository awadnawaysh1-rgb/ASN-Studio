"""Unified Combat Synchronization, Hit Detection & Timeline Hit-Stop Core (ASN V2.5).

Provides:
- `plan_steps()`: resolve `{'sync': (mark, frame)}` holds before baking.
- `bake_fighter()`: bake a step sequence onto a 17+8 IK rig with `knees_forward` support.
- `apply_synchronized_hit_stop()`: freeze attacker, defender, and pose markers together for
  `hold` frames on impact without breaking multi-fighter synchronization.
- `evaluate_combat_hits()`: 2D world-space Hitbox/Hurtbox evaluation at impact frames.
"""

from __future__ import annotations

import json
import math
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import bpy
from mathutils import Vector

from . import animation_library_v2 as v2
from .character_io import reset_rig_pose
from .combat import iter_action_fcurves
from .timing import frame_index, shifted

EFFECTOR_BONES = ("hand.L", "hand.R", "foot.L", "foot.R")
HURTBOX_BONES = ("hips", "spine", "head")

CHARACTER_COLLISION_PROFILES: Dict[str, Dict[str, float]] = {
    "LightningStickman_Rig": {"hurtbox_radius": 0.22, "strike_radius": 0.14, "shoulder_offset": 0.03, "preferred_gap": 1.68},
    "FireStickman_Rig": {"hurtbox_radius": 0.28, "strike_radius": 0.16, "shoulder_offset": 0.32, "preferred_gap": 1.92},
    "GokuStickman_Rig": {"hurtbox_radius": 0.24, "strike_radius": 0.14, "shoulder_offset": 0.03, "preferred_gap": 1.68},
    "ZoroStickman_Rig": {"hurtbox_radius": 0.26, "strike_radius": 0.15, "shoulder_offset": 0.03, "preferred_gap": 1.72},
}


def get_collision_profile(arm: bpy.types.Object) -> Dict[str, float]:
    """Return character-specific collision profile, falling back to Volt standard."""
    for key, prof in CHARACTER_COLLISION_PROFILES.items():
        if key in arm.name or arm.name.startswith(key.split("_")[0]):
            return prof
    return CHARACTER_COLLISION_PROFILES["LightningStickman_Rig"]


def _clip_length(step: dict, fps: int) -> Tuple[int, v2._Clip]:
    c = v2._Clip(
        step["clip"],
        fps,
        step.get("speed", 1.0),
        in_place=step.get("in_place", False),
        hit_stop=step.get("hit_stop", 0),
        start_at=step.get("start_at", 0.0),
        end_at=step.get("end_at"),
    )
    return c.n + 1, c


def plan_steps(steps: Sequence[dict], fps: int = 60, start: int = 1) -> Tuple[List[dict], int]:
    """Resolve `{'sync': (mark, target_frame)}` entries into explicit `{'hold': N}` waits."""
    out: List[dict] = []
    f = start
    for raw in steps:
        st = dict(raw)
        if "hold" in st:
            h = int(st["hold"])
            out.append({"hold": h})
            f += h
            continue
        n, clip = _clip_length(st, fps)
        if "sync" in st:
            mark, target = st.pop("sync")
            if mark == "start":
                rel = 0.0
            elif mark == "end":
                rel = float(n - 1)
            else:
                rel = next(fr for fr, m in clip.marks(0) if m == mark)
            wait = frame_index(target) - frame_index(rel) - f
            if wait < 0:
                raise ValueError(
                    f"{st['clip']}: sync {mark}@{target} is {-wait} frames too early (step starts at {f})"
                )
            if wait > 0:
                out.append({"hold": wait})
                f += wait
        out.append(st)
        f += n
    return out, f


def bake_fighter(
    arm: bpy.types.Object,
    steps: Sequence[dict],
    action_name: str,
    x0: float,
    facing: int,
    fps: int = 60,
    blend: int = 6,
    knees_forward: bool = True,
) -> dict:
    """Reset pose, place fighter at `x0` with `facing`, and bake `steps` into `action_name`."""
    v2.validate_rig(arm)
    reset_rig_pose(arm)
    v2.set_facing(arm, facing)
    arm.location = (x0, 0.0, 0.0)

    ad = arm.animation_data_create()
    old = bpy.data.actions.get(action_name)
    if old is not None:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(action_name)
    ad.action = act
    if hasattr(ad, "action_slot") and getattr(act, "slots", None):
        if act.slots:
            ad.action_slot = act.slots[0]

    res = v2.apply_sequence(arm, steps, start=1, fps=fps, blend=blend, knees_forward=knees_forward)
    if hasattr(ad, "action_slot") and getattr(act, "slots", None) and act.slots:
        ad.action_slot = act.slots[0]

    act.use_fake_user = True
    act["asn_version"] = v2.VERSION
    act["asn_fps"] = fps
    act["asn_events"] = list(res["events"])
    act["asn_travel"] = float(res["travel"])
    act["asn_steps"] = json.dumps([(s["clip"], s["start"], s["end"]) for s in res["steps"]])
    return res


def _shift_action_at(action: bpy.types.Action, frame: int, hold: int) -> None:
    """Insert a flat `hold`-frame freeze at `frame` on all FCurves & pose markers of `action`."""
    for fc in iter_action_fcurves(action):
        kps = fc.keyframe_points
        if not kps:
            continue
        val_at_frame = fc.evaluate(float(frame))
        # Shift existing keys strictly after `frame` by +hold (back-to-front order).
        for kp in reversed(kps):
            if kp.co.x > frame + 0.01:
                kp.co.x += hold
                kp.handle_left.x += hold
                kp.handle_right.x += hold
        kp0 = kps.insert(float(frame), val_at_frame, options={"FAST"})
        kp0.interpolation = "CONSTANT"
        kp1 = kps.insert(float(frame + hold), val_at_frame, options={"FAST"})
        kp1.interpolation = "BEZIER"
        fc.update()

    for pm in getattr(action, "pose_markers", []):
        if pm.frame > frame:
            pm.frame += hold

    if "asn_steps" in action:
        action["asn_steps"] = json.dumps([[k, shifted(a,{frame:hold}), shifted(b,{frame:hold})]
                                          for k,a,b in json.loads(action["asn_steps"])])
    if "asn_events" in action:
        action["asn_events"] = [
            shifted(e, {frame: hold}) for e in list(action["asn_events"])
        ]


def apply_synchronized_hit_stop(
    rigs: Sequence[bpy.types.Object],
    impact_frames: Sequence[int],
    hold: int = 3,
    defender_shudder_map: Optional[Dict[int, bpy.types.Object]] = None,
    shudder_amp: float = 0.04,
    *, bus=None, frame_end=None,
) -> List[Tuple[int, int]]:
    """Freeze all `rigs` simultaneously at each impact frame for `hold` frames.

    Returns the adjusted list of `(freeze_start, freeze_end)` ranges in final timeline frames.
    """
    stops = {frame_index(f): int(hold.get(frame_index(f), 0) if isinstance(hold, dict) else hold)
             for f in impact_frames}
    if any(f < 1 or h < 0 for f,h in stops.items()):
        raise ValueError("Invalid freeze")
    stops = {f:h for f,h in sorted(stops.items()) if h}
    actions = {r.animation_data.action for r in rigs if r.animation_data and r.animation_data.action}
    if frame_end is not None:
        ends = [shifted(act.frame_range[1], stops) for act in actions]
        ends.extend(shifted(f, stops)+h for f,h in stops.items())
        if bus:
            ends.extend(shifted(e.frame, stops) for e in bus.events)
        if max(ends, default=0) > frame_end:
            raise ValueError("Hit-stop exceeds scene budget")
    ranges = []
    for raw_f, hold in stops.items():
        f_cur = shifted(raw_f, stops)
        for act in actions:
            _shift_action_at(act, f_cur, hold)
        if bus is not None:
            bus.shift_frames(f_cur, hold)

        if defender_shudder_map and raw_f in defender_shudder_map:
            dfn = defender_shudder_map[raw_f]
            ad = getattr(dfn, "animation_data", None)
            if ad is not None and ad.action is not None:
                pb_root = dfn.pose.bones.get("root")
                if pb_root is not None:
                    bpy.context.scene.frame_set(f_cur)
                    base_x = float(pb_root.location.x)
                    for k in range(1, hold):
                        sign = 1.0 if k % 2 == 1 else -1.0
                        pb_root.location.x = base_x + sign * shudder_amp
                        pb_root.keyframe_insert("location", index=0, frame=f_cur + k, group="root")
                    pb_root.location.x = base_x
                    pb_root.keyframe_insert("location", index=0, frame=f_cur + hold, group="root")

        ranges.append((f_cur, f_cur + hold))


    return ranges


ATTACK_LIMBS = {
    "jab": ("hand.L",), "punch": ("hand.L",),
    "heavy_punch": ("hand.R",), "cross_punch": ("hand.R",),
    "uppercut": ("hand.R",), "combo": ("hand.L", "hand.R", "foot.L"),
    "roundhouse_kick": ("foot.L",), "side_kick": ("foot.L",),
    "air_attack": ("foot.L",), "kick": ("foot.L",),
}


def _closest(point, a, b):
    segment = b - a
    t = (point-a).dot(segment) / max(segment.length_squared, 1e-12)
    return a + segment * min(1.0, max(0.0, t))


def evaluate_combat_hits(attacker, defender, impact_frames, hit_radius=None,
                         body_padding=None, attack_id="", *, limb=None, clip=None,
                         source=None, local_point=(0, 0, 0), defense=False,
                         active_window=None, tolerance=0.0, max_reach=None,
                         planar=True, hit_index=0):
    """Sample evaluated world-space points against body or raised-guard capsules.

    Pass an animated source object and its local contact point for a prop or projectile.
    The optional planar projection is for the studio's layered XZ animation rigs.
    Without a clip, use the nearest eligible extremity for legacy diagnostic callers.
    """
    sc = bpy.context.scene
    prof = get_collision_profile(attacker)
    radius = prof["strike_radius"] if hit_radius is None else hit_radius
    pad = get_collision_profile(defender)["hurtbox_radius"] if body_padding is None else body_padding
    if min(radius, pad, tolerance) < 0:
        raise ValueError("Negative collision radius or tolerance")
    if clip and limb is None and source is None:
        limb = ATTACK_LIMBS[clip][hit_index % len(ATTACK_LIMBS[clip])]
    names = (limb,) if limb else EFFECTOR_BONES
    result = []
    for raw in impact_frames:
        f = frame_index(raw)
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        a, d = attacker.evaluated_get(dg), defender.evaluated_get(dg)
        def world(arm, name, end=False):
            bone = arm.pose.bones[name]
            return arm.matrix_world @ (bone.tail if end else bone.head)

        def project(pt):
            return Vector((pt.x, 0 if planar else pt.y, pt.z))

        origin = project(world(a, "hips"))
        dst = project(world(d, "hips"))
        direction = 1 if a.matrix_world[0][0] >= 0 else -1
        if source is not None:
            points = {limb or source.name: source.evaluated_get(dg).matrix_world @ Vector(local_point)}
        else:
            points = {k:world(a, k, True) for k in names if k in a.pose.bones}
        if not points:
            raise ValueError(f"Missing attack effector {names}")
        if defense:
            segments = [(k, project(world(d,k)), project(world(d,k,True)))
                        for k in ("hand.L","hand.R","forearm.L","forearm.R") if k in d.pose.bones]
        else:
            segments = [(k, project(world(d,k)), project(world(d,j)))
                        for k,j in (("hips","spine"), ("spine","head"), ("head","head"))]
        choices = []
        for key, point in points.items():
            p = project(point)
            for bone, lo, hi in segments:
                closest = _closest(p,lo,hi)
                distance = (p-closest).length
                gap = distance - radius - pad
                reach = (p-origin).length
                z_ok = min(lo.z,hi.z)-pad-radius <= p.z <= max(lo.z,hi.z)+pad+radius
                forward = source is not None or (dst.x-origin.x)*direction >= 0 and (p.x-origin.x)*direction >= 0
                in_time = active_window is None or active_window[0] <= f <= active_window[1]
                in_reach = max_reach is None or reach <= max_reach
                valid = forward and in_time and in_reach and z_ok and gap <= tolerance + 1e-6
                row = dict(attack_id=attack_id or f"{attacker.name}_atk_{f}", target_id=defender.name,
                           hit_index=hit_index, frame=f, limb=key, target_bone=bone,
                           strike_x=round(p.x,5), strike_z=round(p.z,5), reach=round(reach,5),
                           distance=round(distance,5), edge_gap=round(gap,5), pelvis_gap=round(abs(dst.x-origin.x),5),
                           z_overlap=z_ok, penetrated=gap < -0.15, in_hit_zone=valid, active=in_time)
                choices.append(((not valid, distance), row))
        result.append(min(choices, key=lambda pair:pair[0])[1])
    return result
