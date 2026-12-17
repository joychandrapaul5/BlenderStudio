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

## Not started
Bedroom/hallway scenes, character animation, hand grip, 5-second test, full render, final mux.
