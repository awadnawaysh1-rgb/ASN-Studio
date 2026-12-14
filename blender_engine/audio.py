"""Studio-Grade Procedural Fight Audio Engine & Sidechain Mixer (v4.0).

Mixes separate music and SFX tracks with automatic sidechain ducking on heavy
impacts, smooth tanh soft-limiter normalization (-1 dBFS), and exact silence windows.
"""

from __future__ import annotations

import math
import os
import random
import struct
import wave
from typing import List, Sequence, Tuple


class FightAudioMixer:
    """Dual-bus procedural fight audio synthesizer and sidechain mixer."""

    def __init__(
        self,
        duration: float,
        fps: float = 30.0,
        sr: int = 44100,
        seed: int = 402026,
    ) -> None:
        self.duration = float(duration)
        self.fps = float(fps)
        self.sr = int(sr)
        self.n_samples = int(self.sr * self.duration)
        self.music_buf: List[float] = [0.0] * self.n_samples
        self.sfx_buf: List[float] = [0.0] * self.n_samples
        self._duck_windows: List[Tuple[int, int, float]] = []
        self._silence_windows: List[Tuple[int, int]] = []
        self._rng = random.Random(seed)

    def _add_duck(self, t_start: float, dur: float, gain: float = 0.35) -> None:
        i0 = max(0, int(t_start * self.sr))
        i1 = min(self.n_samples, int((t_start + dur) * self.sr))
        if i1 > i0:
            self._duck_windows.append((i0, i1, gain))

    def add_silence_window(self, f_start: int, f_end: int) -> None:
        """Register an exact frame-accurate dead-silence window [f_start, f_end]."""
        i0 = max(0, int(((f_start - 1) / self.fps) * self.sr))
        i1 = min(self.n_samples, int((f_end / self.fps) * self.sr))
        if i1 > i0:
            self._silence_windows.append((i0, i1))

    def add_music_bed(
        self,
        bpm: float = 145.0,
        notes: Sequence[float] = (55.0, 55.0, 61.74, 49.0),
        intensity: float = 0.35,
    ) -> None:
        """Synthesize a driving dark-anime/phonk kick, hi-hat, and sub-bass pulse."""
        beat = 60.0 / bpm
        t = 0.0
        b_idx = 0
        while t < self.duration - 0.04:
            # Punchy kick
            i0 = int(t * self.sr)
            n = int(0.16 * self.sr)
            for k in range(n):
                idx = i0 + k
                if 0 <= idx < self.n_samples:
                    u = k / n
                    f = 118.0 * ((40.0 / 118.0) ** u)
                    self.music_buf[idx] += math.sin(2.0 * math.pi * f * (k / self.sr)) * math.exp(-10.5 * u) * intensity
            # Crisp off-beat hi-hat
            ht0 = t + beat * 0.5
            hi0 = int(ht0 * self.sr)
            hn = int(0.045 * self.sr)
            for k in range(hn):
                idx = hi0 + k
                if 0 <= idx < self.n_samples:
                    self.music_buf[idx] += (self._rng.random() * 2.0 - 1.0) * math.exp(-46.0 * (k / hn)) * 0.14 * intensity
            # Sub bass pulse
            note = notes[(b_idx // 4) % len(notes)]
            bi0 = int(t * self.sr)
            bn = int(beat * self.sr)
            for k in range(0, bn, 2):
                idx = bi0 + k
                if 0 <= idx < self.n_samples - 1:
                    val = math.sin(2.0 * math.pi * note * (idx / self.sr)) * 0.17 * intensity
                    self.music_buf[idx] += val
                    self.music_buf[idx + 1] += val
            t += beat
            b_idx += 1

    def add_whoosh(self, t_sec: float, dur: float = 0.12, amp: float = 0.30) -> None:
        i0 = int(t_sec * self.sr)
        n = max(1, int(dur * self.sr))
        prev = 0.0
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                env = math.sin(math.pi * u) ** 1.25
                raw = self._rng.random() * 2.0 - 1.0
                lp = prev * 0.62 + raw * 0.38
                prev = lp
                self.sfx_buf[idx] += lp * env * amp

    def add_flash_step(self, frame: int, amp: float = 0.42) -> None:
        """Crisp anime teleport / flash-step snap + air vacuum whoosh."""
        t0 = (frame - 1) / self.fps
        self.add_whoosh(max(0.0, t0 - 0.04), dur=0.08, amp=amp * 0.75)
        i0 = int(t0 * self.sr)
        n = int(0.11 * self.sr)
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                t = k / self.sr
                f = 1900.0 * ((320.0 / 1900.0) ** u)
                snap = math.sin(2.0 * math.pi * f * t) * math.exp(-24.0 * u)
                self.sfx_buf[idx] += snap * amp

    def add_slash_zing(self, frame: int, amp: float = 0.48) -> None:
        """Razor-sharp Dismantle slash slice + high metallic zing."""
        t0 = (frame - 1) / self.fps
        self.add_whoosh(max(0.0, t0 - 0.05), dur=0.09, amp=amp * 0.65)
        i0 = int(t0 * self.sr)
        n = int(0.18 * self.sr)
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                t = k / self.sr
                f = 2400.0 * ((680.0 / 2400.0) ** u)
                zing = math.sin(2.0 * math.pi * f * t) * math.exp(-16.0 * u)
                slice_n = (self._rng.random() * 2.0 - 1.0) * math.exp(-28.0 * u) * 0.6
                self.sfx_buf[idx] += (zing * 0.65 + slice_n) * amp

    def add_hit_stack(self, frame: int, heavy: bool = False) -> None:
        """Layered hit: pre-hit whoosh + low thud + sharp crack + metallic clang (+ sidechain duck)."""
        t_hit = (frame - 1) / self.fps
        self.add_whoosh(max(0.0, t_hit - 0.085), dur=0.11, amp=0.36 if heavy else 0.24)
        dur = 0.44 if heavy else 0.24
        i0 = int(t_hit * self.sr)
        n = int(dur * self.sr)
        amp = 0.86 if heavy else 0.58
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                t = k / self.sr
                thud = math.sin(2.0 * math.pi * (155.0 * ((30.0 / 155.0) ** u)) * t) * math.exp(-7.2 * u)
                crack = (self._rng.random() * 2.0 - 1.0) * math.exp(-30.0 * u) * 0.72
                clang = math.sin(2.0 * math.pi * 1580.0 * t) * math.exp(-20.0 * u) * 0.28
                self.sfx_buf[idx] += (thud + crack + clang) * amp
        if heavy:
            self._add_duck(max(0.0, t_hit - 0.02), dur=0.36, gain=0.32)

    def add_ground_slam(self, frame: int, amp: float = 0.72) -> None:
        """Heavy sub thump + low-passed rock crumble on ground slams."""
        t0 = (frame - 1) / self.fps
        i0 = int(t0 * self.sr)
        n = int(0.42 * self.sr)
        lp = 0.0
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                t = k / self.sr
                sub = math.sin(2.0 * math.pi * (95.0 * ((26.0 / 95.0) ** u)) * t) * math.exp(-6.5 * u)
                raw = self._rng.random() * 2.0 - 1.0
                lp = lp * 0.82 + raw * 0.18
                crumble = lp * math.exp(-8.0 * u) * 0.85
                self.sfx_buf[idx] += (sub + crumble) * amp
        self._add_duck(max(0.0, t0 - 0.01), dur=0.28, gain=0.40)

    def add_bass_drop(self, frame: int, dur: float = 1.5, amp: float = 0.90) -> None:
        t0 = (frame - 1) / self.fps
        i0 = int(t0 * self.sr)
        n = int(dur * self.sr)
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                t = k / self.sr
                f = 125.0 * ((28.0 / 125.0) ** (u ** 0.7))
                self.sfx_buf[idx] += math.sin(2.0 * math.pi * f * t) * math.exp(-2.6 * u) * amp
        self._add_duck(max(0.0, t0 - 0.02), dur=min(0.65, dur * 0.5), gain=0.30)

    def add_electric_surge(self, frame: int, dur: float = 1.2, amp: float = 0.38) -> None:
        i0 = int(((frame - 1) / self.fps) * self.sr)
        n = int(dur * self.sr)
        prev = 0.0
        for k in range(n):
            idx = i0 + k
            if 0 <= idx < self.n_samples:
                u = k / n
                raw = self._rng.random() * 2.0 - 1.0
                hp = raw - prev * 0.86
                prev = raw
                buzz = math.sin(2.0 * math.pi * (120.0 + 240.0 * u) * (k / self.sr)) * 0.28
                self.sfx_buf[idx] += (hp * 0.75 + buzz) * math.sin(math.pi * u) * amp

    def render_wav(self, out_path: str) -> str:
        """Mix music (sidechain-ducked) + SFX with tanh soft-limiter (-1 dBFS) and write WAV."""
        duck_env = [1.0] * self.n_samples
        for i0, i1, gain in self._duck_windows:
            span = max(i1 - i0, 1)
            for idx in range(i0, i1):
                u = (idx - i0) / span
                # Fast attack (first 10%), smooth release back to 1.0
                g = gain + (1.0 - gain) * (u ** 1.6) if u > 0.1 else (1.0 - (1.0 - gain) * (u / 0.1))
                if g < duck_env[idx]:
                    duck_env[idx] = g

        mixed = [0.0] * self.n_samples
        for i in range(self.n_samples):
            raw = self.music_buf[i] * duck_env[i] + self.sfx_buf[i]
            # Smooth tanh soft limiter targeting -1 dBFS (~0.891 peak)
            mixed[i] = math.tanh(raw * 1.15) * 0.891

        for i0, i1 in self._silence_windows:
            for i in range(i0, i1):
                mixed[i] = 0.0

        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        with wave.open(out_path, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(self.sr)
            chunk = bytearray()
            for s in mixed:
                v = max(-32767, min(32767, int(s * 32767)))
                chunk.extend(struct.pack("<hh", v, v))
                if len(chunk) >= 65536:
                    wf.writeframes(chunk)
                    chunk.clear()
            if chunk:
                wf.writeframes(chunk)
        return out_path
