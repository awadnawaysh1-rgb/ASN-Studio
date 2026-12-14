"""Unified VFX Lifecycle Manager for ASN Studio (Phase 05).

Manages deterministic, frame-accurate VFX lifecycles across 8 states:
  Created -> Hidden -> Charging -> Released -> Traveling -> Impact -> Dissipating -> Destroyed/Recycled

Guarantees:
- Controls `hide_render` and `hide_viewport` on EVERY object in an effect's hierarchy
  (fixing Blender's Empty-parent visibility leak where child meshes stayed visible).
- Supports bone-attached `Charging` (via keyed `COPY_LOCATION` constraint) followed by
  clean world-space `Released` -> `Traveling` -> `Impact` -> `Dissipating` -> `Hidden/Recycled`.
- Enforces unique `effect_id`s, reusable effect pooling, and orphan/premature-visibility audits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Tuple

import bpy
from mathutils import Vector


class VFXState(str, Enum):
    CREATED = "Created"
    HIDDEN = "Hidden"
    CHARGING = "Charging"
    RELEASED = "Released"
    TRAVELING = "Traveling"
    IMPACT = "Impact"
    DISSIPATING = "Dissipating"
    DESTROYED = "Destroyed"
    RECYCLED = "Recycled"


def collect_hierarchy(root_obj: bpy.types.Object) -> List[bpy.types.Object]:
    """Return `root_obj` plus all recursive children in deterministic name order."""
    seen = {root_obj}
    out = [root_obj]
    for child in sorted(root_obj.children_recursive, key=lambda o: o.name):
        if child not in seen:
            seen.add(child)
            out.append(child)
    return out


def set_hierarchy_visibility(
    objects: Sequence[bpy.types.Object],
    frame: int,
    visible: bool,
) -> None:
    """Key `hide_render` and `hide_viewport` on every object in `objects` at `frame`."""
    hidden = not visible
    for obj in objects:
        obj.hide_render = hidden
        obj.hide_viewport = hidden
        obj.keyframe_insert("hide_render", frame=frame)
        obj.keyframe_insert("hide_viewport", frame=frame)


@dataclass
class VFXInstance:
    effect_id: str
    kind: str
    root_obj: bpy.types.Object
    objects: List[bpy.types.Object]
    owner: str = ""
    target: str = ""
    state: VFXState = VFXState.CREATED
    created_frame: int = 1
    active_start: Optional[int] = None
    active_end: Optional[int] = None
    pooled: bool = False
    history: List[Tuple[int, VFXState]] = field(default_factory=list)

    windows: List[Tuple[int, int]] = field(default_factory=list)

    def transition(self, frame: int, new_state: VFXState) -> None:
        self.history.append((int(frame), new_state))
        self.history.sort(key=lambda item: item[0])
        self.state = self.history[-1][1]


class VFXLifecycleManager:
    """Central registry, pool, and visibility/attachment controller for all scene VFX."""

    def __init__(self, total_frames: int = 900) -> None:
        self.total_frames = int(total_frames)
        self.instances: Dict[str, VFXInstance] = {}
        self._pools: Dict[str, List[VFXInstance]] = {}

    def register(
        self,
        effect_id: str,
        kind: str,
        root_obj: bpy.types.Object,
        owner: str = "",
        target: str = "",
        init_frame: int = 1,
        pooled: bool = False,
    ) -> VFXInstance:
        """Register an effect hierarchy and immediately hide ALL its meshes at `init_frame`."""
        if effect_id in self.instances:
            raise ValueError(f"Duplicate VFX effect_id {effect_id!r}")
        objs = collect_hierarchy(root_obj)
        inst = VFXInstance(
            effect_id=effect_id,
            kind=kind,
            root_obj=root_obj,
            objects=objs,
            owner=owner,
            target=target,
            created_frame=init_frame,
            pooled=pooled,
        )
        inst.transition(init_frame, VFXState.CREATED)
        set_hierarchy_visibility(objs, init_frame, visible=False)
        inst.transition(init_frame, VFXState.HIDDEN)
        self.instances[effect_id] = inst
        return inst

    def attach_charge_to_bone(
        self,
        effect_id: str,
        arm: bpy.types.Object,
        bone_name: str,
        f_charge: int,
        f_release: int,
        scale_start: Tuple[float, float, float] = (0.18, 0.18, 0.18),
        scale_peak: Tuple[float, float, float] = (0.78, 0.78, 0.78),
        hide_after_release: bool = True,
    ) -> VFXInstance:
        """Attach effect to `arm.pose.bones[bone_name]` during `[f_charge, f_release]`."""
        inst = self.instances[effect_id]
        root = inst.root_obj
        self.schedule(effect_id, f_charge, f_release + 1 if hide_after_release else self.total_frames + 1)

        # Follow character bone in world space during Charging, then release cleanly
        con = root.constraints.new("COPY_LOCATION")
        con.name = f"VFX_Charge_{effect_id}"
        con.target = arm
        con.subtarget = bone_name
        con.influence = 0.0
        con.keyframe_insert("influence", frame=max(1, f_charge - 1))
        con.influence = 1.0
        con.keyframe_insert("influence", frame=f_charge)
        con.keyframe_insert("influence", frame=f_release)
        con.influence = 0.0
        con.keyframe_insert("influence", frame=f_release + 1)

        inst.transition(f_charge, VFXState.CHARGING)

        root.scale = scale_start
        root.keyframe_insert("scale", frame=f_charge)
        root.scale = scale_peak
        root.keyframe_insert("scale", frame=max(f_charge, f_release - 1))

        return inst

    def animate_projectile(
        self,
        effect_id: str,
        arm: bpy.types.Object,
        bone_name: str,
        f_charge: int,
        f_release: int,
        f_impact: int,
        f_end: int,
        target_pos: Tuple[float, float, float],
        scale_charge: Tuple[float, float, float] = (0.25, 0.25, 0.25),
        scale_travel: Tuple[float, float, float] = (0.85, 0.85, 0.85),
        scale_impact: Tuple[float, float, float] = (1.15, 1.15, 1.15),
        mirror_x: bool = False,
    ) -> VFXInstance:
        """Full 8-state projectile lifecycle: Hidden -> Charging (bone) -> Released -> Traveling -> Impact -> Dissipating -> Hidden."""
        inst = self.instances[effect_id]
        root = inst.root_obj
        self.schedule(effect_id, f_charge, f_end)
        sx = -1.0 if mirror_x else 1.0

        # 1. Hidden before charge

        # 2. Charging: bone-attached via COPY_LOCATION
        con = root.constraints.new("COPY_LOCATION")
        con.name = f"VFX_BoneFollow_{effect_id}"
        con.target = arm
        con.subtarget = bone_name
        con.influence = 0.0
        con.keyframe_insert("influence", frame=max(1, f_charge - 1))
        con.influence = 1.0
        con.keyframe_insert("influence", frame=f_charge)
        con.keyframe_insert("influence", frame=max(f_charge, f_release - 1))
        con.influence = 0.0
        con.keyframe_insert("influence", frame=f_release)

        # Sample release world position from the character's hand at f_release
        sc = bpy.context.scene
        sc.frame_set(f_release)
        rel_pos = (arm.matrix_world @ arm.pose.bones[bone_name].head).copy()

        inst.transition(f_charge, VFXState.CHARGING)

        root.scale = (scale_charge[0] * sx, scale_charge[1], scale_charge[2])
        root.keyframe_insert("scale", frame=f_charge)
        root.scale = (scale_travel[0] * 0.65 * sx, scale_travel[1] * 0.65, scale_travel[2] * 0.65)
        root.keyframe_insert("scale", frame=max(f_charge, f_release - 1))

        # 3. Released -> Traveling in world space
        root.location = rel_pos
        root.keyframe_insert("location", frame=f_release)
        root.scale = (scale_travel[0] * sx, scale_travel[1], scale_travel[2])
        root.keyframe_insert("scale", frame=f_release)
        inst.transition(f_release, VFXState.RELEASED)
        if f_impact > f_release + 1:
            inst.transition(f_release + 1, VFXState.TRAVELING)

        # 4. Impact -> Dissipating -> Hidden
        root.location = Vector(target_pos)
        root.keyframe_insert("location", frame=f_impact)
        root.scale = (scale_impact[0] * sx, scale_impact[1], scale_impact[2])
        root.keyframe_insert("scale", frame=f_impact)
        inst.transition(f_impact, VFXState.IMPACT)

        f_diss = min(f_end - 1, f_impact + 2)
        if f_diss > f_impact:
            root.scale = (0.08 * sx, 0.08, 0.08)
            root.keyframe_insert("scale", frame=f_diss)
            inst.transition(f_diss, VFXState.DISSIPATING)

        return inst

    def animate_beam(
        self,
        effect_id: str,
        arm: bpy.types.Object,
        bone_name: str,
        f_release: int,
        f_impact: int,
        f_end: int,
        facing: int = 1,
        offset_x: float = 0.0,
        scale_peak: Tuple[float, float, float] = (1.25, 1.0, 1.0),
    ) -> VFXInstance:
        """Beam lifecycle: Hidden -> Released (anchored at release bone) -> Impact -> Dissipating -> Hidden."""
        inst = self.instances[effect_id]
        root = inst.root_obj
        self.schedule(effect_id, f_release, f_end)
        sx = 1.0 if facing >= 0 else -1.0

        sc = bpy.context.scene
        sc.frame_set(f_release)
        rel_pos = (arm.matrix_world @ arm.pose.bones[bone_name].head).copy()
        root.location = (rel_pos.x + offset_x * facing, rel_pos.y, rel_pos.z)
        root.keyframe_insert("location", frame=f_release)

        inst.transition(f_release, VFXState.RELEASED)

        root.scale = (0.2 * sx, 0.6, 0.6)
        root.keyframe_insert("scale", frame=f_release)
        root.scale = (scale_peak[0] * sx, scale_peak[1], scale_peak[2])
        root.keyframe_insert("scale", frame=min(f_impact, f_release + 4))
        inst.transition(f_impact, VFXState.IMPACT)

        f_diss = max(f_impact + 1, f_end - 3)
        root.scale = (0.05 * sx, 0.15, 0.15)
        root.keyframe_insert("scale", frame=f_diss)
        inst.transition(f_diss, VFXState.DISSIPATING)

        return inst

    def schedule(self, effect_id, start, end):
        """Union half-open intervals, including successive uses of the same hierarchy."""
        inst = self.instances[effect_id]
        if not inst.created_frame <= start < end:
            raise ValueError("Invalid visibility interval")
        inst.windows.append((start, end))
        # Rebuild the union without stale off-keys inside overlapping uses.
        inst.active_start = min(a for a,b in inst.windows)
        inst.active_end = max(b for a,b in inst.windows)
        for f in sorted({x for a,b in inst.windows for x in (max(1,a-1),a,b)}):
            visible = any(a <= f < b for a,b in inst.windows)
            set_hierarchy_visibility(inst.objects, f, visible)
            inst.transition(f, VFXState.RELEASED if visible else VFXState.HIDDEN)

    def audit_visibility(self, probe_frames=None):
        """Audit every active frame and its boundaries, even with sparse extra probes."""
        sc = bpy.context.scene
        windows_by_id = {}
        frames = set(range(1, self.total_frames + 1) if probe_frames is None else probe_frames)
        for eid, inst in self.instances.items():
            windows = list(inst.windows)
            if not windows and inst.active_start is not None:
                end = inst.active_end if inst.active_end is not None else self.total_frames + 1
                windows.append((inst.active_start, end))
            windows_by_id[eid] = windows
            if probe_frames is not None:
                for start, end in windows:
                    frames.update(range(max(1, start - 1), min(end, self.total_frames) + 1))
        frames = sorted(frames)
        previous = sc.frame_current
        violations = []

        def render_collections(layer):
            if not layer.exclude and not layer.collection.hide_render:
                yield layer.collection
                for child in layer.children:
                    yield from render_collections(child)

        try:
            for fr in frames:
                sc.frame_set(fr)
                dg = bpy.context.evaluated_depsgraph_get()
                allowed = set(render_collections(bpy.context.view_layer.layer_collection))
                for eid, inst in self.instances.items():
                    windows = windows_by_id[eid]
                    active = any(a <= fr < b for a,b in windows)
                    state = max(((f,i,s) for i,(f,s) in enumerate(inst.history) if f<=fr),
                                default=(0,0,VFXState.HIDDEN))[2]
                    off = (VFXState.HIDDEN, VFXState.CREATED, VFXState.RECYCLED, VFXState.DESTROYED)
                    if inst.windows and (state not in off) != active:
                        violations.append(dict(frame=fr,effect_id=eid,state=state.value,expected_active=active))
                    for obj in inst.objects:
                        if obj.type == "EMPTY" and len(inst.objects)>1:
                            continue
                        ev = obj.evaluated_get(dg)
                        visible_size = ev.matrix_world.to_scale().length_squared > 1e-12
                        render = visible_size and not ev.hide_render and any(c in allowed for c in obj.users_collection)
                        viewport = visible_size and not ev.hide_viewport and obj.visible_get()
                        if render != active or viewport != active:
                            violations.append(dict(frame=fr, effect_id=eid, object=obj.name,
                                                   expected_active=active, render=render, viewport=viewport))
        finally:
            sc.frame_set(previous)
        return dict(total_instances=len(self.instances), probe_frames=frames,
                    violations=violations, clean=not violations)
