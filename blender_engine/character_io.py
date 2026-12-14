"""Unified Fixed-Character & Power Loader for ASN Studio (17-bone + 8-IK standard).

Provides non-destructive appending from `outputs/blender/characters/{2D,3D}/`,
automatic pose reset (clearing baked stances like FireStickman's heat_stance),
rig validation against `animation_library_v2`, runtime 2D outline unification,
and unused-action cleanup for clean production `.blend` files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple

import bpy
from mathutils import Vector

from . import animation_library_v2 as v2
from .rig import make_emission_material

DEFAULT_CHARS_ROOT = Path(__file__).resolve().parents[1] / "outputs" / "blender" / "characters"

CHARACTER_REGISTRY: Dict[str, Tuple[str, str, str]] = {
    "volt": ("LightningStickman", "LightningStickman", "LightningStickman_Rig"),
    "lightning": ("LightningStickman", "LightningStickman", "LightningStickman_Rig"),
    "lightningstickman": ("LightningStickman", "LightningStickman", "LightningStickman_Rig"),
    "fire": ("FireStickman", "FireStickman", "FireStickman_Rig"),
    "firestickman": ("FireStickman", "FireStickman", "FireStickman_Rig"),
    "goku": ("GokuStickman", "GokuStickman", "GokuStickman_Rig"),
    "gokustickman": ("GokuStickman", "GokuStickman", "GokuStickman_Rig"),
    "zoro": ("ZoroStickman", "ZoroStickman", "ZoroStickman_Rig"),
    "zorostickman": ("ZoroStickman", "ZoroStickman", "ZoroStickman_Rig"),
}


def reset_rig_pose(arm: bpy.types.Object) -> None:
    """Reset all pose bones on `arm` to identity rest transforms."""
    for pb in arm.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)


def append_collection(blend_path: str | Path, collection_name: str) -> bpy.types.Collection:
    """Append `collection_name` from `blend_path` and link it to the active scene."""
    path_str = str(Path(blend_path).resolve())
    with bpy.data.libraries.load(path_str, link=False) as (df, dt):
        if collection_name not in df.collections:
            raise ValueError(f"Collection {collection_name!r} not found in {path_str}")
        dt.collections = [collection_name]
    coll = bpy.data.collections[collection_name]
    scene_coll = bpy.context.scene.collection
    if coll.name not in scene_coll.children:
        scene_coll.children.link(coll)
    return coll


def load_character(
    name: str,
    style: str = "2D",
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    facing: int = 1,
    reset_pose: bool = True,
    validate: bool = True,
    chars_root: Optional[Path] = None,
) -> Dict[str, object]:
    """Load a fixed ASN character (`volt`, `fire`, `goku`, `zoro`), reset pose, and validate rig."""
    key = name.strip().lower().replace("_", "").replace(" ", "")
    if key not in CHARACTER_REGISTRY:
        raise KeyError(f"Unknown character {name!r}; expected one of {sorted(CHARACTER_REGISTRY)}")

    coll_name, stem, rig_name = CHARACTER_REGISTRY[key]
    style_norm = style.strip().upper()
    if style_norm not in ("2D", "3D"):
        raise ValueError(f"Unsupported style {style!r}; expected '2D' or '3D'")

    root = Path(chars_root) if chars_root is not None else DEFAULT_CHARS_ROOT
    blend_path = root / style_norm / f"{stem}_{style_norm}.blend"

    existing_rig = bpy.data.objects.get(rig_name)
    if existing_rig is not None:
        arm = existing_rig
        coll = bpy.data.collections.get(coll_name)
    else:
        coll = append_collection(blend_path, coll_name)
        arm = bpy.data.objects.get(rig_name)
        if arm is None:
            arms = [o for o in coll.all_objects if o.type == "ARMATURE"]
            if not arms:
                raise RuntimeError(f"No Armature found in collection {coll_name!r}")
            arm = arms[0]

    if reset_pose:
        reset_rig_pose(arm)
    if validate:
        v2.validate_rig(arm)

    arm.location = Vector(location)
    v2.set_facing(arm, facing)
    return {"collection": coll, "armature": arm}


def load_power(
    power_name: str,
    style: str = "2D",
    location: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    parent_armature: Optional[bpy.types.Object] = None,
    parent_bone: Optional[str] = None,
    chars_root: Optional[Path] = None,
) -> Dict[str, object]:
    """Load a fixed elemental power (`LP_*` or `FP_*`) and optionally parent its Root Empty."""
    style_norm = style.strip().upper()
    if style_norm not in ("2D", "3D"):
        raise ValueError(f"Unsupported style {style!r}; expected '2D' or '3D'")

    if power_name.startswith("LP_"):
        pack_stem = "LightningPowers"
    elif power_name.startswith("FP_"):
        pack_stem = "FirePowers"
    else:
        raise ValueError(f"Power name {power_name!r} must start with 'LP_' or 'FP_'")

    root = Path(chars_root) if chars_root is not None else DEFAULT_CHARS_ROOT
    blend_path = root / style_norm / f"{pack_stem}_{style_norm}.blend"
    coll = append_collection(blend_path, power_name)
    root_empty = bpy.data.objects.get(f"{power_name}_Root")
    if root_empty is not None:
        root_empty.location = Vector(location)
        if parent_armature is not None and parent_bone is not None:
            root_empty.parent = parent_armature
            root_empty.parent_type = "BONE"
            root_empty.parent_bone = parent_bone
    return {"collection": coll, "root": root_empty}


def add_inverted_hull_outline(
    arm: bpy.types.Object,
    color: Tuple[float, float, float, float] = (1.0, 0.42, 0.04, 1.0),
    thickness: float = 0.018,
    mat_name: str = "ASN_Unified_Outline",
    skip_name_substrings: Tuple[str, ...] = ("Flame", "Eye", "Bolt", "FX"),
) -> int:
    """Add an inverted-hull Solidify outline to body meshes of `arm` (unifies Fire with 2D cast)."""
    mat = make_emission_material(mat_name, color, strength=1.3)
    mat.use_backface_culling = True
    added = 0
    for obj in arm.children_recursive:
        if obj.type != "MESH":
            continue
        if any(tok in obj.name for tok in skip_name_substrings):
            continue
        if obj.modifiers.get("Outline") is not None:
            continue
        obj.data.materials.append(mat)
        mod = obj.modifiers.new("Outline", "SOLIDIFY")
        mod.thickness = thickness
        mod.offset = 1.0
        mod.use_flip_normals = True
        mod.material_offset = len(obj.data.materials) - 1
        added += 1
    return added


def cleanup_unused_actions(keep: Optional[Iterable[str]] = None) -> int:
    """Remove unused Actions (clearing fake_user on unreferenced ones not in `keep`)."""
    keep_set = set(keep or ())
    active_actions = {
        ad.action
        for ob in bpy.data.objects
        for ad in (getattr(ob, "animation_data", None),)
        if ad is not None and ad.action is not None
    }
    removed = 0
    for act in list(bpy.data.actions):
        if act in active_actions or act.name in keep_set:
            continue
        act.use_fake_user = False
        if act.users == 0:
            bpy.data.actions.remove(act)
            removed += 1
    return removed
