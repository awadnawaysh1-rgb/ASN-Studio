"""Procedural Stickman Rig & Weapon Builder for Blender (bpy).

Implements the flat 2D silhouette & capsule-limb rig architecture from
`blender-stickman-fight-pro` with Adaptive Stickman glowing white oval eyes.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import bpy
import bmesh
from mathutils import Matrix, Vector

RGBA = Tuple[float, float, float, float]
Vec3 = Tuple[float, float, float]


def make_emission_material(name: str, color: RGBA, strength: float = 1.0) -> bpy.types.Material:
    """Create a flat, unlit emission material ideal for 2D silhouette stickman fights."""
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    out = nodes.new(type="ShaderNodeOutputMaterial")
    emit = nodes.new(type="ShaderNodeEmission")
    emit.inputs["Color"].default_value = color
    emit.inputs["Strength"].default_value = strength
    links.new(emit.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_limb(
    name: str,
    p0: Vec3,
    p1: Vec3,
    radius: float = 0.055,
    material: bpy.types.Material | None = None,
) -> bpy.types.Object:
    """Create a thick phone-readable cylinder limb spanning p0 -> p1."""
    v0, v1 = Vector(p0), Vector(p1)
    mid = (v0 + v1) / 2.0
    delta = v1 - v0
    length = max(delta.length, 1e-4)

    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=radius, depth=length, location=mid)
    obj = bpy.context.active_object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = delta.to_track_quat("Z", "Y")
    if material is not None:
        obj.data.materials.clear()
        obj.data.materials.append(material)
    return obj


def _parent_to_bone(obj: bpy.types.Object, armature: bpy.types.Object, bone_name: str) -> None:
    """Parent a mesh object directly to a specific bone while keeping world transform."""
    world_mat = obj.matrix_world.copy()
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_world = world_mat


def build_stickman(
    name: str = "VoltStick",
    body_color: RGBA = (0.02, 0.02, 0.03, 1.0),
    accent_color: RGBA = (0.0, 0.85, 1.0, 1.0),
    eye_color: RGBA = (1.0, 1.0, 1.0, 1.0),
    scale: float = 1.0,
    location: Vec3 = (0.0, 0.0, 0.0),
    limb_radius: float = 0.055,
    add_eyes: bool = True,
) -> Dict[str, bpy.types.Object]:
    """Spawn a procedural stickman armature + bone-parented limbs + IK empties.

    Proportions: head sphere ~1/6 total height, thick limbs for 9:16 phone readability.
    Returns a dict with keys: 'armature', 'collection', 'ik_targets'.
    """
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)

    body_mat = make_emission_material(f"{name}_body_mat", body_color, strength=1.0)
    eye_mat = make_emission_material(f"{name}_eye_mat", eye_color, strength=2.5)
    accent_mat = make_emission_material(f"{name}_accent_mat", accent_color, strength=3.0)

    # Joint coordinates in local character space (total height ~1.8m * scale)
    s = scale
    j = {
        "root": Vector((0.0, 0.0, 0.0)),
        "hips": Vector((0.0, 0.0, 0.92 * s)),
        "spine": Vector((0.0, 0.0, 1.15 * s)),
        "chest": Vector((0.0, 0.0, 1.38 * s)),
        "neck": Vector((0.0, 0.0, 1.48 * s)),
        "head_top": Vector((0.0, 0.0, 1.78 * s)),
        "shoulder.L": Vector((-0.18 * s, 0.0, 1.36 * s)),
        "elbow.L": Vector((-0.36 * s, 0.0, 1.12 * s)),
        "hand.L": Vector((-0.44 * s, 0.0, 0.86 * s)),
        "shoulder.R": Vector((0.18 * s, 0.0, 1.36 * s)),
        "elbow.R": Vector((0.36 * s, 0.0, 1.12 * s)),
        "hand.R": Vector((0.44 * s, 0.0, 0.86 * s)),
        "hip.L": Vector((-0.13 * s, 0.0, 0.90 * s)),
        "knee.L": Vector((-0.15 * s, -0.02 * s, 0.48 * s)),
        "foot.L": Vector((-0.16 * s, 0.0, 0.06 * s)),
        "toe.L": Vector((-0.16 * s, -0.14 * s, 0.02 * s)),
        "hip.R": Vector((0.13 * s, 0.0, 0.90 * s)),
        "knee.R": Vector((0.15 * s, -0.02 * s, 0.48 * s)),
        "foot.R": Vector((0.16 * s, 0.0, 0.06 * s)),
        "toe.R": Vector((0.16 * s, -0.14 * s, 0.02 * s)),
    }

    arm_data = bpy.data.armatures.new(f"{name}_ArmatureData")
    arm_obj = bpy.data.objects.new(f"{name}_Armature", arm_data)
    coll.objects.link(arm_obj)
    arm_obj.location = Vector(location)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    bone_specs = [
        ("root", j["root"], Vector((0, 0, 0.2 * s)), None, False),
        ("hips", j["hips"], j["spine"], "root", False),
        ("spine", j["spine"], j["chest"], "hips", True),
        ("chest", j["chest"], j["neck"], "spine", True),
        ("head", j["neck"], j["head_top"], "chest", True),
        ("shoulder.L", j["chest"], j["shoulder.L"], "chest", False),
        ("upper_arm.L", j["shoulder.L"], j["elbow.L"], "shoulder.L", True),
        ("forearm.L", j["elbow.L"], j["hand.L"], "upper_arm.L", True),
        ("shoulder.R", j["chest"], j["shoulder.R"], "chest", False),
        ("upper_arm.R", j["shoulder.R"], j["elbow.R"], "shoulder.R", True),
        ("forearm.R", j["elbow.R"], j["hand.R"], "upper_arm.R", True),
        ("thigh.L", j["hip.L"], j["knee.L"], "hips", False),
        ("shin.L", j["knee.L"], j["foot.L"], "thigh.L", True),
        ("foot.L", j["foot.L"], j["toe.L"], "shin.L", True),
        ("thigh.R", j["hip.R"], j["knee.R"], "hips", False),
        ("shin.R", j["knee.R"], j["foot.R"], "thigh.R", True),
        ("foot.R", j["foot.R"], j["toe.R"], "shin.R", True),
    ]

    created_bones: Dict[str, bpy.types.EditBone] = {}
    for bname, head, tail, parent_name, connected in bone_specs:
        b = eb.new(bname)
        b.head = head
        b.tail = tail
        if parent_name:
            b.parent = created_bones[parent_name]
            b.use_connect = connected
        created_bones[bname] = b

    bpy.ops.object.mode_set(mode="OBJECT")

    # Build thick capsule-style limbs and parent to bones
    offset = Vector(location)
    limb_defs = [
        ("spine", j["hips"], j["chest"], limb_radius * 1.15),
        ("upper_arm.L", j["shoulder.L"], j["elbow.L"], limb_radius),
        ("forearm.L", j["elbow.L"], j["hand.L"], limb_radius * 0.92),
        ("upper_arm.R", j["shoulder.R"], j["elbow.R"], limb_radius),
        ("forearm.R", j["elbow.R"], j["hand.R"], limb_radius * 0.92),
        ("thigh.L", j["hip.L"], j["knee.L"], limb_radius * 1.08),
        ("shin.L", j["knee.L"], j["foot.L"], limb_radius * 0.95),
        ("thigh.R", j["hip.R"], j["knee.R"], limb_radius * 1.08),
        ("shin.R", j["knee.R"], j["foot.R"], limb_radius * 0.95),
    ]

    for bname, p0, p1, rad in limb_defs:
        limb = make_limb(f"{name}_{bname}", p0 + offset, p1 + offset, radius=rad * s, material=body_mat)
        for c in list(limb.users_collection):
            c.objects.unlink(limb)
        coll.objects.link(limb)
        _parent_to_bone(limb, arm_obj, bname)

    # Head sphere (~1/6 total height)
    head_center = (j["neck"] + j["head_top"]) / 2.0 + offset
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.15 * s, location=head_center)
    head_mesh = bpy.context.active_object
    head_mesh.name = f"{name}_head"
    head_mesh.data.materials.append(body_mat)
    for c in list(head_mesh.users_collection):
        c.objects.unlink(head_mesh)
    coll.objects.link(head_mesh)
    _parent_to_bone(head_mesh, arm_obj, "head")

    # Adaptive Stickman signature: expressive glowing white oval eyes
    if add_eyes:
        for side, x_off in (("L", -0.055 * s), ("R", 0.055 * s)):
            eye_pos = head_center + Vector((x_off, -0.135 * s, 0.015 * s))
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.032 * s, location=eye_pos)
            eye = bpy.context.active_object
            eye.name = f"{name}_eye.{side}"
            eye.scale = (0.75, 0.35, 1.25)
            eye.data.materials.append(eye_mat)
            for c in list(eye.users_collection):
                c.objects.unlink(eye)
            coll.objects.link(eye)
            _parent_to_bone(eye, arm_obj, "head")

    # Accent energy ring / headband cue around chest or head for instant readability
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.155 * s,
        minor_radius=0.015 * s,
        location=head_center + Vector((0, 0, 0.06 * s)),
    )
    band = bpy.context.active_object
    band.name = f"{name}_accent_band"
    band.data.materials.append(accent_mat)
    for c in list(band.users_collection):
        c.objects.unlink(band)
    coll.objects.link(band)
    _parent_to_bone(band, arm_obj, "head")

    # IK Control Empties
    ik_targets: Dict[str, bpy.types.Object] = {}
    ik_defs = [
        ("hand_IK.L", "forearm.L", j["hand.L"] + offset, 2),
        ("hand_IK.R", "forearm.R", j["hand.R"] + offset, 2),
        ("foot_IK.L", "shin.L", j["foot.L"] + offset, 2),
        ("foot_IK.R", "shin.R", j["foot.R"] + offset, 2),
    ]
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    for target_name, bone_name, pos, chain_len in ik_defs:
        empty = bpy.data.objects.new(f"{name}_{target_name}", None)
        empty.empty_display_type = "SPHERE"
        empty.empty_display_size = 0.08 * s
        empty.location = pos
        coll.objects.link(empty)
        ik_targets[target_name] = empty

        pbone = arm_obj.pose.bones[bone_name]
        con = pbone.constraints.new("IK")
        con.target = empty
        con.chain_count = chain_len

    bpy.ops.object.mode_set(mode="OBJECT")
    return {"armature": arm_obj, "collection": coll, "ik_targets": ik_targets}


def build_weapon(
    name: str,
    armature: bpy.types.Object,
    hand_bone: str = "forearm.R",
    kind: str = "staff",
    length: float = 1.6,
    color: RGBA = (0.0, 0.9, 1.0, 1.0),
) -> bpy.types.Object:
    """Attach a glowing stickman weapon (staff or katana) to a fighter's hand bone."""
    mat = make_emission_material(f"{name}_mat", color, strength=3.5)
    radius = 0.028 if kind == "staff" else 0.022
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=radius, depth=length, location=(0, 0, 0))
    weapon = bpy.context.active_object
    weapon.name = name
    weapon.data.materials.append(mat)
    if kind == "katana":
        weapon.scale = (0.4, 1.3, 1.0)
    weapon.rotation_euler = (math.radians(90), 0.0, 0.0)
    _parent_to_bone(weapon, armature, hand_bone)
    return weapon


def attach_to_bone(
    obj: bpy.types.Object,
    armature: bpy.types.Object,
    bone_name: str,
    collection: Optional[bpy.types.Collection] = None,
) -> None:
    """Link `obj` to `collection` (if provided) and parent directly to `bone_name` tail."""
    if collection is not None:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        collection.objects.link(obj)
    obj.parent = armature
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    b = armature.data.bones[bone_name]
    tail_mat = armature.matrix_world @ b.matrix_local @ Matrix.Translation((0.0, b.length, 0.0))
    obj.matrix_parent_inverse = tail_mat.inverted()


def build_2d_stickman(
    name: str = "VoltStick",
    collection: Optional[bpy.types.Collection] = None,
    body_color: RGBA = (0.02, 0.025, 0.04, 1.0),
    accent_color: RGBA = (0.0, 0.94, 1.0, 1.0),
    eye_color: RGBA = (1.0, 1.0, 1.0, 1.0),
    torso_radius: float = 0.088,
    limb_radius: float = 0.070,
    add_eyes: bool = True,
    add_headband: bool = True,
) -> Dict[str, object]:
    """[LEGACY FK PATH] Spawn a pure 2D-plane vertical-rest stickman rig (Blender v3.2 core).

    Deprecated for new production battles: use `blender_engine.character_io.load_character()`
    with the unified 17-bone + 8-IK fixed character library (`outputs/blender/characters/`).
    Arms and legs hang straight -Z with roll=0.0 so local X rotation moves strictly
    in the 2D X-Z fight plane with zero out-of-plane twist.
    """
    col = collection
    if col is None:
        col = bpy.data.collections.new(f"{name}_2D")
        bpy.context.scene.collection.children.link(col)

    body_mat = make_emission_material(f"{name}_Body", body_color, strength=1.0)
    accent_mat = make_emission_material(f"{name}_Accent", accent_color, strength=4.5)
    eye_mat = make_emission_material(f"{name}_Eyes", eye_color, strength=5.5)

    arm_data = bpy.data.armatures.new(f"{name}_Arm")
    arm_obj = bpy.data.objects.new(f"{name}_Rig", arm_data)
    col.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_b(bn: str, h: Vec3, t: Vec3, parent: Optional[str] = None, conn: bool = False):
        b = eb.new(bn)
        b.head = Vector(h)
        b.tail = Vector(t)
        b.roll = 0.0
        if parent:
            b.parent = eb[parent]
            b.use_connect = conn
        return b

    add_b("Root", (0, 0, 0), (0, 0, 0.20))
    add_b("Pelvis", (0, 0, 0.94), (0, 0, 1.08), "Root")
    add_b("Torso", (0, 0, 1.08), (0, 0, 1.56), "Pelvis", True)
    add_b("Head", (0, 0, 1.56), (0, 0, 1.96), "Torso", True)

    add_b("UpperArm_L", (-0.05, 0, 1.50), (-0.05, 0, 1.14), "Torso")
    add_b("LowerArm_L", (-0.05, 0, 1.14), (-0.05, 0, 0.78), "UpperArm_L", True)
    add_b("UpperArm_R", (0.05, 0, 1.50), (0.05, 0, 1.14), "Torso")
    add_b("LowerArm_R", (0.05, 0, 1.14), (0.05, 0, 0.78), "UpperArm_R", True)

    add_b("Thigh_L", (-0.04, 0, 0.94), (-0.04, 0, 0.48), "Pelvis")
    add_b("Shin_L", (-0.04, 0, 0.48), (-0.04, 0, 0.04), "Thigh_L", True)
    add_b("Thigh_R", (0.04, 0, 0.94), (0.04, 0, 0.48), "Pelvis")
    add_b("Shin_R", (0.04, 0, 0.48), (0.04, 0, 0.04), "Thigh_R", True)

    # 3-bone articulated headband/scarf chain for v4.0 cloth lag & whip physics
    add_b("BandTail_1", (0, 0.20, 1.86), (0, 0.42, 1.86), "Head", False)
    add_b("BandTail_2", (0, 0.42, 1.86), (0, 0.64, 1.86), "BandTail_1", True)
    add_b("BandTail_3", (0, 0.64, 1.86), (0, 0.84, 1.86), "BandTail_2", True)

    bpy.ops.object.mode_set(mode="OBJECT")
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    limbs: Dict[str, bpy.types.Object] = {}

    def make_capsule(pname: str, bname: str, r: float) -> None:
        b = arm_data.bones[bname]
        p0, p1 = b.head_local, b.tail_local
        vec = p1 - p0
        length = max(vec.length, 1e-4)
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=r, depth=length)
        cyl = bpy.context.active_object
        cyl.name = f"{name}_{pname}"
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=r * 1.02, location=(0, 0, length * 0.5))
        s1 = bpy.context.active_object
        bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=r * 1.02, location=(0, 0, -length * 0.5))
        s2 = bpy.context.active_object
        bpy.ops.object.select_all(action="DESELECT")
        cyl.select_set(True)
        s1.select_set(True)
        s2.select_set(True)
        bpy.context.view_layer.objects.active = cyl
        bpy.ops.object.join()
        cyl.location = (p0 + p1) * 0.5
        cyl.rotation_mode = "QUATERNION"
        cyl.rotation_quaternion = vec.to_track_quat("Z", "Y")
        cyl.data.materials.append(body_mat)
        attach_to_bone(cyl, arm_obj, bname, col)
        limbs[bname] = cyl

    make_capsule("Torso", "Torso", torso_radius)
    for bn in ("UpperArm_L", "LowerArm_L", "UpperArm_R", "LowerArm_R", "Thigh_L", "Shin_L", "Thigh_R", "Shin_R"):
        make_capsule(bn, bn, limb_radius)

    hb = arm_data.bones["Head"]
    hc = (hb.head_local + hb.tail_local) * 0.5 + Vector((0, 0, 0.04))
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=0.22, location=hc)
    head = bpy.context.active_object
    head.name = f"{name}_Head"
    head.data.materials.append(body_mat)
    attach_to_bone(head, arm_obj, "Head", col)

    eye_objs: List[bpy.types.Object] = []
    if add_eyes:
        for side, sx in (("L", -0.075), ("R", 0.075)):
            bpy.ops.mesh.primitive_uv_sphere_add(
                segments=10, ring_count=8, radius=0.046, location=hc + Vector((sx, -0.20, 0.02))
            )
            eye = bpy.context.active_object
            eye.name = f"{name}_Eye_{side}"
            eye.scale = (0.78, 0.35, 1.38)
            eye.data.materials.append(eye_mat)
            attach_to_bone(eye, arm_obj, "Head", col)
            eye_objs.append(eye)

    if add_headband:
        bpy.ops.mesh.primitive_torus_add(
            major_radius=0.225, minor_radius=0.024, location=hc + Vector((0, 0, 0.07))
        )
        band = bpy.context.active_object
        band.name = f"{name}_Headband"
        band.data.materials.append(accent_mat)
        attach_to_bone(band, arm_obj, "Head", col)

        for bn, taper in (("BandTail_1", 1.0), ("BandTail_2", 0.82), ("BandTail_3", 0.62)):
            b = arm_data.bones[bn]
            mid = (b.head_local + b.tail_local) * 0.5
            seg_len = (b.tail_local - b.head_local).length
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=mid)
            seg = bpy.context.active_object
            seg.name = f"{name}_{bn}_Mesh"
            seg.scale = (0.036 * taper, seg_len * 1.08, 0.052 * taper)
            seg.data.materials.append(accent_mat)
            attach_to_bone(seg, arm_obj, bn, col)

    return {
        "armature": arm_obj,
        "collection": col,
        "limbs": limbs,
        "eyes": eye_objs,
        "band_bones": ("BandTail_1", "BandTail_2", "BandTail_3"),
        "materials": {"body": body_mat, "accent": accent_mat, "eye": eye_mat},
        "head_center": hc,
    }


def build_aura_shell(
    name: str,
    armature: bpy.types.Object,
    bone_name: str = "Torso",
    color: RGBA = (0.0, 0.94, 1.0, 1.0),
    collection: Optional[bpy.types.Collection] = None,
) -> bpy.types.Object:
    """Create a hollow jagged 14-point 2D anime ki/lightning aura shell around `armature`."""
    bm = bmesh.new()
    pts = 28  # 14 spikes alternating outer & inner
    inner_verts = []
    outer_verts = []
    for i in range(pts):
        ang = (i / pts) * math.tau
        r_out = 1.55 if i % 2 == 0 else 1.02
        r_in = 0.78
        # Build in armature Y-Z plane (which maps to 2D screen X-Z when facing FACE_R or FACE_L!)
        vy_o = math.cos(ang) * r_out * 0.78
        vz_o = math.sin(ang) * r_out
        vy_i = math.cos(ang) * r_in * 0.78
        vz_i = math.sin(ang) * r_in
        outer_verts.append(bm.verts.new((0.0, vy_o, vz_o)))
        inner_verts.append(bm.verts.new((0.0, vy_i, vz_i)))
    for i in range(pts):
        ni = (i + 1) % pts
        bm.faces.new((inner_verts[i], outer_verts[i], outer_verts[ni], inner_verts[ni]))

    mesh = bpy.data.meshes.new(f"{name}_AuraMesh")
    bm.to_mesh(mesh)
    bm.free()

    aura = bpy.data.objects.new(f"{name}_Aura", mesh)
    aura.data.materials.append(make_emission_material(f"{name}_AuraMat", color, strength=5.2))
    aura.scale = (0.001, 0.001, 0.001)
    col = collection if collection is not None else bpy.context.scene.collection
    col.objects.link(aura)
    aura.parent = armature
    aura.location = (0.0, 0.0, 1.15)
    return aura


def animate_aura_flicker(
    aura_obj: bpy.types.Object,
    f_start: int,
    f_end: int,
    base_scale: float = 1.15,
) -> None:
    """Key rapid 2-frame scale and rotation flicker across [f_start, f_end] for anime ki aura."""
    aura_obj.scale = (0.001, 0.001, 0.001)
    aura_obj.keyframe_insert("scale", frame=max(1, f_start - 1))

    idx = 0
    for f in range(f_start, f_end + 1, 2):
        sy = base_scale * (1.08 if idx % 2 == 0 else 0.92)
        sz = base_scale * (0.96 if idx % 2 == 0 else 1.14)
        aura_obj.scale = (1.0, sy, sz)
        aura_obj.rotation_euler = ((idx % 5 - 2) * 0.14, 0.0, 0.0)
        aura_obj.keyframe_insert("scale", frame=f)
        aura_obj.keyframe_insert("rotation_euler", frame=f)
        idx += 1

    aura_obj.scale = (0.001, 0.001, 0.001)
    aura_obj.keyframe_insert("scale", frame=f_end + 1)


def build_afterimage_ghosts(
    name: str,
    count: int = 3,
    tint_color: RGBA = (0.0, 0.85, 1.0, 1.0),
    collection: Optional[bpy.types.Collection] = None,
) -> List[Dict[str, object]]:
    """Spawn lightweight tinted stickman clones hidden by default for anime speed-afterimages."""
    strengths = [2.2, 1.4, 0.85]
    ghosts: List[Dict[str, object]] = []
    for i in range(count):
        g = build_2d_stickman(
            name=f"{name}_Ghost_{i}",
            collection=collection,
            body_color=tint_color,
            accent_color=tint_color,
            eye_color=tint_color,
            add_eyes=False,
            add_headband=False,
        )
        st = strengths[i] if i < len(strengths) else max(0.4, 2.2 - 0.55 * i)
        emit = g["materials"]["body"].node_tree.nodes.get("Emission")
        if emit is not None:
            emit.inputs["Strength"].default_value = st
        arm = g["armature"]
        for obj in [arm] + list(arm.children_recursive):
            obj.hide_render = True
            obj.hide_viewport = True
            obj.keyframe_insert("hide_render", frame=1)
            obj.keyframe_insert("hide_viewport", frame=1)
        ghosts.append(g)
    return ghosts
