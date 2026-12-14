"""Event-Driven Special Ability Adapters (30 FPS -> 60 FPS, Lifecycle-Managed).

Every spawned power hierarchy (`LP_ThunderOrb`, `LP_LightningBeam`, `FP_Fireball`,
`Kamehameha_Beam`, `Santoryu_Arc_*`) is registered in `VFXLifecycleManager` so ALL
child meshes are hidden before `f_charge` and after `f_end`, charging orbs follow
`hand.R` via `COPY_LOCATION`, and projectiles release cleanly into world space.
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

import bmesh
import bpy
from .timing import source_frame, shifted

from .character_io import load_power
from .combat_events import CombatEvent, CombatEventBus
from .rig import make_emission_material
from .vfx_lifecycle import VFXLifecycleManager


def convert_frame_30_to_fps(frame_30: float, start_frame: int, fps: int = 60, freezes=None) -> int:
    """Convert a 1-based 30 FPS ability beat offset into the target `fps` timeline."""
    return shifted(source_frame(frame_30, start_frame, fps), freezes or {})


def _target_impact_pos(
    arm: bpy.types.Object,
    target_arm: Optional[bpy.types.Object],
    frame: int,
    facing: int,
    fallback_dx: float = 3.2,
) -> Tuple[float, float, float]:
    sc = bpy.context.scene
    sc.frame_set(frame)
    if target_arm is not None:
        p = (target_arm.matrix_world @ target_arm.pose.bones["hips"].head).copy()
        return (float(p.x), float(p.y), float(p.z + 0.35))
    h = (arm.matrix_world @ arm.pose.bones["hand.R"].head).copy()
    return (float(h.x + fallback_dx * facing), float(h.y), float(h.z))


def trigger_lightning_blast(
    arm: bpy.types.Object,
    start_frame: int,
    facing: int = 1,
    fps: int = 60,
    bus: Optional[CombatEventBus] = None,
    target_arm: Optional[bpy.types.Object] = None,
    vfx_mgr: Optional[VFXLifecycleManager] = None,
    *, freezes=None,
) -> dict:
    """Volt Lightning Blast: bone-attached ThunderOrb charge -> LightningBeam release."""
    mgr = vfx_mgr if vfx_mgr is not None else VFXLifecycleManager()
    f_charge = convert_frame_30_to_fps(6, start_frame, fps, freezes)
    f_release = convert_frame_30_to_fps(21, start_frame, fps, freezes)
    f_impact = convert_frame_30_to_fps(24, start_frame, fps, freezes)
    f_end = convert_frame_30_to_fps(50, start_frame, fps, freezes)
    atk_id = f"{arm.name}_lightning_blast_{start_frame}"
    tgt_name = target_arm.name if target_arm is not None else None

    orb = load_power("LP_ThunderOrb", "2D")["root"]
    if orb is not None:
        oid = f"lp_orb_{start_frame}"
        mgr.register(oid, "LP_ThunderOrb", orb, owner=arm.name, target=tgt_name or "", init_frame=1)
        mgr.attach_charge_to_bone(
            oid, arm, "hand.R", f_charge, f_release,
            scale_start=(0.18, 0.18, 0.18), scale_peak=(0.75, 0.75, 0.75), hide_after_release=True,
        )

    beam = load_power("LP_LightningBeam", "2D")["root"]
    if beam is not None:
        bid = f"lp_beam_{start_frame}"
        mgr.register(bid, "LP_LightningBeam", beam, owner=arm.name, target=tgt_name or "", init_frame=1)
        mgr.animate_beam(
            bid, arm, "hand.R", f_release, f_impact, f_end,
            facing=facing, offset_x=0.15, scale_peak=(1.3, 1.0, 1.0),
        )

    imp_loc = _target_impact_pos(arm, target_arm, f_impact, facing, fallback_dx=2.5)
    bpy.context.scene.frame_set(f_release)
    rel_pos = tuple(float(v) for v in (arm.matrix_world @ arm.pose.bones["hand.R"].head))
    if bus is not None:
        bus.emit(CombatEvent("ability_charge", f_charge, arm.name, tgt_name, "lightning_blast", location=rel_pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("ability_release", f_release, arm.name, tgt_name, "lightning_blast", location=rel_pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("projectile_impact", f_impact, arm.name, tgt_name, "lightning_blast", location=imp_loc, direction=float(facing), attack_id=atk_id))

    return {"ability": "lightning_blast", "charge": f_charge, "release": f_release, "impact": f_impact, "end": f_end}


def trigger_fireball(
    arm: bpy.types.Object,
    start_frame: int,
    facing: int = 1,
    fps: int = 60,
    bus: Optional[CombatEventBus] = None,
    target_arm: Optional[bpy.types.Object] = None,
    vfx_mgr: Optional[VFXLifecycleManager] = None,
    *, freezes=None,
) -> dict:
    """Fire Stickman Fireball: bone-attached charge -> world-space travel -> impact -> hidden."""
    mgr = vfx_mgr if vfx_mgr is not None else VFXLifecycleManager()
    f_charge = convert_frame_30_to_fps(8, start_frame, fps, freezes)
    f_release = convert_frame_30_to_fps(23, start_frame, fps, freezes)
    f_impact = convert_frame_30_to_fps(29, start_frame, fps, freezes)
    f_end = convert_frame_30_to_fps(46, start_frame, fps, freezes)
    atk_id = f"{arm.name}_fireball_{start_frame}"
    tgt_name = target_arm.name if target_arm is not None else None

    imp_loc = _target_impact_pos(arm, target_arm, f_impact, facing, fallback_dx=3.2)
    fb = load_power("FP_Fireball", "2D")["root"]
    if fb is not None:
        fid = f"fp_fireball_{start_frame}"
        mgr.register(fid, "FP_Fireball", fb, owner=arm.name, target=tgt_name or "", init_frame=1)
        mgr.animate_projectile(
            fid, arm, "hand.R", f_charge, f_release, f_impact, f_end,
            target_pos=imp_loc,
            scale_charge=(0.22, 0.22, 0.22),
            scale_travel=(0.85, 0.85, 0.85),
            scale_impact=(1.15, 1.15, 1.15),
            mirror_x=(facing >= 0),
        )

    bpy.context.scene.frame_set(f_release)
    rel_pos = tuple(float(v) for v in (arm.matrix_world @ arm.pose.bones["hand.R"].head))
    if bus is not None:
        bus.emit(CombatEvent("ability_charge", f_charge, arm.name, tgt_name, "fireball", location=rel_pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("ability_release", f_release, arm.name, tgt_name, "fireball", location=rel_pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("projectile_impact", f_impact, arm.name, tgt_name, "fireball", location=imp_loc, direction=float(facing), attack_id=atk_id))

    return {"ability": "fireball", "charge": f_charge, "release": f_release, "impact": f_impact, "end": f_end}


def trigger_kamehameha(
    arm: bpy.types.Object,
    start_frame: int,
    facing: int = 1,
    fps: int = 60,
    bus: Optional[CombatEventBus] = None,
    target_arm: Optional[bpy.types.Object] = None,
    vfx_mgr: Optional[VFXLifecycleManager] = None,
    *, freezes=None,
) -> dict:
    """Goku Kamehameha adapter (30 -> 60 fps, lifecycle-managed, zero sparks)."""
    mgr = vfx_mgr if vfx_mgr is not None else VFXLifecycleManager()
    f_charge = convert_frame_30_to_fps(14, start_frame, fps, freezes)
    f_release = convert_frame_30_to_fps(43, start_frame, fps, freezes)
    f_impact = convert_frame_30_to_fps(48, start_frame, fps, freezes)
    f_end = convert_frame_30_to_fps(80, start_frame, fps, freezes)
    atk_id = f"{arm.name}_kamehameha_{start_frame}"
    tgt_name = target_arm.name if target_arm is not None else None

    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.22, radius2=0.22, depth=5.5)
    me = bpy.data.meshes.new(f"Kamehameha_Beam_{start_frame}_Mesh")
    bm.to_mesh(me)
    bm.free()
    beam = bpy.data.objects.new(f"Kamehameha_Beam_{start_frame}", me)
    beam.data.materials.append(make_emission_material("Kamehameha_Mat", (0.2, 0.78, 1.0, 1.0), strength=5.0))
    bpy.context.scene.collection.objects.link(beam)
    beam.rotation_euler = (0.0, math.radians(90.0 if facing >= 0 else -90.0), 0.0)

    bid = f"goku_beam_{start_frame}"
    mgr.register(bid, "Kamehameha_Beam", beam, owner=arm.name, target=tgt_name or "", init_frame=1)
    mgr.animate_beam(bid, arm, "hand.R", f_release, f_impact, f_end, facing=facing, offset_x=2.75, scale_peak=(1.1, 1.1, 1.0))

    bpy.context.scene.frame_set(f_release)
    rel_pos = tuple(float(v) for v in (arm.matrix_world @ arm.pose.bones["hand.R"].head))
    imp_loc = _target_impact_pos(arm, target_arm, f_impact, facing, fallback_dx=2.5)
    if bus is not None:
        bus.emit(CombatEvent("ability_charge", f_charge, arm.name, tgt_name, "kamehameha", location=rel_pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("ability_release", f_release, arm.name, tgt_name, "kamehameha", location=rel_pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("projectile_impact", f_impact, arm.name, tgt_name, "kamehameha", location=imp_loc, direction=float(facing), attack_id=atk_id))

    return {"ability": "kamehameha", "charge": f_charge, "release": f_release, "impact": f_impact, "end": f_end}


def trigger_santoryu(
    arm: bpy.types.Object,
    start_frame: int,
    facing: int = 1,
    fps: int = 60,
    bus: Optional[CombatEventBus] = None,
    target_arm: Optional[bpy.types.Object] = None,
    vfx_mgr: Optional[VFXLifecycleManager] = None,
    *, freezes=None,
) -> dict:
    """Zoro Santoryu adapter (30 -> 60 fps, lifecycle-managed 3-slash arcs)."""
    mgr = vfx_mgr if vfx_mgr is not None else VFXLifecycleManager()
    f_charge = convert_frame_30_to_fps(14, start_frame, fps, freezes)
    f_release = convert_frame_30_to_fps(42, start_frame, fps, freezes)
    f_impact = convert_frame_30_to_fps(46, start_frame, fps, freezes)
    f_end = convert_frame_30_to_fps(70, start_frame, fps, freezes)
    atk_id = f"{arm.name}_santoryu_{start_frame}"
    tgt_name = target_arm.name if target_arm is not None else None

    mat = make_emission_material("Santoryu_SlashMat", (0.28, 1.0, 0.45, 1.0), strength=6.0)
    for idx, angle in enumerate((-35.0, 0.0, 35.0)):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        me = bpy.data.meshes.new(f"Santoryu_Arc_{start_frame}_{idx}_Mesh")
        bm.to_mesh(me)
        bm.free()
        slash = bpy.data.objects.new(f"Santoryu_Arc_{start_frame}_{idx}", me)
        slash.data.materials.append(mat)
        bpy.context.scene.collection.objects.link(slash)
        slash.rotation_euler = (0.0, math.radians(angle), 0.0)
        sid = f"zoro_slash_{start_frame}_{idx}"
        mgr.register(sid, "Santoryu_Arc", slash, owner=arm.name, target=tgt_name or "", init_frame=1)
        mgr.animate_beam(sid, arm, "hand.R", f_impact, f_impact + 2, f_end, facing=facing, offset_x=0.6, scale_peak=(2.2, 0.05, 0.06))

    bpy.context.scene.frame_set(f_impact)
    pos = tuple(float(v) for v in (arm.matrix_world @ arm.pose.bones["hand.R"].head))
    if bus is not None:
        bus.emit(CombatEvent("ability_charge", f_charge, arm.name, tgt_name, "santoryu", location=pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("ability_release", f_release, arm.name, tgt_name, "santoryu", location=pos, direction=float(facing), attack_id=atk_id))
        bus.emit(CombatEvent("impact", f_impact, arm.name, tgt_name, "santoryu", location=pos, direction=float(facing), attack_id=atk_id))

    return {"ability": "santoryu", "charge": f_charge, "release": f_release, "impact": f_impact, "end": f_end}


ABILITY_ADAPTERS: Dict[str, callable] = {
    "lightning_blast": trigger_lightning_blast,
    "fireball": trigger_fireball,
    "kamehameha": trigger_kamehameha,
    "santoryu": trigger_santoryu,
}


def trigger_ability(
    ability_name: str,
    arm: bpy.types.Object,
    start_frame: int,
    facing: int = 1,
    fps: int = 60,
    bus: Optional[CombatEventBus] = None,
    target_arm: Optional[bpy.types.Object] = None,
    vfx_mgr: Optional[VFXLifecycleManager] = None,
    *, freezes=None,
) -> dict:
    """Dispatch any registered special ability adapter by name."""
    key = ability_name.strip().lower()
    if key not in ABILITY_ADAPTERS:
        raise KeyError(f"Unknown ability {ability_name!r}; expected one of {sorted(ABILITY_ADAPTERS)}")
    return ABILITY_ADAPTERS[key](arm, start_frame, facing=facing, fps=fps, bus=bus, target_arm=target_arm, vfx_mgr=vfx_mgr, freezes=freezes)
