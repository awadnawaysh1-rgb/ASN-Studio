"""Render Configuration & FFmpeg Export Helpers for Blender Stickman Fights."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import bpy


def configure_scene_render(
    output_dir: str,
    resolution: tuple[int, int] = (1080, 1920),
    fps: int = 30,
    samples: int = 32,
    draft_percent: int = 100,
    flat_look: bool = True,
) -> bpy.types.Scene:
    """Configure Blender scene for crisp 9:16 (or 16:9) PNG-sequence rendering."""
    scene = bpy.context.scene
    # Prefer EEVEE Next (Blender 4.2+), fall back to EEVEE
    available_engines = {item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items}
    if "BLENDER_EEVEE_NEXT" in available_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    elif "BLENDER_EEVEE" in available_engines:
        scene.render.engine = "BLENDER_EEVEE"
    else:
        scene.render.engine = "BLENDER_WORKBENCH"

    scene.render.resolution_x, scene.render.resolution_y = resolution
    scene.render.resolution_percentage = draft_percent
    scene.render.fps = fps
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(Path(output_dir) / "frame_")

    if flat_look:
        scene.view_settings.view_transform = "Standard"
        scene.render.use_motion_blur = False
    else:
        scene.render.use_motion_blur = True
        scene.render.motion_blur_shutter = 0.4

    if hasattr(scene, "eevee"):
        scene.eevee.taa_render_samples = samples

    return scene


def build_ffmpeg_command(
    frames_pattern: str,
    output_mp4: str,
    audio_path: Optional[str] = None,
    fps: int = 30,
    crf: int = 16,
) -> List[str]:
    """Build a YouTube-ready H.264 (yuv420p) FFmpeg encoding command."""
    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-i",
        frames_pattern,
    ]
    if audio_path:
        cmd.extend(["-i", audio_path])
    cmd.extend([
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
    ])
    if audio_path:
        cmd.extend(["-c:a", "aac", "-b:a", "192k", "-shortest"])
    cmd.append(output_mp4)
    return cmd
