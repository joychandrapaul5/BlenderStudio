# Leo short: status (2026-12-18)

Project: 59.4 s Zack-style 3D horror short, "What if you could hear everyone's thoughts?" Voice: ElevenLabs "Liam - Viral Short-Form Storyteller".

## Done
- Script approved, voiceover generated and pause-trimmed (`leo-short/audio/vo_trimmed.mp3`, 59.4 s, words untouched).
- Caption/word/shot timing (`leo-short/timing/timing.json`, `.srt`) and 14-shot list (`leo-short/Leo_shot_list.md`). Old shots 2+3 merged, so 14 shots, not 15. Timing is fitted to pauses, not word-level ASR (`timing/align_audio.py`).
- Blender 5.2.6 works in the cloud via PyPI `bpy` (`scripts/setup_bpy_52.sh`). Measured: ~5 s per 720p Cycles CPU frame at 24 samples on the 2-CPU sandbox, so the full film is a multi-hour render.

## Blocked / limits in the Claude Code Web sandbox
- MPFB cannot be installed: extensions.blender.org, github.com (web/zip) and static.makehumancommunity.org are blocked, so no new characters can be built. Only the pack's ready-made rigs exist (Mom, and a boy "Kid" in a male casual suit); there is no adult male "Leo".
- Poly Haven (api.polyhaven.com) is blocked: rooms must be built procedurally from primitives.
- No GPU; 2 CPUs, 7 GB RAM.
- No Blender app GUI, so frames are checked by rendering stills.

## Update: scenes, animation and 5-second test (same day)
- `leo-short/blender/leo_build.py` builds the bedroom, corridor, door and lever procedurally and renders any frame from time t (no keyframes needed). Run: `python -I leo-short/blender/leo_build.py -- <out> <samples> <width> <sheet|a-b|all>` with the venv from `scripts/setup_bpy_52.sh`.
- 14 shots (not 15: old shots 2+3 merged, see `Leo_shot_list.md`). Leo is the pack's BOY rig (MPFB unavailable); the smiling figure in shot 14 is the pack's woman rig.
- Verified by stills (`renders/stills`): bedroom + clock, wall/ceiling/floor shots, hands over ears (6, 8, 9), run and corridor walk (7, 8), black card (10), over-the-shoulder door reveal (14).
- `leo-short/blender/grip_fit.py` fits the left hand to the lever numerically. After the fit, fingertips/joints sit 1.3-2.4 cm from the bar axis (radius 1.05 cm), nothing penetrates.
- 5-second test (`renders/test_5s/Leo_test_5s.mp4`, t=46.0-51.0 s, 360x640, voice + captions): **grip NOT good enough.** The hand reads as a fist resting on the lever base with an awkward foreshortened forearm; the fingers do not visibly wrap the bar, and the hand is not re-fitted as the lever turns. Do not treat the grip requirement as met.
- Full render NOT done. Measured cost: about 3 s fixed + 1 s per sample per 360x640 frame on 2 CPUs (about 10 s/frame at 6 spp). 1425 frames is about 4 hours at 360x640 and more at higher quality.

## Next steps
1. Fix the grip: build a proper hand pose (curl axis and wrist roll per finger, thumb opposing), refit at several lever angles, and check close-ups.
2. Check the remaining shots in motion (shots 3-5 are weak: plain wall/floor).
3. Render all frames in chunks (`FRAMES=a-b`, resumes by skipping existing PNGs), then `leo-short/make_video.sh`.
