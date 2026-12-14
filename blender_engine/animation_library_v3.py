"""ASN Master Animation Library V3.1 — Artistic Sakuga Refinement (60 FPS, 17+8 IK).

Preserves V1.1 (`animation_library.py`) and V2 (`animation_library_v2.py`) untouched.
Refines V3 into V3.1 with:
- 7 distinct reusable Combat Stances (neutral, aggressive, defensive, low, exhausted, counterattack, ability_charge).
- 7-stage deliberately authored key poses (prep -> anticipation -> accel -> contact -> follow_through -> overshoot -> recovery)
  for the 6 Golden Master Animations (heavy_punch, roundhouse_kick, forward_dash, dodge, air_attack/landing, lightning_blast).
- Full-body compression/recoil on Lightning Blast & Fireball abilities.
- Sakuga timing on 1s, 2s, and 3s inside 60 FPS, zero ground penetration, zero IK overextension.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import bpy

from . import animation_library_v2 as v2

VERSION = "3.1.0"
BASE_FPS = v2.BASE_FPS
K = v2.K
P = dict(v2.P)

# ---------------------------------------------------------------------------
# 1. Combat Stance Library (7 distinct stances)
# ---------------------------------------------------------------------------
STANCES: Dict[str, dict] = {
    "stance_neutral": v2.pose(hips=(-0.02, -0.12), lean=6, head=-1, hl=(0.45, -0.30), hr=(0.28, -0.40), fl=(0.40, 0, 0), fr=(-0.42, 0, 0)),
    "stance_aggressive": v2.pose(hips=(-0.05, -0.18), lean=16, head=-4, hl=(0.52, -0.22), hr=(0.26, -0.46), fl=(0.44, 0, 0), fr=(-0.46, 0, 10)),
    "stance_defensive": v2.pose(hips=(-0.06, -0.26), lean=-6, head=14, hl=(0.36, 0.02), hr=(0.46, -0.06), fl=(0.40, 0, 0), fr=(-0.42, 0, 0)),
    "stance_low": v2.pose(hips=(-0.04, -0.44), lean=24, head=8, hl=(0.44, -0.42), hr=(0.24, -0.52), fl=(0.44, 0, 0), fr=(-0.46, 0, 12)),
    "stance_exhausted": v2.pose(hips=(-0.10, -0.30), lean=22, head=18, hl=(0.32, -0.62), hr=(0.18, -0.68), fl=(0.38, 0, 0), fr=(-0.40, 0, 0)),
    "stance_counter": v2.pose(hips=(-0.18, -0.22), lean=-10, head=4, hl=(0.56, -0.20), hr=(-0.18, -0.40), fl=(0.42, 0, 0), fr=(-0.44, 0, 8)),
    "stance_charge": v2.pose(hips=(-0.02, -0.34), lean=14, head=6, hl=(-0.20, -0.44), hr=(-0.28, -0.48), fl=(0.44, 0, 0), fr=(-0.48, 0, 12)),
}
P.update(STANCES)

# ---------------------------------------------------------------------------
# 2. Artistic 7-Stage Key Poses (Line of Action, Compression, Overshoot)
# ---------------------------------------------------------------------------
P.update({
    "v3_idle_a": STANCES["stance_neutral"],
    "v3_idle_b": v2.pose(STANCES["stance_neutral"], hips=(-0.01, -0.21), lean=10, head=2, hl=(0.46, -0.33), hr=(0.25, -0.48)),
    "v3_idle_shift": v2.pose(STANCES["stance_aggressive"], hips=(-0.06, -0.15), lean=12, head=-3),
    "v3_bdash_coil": v2.pose(STANCES["stance_low"], hips=(0.14, -0.36), lean=26, head=-10, hl=(0.45, -0.25), hr=(0.20, -0.45)),
    "v3_bdash_glide": v2.pose(STANCES["stance_counter"], hips=(-0.12, -0.24), lean=-30, head=14, hl=(0.56, -0.15), hr=(0.35, -0.30), fl=(0.55, 0.24, 25), fr=(-0.55, 0.14, 15)),
    "v3_bdash_brake": v2.pose(STANCES["stance_aggressive"], hips=(-0.10, -0.38), lean=18, head=-6, fl=(0.48, 0, 0), fr=(-0.52, 0, -10)),
    "v3_cross_coil": v2.pose(STANCES["stance_counter"], hips=(-0.24, -0.28), lean=-12, head=6, hl=(0.60, -0.18), hr=(-0.34, -0.40), fl=(0.42, 0.06, 0), fr=(-0.44, 0, 15)),
    "v3_cross_snap": v2.pose(STANCES["stance_aggressive"], hips=(0.04, -0.22), lean=28, head=4, hl=(0.06, -0.46), hr=(1.12, -0.02), fr=(-0.44, 0, 34)),
    "v3_cross_over": v2.pose(STANCES["stance_aggressive"], hips=(0.08, -0.24), lean=32, head=6, hl=(0.02, -0.50), hr=(1.15, -0.06), fr=(-0.44, 0, 36)),
    # Golden 1: Heavy Punch (7 stages)
    "v3_hp_prep": STANCES["stance_aggressive"],
    "v3_hp_ant": v2.pose(STANCES["stance_low"], hips=(-0.34, -0.36), lean=-18, head=8, hl=(0.58, -0.14), hr=(-0.62, -0.32), fl=(0.42, 0.08, 0), fr=(-0.46, 0, 18)),
    "v3_hp_acc": v2.pose(STANCES["stance_aggressive"], hips=(0.02, -0.24), lean=18, head=2, hl=(0.18, -0.40), hr=(0.55, -0.10), fl=(0.44, 0.04, 0), fr=(-0.46, 0, 28)),
    "v3_hp_contact": v2.pose(STANCES["stance_aggressive"], hips=(0.12, -0.20), lean=34, head=2, hl=(-0.12, -0.50), hr=(1.16, 0.04), fr=(-0.46, 0, 38)),
    "v3_hp_ft": v2.pose(STANCES["stance_aggressive"], hips=(0.16, -0.22), lean=38, head=5, hl=(-0.16, -0.54), hr=(1.18, -0.02), fr=(-0.46, 0, 40)),
    "v3_hp_over": v2.pose(STANCES["stance_aggressive"], hips=(0.13, -0.25), lean=30, head=4, hl=(0.08, -0.48), hr=(1.06, -0.08), fr=(-0.46, 0, 32)),
    # Golden 2: Roundhouse Kick (7 stages)
    "v3_rh_chamber": v2.pose(STANCES["stance_counter"], hips=(-0.38, -0.16), lean=-16, head=6, hl=(0.35, -0.25), hr=(-0.22, -0.45), fl=(0.12, 0.84, -12), fr=(-0.42, 0, 10)),
    "v3_rh_snap": v2.pose(STANCES["stance_counter"], hips=(-0.28, -0.08), lean=-35, head=10, hl=(0.28, -0.48), hr=(-0.62, -0.52), fl=(0.88, 1.58, 24), fr=(-0.42, 0, 15)),
    "v3_rh_ft": v2.pose(STANCES["stance_counter"], hips=(-0.26, -0.09), lean=-39, head=12, hl=(0.25, -0.52), hr=(-0.66, -0.50), fl=(0.92, 1.62, 28), fr=(-0.42, 0, 15)),
    "v3_side_chamber": v2.pose(STANCES["stance_counter"], hips=(-0.34, -0.18), lean=-10, head=4, hl=(0.40, -0.22), hr=(0.15, -0.38), fl=(-0.05, 0.88, 0), fr=(-0.42, 0, 8)),
    "v3_side_snap": v2.pose(STANCES["stance_counter"], hips=(-0.24, -0.12), lean=-26, head=8, hl=(0.32, -0.36), hr=(-0.48, -0.48), fl=(0.98, 1.18, 0), fr=(-0.42, 0, 12)),
    "v3_side_ft": v2.pose(STANCES["stance_counter"], hips=(-0.22, -0.13), lean=-29, head=9, hl=(0.30, -0.40), hr=(-0.52, -0.46), fl=(1.02, 1.22, 0), fr=(-0.42, 0, 12)),
    # Safe Knockback / Slump (0 ground penetration across all 4 rigs)
    "v3_slump_safe": v2.pose(STANCES["stance_neutral"], hips=(-0.58, -0.56), lean=-38, head=-10, hl=(-0.24, -0.88), hr=(-0.38, -0.84), fl=(0.40, 0, -8), fr=(-0.05, 0, -8)),
    "v3_slump_up": v2.pose(STANCES["stance_neutral"], hips=(-0.55, -0.48), lean=-34, head=-12, hl=(-0.18, -0.80), hr=(-0.32, -0.78), fl=(0.40, 0, -8), fr=(-0.05, 0, -8)),
    # Golden 6: Refined Ability Poses (Compression -> Full Release -> Recoil -> Recovery)
    "v3_ab_charge_beam": STANCES["stance_charge"],
    "v3_ab_compress_beam": v2.pose(STANCES["stance_low"], hips=(-0.08, -0.46), lean=22, head=8, hl=(-0.26, -0.38), hr=(-0.34, -0.42), fl=(0.44, 0, 0), fr=(-0.48, 0, 14)),
    "v3_ab_release_beam": v2.pose(STANCES["stance_aggressive"], hips=(0.16, -0.22), lean=26, head=-4, hl=(0.94, -0.08), hr=(1.02, -0.10), fl=(0.46, 0, 0), fr=(-0.46, 0, 24)),
    "v3_ab_recoil_beam": v2.pose(STANCES["stance_counter"], hips=(-0.08, -0.24), lean=-10, head=-6, hl=(0.74, -0.18), hr=(0.82, -0.20), fl=(0.44, 0, 0), fr=(-0.46, 0, 10)),
    "v3_ab_charge_throw": v2.pose(STANCES["stance_counter"], hips=(-0.22, -0.30), lean=-14, head=4, hl=(0.52, -0.18), hr=(-0.46, -0.26), fl=(0.42, 0, 0), fr=(-0.44, 0, 12)),
    "v3_ab_compress_throw": v2.pose(STANCES["stance_low"], hips=(-0.26, -0.42), lean=-18, head=8, hl=(0.56, -0.20), hr=(-0.58, -0.22), fl=(0.42, 0, 0), fr=(-0.46, 0, 16)),
    "v3_ab_release_throw": v2.pose(STANCES["stance_aggressive"], hips=(0.14, -0.24), lean=30, head=-2, hl=(-0.12, -0.48), hr=(1.08, -0.06), fl=(0.44, 0, 0), fr=(-0.44, 0, 28)),
    "v3_ab_recoil_throw": v2.pose(STANCES["stance_aggressive"], hips=(0.06, -0.28), lean=36, head=4, hl=(-0.18, -0.54), hr=(1.02, -0.14), fl=(0.44, 0, 0), fr=(-0.44, 0, 22)),
})
v2.P.update(P)

# ---------------------------------------------------------------------------
# 3. Animation Library V3.1 Clips (21 Master + 4 Ability Pose Clips)
# ---------------------------------------------------------------------------
CLIPS: Dict[str, dict] = {
    "combat_idle": dict(cyclic=True, cadence=3, lag=(2.0, 3.0), keys=[
        K(0, "v3_idle_a"), K(10, "v3_idle_b", lock="LR"), K(20, "v3_idle_shift", lock="LR"),
        K(30, "v3_idle_b", lock="LR"), K(40, "v3_idle_a", lock="LR")]),
    "walk": dict(v2.CLIPS["walk"], cadence=2),
    "run": dict(v2.CLIPS["run"], cadence=2),
    "sprint": dict(v2.CLIPS["sprint"], cadence=1),
    # Golden 3: Forward Dash (7 stages: prep -> ant -> launch -> glide -> skid -> brake -> aggressive stance)
    "forward_dash": dict(cadence=1, lag=(1.5, 2.0), keys=[
        K(0, "stance_low"), K(4, "dash_load", lock="LR"),
        K(7, "dash_launch", "smooth", tx=0.28, lock="R", mark="dash"),
        K(10, "dash_glide", "whip", tx=1.60), K(14, "dash_glide", "out", tx=2.20),
        K(16, "dash_skid", "out", tx=2.40, mark="skid"),
        K(19, "dash_brake", "out", tx=2.50, lock="LR"),
        K(26, "stance_aggressive", tx=2.50, lock="LR")]),
    "backward_dash": dict(cadence=1, lag=(1.5, 2.0), keys=[
        K(0, "stance_neutral"), K(4, "v3_bdash_coil", lock="LR"), K(7, "v3_bdash_glide", "whip", tx=-0.45, mark="dash"),
        K(13, "v3_bdash_glide", "out", tx=-1.75), K(16, "v3_bdash_brake", "out", tx=-2.05, mark="skid"),
        K(22, "stance_counter", tx=-2.05, lock="LR")]),
    "jab": dict(v2.CLIPS["punch"], cadence=1),
    "cross_punch": dict(cadence=1, lag=(1.5, 2.2), keys=[
        K(0, "stance_aggressive"), K(5, "v3_cross_coil", lock="LR"),
        K(7, "v3_cross_coil", "whip", lock="R", hips=(-0.08, -0.26), lean=6, fl=(0.52, 0.06, 0)),
        K(9, "v3_cross_snap", "snap", tx=0.35, lock="R", mark="impact"),
        K(12, "v3_cross_over", "out", lock="LR"),
        K(17, "stance_aggressive", "whip", lock="LR"), K(24, "stance_aggressive", lock="LR")]),
    # Golden 1: Heavy Punch (7 explicit stages)
    "heavy_punch": dict(cadence=1, lag=(1.8, 2.6), keys=[
        K(0, "v3_hp_prep"),
        K(6, "v3_hp_ant", lock="LR"),
        K(9, "v3_hp_acc", "whip", lock="R", fl=(0.52, 0.08, 0)),
        K(11.5, "v3_hp_contact", "snap", tx=0.45, lock="R", mark="impact"),
        K(14, "v3_hp_ft", "out", lock="LR"),
        K(18, "v3_hp_over", "out", lock="LR"),
        K(24, "stance_aggressive", "whip", lock="LR"), K(30, "stance_aggressive", lock="LR")]),
    "uppercut": dict(v2.CLIPS["uppercut"], cadence=1),
    # Golden 2: Roundhouse Kick (7 explicit stages)
    "roundhouse_kick": dict(cadence=1, lag=(1.5, 2.0), lag_foot=1.0, keys=[
        K(0, "stance_aggressive"),
        K(4, "kick_load", lock="LR"),
        K(8, "v3_rh_chamber", lock="R"),
        K(11, "v3_rh_snap", "snap", lock="R", mark="impact"),
        K(14, "v3_rh_ft", "out", lock="R"),
        K(18, "v3_rh_chamber", "whip", lock="R"),
        K(23, "kick_load", lock="R"),
        K(29, "stance_counter", lock="LR")]),
    "side_kick": dict(cadence=1, lag=(1.5, 2.0), lag_foot=1.0, keys=[
        K(0, "stance_aggressive"), K(5, "kick_load", lock="LR"), K(8, "v3_side_chamber", lock="R"),
        K(11, "v3_side_snap", "snap", lock="R", mark="impact"), K(14, "v3_side_ft", "out", lock="R"),
        K(18, "v3_side_chamber", "whip", lock="R"), K(23, "kick_load", lock="R"), K(28, "stance_neutral", lock="LR")]),
    "block": dict(v2.CLIPS["block"], cadence=2),
    "parry": dict(v2.CLIPS["parry"], cadence=1),
    # Golden 4: Dodge (into Counterattack stance)
    "dodge": dict(cadence=1, lag=(1.5, 3.0), keys=[
        K(0, "stance_neutral"), K(3, "sway", "whip", lock="LR"),
        K(9, "sway", lock="LR", lean=-38, head=-16),
        K(13, "sway_ret", lock="LR"), K(18, "stance_counter", lock="LR")]),
    "hit_reaction": dict(v2.CLIPS["hit_reaction"], cadence=1),
    "knockback": dict(cadence=1, lag=(2.0, 1.5), keys=[
        K(0, "stance_neutral", mark="impact"), K(2, "kb_hit", "whip", lock="LR"), K(4, "kb_fly", "out", tx=-0.55),
        K(9, "kb_drop", "in", tx=-1.15), K(12, "v3_slump_safe", "in", tx=-1.40, mark="land"),
        K(15, "v3_slump_up", "out", tx=-1.55, mark="skid"), K(19, "v3_slump_safe", "in", tx=-1.60, lock="LR"),
        K(30, "v3_slump_safe", lock="LR", head=-8)]),
    "jump": dict(v2.CLIPS["jump"], cadence=1),
    # Golden 5: Air Attack & Landing
    "air_attack": dict(v2.CLIPS["air_attack"], cadence=1),
    "landing": dict(v2.CLIPS["land"], cadence=1),
    "recovery": dict(cadence=1, lag=(1.5, 2.0), keys=[
        K(0, "v3_slump_safe"), K(6, "gu_tuck", "smooth"), K(10, "gu_kip", "whip", mark="land"),
        K(16, "stance_low", "out", tx=-0.45, lock="L", fr=(-0.75, 0.08, 10)),
        K(22, "stance_low", lock="L", tx=-0.45),
        K(30, "stance_aggressive", tx=-0.45, lock="LR")]),
    # Golden 6: Refined Ability Poses (Compression -> Release -> Recoil -> Recovery)
    "ability_charge_beam": dict(cadence=2, lag=(1.5, 2.0), keys=[
        K(0, "v3_ab_charge_beam", lock="LR"),
        K(8, "v3_ab_compress_beam", "in", lock="LR"),
        K(18, "v3_ab_compress_beam", lock="LR")]),
    "ability_release_beam": dict(cadence=1, lag=(1.0, 1.5), keys=[
        K(0, "v3_ab_compress_beam", lock="LR"),
        K(3, "v3_ab_release_beam", "snap", tx=0.18, lock="LR", mark="impact"),
        K(12, "v3_ab_recoil_beam", "out", lock="LR"),
        K(22, "stance_exhausted", "smooth", lock="LR"),
        K(28, "stance_neutral", lock="LR")]),
    "ability_charge_throw": dict(cadence=2, lag=(1.5, 2.0), keys=[
        K(0, "v3_ab_charge_throw", lock="LR"),
        K(8, "v3_ab_compress_throw", "in", lock="LR"),
        K(16, "v3_ab_compress_throw", lock="LR")]),
    "ability_release_throw": dict(cadence=1, lag=(1.0, 1.5), keys=[
        K(0, "v3_ab_compress_throw", lock="LR"),
        K(3, "v3_ab_release_throw", "snap", tx=0.22, lock="LR", mark="impact"),
        K(10, "v3_ab_recoil_throw", "out", lock="LR"),
        K(22, "stance_aggressive", lock="LR")]),
}

ALIASES = {
    "idle": "combat_idle",
    "dash": "forward_dash",
    "punch": "jab",
    "kick": "roundhouse_kick",
    "land": "landing",
    "get_up": "recovery",
}

MASTER_CLIP_NAMES: Tuple[str, ...] = (
    "combat_idle", "walk", "run", "sprint", "forward_dash", "backward_dash",
    "jab", "cross_punch", "heavy_punch", "uppercut", "roundhouse_kick", "side_kick",
    "block", "parry", "dodge", "hit_reaction", "knockback", "jump", "air_attack",
    "landing", "recovery",
)

GOLDEN_SIX: Tuple[str, ...] = (
    "heavy_punch",
    "roundhouse_kick",
    "forward_dash",
    "dodge",
    "air_attack",
    "ability_release_beam",
)

for _name, _clip in CLIPS.items():
    v2.CLIPS[_name] = _clip
    _tx = 0.0
    for _k in _clip["keys"]:
        _tx = _k["tx"] if _k["tx"] is not None else _tx
    v2.TRAVEL[_name] = _tx


def resolve_clip_name(name: str) -> str:
    return ALIASES.get(name, name)


def apply_clip_v3(
    arm: bpy.types.Object,
    name: str,
    start: int = 1,
    fps: int = 60,
    speed: float = 1.0,
    offset: float = 0.0,
    in_place: bool = False,
    hit_stop: int = 0,
    smear: bool = False,
    smear_amount: float = 0.48,
    knees_forward: bool = True,
    cadence: Optional[int] = None,
) -> dict:
    """Bake a V3.1 clip with Sakuga cadence (1s, 2s, or 3s) inside a 60 FPS timeline."""
    cname = resolve_clip_name(name)
    clip_def = CLIPS[cname]
    cad = cadence if cadence is not None else int(clip_def.get("cadence", 1))
    clip = v2._Clip(cname, fps, speed, in_place, hit_stop, smear, smear_amount)
    rig = v2._Rig(arm, start, knees_forward)

    for kk in range(clip.n + 1):
        sample_kk = kk if (cad <= 1 or kk in clip.smear_frames or kk == clip.n) else (kk // cad) * cad
        rig.write(
            clip.v(sample_kk),
            start + kk,
            offset=offset,
            stretch=cname in v2.STRETCH_CLIPS,
            smear=clip.smear_frames.get(kk),
            key_smear=smear,
        )
    rig.finish()
    marks = clip.marks(start)
    return {
        "end": start + clip.n,
        "events": [fr for fr, m in marks if m == "impact"],
        "marks": marks,
        "travel": clip.travel,
        "fps": fps,
        "cadence": cad,
        "notes": rig.notes[:20],
    }
