"""One-based timeline. A freeze at f inserts h copies after f; resume at f+h+1."""
import math


def frame_index(value):
    return math.floor(value + 0.5)


def source_frame(frame, start=1, fps=60, source_fps=30):
    if min(fps, source_fps) <= 0:
        raise ValueError("Frame rates must be positive")
    return start + frame_index((frame - 1) * fps / source_fps)


def seconds(frame, fps=60):
    return (frame - 1) / fps


def shifted(frame, freezes):
    """Map an original marker to the final scene, once. Keys are original frames."""
    f = frame_index(frame)
    return f + sum(h for at, h in freezes.items() if at < f)
