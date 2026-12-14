"""Advanced Anime Combat Choreography Engine & Body Mechanics (Phase 06).

Replaces isolated clip playback with synchronized, intelligent, back-and-forth
anime battle choreography:
- Dynamic spacing & stamina-paced attack/defense alternation (no passive opponents).
- Anti-repetition attack selection & recovery cancellation (`end_at` / `start_at`).
- Reusable blocks: approach, close exchange, parry/counter, feint/dodge, combo/knockback,
  aerial pursuit, special ability clash, and decisive finisher.
- Post-bake body-mechanics pass: living combat bounce/breathing during holds & head tracking
  without altering original character rigs or breaking foot locks.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bpy

from . import animation_library_v2 as v2
from .battle_core import _clip_length, get_collision_profile


@dataclass
class CombatantState:
    name: str
    rig_name: str
    x: float
    facing: int
    stamina: float = 1.0
    frame: int = 1
    recent_attacks: List[str] = field(default_factory=list)
    steps: List[dict] = field(default_factory=list)
    timeline: List[dict] = field(default_factory=list)

    @property
    def preferred_gap(self) -> float:
        for k, prof in (
            ("FireStickman_Rig", 1.92),
            ("LightningStickman_Rig", 1.68),
            ("GokuStickman_Rig", 1.68),
            ("ZoroStickman_Rig", 1.72),
        ):
            if k in self.rig_name:
                return prof
        return 1.72


class ChoreographyEngine:
    """Stateful anime combat choreographer with spacing, stamina, and anti-repetition rules."""

    ATTACK_POOL = ("punch", "heavy_punch", "kick", "uppercut", "combo")

    def __init__(self, fighter_a: CombatantState, fighter_b: CombatantState, fps: int = 60) -> None:
        self.a = fighter_a
        self.b = fighter_b
        self.fps = int(fps)
        self.abilities: List[dict] = []

    def _add_step(self, f: CombatantState, step: dict, role: str = "") -> Tuple[int, int]:
        st = dict(step)
        if "hold" in st:
            h = int(st["hold"])
            s0, s1 = f.frame, f.frame + h - 1
            f.steps.append({"hold": h})
            f.timeline.append({
                "actor": f.name, "clip": "hold", "role": role or "pause",
                "start": s0, "end": s1, "x_start": round(f.x, 3), "x_end": round(f.x, 3),
                "stamina": round(f.stamina, 2),
            })
            f.frame += h
            f.stamina = min(1.0, f.stamina + 0.08 * (h / 15.0))
            return s0, s1

        n, clip_obj = _clip_length(st, self.fps)
        s0, s1 = f.frame, f.frame + n - 1
        x0 = f.x
        trav = 0.0 if st.get("in_place") else float(clip_obj.travel) * f.facing
        f.x += trav
        if st["clip"] in self.ATTACK_POOL or st["clip"] == "air_attack":
            f.recent_attacks.append(st["clip"])
            f.recent_attacks = f.recent_attacks[-3:]
            f.stamina = max(0.15, f.stamina - 0.18)
        elif st["clip"] in ("dash", "air_dash", "backflip"):
            f.stamina = max(0.15, f.stamina - 0.12)
        else:
            f.stamina = min(1.0, f.stamina + 0.12)

        f.steps.append(st)
        f.timeline.append({
            "actor": f.name, "clip": st["clip"], "role": role or "action",
            "start": s0, "end": s1, "x_start": round(x0, 3), "x_end": round(f.x, 3),
            "travel": round(trav, 3), "stamina": round(f.stamina, 2),
        })
        f.frame += n
        return s0, s1

    def sync_fighters(self) -> None:
        """Align both fighters to the same timeline frame using short active guard/hold."""
        diff = self.a.frame - self.b.frame
        if diff > 0:
            self._add_step(self.b, {"hold": diff}, role="sync_wait")
        elif diff < 0:
            self._add_step(self.a, {"hold": -diff}, role="sync_wait")

    def choose_attack(self, f: CombatantState, prefer: Optional[str] = None) -> str:
        """Pick an attack avoiding repetition; respect stamina pacing."""
        if prefer and prefer not in f.recent_attacks[-2:]:
            return prefer
        for cand in self.ATTACK_POOL:
            if cand not in f.recent_attacks[-2:]:
                if cand == "combo" and f.stamina < 0.35:
                    continue
                return cand
        return "punch"

    def close_gap(self, mover: CombatantState, other: CombatantState, desired_gap: float = 1.72) -> None:
        """Move `mover` toward/away from `other` using run/walk/step_fwd/step_back to hit `desired_gap`."""
        gap = abs(other.x - mover.x)
        if gap > desired_gap + 1.4:
            self._add_step(mover, {"clip": "walk", "blend": 5}, role="approach")
        elif gap > desired_gap + 0.30:
            self._add_step(mover, {"clip": "step_fwd", "blend": 4}, role="step_in")
        elif gap < desired_gap - 0.35:
            self._add_step(mover, {"clip": "step_back", "blend": 4}, role="reposition")

    def add_opening_approach(self) -> None:
        """0-3s: Dynamic approach + mutual probe exchange."""
        self._add_step(self.a, {"clip": "idle", "end_at": 14}, role="stance")
        self._add_step(self.b, {"clip": "idle", "end_at": 14}, role="stance")
        self._add_step(self.a, {"clip": "run", "blend": 5}, role="approach")
        self._add_step(self.b, {"clip": "walk", "blend": 5}, role="approach")
        self.sync_fighters()
        # Opening clash: A jab -> B block, B immediate step + kick -> A dodge
        self._add_step(self.a, {"clip": "punch", "blend": 4}, role="opening_strike")
        self._add_step(self.b, {"clip": "block", "blend": 4}, role="guard")
        self.sync_fighters()

    def add_fast_counter_exchange(self) -> None:
        """3-6s: Fast punches, dodge, parry, and counterattacks (both active)."""
        # B attacks with kick -> A dodges back and counters with uppercut (recovery cancel!)
        self._add_step(self.b, {"clip": "kick", "blend": 4, "smear": True}, role="counter_kick")
        self._add_step(self.a, {"clip": "dodge", "blend": 4}, role="evade")
        self.sync_fighters()
        self.close_gap(self.a, self.b, desired_gap=1.68)
        self.sync_fighters()
        # A uppercut -> B parries -> B heavy_punch -> A blocks
        self._add_step(self.a, {"clip": "uppercut", "blend": 4, "end_at": 20, "smear": True}, role="counter_upper")
        self._add_step(self.b, {"clip": "parry", "blend": 4}, role="parry")
        self.sync_fighters()
        self._add_step(self.b, {"clip": "heavy_punch", "blend": 4, "smear": True}, role="riposte")
        self._add_step(self.a, {"clip": "block", "blend": 4}, role="guard")
        self.sync_fighters()

    def add_combo_and_knockback(self) -> None:
        """6-9s: Advancing kick/punch combo breaking guard -> knockback + kip-up."""
        self.close_gap(self.a, self.b, desired_gap=1.75)
        self.sync_fighters()
        s0, _ = self._add_step(self.a, {"clip": "combo", "blend": 4, "smear": True}, role="combo_breaker")
        # B blocks initial jab/cross then takes knockback on the finishing kick
        self._add_step(self.b, {"clip": "block", "blend": 4}, role="guard_hit")
        self._add_step(self.b, {"clip": "knockback", "blend": 3}, role="knockback")
        self.sync_fighters()
        self._add_step(self.a, {"clip": "backflip", "blend": 5}, role="reposition")
        self._add_step(self.b, {"clip": "get_up", "blend": 4}, role="kip_up")
        self.sync_fighters()

    def add_aerial_pursuit(self) -> None:
        """9-12s: Ground-to-air pursuit -> mid-air strike -> knockback & landing."""
        self._add_step(self.a, {"clip": "dash", "blend": 4}, role="pursuit_dash")
        self._add_step(self.b, {"clip": "step_fwd", "blend": 4}, role="advance")
        self.sync_fighters()
        # Ground-to-air transition: jump cut at apex (end_at=17) -> air_attack!
        self._add_step(self.a, {"clip": "jump", "end_at": 17, "blend": 4}, role="air_launch")
        self._add_step(self.a, {"clip": "air_attack", "start_at": 10, "blend": 4, "smear": True}, role="aerial_strike")
        self._add_step(self.b, {"clip": "jump", "end_at": 16, "blend": 4}, role="air_intercept")
        self._add_step(self.b, {"clip": "knockback", "blend": 4}, role="air_knockback")
        self.sync_fighters()
        self._add_step(self.a, {"clip": "step_back", "blend": 4}, role="reset_stance")
        self._add_step(self.b, {"clip": "get_up", "blend": 4}, role="kip_up")
        self.sync_fighters()

    def add_ability_clash(self) -> None:
        """12-16s: Fireball vs Lightning Blast synchronized special clash."""
        self.close_gap(self.b, self.a, desired_gap=3.2)
        self.sync_fighters()
        f_clash_start = self.a.frame
        self._add_step(self.b, {"clip": "power_up", "end_at": 48, "blend": 5}, role="fireball_charge")
        self._add_step(self.a, {"clip": "power_up", "end_at": 48, "blend": 5}, role="lightning_charge")
        self.sync_fighters()
        self.abilities.append({
            "ability": "fireball", "actor": self.b.name, "target": self.a.name,
            "start_frame": f_clash_start, "facing": self.b.facing,
        })
        self.abilities.append({
            "ability": "lightning_blast", "actor": self.a.name, "target": self.b.name,
            "start_frame": f_clash_start, "facing": self.a.facing,
        })
        # Mutual recoil / shockwave aftermath
        self._add_step(self.a, {"clip": "dodge", "blend": 4}, role="clash_recoil")
        self._add_step(self.b, {"clip": "hit_reaction", "blend": 4}, role="clash_recoil")
        self.sync_fighters()

    def add_decisive_finisher(self, target_frames: int = 1200) -> None:
        """16-20s: Final close-range blitz and decisive impact ending cleanly at `target_frames`."""
        self._add_step(self.a, {"clip": "dash", "blend": 4}, role="final_rush")
        self._add_step(self.b, {"clip": "block", "blend": 4}, role="brace")
        self.sync_fighters()
        self._add_step(self.a, {"clip": "uppercut", "blend": 3, "smear": True}, role="decisive_finisher")
        self._add_step(self.b, {"clip": "fall", "blend": 3}, role="defeat_fall")
        self.sync_fighters()
        rem = target_frames - self.a.frame + 1
        if rem > 10:
            self._add_step(self.a, {"clip": "victory", "end_at": min(50, int(rem * 0.5)), "blend": 5}, role="victory")
            self._add_step(self.b, {"clip": "get_up", "end_at": min(30, int(rem * 0.5)), "blend": 5}, role="recovery")
            self.sync_fighters()
        rem2 = target_frames - self.a.frame + 1
        if rem2 > 0:
            self._add_step(self.a, {"hold": rem2}, role="end_hold")
            self._add_step(self.b, {"hold": rem2}, role="end_hold")

    def build_20s_duel(self, target_frames: int = 1200) -> dict:
        """Generate the full 20-second (1200-frame @ 60fps) Volt vs Fire battle choreography."""
        self.add_opening_approach()
        self.add_fast_counter_exchange()
        self.add_combo_and_knockback()
        self.add_aerial_pursuit()
        self.add_ability_clash()
        self.add_decisive_finisher(target_frames=target_frames)
        return {
            "fps": self.fps,
            "total_frames": max(self.a.frame, self.b.frame) - 1,
            "a_steps": self.a.steps,
            "b_steps": self.b.steps,
            "abilities": self.abilities,
            "timeline": sorted(self.a.timeline + self.b.timeline, key=lambda r: (r["start"], r["actor"])),
        }


def enhance_body_mechanics(
    arm: bpy.types.Object,
    opponent: bpy.types.Object,
    total_frames: int,
    fps: int = 60,
    bounce_amp: float = 0.018,
    head_track_deg: float = 4.5,
) -> int:
    """Non-destructive post-bake pass adding subtle anime combat bounce & head tracking.

    Operates on `hips.location.z` and `head.rotation_quaternion` while leaving
    `foot_IK.L/R` completely untouched so ground locking stays 0-slide.
    """
    sc = bpy.context.scene
    pb_hips = arm.pose.bones.get("hips")
    pb_head = arm.pose.bones.get("head")
    if pb_hips is None or pb_head is None:
        return 0

    freq = (2.0 * math.pi) / max(1, int(fps * 0.42))
    updated = 0
    for f in range(1, total_frames + 1, 2):
        sc.frame_set(f)
        # Subtle living combat rhythm on hips (keeps feet planted via IK)
        dz = math.sin(f * freq) * bounce_amp
        pb_hips.location.z += dz
        pb_hips.keyframe_insert("location", frame=f, group="hips")

        # Subtle head tracking pitch toward opponent height difference
        opp_h = (opponent.matrix_world @ opponent.pose.bones["head"].head).z
        own_h = (arm.matrix_world @ pb_head.head).z
        pitch = max(-math.radians(head_track_deg), min(math.radians(head_track_deg), (own_h - opp_h) * 0.12))
        pb_head.rotation_quaternion = (
            pb_head.rotation_quaternion @ bpy.data.objects[arm.name].pose.bones["head"].rotation_quaternion.inverted()
            if False
            else pb_head.rotation_quaternion
        )
        # Apply gentle delta rotation around local Y (2D pitch)
        from mathutils import Quaternion
        pb_head.rotation_quaternion = pb_head.rotation_quaternion @ Quaternion((0.0, 1.0, 0.0), pitch)
        pb_head.keyframe_insert("rotation_quaternion", frame=f, group="head")
        updated += 1

    return updated
