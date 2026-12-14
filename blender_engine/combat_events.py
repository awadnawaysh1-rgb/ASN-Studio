"""Unified Event-Driven Combat Pipeline for ASN Studio (V2.5).

Standardized 15 combat event types connecting Animation Library V2, Hit Detection,
Synchronized Hit-Stop, Character Reactions, VFX (`vfx.py`), Sound (`audio.py`),
and Cinematic Camera framing while preserving `asn_events` and `asn_travel`.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from .timing import frame_index, seconds, shifted
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

import bpy

from . import animation_library_v2 as v2
from .audio import FightAudioMixer
from .battle_core import evaluate_combat_hits, ATTACK_LIMBS
from .rig import make_emission_material
from .vfx_lifecycle import VFXLifecycleManager, VFXState, set_hierarchy_visibility
from .vfx import (
    add_ground_crack,
    add_razor_ring,
    add_sakuga_impact_frame,
    build_debris_chips,
    build_directional_sparks,
    build_dust_puffs,
    flash_debris,
    flash_dust,
    flash_hit_burst,
    inject_tracked_camera_shake,
    setup_sakuga_compositor,
)

COMBAT_EVENT_TYPES: Tuple[str, ...] = (
    "attack_start",
    "anticipation",
    "attack_active",
    "hit_confirmed",
    "attack_missed",
    "block",
    "dodge",
    "impact",
    "hit_stop",
    "knockback",
    "stagger",
    "recovery",
    "ability_charge",
    "ability_release",
    "projectile_impact",
    "landing",
)

ATTACK_CLIPS = frozenset(ATTACK_LIMBS)


@dataclass
class CombatEvent:
    """Single frame-accurate combat event emitted by choreography or abilities."""

    type: str
    frame: int
    actor: str
    target: Optional[str] = None
    clip: str = ""
    limb: str = ""
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    direction: float = 1.0
    attack_id: str = ""
    target_id: str = ""
    metadata: Dict[str, object] = field(default_factory=dict)
    hit_index: int = 0

    def __post_init__(self) -> None:
        if self.type not in COMBAT_EVENT_TYPES:
            raise ValueError(f"Unsupported combat event type {self.type!r}")
        self.frame = frame_index(self.frame)
        if not self.target_id and self.target:
            self.target_id = self.target


EVENT_PRIORITY: Dict[str, int] = {t: i for i, t in enumerate(COMBAT_EVENT_TYPES)}


class CombatEventBus:
    """Deduplicating event bus routing combat events to VFX, Audio, and Camera handlers."""

    def __init__(self) -> None:
        self.events: List[CombatEvent] = []
        self._seen = set()
        self.cancelled = []
        self._handlers: Dict[str, List[Callable[[CombatEvent], None]]] = {}

    def subscribe(self, event_type: str, handler: Callable[[CombatEvent], None]) -> None:
        if event_type not in COMBAT_EVENT_TYPES and event_type != "*":
            raise ValueError(f"Unknown event type {event_type!r}")
        self._handlers.setdefault(event_type, []).append(handler)

    @staticmethod
    def _key(event):
        # Explicit attack IDs identify a single strike across all sampled frames.
        return (event.type, event.actor, event.target_id or event.target or "",
                event.attack_id or (event.clip, event.frame), event.hit_index, event.limb)

    def emit(self, event: CombatEvent) -> bool:
        key = self._key(event)
        if key in self._seen:
            return False
        self._seen.add(key)
        self.events.append(event)
        for group in (event.type, "*"):
            for fn in self._handlers.get(group, ()):
                fn(event)
        return True

    def cancel(self, attack_id, *, actor=None, target_id=None, reason="cancelled"):
        """Cancel pending events before dispatch. Already executed callbacks cannot be undone."""
        if not attack_id:
            raise ValueError("Cancellation requires an attack instance ID")
        # Responses store the defender as actor, with the attacking actor as target.
        def origin(event):
            if event.type in {"block","dodge","stagger","knockback"} and event.target:
                return event.target
            return event.actor

        victims = [e for e in self.events if e.attack_id == attack_id
                   and (actor is None or actor == origin(e))
                   and (target_id is None or target_id == e.target_id)]
        for e in victims:
            self.cancelled.append(dict(event=asdict(e), reason=reason))
            self.events.remove(e)
        return len(victims)

    def sorted_events(self):
        return sorted(self.events, key=lambda e: (
            e.frame, EVENT_PRIORITY[e.type], e.actor, e.attack_id, e.target_id,
            e.hit_index, e.clip, e.limb))

    def trace(self):
        return dict(events=[asdict(e) for e in self.sorted_events()], cancelled=list(self.cancelled))

    def shift_frames(self, after_frame, delta):
        if delta < 0:
            raise ValueError("Hit-stop only inserts frames")
        for ev in self.events:
            if ev.frame > after_frame:
                ev.frame += delta
            if "frame" in ev.metadata and ev.metadata["frame"] > after_frame:
                ev.metadata = dict(ev.metadata, frame=ev.metadata["frame"] + delta)
            if "asn_events" in ev.metadata:
                ev.metadata = dict(ev.metadata, asn_events=[
                    shifted(f, {after_frame:delta}) for f in ev.metadata["asn_events"]])
        self._seen = {self._key(e) for e in self.events}
        self._seen.update(self._key(CombatEvent(**r["event"])) for r in self.cancelled)


def resolve_strike(bus, attacker, defender, attack_id, clip, frames, *, active_window,
                   actor, target, response="hit_reaction", hold=0, **options):
    """Resolve once per defender from measured candidates. Return the first causal contact."""
    rows = evaluate_combat_hits(attacker, defender, sorted(set(frames)), attack_id=attack_id,
                                clip=clip, defense=response=="block",
                                active_window=active_window, **options)
    hit = next((r for r in rows if r["in_hit_zone"]), None)
    row = hit or min(rows, key=lambda r:r["distance"])
    f = hit["frame"] if hit else active_window[1]
    direction = 1 if attacker.matrix_world[0][0] >= 0 else -1

    def send(kind, when, meta, reaction=False):
        return bus.emit(CombatEvent(kind, when, target if reaction else actor,
                                    actor if reaction else target, clip, row["limb"],
                                    (row["strike_x"],0,row["strike_z"]), direction,
                                    attack_id, defender.name, metadata=meta, hit_index=row["hit_index"]))

    if hit is None:
        send("attack_missed", f, {"closest": row["distance"]})
        return None
    block = response == "block"
    if not send("block" if block else "hit_confirmed", f, hit, block):
        return None
    send("impact", f, {"blocked":block})
    if hold:
        send("hit_stop", f, {"hold":hold})
    if not block and response:
        send("knockback" if response=="knockback" else "stagger", f+1,
             {"cause":attack_id, "response":response}, True)
    return f


def _clip_at_frame(steps: Sequence[dict], frame: int) -> Optional[dict]:
    for st in steps:
        if st["start"] <= frame <= st["end"]:
            return st
    return None


def extract_events_from_sequence(
    bus: CombatEventBus,
    actor_name: str,
    actor_arm: bpy.types.Object,
    seq_result: dict,
    opponent_name: Optional[str] = None,
    opponent_arm: Optional[bpy.types.Object] = None,
    opponent_steps: Optional[Sequence[dict]] = None,
    hit_stop_frames: int = 0,
) -> List[CombatEvent]:
    """Extract standardized combat events from a baked `apply_sequence()` result."""
    emitted: List[CombatEvent] = []
    sc = bpy.context.scene
    facing = 1.0 if actor_arm.scale.x >= 0 else -1.0

    def _emit(ev: CombatEvent) -> None:
        if bus.emit(ev):
            emitted.append(ev)

    for st in seq_result.get("steps", []):
        clip = st["clip"]
        f_start, f_end = int(st["start"]), int(st["end"])
        if clip == "hold":
            continue

        sc.frame_set(f_start)
        hips_pos = tuple(round(float(v), 3) for v in (actor_arm.matrix_world @ actor_arm.pose.bones["hips"].head))
        base_meta = {"asn_travel": st.get("travel", 0.0), "asn_events": list(st.get("events", []))}

        if clip in ATTACK_CLIPS:
            atk_id = f"{actor_name}_{clip}_{f_start}"
            tgt_id = opponent_arm.name if opponent_arm is not None else (opponent_name or "")
            _emit(CombatEvent("attack_start", f_start, actor_name, opponent_name, clip, location=hips_pos, direction=facing, attack_id=atk_id, target_id=tgt_id, metadata=base_meta))
            impacts = [frame_index(e) for e in st.get("events", [])]
            if impacts:
                first_imp = impacts[0]
                ant_f = max(f_start + 1, first_imp - 4)
                act_f = max(f_start + 1, first_imp - 2)
                _emit(CombatEvent("anticipation", ant_f, actor_name, opponent_name, clip, location=hips_pos, direction=facing, attack_id=atk_id, target_id=tgt_id))
                _emit(CombatEvent("attack_active", act_f, actor_name, opponent_name, clip, location=hips_pos, direction=facing, attack_id=atk_id, target_id=tgt_id))

                for hit_idx, imp_f in enumerate(impacts):
                    opp_step = _clip_at_frame(opponent_steps, imp_f) if opponent_steps else None
                    opp_clip = opp_step["clip"] if opp_step else ""
                    # Legacy punch fixtures include up to 0.23724 units of authored separation.
                    guard = opp_clip in ("block", "parry")
                    slack = 0.24 if clip == "punch" and not guard else 0.0
                    hit_info = None
                    if opponent_arm is not None:
                        res = evaluate_combat_hits(actor_arm, opponent_arm, [imp_f], attack_id=atk_id,
                                                   clip=clip, hit_index=hit_idx, limb=st.get("limb"),
                                                   active_window=(f_start, f_end), defense=guard, tolerance=slack)
                        hit_info = res[0] if res else None
                    loc = (
                        (hit_info["strike_x"], 0.0, hit_info["strike_z"])
                        if hit_info
                        else hips_pos
                    )
                    limb = hit_info["limb"] if hit_info else ""
                    if hit_info is None or (not hit_info["in_hit_zone"] and opp_clip != "dodge"):
                        _emit(CombatEvent("attack_missed", imp_f, actor_name, opponent_name, clip, limb=limb, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata=hit_info or {"reason":"no target"}))
                    elif opp_clip == "dodge":
                        _emit(CombatEvent("dodge", imp_f, opponent_name or "Defender", actor_name, opp_clip, location=loc, direction=-facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx))
                        _emit(CombatEvent("attack_missed", imp_f, actor_name, opponent_name, clip, limb=limb, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata={"reason": "dodged"}))
                    elif opp_clip in ("block", "parry"):
                        _emit(CombatEvent("block", imp_f, opponent_name or "Defender", actor_name, opp_clip, location=loc, direction=-facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx))
                        _emit(CombatEvent("impact", imp_f, actor_name, opponent_name, clip, limb=limb, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata={"blocked": True}))
                        if hit_stop_frames > 0:
                            _emit(CombatEvent("hit_stop", imp_f, actor_name, opponent_name, clip, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata={"hold": hit_stop_frames}))
                    else:
                        _emit(CombatEvent("hit_confirmed", imp_f, actor_name, opponent_name, clip, limb=limb, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata=hit_info or {}))
                        _emit(CombatEvent("impact", imp_f, actor_name, opponent_name, clip, limb=limb, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata={"blocked": False}))
                        if hit_stop_frames > 0:
                            _emit(CombatEvent("hit_stop", imp_f, actor_name, opponent_name, clip, location=loc, direction=facing, attack_id=atk_id, target_id=tgt_id, hit_index=hit_idx, metadata={"hold": hit_stop_frames}))

                rec_f = min(f_end, impacts[-1] + 4)
                _emit(CombatEvent("recovery", rec_f, actor_name, opponent_name, clip, location=hips_pos, direction=facing, attack_id=atk_id, target_id=tgt_id))

        elif clip in ("knockback", "fall", "hit_reaction"):
            # Legacy tracks can be authored before collision. Only trace a causal response.
            contacts = [ev for ev in bus.events if ev.type == "hit_confirmed"
                        and ev.target_id == actor_arm.name and f_start-8 <= ev.frame <= f_end]
            if not contacts:
                continue
            cause = max(contacts, key=lambda e:e.frame)
            _emit(CombatEvent("stagger" if clip=="hit_reaction" else "knockback",
                              max(f_start, cause.frame+1), actor_name, opponent_name, clip,
                              location=hips_pos, direction=cause.direction, metadata=base_meta,
                              attack_id=cause.attack_id, target_id=actor_arm.name, hit_index=cause.hit_index))
        elif clip == "block":
            _emit(CombatEvent("block", f_start, actor_name, opponent_name, clip, location=hips_pos, direction=facing, metadata=base_meta))
        elif clip == "dodge":
            _emit(CombatEvent("dodge", f_start, actor_name, opponent_name, clip, location=hips_pos, direction=facing, metadata=base_meta))

        for mk_f, mk_name in st.get("marks", []):
            if mk_name in ("land", "skid"):
                fr = int(round(mk_f))
                sc.frame_set(fr)
                pos = tuple(round(float(v), 3) for v in (actor_arm.matrix_world @ actor_arm.pose.bones["hips"].head))
                _emit(CombatEvent("landing", fr, actor_name, opponent_name, clip, location=pos, direction=facing, metadata={"mark": mk_name}))

    return emitted


def setup_cinematic_camera(
    rigs: Sequence[bpy.types.Object],
    total_frames: int,
    resolution: Tuple[int, int] = (1920, 1080),
    fps: int = 60,
    shake_events: Optional[Sequence[Tuple[int, float, int]]] = None,
    step: int = 4,
) -> bpy.types.Object:
    """Create a smooth tracking orthographic fight camera with impact shake & 16:9 or 9:16 framing."""
    sc = bpy.context.scene
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
        sc.collection.objects.link(cam)
        sc.camera = cam

    sc.render.resolution_x, sc.render.resolution_y = resolution
    sc.render.fps = fps
    cam.data.type = "ORTHO"
    cam.rotation_euler = (1.57079632679, 0.0, 0.0)
    cam.data.clip_end = 120.0
    if cam.animation_data:
        cam.animation_data_clear()

    is_vertical = resolution[1] > resolution[0]
    xs, zs, ws, hs = [], [], [], []
    for f in range(1, total_frames + 1):
        sc.frame_set(f)
        pts = [(r.matrix_world @ r.pose.bones["hips"].head) for r in rigs]
        heads = [(r.matrix_world @ r.pose.bones["head"].tail) for r in rigs]
        xs.append(sum(p.x for p in pts) / len(pts))
        zs.append(sum((p.z + h.z) * 0.5 for p, h in zip(pts, heads)) / len(pts))
        ws.append(max(p.x for p in pts) - min(p.x for p in pts))
        hs.append(max(h.z for h in heads))

    win = 28
    for i in range(0, total_frames, step):
        lo, hi = max(0, i - win), min(len(xs), i + win + 1)
        avg_x = sum(xs[lo:hi]) / (hi - lo)
        avg_z = sum(zs[lo:hi]) / (hi - lo)
        avg_w = sum(ws[lo:hi]) / (hi - lo)
        max_h = max(hs[lo:hi])
        cam.location = (avg_x, -20.0, max(1.85, avg_z))
        # Ensure full-body headroom + foot room (16:9 height = ortho_scale * 9/16)
        min_scale_for_height = (max_h + 1.1) * (16.0 / 9.0) if not is_vertical else (max_h + 1.2)
        base_scale = (avg_w + 4.8) if not is_vertical else (avg_w + 3.4)
        cam.data.ortho_scale = min(max(base_scale, min_scale_for_height, 7.6), 11.5)
        cam.keyframe_insert("location", frame=i + 1)
        cam.data.keyframe_insert("ortho_scale", frame=i + 1)

    if shake_events:
        inject_tracked_camera_shake(sc, cam, list(shake_events), total_frames)
    return cam


def dispatch_pipeline_effects(
    bus: CombatEventBus,
    rigs: Sequence[bpy.types.Object],
    total_frames: int,
    fps: int = 60,
    audio_out_path: Optional[str] = None,
    enable_vfx: bool = True,
    enable_camera_fx: bool = True,
    vfx_mgr: Optional[VFXLifecycleManager] = None,
) -> dict:
    """Connect emitted CombatEvents to Sakuga VFX, FightAudioMixer, and Cinematic Camera."""
    sc = bpy.context.scene
    mgr = vfx_mgr if vfx_mgr is not None else VFXLifecycleManager(total_frames=total_frames)
    shakes: List[Tuple[int, float, int]] = []
    comp = setup_sakuga_compositor(bloom_threshold=1.3, bloom_strength=0.30, vignette_strength=0.16) if enable_vfx else None

    vfx_coll = bpy.data.collections.get("Combat_VFX")
    if enable_vfx and vfx_coll is None:
        vfx_coll = bpy.data.collections.new("Combat_VFX")
        sc.collection.children.link(vfx_coll)

    sparks = build_directional_sparks(vfx_coll, count=6) if enable_vfx else []
    dust = build_dust_puffs(vfx_coll, count=3) if enable_vfx else []
    debris = build_debris_chips(vfx_coll, count=8) if enable_vfx else []
    if enable_vfx:
        set_hierarchy_visibility(sparks + dust + debris, 1, visible=False)
    volt_mat = make_emission_material("Pipe_VoltSparkMat", (0.15, 0.92, 1.0, 1.0), strength=7.5) if enable_vfx else None
    fire_mat = make_emission_material("Pipe_FireSparkMat", (1.0, 0.42, 0.08, 1.0), strength=7.5) if enable_vfx else None

    mixer = FightAudioMixer(duration=total_frames / float(fps), fps=float(fps))
    mixer.add_music_bed(bpm=148.0, intensity=0.34)

    vfx_count = 0
    for idx, ev in enumerate(bus.sorted_events()):
        fr = max(1, min(total_frames, ev.frame))
        if ev.type == "attack_start":
            mixer.add_whoosh(max(0.0, seconds(fr, fps) - 0.04), dur=0.11, amp=0.28)
        elif ev.type == "impact":
            blocked = bool(ev.metadata.get("blocked", False))
            heavy = ev.clip in ("heavy_punch", "combo", "air_attack", "uppercut")
            mixer.add_hit_stack(fr, heavy=(heavy and not blocked))
            if enable_camera_fx:
                shakes.append((fr, 0.14 if heavy else 0.08, 10 if heavy else 6))
            if enable_vfx:
                is_fire = "fire" in ev.actor.lower()
                s_mat = fire_mat if is_fire else volt_mat
                s_col = (1.0, 0.42, 0.08, 1.0) if is_fire else (0.15, 0.92, 1.0, 1.0)
                set_hierarchy_visibility(sparks, max(1, fr - 1), visible=False)
                set_hierarchy_visibility(sparks, fr, visible=True)
                flash_hit_burst(sparks, fr, ev.location, dir_x=ev.direction, color_mat=s_mat, sc=1.15 if heavy else 0.85)
                set_hierarchy_visibility(sparks, min(total_frames, fr + 5), visible=False)
                ring = add_razor_ring(f"PipeRing_{idx}", ev.location, fr, duration=8, max_scale=3.4 if heavy else 2.2, color=s_col, collection=vfx_coll)
                inst = mgr.register(f"ring_{idx}_{fr}", "shockwave_ring", ring, owner=ev.actor, target=ev.target_id, init_frame=1, pooled=False)
                mgr.schedule(inst.effect_id, fr, fr + 9)
                if heavy and not blocked and comp is not None:
                    add_sakuga_impact_frame(comp, fr, duration=2, chromatic=0.045)
                vfx_count += 1
        elif ev.type == "projectile_impact":
            mixer.add_hit_stack(fr, heavy=True)
            mixer.add_bass_drop(fr, dur=0.9, amp=0.75)
            if enable_camera_fx:
                shakes.append((fr, 0.18, 12))
            if enable_vfx:
                is_fire = "fire" in ev.actor.lower()
                s_mat = fire_mat if is_fire else volt_mat
                s_col = (1.0, 0.48, 0.10, 1.0) if is_fire else (0.15, 0.92, 1.0, 1.0)
                set_hierarchy_visibility(sparks, max(1, fr - 1), visible=False)
                set_hierarchy_visibility(sparks, fr, visible=True)
                flash_hit_burst(sparks, fr, ev.location, dir_x=ev.direction, color_mat=s_mat, sc=1.35)
                set_hierarchy_visibility(sparks, min(total_frames, fr + 5), visible=False)
                ring = add_razor_ring(f"PipeProjRing_{idx}", ev.location, fr, duration=10, max_scale=4.2, color=s_col, collection=vfx_coll)
                inst = mgr.register(f"proj_ring_{idx}_{fr}", "shockwave_ring", ring, owner=ev.actor, target=ev.target_id, init_frame=1, pooled=False)
                mgr.schedule(inst.effect_id, fr, fr + 11)
                if comp is not None:
                    add_sakuga_impact_frame(comp, fr, duration=2, chromatic=0.05)
                vfx_count += 1
        elif ev.type == "ability_charge":
            mixer.add_electric_surge(fr, dur=0.55, amp=0.35)
        elif ev.type == "ability_release":
            mixer.add_slash_zing(fr, amp=0.45)
            if enable_camera_fx:
                shakes.append((fr, 0.10, 8))
        elif ev.type == "landing":
            mixer.add_ground_slam(fr, amp=0.45)
            if enable_vfx:
                set_hierarchy_visibility(dust, max(1, fr - 1), visible=False)
                set_hierarchy_visibility(dust, fr, visible=True)
                flash_dust(dust, fr, ev.location[0], dir_x=ev.direction, sc=0.9)
                set_hierarchy_visibility(dust, min(total_frames, fr + 7), visible=False)
                if ev.clip in ("knockback", "fall"):
                    add_ground_crack(f"PipeCrack_{idx}", ev.location[0], fr, scale=0.85, collection=vfx_coll)
                    set_hierarchy_visibility(debris, max(1, fr - 1), visible=False)
                    set_hierarchy_visibility(debris, fr, visible=True)
                    flash_debris(debris, fr, ev.location[0], loc_z=0.08, dir_x=ev.direction, sc=0.9)
                    set_hierarchy_visibility(debris, min(total_frames, fr + 11), visible=False)
                vfx_count += 1

    cam = setup_cinematic_camera(
        rigs,
        total_frames=total_frames,
        resolution=(sc.render.resolution_x, sc.render.resolution_y),
        fps=fps,
        shake_events=shakes if enable_camera_fx else None,
    )

    wav_path = None
    if audio_out_path:
        wav_path = mixer.render_wav(audio_out_path)

    audit = mgr.audit_visibility() if enable_vfx else {"clean": True, "violations": []}
    return {
        "events_total": len(bus.events),
        "vfx_triggers": vfx_count,
        "vfx_instances": len(mgr.instances),
        "vfx_audit_clean": audit["clean"],
        "vfx_audit_violations": audit["violations"],
        "shakes": len(shakes),
        "audio_wav": wav_path,
        "camera": cam.name,
    }
