"""Impact & VFX Stack Helpers for Blender Stickman Fights.

Stacks camera shake, B&W impact frames (compositor invert), shockwave rings,
and emission bloom/glare at exact hit frames.
"""

from __future__ import annotations

import math
import random
from typing import List, Optional, Sequence, Tuple

import bpy
import bmesh

from .combat import iter_action_fcurves
from .rig import make_emission_material

RGBA = Tuple[float, float, float, float]
Vec3 = Tuple[float, float, float]


def add_camera_shake(
    camera_obj: bpy.types.Object,
    start_frame: int,
    duration: int = 10,
    strength: float = 0.10,
    scale: float = 2.5,
) -> None:
    """Add a decaying Noise F-modifier on camera X/Z location for punchy hit shake."""
    camera_obj.keyframe_insert(data_path="location", frame=start_frame)
    action = camera_obj.animation_data.action
    for axis_idx in (0, 2):  # X and Z shake for 2D/9:16 fight framing
        fcurve = next(
            (fc for fc in iter_action_fcurves(action) if fc.data_path == "location" and fc.array_index == axis_idx),
            None,
        )
        if fcurve is None:
            continue
        mod = fcurve.modifiers.new(type="NOISE")
        mod.scale = scale
        mod.strength = strength
        mod.use_restricted_range = True
        mod.frame_start = float(start_frame)
        mod.frame_end = float(start_frame + duration)
        mod.blend_in = 1.0
        mod.blend_out = float(max(duration - 2, 2))


def add_shockwave_ring(
    name: str,
    location: Vec3,
    start_frame: int,
    duration: int = 6,
    max_scale: float = 4.0,
    color: RGBA = (0.0, 0.9, 1.0, 1.0),
) -> bpy.types.Object:
    """Spawn an expanding emission shockwave ring on a heavy impact frame."""
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.35,
        minor_radius=0.04,
        location=location,
        rotation=(1.5708, 0.0, 0.0),
    )
    ring = bpy.context.active_object
    ring.name = name
    ring.data.materials.append(make_emission_material(f"{name}_mat", color, strength=6.0))

    # Hide before impact
    ring.hide_render = True
    ring.hide_viewport = True
    ring.keyframe_insert(data_path="hide_render", frame=start_frame - 1)
    ring.keyframe_insert(data_path="hide_viewport", frame=start_frame - 1)

    # Burst outward
    ring.hide_render = False
    ring.hide_viewport = False
    ring.scale = (0.15, 0.15, 0.15)
    ring.keyframe_insert(data_path="hide_render", frame=start_frame)
    ring.keyframe_insert(data_path="hide_viewport", frame=start_frame)
    ring.keyframe_insert(data_path="scale", frame=start_frame)

    ring.scale = (max_scale, max_scale, max_scale)
    ring.keyframe_insert(data_path="scale", frame=start_frame + duration)

    # Disappear after expansion
    ring.hide_render = True
    ring.hide_viewport = True
    ring.keyframe_insert(data_path="hide_render", frame=start_frame + duration + 1)
    ring.keyframe_insert(data_path="hide_viewport", frame=start_frame + duration + 1)
    return ring


def setup_flat_compositor(bloom_threshold: float = 1.4, bloom_mix: float = 0.25) -> dict:
    """Configure compositor with Glare (Bloom) + a keyable B&W Invert Impact Frame node.
    Supports both Blender 5.x (`compositing_node_group`) and Blender 4.x (`scene.node_tree`).
    """
    scene = bpy.context.scene

    if hasattr(scene, "compositing_node_group"):
        ng = bpy.data.node_groups.new("FlatStickmanComp", "CompositorNodeTree")
        scene.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        nodes, links = ng.nodes, ng.links
        rl = nodes.new(type="CompositorNodeRLayers")
        glare = nodes.new(type="CompositorNodeGlare")
        for s_name, val in [("Type", "FOG_GLOW"), ("Threshold", bloom_threshold), ("Strength", bloom_mix), ("Size", 0.55)]:
            if s_name in glare.inputs:
                try:
                    glare.inputs[s_name].default_value = val
                except Exception:
                    pass
        invert = nodes.new(type="CompositorNodeInvert")
        if "Fac" in invert.inputs:
            invert.inputs["Fac"].default_value = 0.0
        comp = nodes.new(type="NodeGroupOutput")
        links.new(rl.outputs["Image"], glare.inputs["Image"])
        links.new(glare.outputs["Image"], invert.inputs["Color"])
        links.new(invert.outputs["Color"], comp.inputs["Image"])
        return {"render_layers": rl, "glare": glare, "invert": invert, "composite": comp}

    tree = scene.node_tree
    nodes = tree.nodes
    links = tree.links
    nodes.clear()

    rl = nodes.new(type="CompositorNodeRLayers")
    glare = nodes.new(type="CompositorNodeGlare")
    glare.glare_type = "FOG_GLOW"
    glare.quality = "HIGH"
    glare.threshold = bloom_threshold
    glare.mix = bloom_mix

    invert = nodes.new(type="CompositorNodeInvert")
    invert.inputs["Fac"].default_value = 0.0  # Key to 1.0 for 1-2 frames on impact!

    comp = nodes.new(type="CompositorNodeComposite")

    links.new(rl.outputs["Image"], glare.inputs["Image"])
    links.new(glare.outputs["Image"], invert.inputs["Color"])
    links.new(invert.outputs["Color"], comp.inputs["Image"])

    return {"render_layers": rl, "glare": glare, "invert": invert, "composite": comp}


def add_impact_flash(invert_node: bpy.types.Node, frame: int, duration: int = 2) -> None:
    """Key a crisp 1-2 frame B&W/inverted sakuga impact flash in the compositor."""
    fac = invert_node.inputs["Fac"]
    fac.default_value = 0.0
    fac.keyframe_insert(data_path="default_value", frame=frame - 1)

    fac.default_value = 1.0
    fac.keyframe_insert(data_path="default_value", frame=frame)
    fac.keyframe_insert(data_path="default_value", frame=frame + max(duration - 1, 0))

    fac.default_value = 0.0
    fac.keyframe_insert(data_path="default_value", frame=frame + duration)


def add_razor_ring(
    name: str,
    location: Vec3,
    start_frame: int,
    duration: int = 6,
    max_scale: float = 4.0,
    color: RGBA = (0.0, 0.95, 1.0, 1.0),
    y_depth: float = 0.15,
    minor_radius: float = 0.012,
    collection: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    """Spawn a razor-thin shockwave ring behind fighters (y_depth=+0.15) so silhouettes stay crisp."""
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.45,
        minor_radius=minor_radius,
        location=(location[0], y_depth, location[2]),
        rotation=(1.5708, 0.0, 0.0),
    )
    ring = bpy.context.active_object
    ring.name = name
    ring.data.materials.append(make_emission_material(f"{name}_mat", color, strength=5.0))
    if collection is not None:
        for c in list(ring.users_collection):
            c.objects.unlink(ring)
        collection.objects.link(ring)

    ring.hide_render = True
    ring.hide_viewport = True
    ring.keyframe_insert(data_path="hide_render", frame=max(1, start_frame - 1))
    ring.keyframe_insert(data_path="hide_viewport", frame=max(1, start_frame - 1))

    ring.hide_render = False
    ring.hide_viewport = False
    ring.scale = (0.20, 0.20, 0.20)
    ring.keyframe_insert(data_path="hide_render", frame=start_frame)
    ring.keyframe_insert(data_path="hide_viewport", frame=start_frame)
    ring.keyframe_insert(data_path="scale", frame=start_frame)

    ring.scale = (max_scale, max_scale, max_scale)
    ring.keyframe_insert(data_path="scale", frame=start_frame + duration)

    ring.hide_render = True
    ring.hide_viewport = True
    ring.keyframe_insert(data_path="hide_render", frame=start_frame + duration + 1)
    ring.keyframe_insert(data_path="hide_viewport", frame=start_frame + duration + 1)
    return ring


def build_directional_sparks(
    collection: bpy.types.Collection,
    default_mat: Optional[bpy.types.Material] = None,
    count: int = 6,
) -> List[bpy.types.Object]:
    """Build sharp tapered 2D energy needles that burst in the direction of a blow."""
    if default_mat is None:
        default_mat = make_emission_material("DirectionalSparkDefaultMat", (1.0, 0.25, 0.20, 1.0), strength=7.5)
    streaks: List[bpy.types.Object] = []
    for i in range(count):
        bm = bmesh.new()
        v0 = bm.verts.new((0.0, -0.36, -0.015))
        v1 = bm.verts.new((0.0, -0.36, 0.015))
        v2 = bm.verts.new((0.95, -0.36, 0.045))
        v3 = bm.verts.new((1.25, -0.36, 0.0))
        v4 = bm.verts.new((0.95, -0.36, -0.045))
        bm.faces.new((v0, v1, v2, v3, v4))
        m = bpy.data.meshes.new(f"ImpactStreak_{i}")
        bm.to_mesh(m)
        bm.free()
        o = bpy.data.objects.new(f"ImpactStreak_{i}", m)
        o.data.materials.append(default_mat)
        o.scale = (0.001, 0.001, 0.001)
        collection.objects.link(o)
        streaks.append(o)
    return streaks


def flash_hit_burst(
    burst_objs: Sequence[bpy.types.Object],
    frame: int,
    loc: Vec3,
    dir_x: float = 1.0,
    color_mat: Optional[bpy.types.Material] = None,
    dir_z: float = 0.0,
    sc: float = 1.0,
) -> None:
    """Fire tapered needles radiating in a 90-degree cone in the exact direction of impact."""
    base_ang = math.atan2(dir_z, dir_x)
    offsets = [-0.72, -0.44, -0.16, 0.16, 0.44, 0.72]
    for idx, obj in enumerate(burst_objs):
        if color_mat is not None:
            if len(obj.data.materials) == 0:
                obj.data.materials.append(color_mat)
            else:
                obj.data.materials[0] = color_mat
        ang = base_ang + offsets[idx % len(offsets)]
        obj.location = (loc[0], -0.36, loc[2])
        obj.rotation_euler = (0.0, -ang, 0.0)
        obj.keyframe_insert("location", frame=frame)
        obj.keyframe_insert("rotation_euler", frame=frame)
        obj.scale = (0.001, 0.001, 0.001)
        obj.keyframe_insert("scale", frame=max(1, frame - 1))
        obj.scale = (sc * (0.85 + 0.12 * (idx % 3)), 1.0, sc)
        obj.keyframe_insert("scale", frame=frame)
        obj.scale = (sc * 1.45, 1.0, sc * 0.65)
        obj.keyframe_insert("scale", frame=frame + 2)
        obj.scale = (0.001, 0.001, 0.001)
        obj.keyframe_insert("scale", frame=frame + 4)


def build_dust_puffs(
    collection: bpy.types.Collection,
    count: int = 3,
    color: RGBA = (0.88, 0.86, 0.84, 1.0),
) -> List[bpy.types.Object]:
    """Build stylized 2D cloud discs for dash takeoffs, landing squashes, and ground slams."""
    dust_mat = make_emission_material("DustPuff2DMat", color, strength=1.15)
    puffs: List[bpy.types.Object] = []
    for i in range(count):
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.22, depth=0.08, location=(0, -0.25, 0.08))
        p = bpy.context.active_object
        p.name = f"DustPuff_{i}"
        p.rotation_euler = (math.radians(90), 0.0, 0.0)
        p.scale = (0.001, 0.001, 0.001)
        p.data.materials.append(dust_mat)
        for c in list(p.users_collection):
            c.objects.unlink(p)
        collection.objects.link(p)
        puffs.append(p)
    return puffs


def flash_dust(
    dust_objs: Sequence[bpy.types.Object],
    frame: int,
    loc_x: float,
    dir_x: float = 1.0,
    sc: float = 1.0,
) -> None:
    """Pop stylized 2D dust discs off Z=0.08 pushing outward from landing or slam point."""
    specs = [
        (0.0, 0.10, 0.9 * sc),
        (-0.28 * dir_x, 0.18, 1.15 * sc),
        (0.30 * dir_x, 0.14, 0.75 * sc),
    ]
    for obj, (dx, dz, s0) in zip(dust_objs, specs):
        obj.location = (loc_x + dx * 0.5, -0.25, dz)
        obj.keyframe_insert("location", frame=frame)
        obj.location = (loc_x + dx * 1.8, -0.25, dz + 0.16)
        obj.keyframe_insert("location", frame=frame + 5)
        obj.scale = (0.001, 0.001, 0.001)
        obj.keyframe_insert("scale", frame=max(1, frame - 1))
        obj.scale = (s0, s0 * 0.85, 1.0)
        obj.keyframe_insert("scale", frame=frame)
        obj.scale = (s0 * 1.45, s0 * 1.25, 1.0)
        obj.keyframe_insert("scale", frame=frame + 4)
        obj.scale = (0.001, 0.001, 0.001)
        obj.keyframe_insert("scale", frame=frame + 6)


def inject_tracked_camera_shake(
    scene: bpy.types.Scene,
    cam_obj: bpy.types.Object,
    shakes: Sequence[Tuple[int, float, int]],
    total_frames: int,
) -> None:
    """Sample moving camera base positions first, then inject decaying 2D X/Z shake keyframes."""
    shake_samples = []
    for sf, amp, dur in shakes:
        for k in range(0, dur + 1, 2):
            f = sf + k
            if f > total_frames:
                break
            scene.frame_set(f)
            decay = 1.0 - (k / max(dur, 1))
            s = (1 if (k // 2) % 2 == 0 else -1) * amp * decay
            shake_samples.append((f, cam_obj.location.x + s, cam_obj.location.y, cam_obj.location.z + s * 0.7))

    for f, cx, cy, cz in shake_samples:
        cam_obj.location = (cx, cy, cz)
        cam_obj.keyframe_insert("location", frame=f)


def setup_sakuga_compositor(
    bloom_threshold: float = 1.5,
    bloom_strength: float = 0.26,
    vignette_strength: float = 0.18,
) -> dict:
    """Configure Blender 5.x Sakuga compositor: Glare + Chromatic Aberration + Vignette + True B&W Ink Impact."""
    scene = bpy.context.scene

    if hasattr(scene, "compositing_node_group"):
        ng = bpy.data.node_groups.new("SakugaProComp", "CompositorNodeTree")
        scene.compositing_node_group = ng
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        nodes, links = ng.nodes, ng.links

        rl = nodes.new(type="CompositorNodeRLayers")
        glare = nodes.new(type="CompositorNodeGlare")
        for s_name, val in [
            ("Type", "FOG_GLOW"),
            ("Threshold", bloom_threshold),
            ("Strength", bloom_strength),
            ("Size", 0.55),
        ]:
            if s_name in glare.inputs:
                try:
                    glare.inputs[s_name].default_value = val
                except Exception:
                    pass

        lens = nodes.new(type="CompositorNodeLensdist")
        if "Dispersion" in lens.inputs:
            lens.inputs["Dispersion"].default_value = 0.0
        if "Fit" in lens.inputs:
            lens.inputs["Fit"].default_value = True

        # Subtle vignette via EllipseMask -> Blur -> Multiply
        mask = nodes.new(type="CompositorNodeEllipseMask")
        if "Size" in mask.inputs:
            mask.inputs["Size"].default_value = (0.95, 0.95)
        blur = nodes.new(type="CompositorNodeBlur")
        if "Size" in blur.inputs:
            blur.inputs["Size"].default_value = (180, 180)
        vignette_mix = nodes.new(type="ShaderNodeMix")
        vignette_mix.data_type = "RGBA"
        vignette_mix.blend_type = "MULTIPLY"
        vignette_mix.inputs[0].default_value = vignette_strength

        # True Monochrome Ink Impact Frame Branch: RGBToBW -> ColorRamp -> Invert -> Mix
        bw = nodes.new(type="CompositorNodeRGBToBW")
        ramp = nodes.new(type="ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.34
        ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
        ramp.color_ramp.elements[1].position = 0.40
        ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)

        impact_invert = nodes.new(type="CompositorNodeInvert")
        inv_key = "Factor" if "Factor" in impact_invert.inputs else "Fac"
        impact_invert.inputs[inv_key].default_value = 0.0

        impact_mix = nodes.new(type="ShaderNodeMix")
        impact_mix.data_type = "RGBA"
        impact_mix.blend_type = "MIX"
        impact_mix.inputs[0].default_value = 0.0

        comp = nodes.new(type="NodeGroupOutput")

        links.new(rl.outputs["Image"], glare.inputs["Image"])
        links.new(glare.outputs["Image"], lens.inputs["Image"])
        links.new(mask.outputs["Mask"], blur.inputs["Image"])
        links.new(lens.outputs["Image"], vignette_mix.inputs[6])
        links.new(blur.outputs["Image"], vignette_mix.inputs[7])

        links.new(vignette_mix.outputs[2], bw.inputs["Image"])
        links.new(bw.outputs["Val"], ramp.inputs["Factor"])
        links.new(ramp.outputs["Color"], impact_invert.inputs["Color"])

        links.new(vignette_mix.outputs[2], impact_mix.inputs[6])
        links.new(impact_invert.outputs["Color"], impact_mix.inputs[7])
        links.new(impact_mix.outputs[2], comp.inputs["Image"])

        return {
            "render_layers": rl,
            "glare": glare,
            "lens": lens,
            "vignette_mix": vignette_mix,
            "impact_mix": impact_mix,
            "impact_invert": impact_invert,
            "invert": impact_invert,
            "composite": comp,
        }

    # Blender 4.x fallback
    scene.use_nodes = True
    base = setup_flat_compositor(bloom_threshold=bloom_threshold, bloom_mix=bloom_strength)
    return base


def add_sakuga_impact_frame(
    comp: dict,
    frame: int,
    duration: int = 2,
    chromatic: float = 0.045,
) -> None:
    """Key crisp monochrome B&W ink impact frame(s) + chromatic aberration spike."""
    impact_mix = comp.get("impact_mix")
    impact_invert = comp.get("impact_invert") or comp.get("invert")
    lens = comp.get("lens")

    if impact_mix is not None:
        mix_fac = impact_mix.inputs[0]
        mix_fac.default_value = 0.0
        mix_fac.keyframe_insert("default_value", frame=max(1, frame - 1))
        mix_fac.default_value = 1.0
        mix_fac.keyframe_insert("default_value", frame=frame)
        mix_fac.keyframe_insert("default_value", frame=frame + max(duration - 1, 0))
        mix_fac.default_value = 0.0
        mix_fac.keyframe_insert("default_value", frame=frame + duration)

        if impact_invert is not None:
            inv_key = "Factor" if "Factor" in impact_invert.inputs else "Fac"
            inv_fac = impact_invert.inputs[inv_key]
            inv_fac.default_value = 1.0
            inv_fac.keyframe_insert("default_value", frame=frame)
            if duration >= 2:
                inv_fac.default_value = 0.0
                inv_fac.keyframe_insert("default_value", frame=frame + 1)
    elif impact_invert is not None:
        add_impact_flash(impact_invert, frame, duration=duration)

    if lens is not None and "Dispersion" in lens.inputs:
        disp = lens.inputs["Dispersion"]
        disp.default_value = 0.0
        disp.keyframe_insert("default_value", frame=max(1, frame - 1))
        disp.default_value = chromatic
        disp.keyframe_insert("default_value", frame=frame)
        disp.default_value = chromatic * 0.45
        disp.keyframe_insert("default_value", frame=frame + 2)
        disp.default_value = 0.0
        disp.keyframe_insert("default_value", frame=frame + 5)


def add_ground_crack(
    name: str,
    x: float,
    frame_appear: int,
    scale: float = 1.0,
    collection: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    """Spawn a permanent jagged 2D ground crack silhouette appearing at `frame_appear`."""
    bm = bmesh.new()
    branches = [
        ((-1.2, 0.0), (0.0, 0.14), (1.2, 0.0)),
        ((-0.6, 0.05), (-0.95, 0.42), (-0.75, 0.48)),
        ((0.35, 0.08), (0.85, 0.50), (0.65, 0.56)),
        ((-0.15, 0.06), (0.12, 0.36), (-0.05, 0.40)),
    ]
    for p0, p1, p2 in branches:
        v0 = bm.verts.new((p0[0] * scale, -0.18, p0[1] * scale))
        v1 = bm.verts.new((p1[0] * scale, -0.18, p1[1] * scale))
        v2 = bm.verts.new((p2[0] * scale, -0.18, p2[1] * scale))
        v3 = bm.verts.new(((p0[0] + 0.05) * scale, -0.18, (p0[1] - 0.05) * scale))
        bm.faces.new((v0, v1, v2, v3))

    m = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(m)
    bm.free()
    crack = bpy.data.objects.new(name, m)
    crack.location = (x, 0.0, 0.02)
    crack.data.materials.append(make_emission_material(f"{name}_Mat", (0.02, 0.02, 0.03, 1.0), strength=1.0))
    col = collection if collection is not None else bpy.context.scene.collection
    col.objects.link(crack)

    crack.hide_render = True
    crack.hide_viewport = True
    crack.keyframe_insert("hide_render", frame=max(1, frame_appear - 1))
    crack.keyframe_insert("hide_viewport", frame=max(1, frame_appear - 1))
    crack.hide_render = False
    crack.hide_viewport = False
    crack.keyframe_insert("hide_render", frame=frame_appear)
    crack.keyframe_insert("hide_viewport", frame=frame_appear)
    return crack


def build_debris_chips(
    collection: bpy.types.Collection,
    count: int = 8,
    color: RGBA = (0.08, 0.07, 0.09, 1.0),
) -> List[bpy.types.Object]:
    """Build jagged 2D rock chip polygons for ground slam debris bursts."""
    mat = make_emission_material("DebrisChip2DMat", color, strength=1.0)
    chips: List[bpy.types.Object] = []
    for i in range(count):
        bm = bmesh.new()
        r = 0.08 + (i % 3) * 0.035
        verts = [
            bm.verts.new((-r, -0.26, -r * 0.6)),
            bm.verts.new((r * 0.8, -0.26, -r * 0.9)),
            bm.verts.new((r * 1.1, -0.26, r * 0.4)),
            bm.verts.new((-r * 0.4, -0.26, r * 0.9)),
        ]
        bm.faces.new(verts)
        m = bpy.data.meshes.new(f"DebrisChip_{i}")
        bm.to_mesh(m)
        bm.free()
        obj = bpy.data.objects.new(f"DebrisChip_{i}", m)
        obj.data.materials.append(mat)
        obj.scale = (0.001, 0.001, 0.001)
        collection.objects.link(obj)
        chips.append(obj)
    return chips


def flash_debris(
    chips: Sequence[bpy.types.Object],
    frame: int,
    loc_x: float,
    loc_z: float = 0.10,
    dir_x: float = 1.0,
    sc: float = 1.0,
) -> None:
    """Blast rock debris chips outward along parabolic arcs over 10 frames."""
    rng = random.Random(frame)
    for idx, chip in enumerate(chips):
        vx = dir_x * rng.uniform(-1.1, 1.8) + (idx - len(chips) * 0.5) * 0.25
        apex = rng.uniform(0.45, 1.25) * sc
        spin = rng.uniform(-4.5, 4.5)

        chip.scale = (0.001, 0.001, 0.001)
        chip.keyframe_insert("scale", frame=max(1, frame - 1))
        chip.scale = (sc, sc, sc)
        chip.keyframe_insert("scale", frame=frame)
        chip.scale = (0.001, 0.001, 0.001)
        chip.keyframe_insert("scale", frame=frame + 10)

        for k in (0, 3, 6, 10):
            u = k / 10.0
            cx = loc_x + vx * u
            cz = max(0.03, loc_z + 4.0 * u * (1.0 - u) * apex - u * 0.08)
            chip.location = (cx, -0.26, cz)
            chip.rotation_euler = (0.0, spin * u, 0.0)
            chip.keyframe_insert("location", frame=frame + k)
            chip.keyframe_insert("rotation_euler", frame=frame + k)


def build_ambient_embers(
    collection: bpy.types.Collection,
    count: int = 22,
    x_range: Tuple[float, float] = (-8.0, 8.0),
    z_range: Tuple[float, float] = (0.2, 6.5),
    total_frames: int = 540,
    color: RGBA = (1.0, 0.32, 0.16, 1.0),
) -> List[bpy.types.Object]:
    """Build glowing ambient embers drifting upward across the timeline at y=+2.2."""
    mat = make_emission_material("AmbientEmberMat", color, strength=4.2)
    rng = random.Random(2026)
    embers: List[bpy.types.Object] = []
    for i in range(count):
        r = rng.uniform(0.025, 0.055)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=8, ring_count=6, radius=r, location=(0, 2.2, 0))
        e = bpy.context.active_object
        e.name = f"Ember_{i}"
        e.data.materials.append(mat)
        for c in list(e.users_collection):
            c.objects.unlink(e)
        collection.objects.link(e)

        x0 = rng.uniform(*x_range)
        z0 = rng.uniform(*z_range)
        drift_x = rng.uniform(-0.8, 0.8)
        rise_z = rng.uniform(1.6, 3.2)
        for f in range(1, total_frames + 1, 60):
            u = (f - 1) / max(total_frames - 1, 1)
            sway = math.sin(u * math.tau * 2.0 + i) * 0.25
            z_cur = z_range[0] + ((z0 - z_range[0] + rise_z * u) % max(z_range[1] - z_range[0], 1.0))
            e.location = (x0 + drift_x * u + sway, 2.2, z_cur)
            e.keyframe_insert("location", frame=f)
        embers.append(e)
    return embers
