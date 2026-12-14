"""[LEGACY FK PATH] Fight Animation Helpers implementing the 12 Pro Stickman Fight Rules in bpy.

Deprecated for new 17+8 IK fixed characters: `POSES_2D` and `kf_pose_2d` target the legacy
FK rig (`build_2d_stickman`). For fixed characters, use `blender_engine.animation_library_v2`.
Covers constant-interpolation blocking, snappy Bezier polish, hit-stop freezes,
and smear-frame limb stretching.
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, Iterator, Optional, Sequence, Tuple, Union

import bpy
from mathutils import Vector

FACE_R = math.radians(90)
FACE_L = math.radians(-90)

CONTACT_SPACING: Dict[str, float] = {
    "punch": 1.15,
    "kick": 1.22,
    "uppercut": 1.07,
    "clash": 1.54,
}


def spine_deg(deg: float) -> Tuple[float, float, float]:
    """Pitch angle for upward (+Z) spine bones: +deg = lean FORWARD, -deg = lean BACKWARD."""
    return (math.radians(deg), 0.0, 0.0)


def limb_deg(deg: float) -> Tuple[float, float, float]:
    """Pitch angle for downward (-Z) limb bones: +deg = swing FORWARD toward opponent."""
    return (math.radians(-deg), 0.0, 0.0)


POSES_2D: Dict[str, Dict[str, Tuple[float, float, float]]] = {
    "ready_a": {
        "Pelvis": spine_deg(6), "Torso": spine_deg(10), "Head": spine_deg(-12),
        "UpperArm_R": limb_deg(38), "LowerArm_R": limb_deg(88),
        "UpperArm_L": limb_deg(18), "LowerArm_L": limb_deg(102),
        "Thigh_R": limb_deg(32), "Shin_R": limb_deg(-42),
        "Thigh_L": limb_deg(-28), "Shin_L": limb_deg(-18),
    },
    "ready_b": {
        "Pelvis": spine_deg(14), "Torso": spine_deg(18), "Head": spine_deg(-24),
        "UpperArm_R": limb_deg(48), "LowerArm_R": limb_deg(92),
        "UpperArm_L": limb_deg(22), "LowerArm_L": limb_deg(108),
        "Thigh_R": limb_deg(46), "Shin_R": limb_deg(-68),
        "Thigh_L": limb_deg(-38), "Shin_L": limb_deg(-32),
    },
    "run_contact_1": {
        "Pelvis": spine_deg(18), "Torso": spine_deg(24), "Head": spine_deg(-30),
        "UpperArm_L": limb_deg(56), "LowerArm_L": limb_deg(78),
        "UpperArm_R": limb_deg(-48), "LowerArm_R": limb_deg(68),
        "Thigh_R": limb_deg(56), "Shin_R": limb_deg(-24),
        "Thigh_L": limb_deg(-46), "Shin_L": limb_deg(-38),
    },
    "run_pass_1": {
        "Pelvis": spine_deg(16), "Torso": spine_deg(22), "Head": spine_deg(-28),
        "UpperArm_L": limb_deg(10), "LowerArm_L": limb_deg(85),
        "UpperArm_R": limb_deg(-10), "LowerArm_R": limb_deg(85),
        "Thigh_R": limb_deg(-6), "Shin_R": limb_deg(-18),
        "Thigh_L": limb_deg(52), "Shin_L": limb_deg(-112),
    },
    "run_contact_2": {
        "Pelvis": spine_deg(18), "Torso": spine_deg(24), "Head": spine_deg(-30),
        "UpperArm_R": limb_deg(56), "LowerArm_R": limb_deg(78),
        "UpperArm_L": limb_deg(-48), "LowerArm_L": limb_deg(68),
        "Thigh_L": limb_deg(56), "Shin_L": limb_deg(-24),
        "Thigh_R": limb_deg(-46), "Shin_R": limb_deg(-38),
    },
    "run_pass_2": {
        "Pelvis": spine_deg(16), "Torso": spine_deg(22), "Head": spine_deg(-28),
        "UpperArm_R": limb_deg(10), "LowerArm_R": limb_deg(85),
        "UpperArm_L": limb_deg(-10), "LowerArm_L": limb_deg(85),
        "Thigh_L": limb_deg(-6), "Shin_L": limb_deg(-18),
        "Thigh_R": limb_deg(52), "Shin_R": limb_deg(-112),
    },
    "jump_launch": {
        "Pelvis": spine_deg(-18), "Torso": spine_deg(-12), "Head": spine_deg(8),
        "UpperArm_R": limb_deg(92), "LowerArm_R": limb_deg(24),
        "UpperArm_L": limb_deg(78), "LowerArm_L": limb_deg(32),
        "Thigh_R": limb_deg(28), "Shin_R": limb_deg(-38),
        "Thigh_L": limb_deg(-16), "Shin_L": limb_deg(-26),
    },
    "air_tuck": {
        "Pelvis": spine_deg(-55), "Torso": spine_deg(42), "Head": spine_deg(20),
        "UpperArm_R": limb_deg(65), "LowerArm_R": limb_deg(95),
        "UpperArm_L": limb_deg(50), "LowerArm_L": limb_deg(95),
        "Thigh_R": limb_deg(95), "Shin_R": limb_deg(-128),
        "Thigh_L": limb_deg(78), "Shin_L": limb_deg(-118),
    },
    "land_reach": {
        "Pelvis": spine_deg(12), "Torso": spine_deg(16), "Head": spine_deg(-20),
        "UpperArm_R": limb_deg(-24), "LowerArm_R": limb_deg(55),
        "UpperArm_L": limb_deg(34), "LowerArm_L": limb_deg(65),
        "Thigh_R": limb_deg(58), "Shin_R": limb_deg(-32),
        "Thigh_L": limb_deg(-22), "Shin_L": limb_deg(-48),
    },
    "duck_low": {
        "Pelvis": spine_deg(28), "Torso": spine_deg(36), "Head": spine_deg(-48),
        "UpperArm_R": limb_deg(-35), "LowerArm_R": limb_deg(85),
        "UpperArm_L": limb_deg(42), "LowerArm_L": limb_deg(85),
        "Thigh_R": limb_deg(84), "Shin_R": limb_deg(-126),
        "Thigh_L": limb_deg(45), "Shin_L": limb_deg(-112),
    },
    "windup": {
        "Pelvis": spine_deg(18), "Torso": spine_deg(22), "Head": spine_deg(-28),
        "UpperArm_R": limb_deg(-72), "LowerArm_R": limb_deg(85),
        "UpperArm_L": limb_deg(62), "LowerArm_L": limb_deg(75),
        "Thigh_R": limb_deg(54), "Shin_R": limb_deg(-76),
        "Thigh_L": limb_deg(-48), "Shin_L": limb_deg(-38),
    },
    "punch_straight": {
        "Pelvis": spine_deg(16), "Torso": spine_deg(24), "Head": spine_deg(-30),
        "UpperArm_R": limb_deg(90), "LowerArm_R": limb_deg(6),
        "UpperArm_L": limb_deg(-58), "LowerArm_L": limb_deg(95),
        "Thigh_R": limb_deg(56), "Shin_R": limb_deg(-64),
        "Thigh_L": limb_deg(-52), "Shin_L": limb_deg(-14),
    },
    "cross_clash": {
        "Pelvis": spine_deg(18), "Torso": spine_deg(26), "Head": spine_deg(-32),
        "UpperArm_R": limb_deg(96), "LowerArm_R": limb_deg(8),
        "UpperArm_L": limb_deg(68), "LowerArm_L": limb_deg(14),
        "Thigh_R": limb_deg(52), "Shin_R": limb_deg(-58),
        "Thigh_L": limb_deg(-48), "Shin_L": limb_deg(-24),
    },
    "parry_high": {
        "Pelvis": spine_deg(-6), "Torso": spine_deg(-8), "Head": spine_deg(10),
        "UpperArm_R": limb_deg(68), "LowerArm_R": limb_deg(82),
        "UpperArm_L": limb_deg(54), "LowerArm_L": limb_deg(92),
        "Thigh_R": limb_deg(38), "Shin_R": limb_deg(-52),
        "Thigh_L": limb_deg(-32), "Shin_L": limb_deg(-24),
    },
    "kick_spin": {
        "Pelvis": spine_deg(-22), "Torso": spine_deg(-18), "Head": spine_deg(22),
        "UpperArm_R": limb_deg(-55), "LowerArm_R": limb_deg(40),
        "UpperArm_L": limb_deg(45), "LowerArm_L": limb_deg(65),
        "Thigh_R": limb_deg(112), "Shin_R": limb_deg(-4),
        "Thigh_L": limb_deg(-35), "Shin_L": limb_deg(-78),
    },
    "uppercut_finisher": {
        "Pelvis": spine_deg(-12), "Torso": spine_deg(-18), "Head": spine_deg(-10),
        "UpperArm_R": limb_deg(142), "LowerArm_R": limb_deg(12),
        "UpperArm_L": limb_deg(-48), "LowerArm_L": limb_deg(85),
        "Thigh_R": limb_deg(48), "Shin_R": limb_deg(-65),
        "Thigh_L": limb_deg(-35), "Shin_L": limb_deg(-18),
    },
    "hit_crunch": {
        "Pelvis": spine_deg(-24), "Torso": spine_deg(56), "Head": spine_deg(-62),
        "UpperArm_R": limb_deg(72), "LowerArm_R": limb_deg(28),
        "UpperArm_L": limb_deg(54), "LowerArm_L": limb_deg(34),
        "Thigh_R": limb_deg(38), "Shin_R": limb_deg(-68),
        "Thigh_L": limb_deg(-18), "Shin_L": limb_deg(-48),
    },
    "hit_uppercut": {
        "Pelvis": spine_deg(-22), "Torso": spine_deg(-32), "Head": spine_deg(-58),
        "UpperArm_R": limb_deg(-42), "LowerArm_R": limb_deg(22),
        "UpperArm_L": limb_deg(-28), "LowerArm_L": limb_deg(18),
        "Thigh_R": limb_deg(12), "Shin_R": limb_deg(-36),
        "Thigh_L": limb_deg(-18), "Shin_L": limb_deg(-48),
    },
    "recoil_fly": {
        "Pelvis": spine_deg(-34), "Torso": spine_deg(-18), "Head": spine_deg(-28),
        "UpperArm_R": limb_deg(48), "LowerArm_R": limb_deg(24),
        "UpperArm_L": limb_deg(26), "LowerArm_L": limb_deg(32),
        "Thigh_R": limb_deg(34), "Shin_R": limb_deg(-78),
        "Thigh_L": limb_deg(-12), "Shin_L": limb_deg(-64),
    },
    "tumble_back": {
        "Pelvis": spine_deg(-65), "Torso": spine_deg(-20), "Head": spine_deg(-30),
        "UpperArm_R": limb_deg(60), "LowerArm_R": limb_deg(35),
        "UpperArm_L": limb_deg(35), "LowerArm_L": limb_deg(45),
        "Thigh_R": limb_deg(45), "Shin_R": limb_deg(-95),
        "Thigh_L": limb_deg(15), "Shin_L": limb_deg(-85),
    },
    "slam_flat": {
        "Pelvis": spine_deg(-84), "Torso": spine_deg(-6), "Head": spine_deg(12),
        "UpperArm_R": limb_deg(25), "LowerArm_R": limb_deg(20),
        "UpperArm_L": limb_deg(-15), "LowerArm_L": limb_deg(20),
        "Thigh_R": limb_deg(15), "Shin_R": limb_deg(-22),
        "Thigh_L": limb_deg(-10), "Shin_L": limb_deg(-18),
    },
    "overdrive_roar": {
        "Pelvis": spine_deg(-8), "Torso": spine_deg(-22), "Head": spine_deg(-28),
        "UpperArm_R": limb_deg(-45), "LowerArm_R": limb_deg(25),
        "UpperArm_L": limb_deg(135), "LowerArm_L": limb_deg(15),
        "Thigh_R": limb_deg(42), "Shin_R": limb_deg(-58),
        "Thigh_L": limb_deg(-42), "Shin_L": limb_deg(-22),
    },
}


def iter_action_fcurves(action: Optional[bpy.types.Action]) -> Iterator[bpy.types.FCurve]:
    """Yield FCurves for both Blender 5.x layered actions and Blender 4.x flat actions."""
    if action is None:
        return
    layers = getattr(action, "layers", None)
    if layers and len(layers) > 0:
        for layer in layers:
            for strip in getattr(layer, "strips", []):
                for cb in getattr(strip, "channelbags", []):
                    for fc in cb.fcurves:
                        yield fc
    elif hasattr(action, "fcurves"):
        for fc in action.fcurves:
            yield fc


def key_object_transform(obj: bpy.types.Object, frame: int) -> None:
    """Insert location, rotation, and scale keyframes for an object at `frame`."""
    bpy.context.scene.frame_set(frame)
    obj.keyframe_insert(data_path="location", frame=frame)
    if obj.rotation_mode == "QUATERNION":
        obj.keyframe_insert(data_path="rotation_quaternion", frame=frame)
    else:
        obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    obj.keyframe_insert(data_path="scale", frame=frame)


def key_bone_pose(armature: bpy.types.Object, bone_name: str, frame: int) -> None:
    """Insert pose bone location and rotation keyframes at `frame`."""
    pbone = armature.pose.bones[bone_name]
    pbone.keyframe_insert(data_path="location", frame=frame)
    if pbone.rotation_mode == "QUATERNION":
        pbone.keyframe_insert(data_path="rotation_quaternion", frame=frame)
    else:
        pbone.keyframe_insert(data_path="rotation_euler", frame=frame)


def hit_stop(obj_list: Iterable[bpy.types.Object], frame: int, hold: int = 4) -> None:
    """Freeze all objects in `obj_list` for `hold` frames starting at `frame`.

    This single technique creates the visceral 'weight' of pro stickman impacts.
    """
    for obj in obj_list:
        key_object_transform(obj, frame)
        key_object_transform(obj, frame + hold)
        if obj.animation_data and obj.animation_data.action:
            for fcurve in iter_action_fcurves(obj.animation_data.action):
                for kp in fcurve.keyframe_points:
                    if int(round(kp.co.x)) == frame:
                        kp.interpolation = "CONSTANT"


def smear_limb(
    limb_obj: bpy.types.Object,
    frame: int,
    stretch_z: float = 1.65,
    base_scale: Tuple[float, float, float] = (1.0, 1.0, 1.0),
) -> None:
    """Apply a 1-frame smear stretch along a limb's length axis at the fastest strike frame."""
    limb_obj.scale = base_scale
    limb_obj.keyframe_insert(data_path="scale", frame=frame - 1)

    limb_obj.scale = (base_scale[0] * 0.85, base_scale[1] * 0.85, base_scale[2] * stretch_z)
    limb_obj.keyframe_insert(data_path="scale", frame=frame)

    limb_obj.scale = base_scale
    limb_obj.keyframe_insert(data_path="scale", frame=frame + 1)


def set_constant_interpolation(obj_list: Iterable[bpy.types.Object]) -> None:
    """Set all keyframes on `obj_list` to CONSTANT for blocking / storyboard review."""
    for obj in obj_list:
        if obj.animation_data and obj.animation_data.action:
            for fcurve in iter_action_fcurves(obj.animation_data.action):
                for kp in fcurve.keyframe_points:
                    kp.interpolation = "CONSTANT"


def convert_to_bezier_snappy(obj_list: Iterable[bpy.types.Object]) -> None:
    """Switch blocking keys to Bezier with snappy AUTO_CLAMPED handles for polish."""
    for obj in obj_list:
        if obj.animation_data and obj.animation_data.action:
            for fcurve in iter_action_fcurves(obj.animation_data.action):
                for kp in fcurve.keyframe_points:
                    if kp.interpolation != "CONSTANT":
                        kp.interpolation = "BEZIER"
                        kp.handle_left_type = "AUTO_CLAMPED"
                        kp.handle_right_type = "AUTO_CLAMPED"


def kf_pose_2d(
    rig: bpy.types.Object,
    pose: Union[str, Dict[str, Tuple[float, float, float]]],
    frame: int,
    loc: Optional[Tuple[float, float, float]] = None,
    rot_z: Optional[float] = None,
    hold: int = 0,
    ground: bool = False,
    foot_radius_offset: float = 0.05,
    poses_map: Optional[Dict[str, Dict[str, Tuple[float, float, float]]]] = None,
) -> Tuple[float, float, float]:
    """Key a 2D-plane pose on `rig` and optionally auto-ground lowest foot to Z=foot_radius_offset."""
    if isinstance(pose, str):
        table = poses_map if poses_map is not None else POSES_2D
        pose_dict = table[pose]
    else:
        pose_dict = pose

    for bn, rot in pose_dict.items():
        pb = rig.pose.bones.get(bn)
        if pb:
            pb.rotation_euler = rot
    if loc is not None:
        rig.location = Vector(loc)
    if rot_z is not None:
        rig.rotation_euler = (0.0, 0.0, rot_z)

    if ground:
        bpy.context.view_layer.update()
        z_l = (rig.matrix_world @ rig.pose.bones["Shin_L"].tail).z
        z_r = (rig.matrix_world @ rig.pose.bones["Shin_R"].tail).z
        min_z = min(z_l, z_r)
        rig.location.z -= (min_z - foot_radius_offset)

    final_loc = (float(rig.location.x), float(rig.location.y), float(rig.location.z))
    frames = [frame] if hold <= 0 else [frame, frame + hold]
    for f in frames:
        rig.location = final_loc
        rig.keyframe_insert("location", frame=f)
        if rot_z is not None:
            rig.rotation_euler = (0.0, 0.0, rot_z)
            rig.keyframe_insert("rotation_euler", frame=f)
        for bn, rot in pose_dict.items():
            pb = rig.pose.bones.get(bn)
            if pb:
                pb.rotation_euler = rot
                pb.keyframe_insert("rotation_euler", frame=f)
    return final_loc


def kf_hit_shudder(
    rig: bpy.types.Object,
    base_loc: Tuple[float, float, float],
    f_start: int,
    hold: int = 4,
    amp: float = 0.065,
) -> None:
    """High-frequency micro-vibration on victim during hit-stop to sell heavy impact weight."""
    bx, by, bz = base_loc
    for i in range(1, hold):
        sign = 1.0 if i % 2 == 1 else -1.0
        rig.location = (bx + sign * amp, by, bz + sign * amp * 0.35)
        rig.keyframe_insert("location", frame=f_start + i)
    rig.location = base_loc
    rig.keyframe_insert("location", frame=f_start + hold)


def animate_dash_2d(
    rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    x_start: float,
    x_end: float,
    face: float,
    step: int = 4,
) -> None:
    """Step through the 4-pose Richard Williams run cycle every `step` frames with ground=True."""
    cycle = ("run_contact_1", "run_pass_1", "run_contact_2", "run_pass_2")
    span = max(f_end - f_start, 1)
    idx = 0
    f = f_start
    while f <= f_end:
        u = (f - f_start) / span
        x = x_start + (x_end - x_start) * u
        kf_pose_2d(rig, cycle[idx % 4], f, (x, 0.0, 0.0), face, ground=True)
        idx += 1
        f += step
    if (f - step) < f_end:
        kf_pose_2d(rig, cycle[idx % 4], f_end, (x_end, 0.0, 0.0), face, ground=True)


def animate_backflip_2d(
    rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    x0: float,
    x1: float,
    apex_z: float,
    face: float,
) -> None:
    """Crisp 5-beat aerial dodge breakdown without Euler 360-degree wrap glitches."""
    span = f_end - f_start
    f1 = f_start + max(2, int(span * 0.22))
    f2 = f_start + max(4, int(span * 0.50))
    f3 = f_start + max(6, int(span * 0.78))
    kf_pose_2d(rig, "duck_low", f_start, (x0, 0.0, 0.0), face, ground=True)
    kf_pose_2d(rig, "jump_launch", f1, (x0 + (x1 - x0) * 0.25, 0.0, apex_z * 0.42), face, ground=False)
    kf_pose_2d(rig, "air_tuck", f2, (x0 + (x1 - x0) * 0.58, 0.0, apex_z), face, ground=False)
    kf_pose_2d(rig, "land_reach", f3, (x0 + (x1 - x0) * 0.85, 0.0, apex_z * 0.36), face, ground=False)
    kf_pose_2d(rig, "duck_low", f_end, (x1, 0.0, 0.0), face, hold=2, ground=True)


def apply_snappy_fcurves(
    arm_obj: bpy.types.Object,
    hit_stop_ranges: Sequence[Tuple[int, int]],
    snap_frames: Sequence[int],
) -> None:
    """Set CONSTANT interpolation inside hit-stop holds and VECTOR handles on strike snaps/launches."""
    ad = getattr(arm_obj, "animation_data", None)
    if not ad or not ad.action:
        return
    snap_set = set()
    for sf in snap_frames:
        for df in range(-3, 5):
            snap_set.add(sf + df)

    for fc in iter_action_fcurves(ad.action):
        is_pose_bone = "pose.bones" in fc.data_path
        for kp in fc.keyframe_points:
            fr = int(round(kp.co.x))
            in_hold = any(hs <= fr < he for (hs, he) in hit_stop_ranges)
            if is_pose_bone and in_hold:
                kp.interpolation = "CONSTANT"
            elif fr in snap_set:
                kp.interpolation = "BEZIER"
                kp.handle_left_type = "VECTOR"
                kp.handle_right_type = "VECTOR"


def animate_eye_state(
    eyes: Sequence[bpy.types.Object],
    state: str,
    frame: int,
) -> None:
    """Morph eye scale and inner brow-tilt angle ('normal', 'fierce', 'shock', 'overdrive')."""
    states = {
        "normal": ((0.78, 0.35, 1.38), 0.0),
        "fierce": ((0.95, 0.35, 0.85), 0.28),
        "shock": ((1.28, 0.35, 1.75), 0.0),
        "overdrive": ((1.05, 0.35, 1.15), 0.35),
    }
    sc, tilt = states.get(state, states["normal"])
    for eye in eyes:
        eye.scale = sc
        # Left eye tilts +Y inward (+X), right eye tilts -Y inward (-X)
        sign = 1.0 if eye.name.endswith("_L") or "_L" in eye.name else -1.0
        eye.rotation_euler = (0.0, sign * tilt, 0.0)
        eye.keyframe_insert("scale", frame=frame)
        eye.keyframe_insert("rotation_euler", frame=frame)


def apply_squash_stretch(
    rig: bpy.types.Object,
    frame: int,
    sx: float = 1.20,
    sz: float = 0.82,
    duration: int = 3,
) -> None:
    """Key crisp squash & stretch volume deformation on landing, jump, or dash bursts."""
    rig.scale = (1.0, 1.0, 1.0)
    rig.keyframe_insert("scale", frame=max(1, frame - 1))
    rig.scale = (sx, 1.0, sz)
    rig.keyframe_insert("scale", frame=frame)
    rig.scale = (1.0, 1.0, 1.0)
    rig.keyframe_insert("scale", frame=frame + max(1, duration))


def animate_cloth_lag(
    rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    step: int = 2,
    bone_names: Tuple[str, ...] = ("BandTail_1", "BandTail_2", "BandTail_3"),
) -> None:
    """Compute fighter velocity across [f_start, f_end] and drive trailing headband whip/lag."""
    scene = bpy.context.scene
    # Sample world positions first so setting pose bones doesn't interfere
    samples = {}
    for f in range(max(1, f_start - step), f_end + 1, step):
        scene.frame_set(f)
        samples[f] = rig.location.copy()

    history = []
    for f in range(f_start, f_end + 1, step):
        p_now = samples.get(f, rig.location)
        p_prev = samples.get(max(1, f - step), p_now)
        vx = (p_now.x - p_prev.x) / max(step, 1)
        vz = (p_now.z - p_prev.z) / max(step, 1)
        speed = math.hypot(vx, vz)
        history.append((f, vx, vz, speed))

    for f_idx, (f, vx, vz, speed) in enumerate(history):
        for seg_idx, bname in enumerate(bone_names):
            pb = rig.pose.bones.get(bname)
            if pb is None:
                continue
            # Delayed frame index for whip lag
            lag_i = max(0, f_idx - seg_idx)
            _, lv_x, lv_z, l_spd = history[lag_i]
            flutter = math.sin(f * 0.42 + seg_idx * 1.15) * (0.08 + 0.14 * min(l_spd * 3.0, 1.0))
            # Moving fast lifts tail horizontal (-X); falling whips tail upward (-X)
            lift = -0.18 - 0.55 * min(abs(lv_x) * 2.5, 0.7) - 0.45 * lv_z + flutter
            pitch = max(-1.1, min(0.75, lift * (0.85 + 0.25 * seg_idx)))
            pb.rotation_euler = (pitch, 0.0, 0.0)
            pb.keyframe_insert("rotation_euler", frame=f)


def animate_parabolic_arc(
    rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    apex_z: float,
    pose_mid: str,
    face: float,
    step: int = 3,
) -> None:
    """Insert intermediate airborne keyframes along a true parabolic gravity curve."""
    span = max(f_end - f_start, 1)
    mid_base = 0.5 * (z0 + z1)
    for f in range(f_start + step, f_end, step):
        u = (f - f_start) / span
        x = x0 + (x1 - x0) * u
        z = (1.0 - u) * z0 + u * z1 + 4.0 * u * (1.0 - u) * (apex_z - mid_base)
        kf_pose_2d(rig, pose_mid, f, (x, 0.0, z), face, ground=False)


def animate_knockback_physics(
    rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    x0: float,
    z0: float,
    x1: float,
    z1: float,
    apex_z: float,
    face: float,
    drag: float = 2.6,
    step: int = 2,
) -> None:
    """Fast-out exponential drag X + parabolic gravity Z transitioning recoil_fly -> tumble_back -> slam_flat."""
    span = max(f_end - f_start, 1)
    denom = max(1.0 - math.exp(-drag), 1e-5)
    mid_base = 0.5 * (z0 + z1)
    for f in range(f_start, f_end + 1, step):
        u = (f - f_start) / span
        e_u = (1.0 - math.exp(-drag * u)) / denom
        x = x0 + (x1 - x0) * e_u
        z = (1.0 - u) * z0 + u * z1 + 4.0 * u * (1.0 - u) * (apex_z - mid_base)
        if u < 0.35:
            pose = "recoil_fly"
        elif u < 0.88:
            pose = "tumble_back"
        else:
            pose = "slam_flat"
        kf_pose_2d(rig, pose, f, (x, 0.0, max(0.06, z)), face, ground=(u >= 0.95))
    if (f_end - f_start) % step != 0:
        kf_pose_2d(rig, "slam_flat", f_end, (x1, 0.0, max(0.06, z1)), face, ground=True)


def add_idle_rhythm(
    rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    x: float,
    face: float,
    period: int = 10,
) -> None:
    """Alternate ready_a and ready_b grounded stances every `period` frames so fighters stay alive."""
    idx = 0
    for f in range(f_start, f_end + 1, max(2, period)):
        pose = "ready_a" if idx % 2 == 0 else "ready_b"
        kf_pose_2d(rig, pose, f, (x, 0.0, 0.0), face, ground=True)
        idx += 1


def spawn_afterimage_burst(
    ghosts: Sequence[Dict[str, object]],
    source_rig: bpy.types.Object,
    f_start: int,
    f_end: int,
    scene: bpy.types.Scene,
    lag: int = 2,
) -> None:
    """Copy lagged source_rig transforms and bone rotations onto ghost clones during [f_start, f_end]."""
    if not ghosts:
        return
    max_lag = lag * len(ghosts)
    sample_start = max(1, f_start - max_lag)
    sampled: Dict[int, Tuple[Tuple[float, float, float], Tuple[float, float, float], Dict[str, Tuple[float, float, float]]]] = {}

    for f in range(sample_start, f_end + 1):
        scene.frame_set(f)
        loc = (float(source_rig.location.x), float(source_rig.location.y), float(source_rig.location.z))
        rot = (float(source_rig.rotation_euler.x), float(source_rig.rotation_euler.y), float(source_rig.rotation_euler.z))
        bones = {
            pb.name: (float(pb.rotation_euler.x), float(pb.rotation_euler.y), float(pb.rotation_euler.z))
            for pb in source_rig.pose.bones
        }
        sampled[f] = (loc, rot, bones)

    for i, g in enumerate(ghosts):
        arm = g["armature"]
        objs = [arm] + list(arm.children_recursive)
        for obj in objs:
            obj.hide_render = True
            obj.hide_viewport = True
            obj.keyframe_insert("hide_render", frame=max(1, f_start - 1))
            obj.keyframe_insert("hide_viewport", frame=max(1, f_start - 1))

            obj.hide_render = False
            obj.hide_viewport = False
            obj.keyframe_insert("hide_render", frame=f_start)
            obj.keyframe_insert("hide_viewport", frame=f_start)

            obj.hide_render = True
            obj.hide_viewport = True
            obj.keyframe_insert("hide_render", frame=f_end + 1)
            obj.keyframe_insert("hide_viewport", frame=f_end + 1)

        y_off = 0.08 * (i + 1)
        for f in range(f_start, f_end + 1, 2):
            src_f = max(sample_start, f - lag * (i + 1))
            loc, rot, bones = sampled[src_f]
            arm.location = (loc[0], loc[1] + y_off, loc[2])
            arm.rotation_euler = rot
            arm.keyframe_insert("location", frame=f)
            arm.keyframe_insert("rotation_euler", frame=f)
            for bname, brot in bones.items():
                pb = arm.pose.bones.get(bname)
                if pb is not None:
                    pb.rotation_euler = brot
                    pb.keyframe_insert("rotation_euler", frame=f)
