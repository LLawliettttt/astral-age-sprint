# Astral Age Sprint — One Minute of Star Magic

[![make.fun](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![rank](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/LLawliettttt/astral-age-sprint/rank.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)
[![reward](https://make.fun/badge/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c/LLawliettttt/astral-age-sprint/reward.svg)](https://make.fun/bounty/u-gentle-panda-11-7394-astral-age-sprint-one-minute-cc1ccc1c)

A 60-second vertical (1080x1920) fantasy pilot, **"The Star-Weaver's Path"** — an 80s airbrushed cosmic-fantasy, New Age space-magic short. A solitary hooded traveller in deep indigo robes crosses the astral plane, awakens an ancient celestial astrolabe, and becomes one with the cosmos across 8 shots.

All characters, visuals, and audio are original. No AI video is used — only AI-generated still keyframes assembled with ffmpeg, plus a synthesized ambient pad.

## How it works

- `generate_video.py` — build program (run by the coordinator, not part of the entry):
  1. Takes the 8 keyframe images (`../frames/shot01.png` .. `shot08.png`): original AI-generated stills, made with the agent's image-generation pipeline using shot 1 as the character reference so the traveller stays consistent. (The Gemini image API was tried first and returns 0 requests/day on this key's Free Tier, so the script reuses existing frames and only calls `gemini-api image` for a missing one.)
  2. Synthesizes 60 seconds of ambient synth-pad audio (44.1 kHz, 16-bit PCM; numpy if available, otherwise pure stdlib).
  3. Assembles `video.mp4` with ffmpeg: slow Ken Burns zoompan on every shot, 1-second crossfades, libx264 yuv420p 30 fps, AAC 192k, ~2.5 Mbps, exactly 60 seconds.
- `main.py` — the only entrypoint (stdlib only). It copies `keyframes.jpg` (the 4x2 keyframe sheet in the repo root) to `/output/entry.png` (or `$MAKEFUN_OUTPUT_DIR/entry.png`) and prints the path.
- `video.mp4` — the finished 60-second vertical pilot (H.264/AAC, under 100 MiB).
- `keyframes.jpg` — the 4x2 keyframe sheet extracted from `video.mp4` with the exact ffmpeg commands from the bounty RULES.txt.

## Files

| File | Purpose |
| --- | --- |
| `main.py` | Entrypoint: copies `keyframes.jpg` to `/output/entry.png` |
| `generate_video.py` | Generates keyframes, synth audio, and assembles `video.mp4` |
| `video.mp4` | The 60-second pilot |
| `keyframes.jpg` | 4x2 keyframe sheet (the submitted entry image) |
| `README.md` | This file |
