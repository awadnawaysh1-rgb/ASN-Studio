# ASN Studio · Volt Stick

Two elemental fighters, one incoming strike, three different outcomes. This Blender study follows Fire and Lightning from an initial approach to a timed counter. The animation is silent.

![Counter timing after an evade, a guard and a late read](outputs/blender/phase-11-counter/v2/Counter.png)

**[Watch the 7-second counter comparison](outputs/blender/phase-11-counter/v2/Counter_Study.mp4)** · [Watch the response study](outputs/blender/phase-11-choice/Decision_Study.mp4)

## Open a scene

Download the repository and open [Early/Counter.blend](outputs/blender/phase-11-counter/v2/Early/Counter.blend) in Blender 5.3.1. Press Space to play frames 60–95 at 60 fps. Switch to camera view with Numpad 0 if needed. No Python setup is required for playback.

| Fire's response | First exchange | Return contact |
| --- | --- | --- |
| [Evade](outputs/blender/phase-11-counter/v2/Early/Counter.blend) | Clear at frame 72 | 79–80 |
| [Guard](outputs/blender/phase-11-counter/v2/Tight/Counter.blend) | Block at frame 72 | 82–83 |
| [Late](outputs/blender/phase-11-choice/Late/Choice.blend) | Body contact at frame 72 | None |

## Explore the project

- [2D](outputs/blender/characters/2D) and [3D](outputs/blender/characters/3D) character rigs and elemental powers
- [Phase 10 scenes](outputs/blender) covering grounding, weight transfer, rotation, landing, recoil and reactions
- [Animation engine](blender_engine) with timing, camera, motion and screen-space contact tools
- [Response selection](blender_engine/choice11.py) and [counter animation](outputs/blender/phase-11-counter/counter.py)

The selector estimates time to contact from three projected gaps. Read frame and available room are supplied inputs. Each response uses authored motion. The projected checks cover selected body parts at quarter-frame intervals. The two videos replay the action at normal speed and in slow motion with extra holds.

## Run the checks

From the repository root, use Python 3.11+ for the selector test and Blender 5.3.1 for the scene checks. Put Blender on your PATH first.

```sh
python tests/test_choice11.py
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P outputs/blender/phase-11-counter/counter.py -- verify Early
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P outputs/blender/phase-11-counter/counter.py -- verify Tight
```

This public snapshot covers work through Phase 11.2. Intermediate render plates are omitted. The optional packaging scripts expect locally generated PNG plates, Pillow, FFmpeg, ffprobe and Windows fonts. Use a separate scratch copy with fresh output directories for rebuilding.

© 2026 Volt Stick Studio. All rights reserved.
