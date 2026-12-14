"""Paired Combat Interactions, Dynamic Spacing & Continuous Flow (Phase 07.2).

Reuses Animation Library V3.1, battle_core collision profiles, and CombatEventBus
to synchronize attacker and defender poses, eliminate idle resets, and ensure
physically justified contact and knockback.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import bpy
from mathutils import Quaternion

from . import animation_library_v2 as v2
from . import animation_library_v3 as v3
from .battle_core import (
    _clip_length,
    apply_synchronized_hit_stop,
    evaluate_combat_hits,
    get_collision_profile,
)


TIMING_PROFILES: Dict[str, dict] = {
    "fast_strike": {
        "speed": 1.15,
        "contact_hold": 1,
        "cadence": 1,
        "blend": 4,
    },
    "heavy_strike": {
        "speed": 1.0,
        "contact_hold": 2,
        "cadence": 1,
        "blend": 4,
    },
    "kick_impact": {
        "speed": 1.0,
        "contact_hold": 3,
        "cadence": 1,
        "blend": 4,
    },
    "counter_exchange": {
        "speed": 1.10,
        "contact_hold": 2,
        "cadence": 1,
        "blend": 4,
    },
    "knockback_heavy": {
        "speed": 1.0,
        "contact_hold": 2,
        "cadence": 2,
        "blend": 3,
    },
}

# Approximate horizontal reach (meters) from attacker pelvis to striking limb at contact.
ATTACK_REACH: Dict[str, float] = {
    "jab": 1.25,
    "punch": 1.25,
    "cross_punch": 1.38,
    "heavy_punch": 1.52,
    "uppercut": 1.22,
    "kick": 1.42,
    "roundhouse_kick": 1.45,
    "side_kick": 1.50,
    "air_attack": 1.35,
}


@dataclass(frozen=True)
class PairedInteraction:
    name: str
    attacker_clip: str
    defender_clip: str
    timing_profile: str
    reaction_lead: int = 3
    expect_hit: bool = True
    allow_knockback: bool = False
    description: str = ""


PAIR_INTERACTIONS: Dict[str, PairedInteraction] = {
    "punch_hit_reaction": PairedInteraction(
        name="punch_hit_reaction",
        attacker_clip="cross_punch",
        defender_clip="hit_reaction",
        timing_profile="fast_strike",
        reaction_lead=2,
        expect_hit=True,
        description="Body punch connecting into torso hit reaction.",
    ),
    "punch_block": PairedInteraction(
        name="punch_block",
        attacker_clip="jab",
        defender_clip="block",
        timing_profile="fast_strike",
        reaction_lead=4,
        expect_hit=True,
        description="Fast opening punch absorbed by raised guard.",
    ),
    "block_counter": PairedInteraction(
        name="block_counter",
        attacker_clip="cross_punch",
        defender_clip="dodge",
        timing_profile="counter_exchange",
        reaction_lead=3,
        expect_hit=False,
        description="Defender parries/blocks then counterattacks while opponent dodges.",
    ),
    "kick_knockback": PairedInteraction(
        name="kick_knockback",
        attacker_clip="roundhouse_kick",
        defender_clip="knockback",
        timing_profile="kick_impact",
        reaction_lead=1,
        expect_hit=True,
        allow_knockback=True,
        description="Clean kick contact driving physically justified knockback.",
    ),
    "dodge_counter": PairedInteraction(
        name="dodge_counter",
        attacker_clip="uppercut",
        defender_clip="hit_reaction",
        timing_profile="counter_exchange",
        reaction_lead=2,
        expect_hit=True,
        description="Evade followed immediately by close-range counterattack.",
    ),
    "heavy_punch_stagger": PairedInteraction(
        name="heavy_punch_stagger",
        attacker_clip="heavy_punch",
        defender_clip="hit_reaction",
        timing_profile="heavy_strike",
        reaction_lead=2,
        expect_hit=True,
        description="Heavy body punch causing stagger.",
    ),
    "air_attack_defense": PairedInteraction(
        name="air_attack_defense",
        attacker_clip="air_attack",
        defender_clip="block",
        timing_profile="heavy_strike",
        reaction_lead=4,
        expect_hit=True,
        description="Aerial strike met with upward guard.",
    ),
}


@dataclass
class FighterTrack:
    name: str
    rig_name: str
    x: float
    facing: int
    frame: int = 1
    steps: List[dict] = field(default_factory=list)
    events: List[dict] = field(default_factory=list)


class DynamicSpacingSolver:
    """Computes approach, contact, and recovery distances from collision profiles."""

    @staticmethod
    def ideal_pelvis_gap(attacker_rig_name: str, defender_rig_name: str, attack_clip: str) -> float:
        reach = ATTACK_REACH.get(attack_clip, 1.35)
        # Target clean contact zone: edge_gap ~ +0.08m (inside [-0.15, +0.45] without penetration)
        dfn_r = 0.42 if "Fire" in defender_rig_name else 0.34
        return reach + dfn_r + 0.08

    @staticmethod
    def step_to_gap(
        mover: FighterTrack,
        other: FighterTrack,
        desired_gap: float,
        max_step_frames: int = 36,
    ) -> None:
        cur_gap = abs(other.x - mover.x)
        delta = cur_gap - desired_gap
        if abs(delta) < 0.18:
            return
        if delta > 1.25:
            step = {"clip": "forward_dash", "speed": 1.25, "blend": 4, "end_at": min(42, max_step_frames)}
        elif delta > 0.18:
            step = {"clip": "step_fwd", "speed": 1.15, "blend": 4}
        else:
            step = {"clip": "step_back", "speed": 1.15, "blend": 4}
        n, clip_obj = _clip_length(step, 60)
        trav = float(clip_obj.travel) * mover.facing
        mover.x += trav
        mover.steps.append(step)
        mover.frame += n


class PairedChoreographer:
    """Builds continuous, paired combat exchanges without repetitive neutral idle resets."""

    def __init__(self, volt: FighterTrack, fire: FighterTrack, fps: int = 60) -> None:
        self.volt = volt
        self.fire = fire
        self.fps = fps
        self.paired_log: List[dict] = []

    def _push(self, f: FighterTrack, step: dict, role: str) -> Tuple[int, int]:
        if "hold" in step:
            n = int(step["hold"])
            s0, s1 = f.frame, f.frame + n - 1
            f.steps.append({"hold": n})
            f.events.append({
                "role": role, "clip": "hold", "start": s0, "end": s1,
                "x_start": round(f.x, 3), "x_end": round(f.x, 3),
            })
            f.frame += n
            return s0, s1
        n, clip_obj = _clip_length(step, self.fps)
        s0 = f.frame  # The baker blends in place, without overlapping clips.
        s1 = s0 + n - 1
        x0 = f.x
        trav = 0.0 if step.get("in_place") else float(clip_obj.travel) * f.facing
        f.x += trav
        f.steps.append(dict(step))
        f.events.append({
            "role": role,
            "clip": step["clip"],
            "start": s0,
            "end": s1,
            "x_start": round(x0, 3),
            "x_end": round(f.x, 3),
        })
        f.frame = s1 + 1
        return s0, s1

    def _sync(self, hold_clip: str = "parry") -> None:
        diff = self.volt.frame - self.fire.frame
        if diff > 2:
            self._push(self.fire, {"hold": diff}, role="sync")
        elif diff < -2:
            self._push(self.volt, {"hold": -diff}, role="sync")

    def build_8s_golden_v2(self, target_frames: int = 480) -> dict:
        """Build the 11-beat 8-second (480 frames @ 60 FPS) continuous Volt vs Fire exchange."""
        # 1. Both fighters approach actively (no static idle)
        self._push(self.volt, {"clip": "forward_dash", "speed": 1.15, "blend": 4, "end_at": 44}, "approach")
        self._push(self.fire, {"clip": "walk", "speed": 1.25, "blend": 4, "end_at": 44}, "approach")
        self._sync()

        # 2-3. Volt fast punch -> Fire blocks
        self._push(self.volt, {"clip": "jab", "speed": 1.05, "blend": 4, "smear": True}, "fast_punch")
        self._push(self.fire, {"clip": "block", "speed": 1.10, "blend": 4, "end_at": 30, "in_place": True}, "block")
        self._sync()

        # 4-5. Fire counterattacks (in_place lunge) -> Volt dodges
        self._push(self.fire, {"clip": "cross_punch", "speed": 1.05, "blend": 4, "smear": True, "in_place": True}, "fire_counter")
        self._push(self.volt, {"clip": "dodge", "speed": 1.05, "blend": 4, "end_at": 34, "in_place": True}, "volt_dodge")
        self._sync()

        # 6-7. Volt lands body punch (in_place so spacing stays ~1.94m) -> Fire staggers
        self._push(self.volt, {"clip": "heavy_punch", "speed": 1.0, "blend": 4, "smear": True, "in_place": True}, "body_punch")
        self._push(self.fire, {"clip": "hit_reaction", "speed": 0.95, "blend": 3, "in_place": True}, "fire_stagger")
        self._sync()

        # 8-9. Fire attempts a kick -> Volt evades, then counter-kicks Fire into knockback AT impact
        self._push(self.fire, {"clip": "side_kick", "speed": 0.95, "blend": 4, "in_place": True}, "fire_kick_attempt")
        self._push(self.volt, {"clip": "dodge", "speed": 1.15, "blend": 4, "end_at": 30, "in_place": True}, "volt_evade_kick")
        self._sync()

        # Volt closes in and lands roundhouse_kick -> Fire enters knockback AT contact!
        self._push(self.volt, {"clip": "step_fwd", "speed": 1.4, "blend": 4, "in_place": False}, "volt_step_in_1")
        self._push(self.volt, {"clip": "step_fwd", "speed": 1.4, "blend": 4, "in_place": False}, "volt_step_in_2")
        self._push(self.volt, {"clip": "roundhouse_kick", "speed": 1.0, "blend": 4, "smear": True}, "volt_counter_kick")
        self._push(self.fire, {"clip": "parry", "speed": 0.85, "blend": 4, "end_at": 32, "in_place": True}, "fire_off_balance")
        self._push(self.fire, {"hold": 34}, "fire_hold_for_kick")
        self._push(self.fire, {"clip": "knockback", "speed": 1.0, "blend": 3, "in_place": False}, "fire_knockback")
        self._sync()

        # 10-11. Both fighters recover smoothly into active combat readiness
        self._push(self.volt, {"clip": "step_back", "speed": 1.0, "blend": 5, "in_place": False}, "volt_recover")
        self._push(self.fire, {"clip": "recovery", "speed": 1.0, "blend": 4, "in_place": False}, "fire_recover")
        self._sync()

        # Pad remaining frames cleanly to target_frames (480) with active guard/combat_idle
        rem_v = target_frames - self.volt.frame + 1
        rem_f = target_frames - self.fire.frame + 1
        if rem_v > 6:
            self._push(self.volt, {"clip": "combat_idle", "end_at": rem_v, "blend": 6, "in_place": True}, "ready")
        if rem_f > 6:
            self._push(self.fire, {"clip": "combat_idle", "end_at": rem_f, "blend": 6, "in_place": True}, "ready")

        return {
            "fps": self.fps,
            "target_frames": target_frames,
            "volt_steps": self.volt.steps,
            "fire_steps": self.fire.steps,
            "volt_timeline": self.volt.events,
            "fire_timeline": self.fire.events,
        }


def apply_momentum_and_recoil(
    arm: bpy.types.Object,
    impact_frames: Sequence[int],
    recoil_sign: int = -1,
    total_frames: int = 480,
    recoil_deg: float = 8.0,
) -> int:
    """Add subtle torso follow-through / impact recoil at confirmed hit frames without breaking foot IK."""
    sc = bpy.context.scene
    pb_spine = arm.pose.bones.get("spine") or arm.pose.bones.get("chest")
    if pb_spine is None:
        return 0
    edited = 0
    for f0 in impact_frames:
        for offset, weight in ((0, 0.35), (2, 1.0), (5, 0.45), (9, 0.0)):
            fr = min(total_frames, max(1, int(f0) + offset))
            sc.frame_set(fr)
            ang = math.radians(recoil_deg * weight) * recoil_sign
            pb_spine.rotation_quaternion = pb_spine.rotation_quaternion @ Quaternion((0.0, 1.0, 0.0), ang)
            pb_spine.keyframe_insert("rotation_quaternion", frame=fr, group=pb_spine.name)
            edited += 1
    return edited
