#!/usr/bin/env python3
"""Astral Age Sprint — build program (run by the coordinator, NOT by main.py).

Generates the 60-second vertical fantasy pilot "The Star-Weaver's Path"
from 8 AI-generated keyframe stills, a synthesized ambient pad, and ffmpeg.

Pipeline:
  1. Use the 8 keyframe images in ../frames/shot01.png .. shot08.png
     (original AI-generated stills, made by the agent's image-generation
     pipeline with the shot-1 image as the character reference so the
     traveller stays consistent; the Gemini image API was tried first and
     returns 0 requests/day on this key's Free Tier, so the script reuses
     existing frames and only calls `gemini-api image` for a missing one).
  2. Synthesize 60 s of ambient synth-pad audio (44.1 kHz, 16-bit PCM):
     numpy if available, otherwise pure stdlib (math + wave).
  3. Assemble video.mp4 with ffmpeg: slow Ken Burns zoompan on every
     shot (zoom 1.0 -> ~1.15, d=252 frames @ 30 fps = 8.4 s), 1 s
     crossfades between shots, libx264 yuv420p 30 fps, AAC 192k,
     ~2.5 Mbps, 1080x1920, exactly 60 s. (Note: d=225 at 7.5 s per shot
     with seven 1 s crossfades would total only 53 s, so each shot is
     8.4 s: 8 x 8.4 - 7 x 1 = 60.2 s, trimmed to 60 s.)

Working files (frames, audio, logs) live OUTSIDE the repo in
../frames/ so they are never committed. Final artefacts written into
the repo root: video.mp4 and (after the coordinator extracts it with
the exact ffmpeg commands from RULES.txt) keyframes.jpg.

All characters, visuals and audio are original. No AI video is used —
only still images + ffmpeg. No API keys or secrets are written anywhere.
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import wave

# ---------------------------------------------------------------- config

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
WORK_DIR = os.path.normpath(os.path.join(REPO_ROOT, "..", "frames"))
AUDIO_PATH = os.path.join(WORK_DIR, "ambient.wav")
VIDEO_PATH = os.path.join(REPO_ROOT, "video.mp4")

GEMINI_CLI = "gemini-api"
IMAGE_MODEL = "gemini-nano-banana-2.1"
ASPECT_RATIO = "9:16"

WIDTH, HEIGHT = 1080, 1920
FPS = 30
SHOT_SECONDS = 8.4          # 252 frames @ 30 fps; 8 shots - 7 x 1 s xfade = 60 s
FRAMES_PER_SHOT = 252
ZOOM_STEP = 0.0006          # 1.0 -> ~1.15 over 252 frames
N_SHOTS = 8
TOTAL_SECONDS = 60
XFADE_SECONDS = 1.0
SAMPLE_RATE = 44100
AUDIO_SECONDS = 60

CHARACTER_TAG = (
    "the exact same hooded traveller in deep indigo robes "
    "with glowing silver trim"
)

STYLE_SUFFIX = (
    "1980s airbrushed cosmic fantasy paperback cover art, Boris Vallejo and "
    "Roger Dean style, high-contrast airbrushed gradients, soft-focus neon "
    "glow with outer bloom on all light sources, rim lighting, subtle analog "
    "film grain, velvet airbrush texture, deep void space #080214, hot "
    "magenta #FF007F and electric cyan #00F0FF nebula, vertical 9:16 "
    "composition, no text, no watermark"
)

# Shot prompts (from brain-output.md section A). Each prompt repeats the
# identical CHARACTER_TAG so the traveller is consistent across shots.
SHOT_PROMPTS = [
    # Shot 1 (0-7.5s) — The Hook
    (
        "Towering ethereal {char}, standing on a floating obsidian monolith, "
        "palm facing the camera. Above the palm floats a glowing multi-layered "
        "golden geometric sigil of concentric star-polyhedrons. Behind, a vast "
        "airbrushed cosmic nebula of electric cyan and magenta swirls with "
        "starlight. Vertical composition: traveller centered in the lower-middle "
        "third, head about 35 percent from the top, hand with sigil dead center. "
        "Palette: deep indigo #100826, electric cyan #00F0FF, hot magenta "
        "#FF007F, radiant gold #FFD700. Instant visual impact, no fade from black."
    ),
    # Shot 2 (7.5-15s) — The Journey Deepens
    (
        "{char}, seen from behind in side profile, walking across a glowing "
        "crystalline bridge spanning an infinite purple abyss. Floating chrome "
        "planets with Saturn-like rings drift under twin moons. The bridge runs "
        "from bottom-left diagonally up-right toward a luminous star cluster. "
        "The traveller walks away in the mid-ground. Palette: deep violet "
        "#240A42, chrome silver #E0E8F0, neon lavender #C77DFF. Vast scale and depth."
    ),
    # Shot 3 (15-22.5s) — The Astral Artifact
    (
        "Close-up of a colossal floating cosmic astrolabe: spinning brass and "
        "chrome rings embedded with glowing opals and quartz crystals. The "
        "hands of {char} enter the frame from the sides, gently touching the "
        "central axis to align the spheres. The astrolabe fills 70 percent of "
        "the vertical frame, symmetrical circular geometry, hands across the "
        "lower third. Palette: polished brass #D4AF37, iridescent opal white "
        "#F0F8FF, teal energy lines #008080."
    ),
    # Shot 4 (22.5-30s) — The Prism Gateway
    (
        "A massive floating crystal pyramid splits a beam of starlight into "
        "rainbow prismatic airbrushed laser rays slicing across the vertical "
        "frame. {char} stands beneath it, arms raised in invocation. The "
        "crystal pyramid apex is at the top 15 percent, beams fan downward in "
        "a V-shape, the traveller at the focal point of beam convergence. "
        "Palette: saturated prism spectrum of red, yellow, green, cyan and "
        "violet on a dark space background #0A0014. Explosive burst of color."
    ),
    # Shot 5 (30-37.5s) — The Cosmic Passage
    (
        "{char} ascends in a column of swirling stardust, lifting off the "
        "ground, robes flowing upward as if caught in stellar wind. Countless "
        "glowing runic symbols float around like falling leaves. Vertical "
        "elongation: the traveller floats straight up the central vertical axis, "
        "runic glyphs scattered symmetrically. Palette: deep space black "
        "#05000A, starlight white #FFFFFF, glowing amber #FF8C00."
    ),
    # Shot 6 (37.5-45s) — The Realm of Light
    (
        "Breathtaking wide vista of the Astral Core: an immense celestial lotus "
        "flower made of glowing pink neon and translucent crystal floats in a "
        "sea of nebula. {char} is small, perched on an outer petal, gazing "
        "into the core. The giant celestial lotus dominates the upper 60 percent; "
        "the traveller is tiny in the lower third for dramatic scale. Palette: "
        "bubblegum pink #FF69B4, deep cosmic blue #000033, soft peach #FFDAB9. "
        "Serene, awe-filled mood."
    ),
    # Shot 7 (45-52.5s) — The Transformation
    (
        "Medium shot of {char} turning back toward the camera. The hood falls "
        "back slightly and glows from within, revealing a face made of swirling "
        "constellations and soft starlight. Both hands cradle a glowing orb of "
        "pure white stellar fire at chest level. The traveller's upper body is "
        "centered, face about 30 percent from the top. Palette: stellar white "
        "#FFFFFF, deep indigo #191970, electric violet #8A2BE2. Intimate, "
        "transformative moment."
    ),
    # Shot 8 (52.5-60s) — Resolution & Title
    (
        "{char} raises a glowing orb high above the head, sending a final pulse "
        "of light that fills the frame with a warm airbrushed sunrise glow across "
        "the nebula. At the very bottom, clean elegant chrome typography reads "
        "ASTRAL AGE. The orb is at top center, the traveller stands tall below, "
        "typography in the lower 10 percent margin, perfectly readable. Palette: "
        "dawn rose #FFB6C1, sunset gold #FFA500, deep space purple #301934. "
        "Triumphant resolution."
    ),
]


def shot_prompt(index):
    """Full image prompt for shot `index` (0-based)."""
    return SHOT_PROMPTS[index].format(char=CHARACTER_TAG) + " " + STYLE_SUFFIX


def frame_path(index):
    return os.path.join(WORK_DIR, "shot%02d.png" % (index + 1))


# ---------------------------------------------------------------- images

def run(cmd, description):
    print("+ %s" % " ".join(cmd), flush=True)
    result = subprocess.run(cmd)
    if result.returncode != 0:
        raise RuntimeError("%s failed (exit %d): %s"
                           % (description, result.returncode, " ".join(cmd)))
    return result


def generate_images():
    """Generate the 8 keyframes via the gemini-api image CLI.

    Shot 1 first, then shots 2-8 with shot 1 as the reference image (-i)
    for character consistency. Skips shots that already exist so a
    re-run resumes instead of regenerating everything.
    """
    os.makedirs(WORK_DIR, exist_ok=True)
    reference = frame_path(0)

    for index in range(N_SHOTS):
        out = frame_path(index)
        if os.path.isfile(out):
            print("shot %d already exists, skipping: %s" % (index + 1, out))
            continue
        cmd = [
            GEMINI_CLI, "image",
            "--model", IMAGE_MODEL,
            "--aspect-ratio", ASPECT_RATIO,
            "--out", out,
        ]
        if index > 0:
            cmd += ["-i", reference]
        cmd.append(shot_prompt(index))
        run(cmd, "image generation for shot %d" % (index + 1))

    missing = [frame_path(i) for i in range(N_SHOTS)
               if not os.path.isfile(frame_path(i))]
    if missing:
        raise RuntimeError("missing keyframes after generation: %s" % missing)


# ---------------------------------------------------------------- audio

def _pad_sample(t, freqs, gains):
    """One ambient-pad sample: detuned sines + slow tremolo, no numpy."""
    value = 0.0
    for freq, gain in zip(freqs, gains):
        # Three detuned voices per chord tone for a thick pad.
        value += gain * (
            math.sin(2.0 * math.pi * freq * t)
            + 0.6 * math.sin(2.0 * math.pi * freq * 1.003 * t)
            + 0.4 * math.sin(2.0 * math.pi * freq * 0.997 * t)
        )
    # Slow breathing tremolo.
    value *= 0.75 + 0.25 * math.sin(2.0 * math.pi * 0.07 * t)
    return value


def synth_audio_numpy():
    """60 s ambient pad with numpy: slow chord crossfades + echo."""
    import numpy as np

    n = SAMPLE_RATE * AUDIO_SECONDS
    t = np.arange(n, dtype=np.float64) / SAMPLE_RATE
    out = np.zeros(n, dtype=np.float64)

    # Four 15 s chords (Am9 -> Fmaj7 -> Cmaj7 -> G6), detuned saw-ish stack.
    chords = [
        [110.00, 164.81, 220.00, 261.63, 329.63],   # A2 E3 A3 C4 E4
        [87.31, 174.61, 220.00, 261.63, 349.23],    # F2 F3 A3 C4 F4
        [130.81, 196.00, 261.63, 329.63, 493.88],   # C3 G3 C4 E4 B4
        [98.00, 196.00, 246.94, 293.66, 329.63],    # G2 G3 B3 D4 E4
    ]
    chord_len = n // len(chords)
    for ci, freqs in enumerate(chords):
        seg = np.zeros(chord_len, dtype=np.float64)
        for freq in freqs:
            seg += np.sin(2 * np.pi * freq * t[:chord_len])
            seg += 0.6 * np.sin(2 * np.pi * freq * 1.003 * t[:chord_len])
            seg += 0.4 * np.sin(2 * np.pi * freq * 0.997 * t[:chord_len])
            # Soft "saw" shimmer: quiet 2nd harmonic.
            seg += 0.15 * np.sin(2 * np.pi * freq * 2.0 * t[:chord_len])
        # 3 s crossfade in/out at chord boundaries.
        fade = int(3 * SAMPLE_RATE)
        ramp = np.linspace(0, 1, fade)
        seg[:fade] *= ramp
        seg[-fade:] *= ramp[::-1]
        out[ci * chord_len:(ci + 1) * chord_len] += seg / len(freqs)

    # Slow tremolo + simple feedback echo (reverb/delay emulation).
    out *= 0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * t)
    echo = np.zeros(n, dtype=np.float64)
    delay = int(0.45 * SAMPLE_RATE)
    echo[delay:] = out[:-delay] * 0.35
    echo[2 * delay:] += out[:-2 * delay] * 0.15
    out = out + echo

    # Gentle overall fade in/out so the track starts and ends cleanly.
    fade = int(2 * SAMPLE_RATE)
    ramp = np.linspace(0, 1, fade)
    out[:fade] *= ramp
    out[-fade:] *= ramp[::-1]

    peak = np.max(np.abs(out)) or 1.0
    pcm = (out / peak * 0.85 * 32767).astype(np.int16)
    with wave.open(AUDIO_PATH, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())


def synth_audio_stdlib():
    """Same pad without numpy: pure math + wave, one sample at a time."""
    chords = [
        [110.00, 164.81, 220.00, 261.63, 329.63],
        [87.31, 174.61, 220.00, 261.63, 349.23],
        [130.81, 196.00, 261.63, 329.63, 493.88],
        [98.00, 196.00, 246.94, 293.66, 329.63],
    ]
    chord_seconds = AUDIO_SECONDS // len(chords)
    total = SAMPLE_RATE * AUDIO_SECONDS
    samples = []
    echo_buf = [0.0] * int(0.45 * SAMPLE_RATE)
    echo_idx = 0
    for i in range(total):
        t = i / SAMPLE_RATE
        ci = min(i // (SAMPLE_RATE * chord_seconds), len(chords) - 1)
        local = i - ci * SAMPLE_RATE * chord_seconds
        value = _pad_sample(t, chords[ci], [1.0 / len(chords[ci])] * len(chords[ci]))
        # 3 s crossfade at chord boundaries.
        fade = 3 * SAMPLE_RATE
        if local < fade:
            value *= local / fade
        elif local > chord_seconds * SAMPLE_RATE - fade:
            value *= (chord_seconds * SAMPLE_RATE - local) / fade
        # Feedback echo.
        delayed = echo_buf[echo_idx]
        echo_buf[echo_idx] = value + delayed * 0.35
        echo_idx = (echo_idx + 1) % len(echo_buf)
        value = value + delayed * 0.35
        samples.append(value)

    peak = max(abs(s) for s in samples) or 1.0
    frames = b"".join(
        struct.pack("<h", int(max(-1.0, min(1.0, s / peak * 0.85)) * 32767))
        for s in samples
    )
    with wave.open(AUDIO_PATH, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(frames)


def synth_audio():
    """Synthesize the 60 s ambient pad, numpy if available, else stdlib."""
    os.makedirs(WORK_DIR, exist_ok=True)
    try:
        import numpy  # noqa: F401
    except ImportError:
        print("numpy not available, using stdlib synth", flush=True)
        synth_audio_stdlib()
    else:
        synth_audio_numpy()
    print("audio written: %s" % AUDIO_PATH, flush=True)


# ---------------------------------------------------------------- video

def build_filtergraph():
    """Ken Burns zoompan per shot + 1 s xfade chain, total 60 s.

    Each input still is zoompanned for d=252 frames @ 30 fps (8.4 s),
    zooming from 1.0 toward 1.15. Consecutive clips crossfade for 1 s
    with offsets at 7.4, 14.8, 22.2, 29.6, 37.0, 44.4, 51.8 s, for a
    total of 8 x 8.4 - 7 x 1 = 60.2 s, trimmed to exactly 60 s.
    """
    parts = []
    for i in range(N_SHOTS):
        parts.append(
            "[{i}:v]scale=2160:3840,zoompan=z='min(zoom+{step},{zmax})':"
            "d={d}:s=1080x1920:fps=30,format=yuv420p,"
            "setpts=PTS-STARTPTS[v{i}]".format(
                i=i, step=ZOOM_STEP, zmax=1.15, d=FRAMES_PER_SHOT)
        )
    current = "v0"
    offset = SHOT_SECONDS - XFADE_SECONDS  # 6.5 s
    for i in range(1, N_SHOTS):
        nxt = "x%d" % i
        parts.append(
            "[{cur}][v{i}]xfade=transition=fade:duration={d}:offset={o}[{nxt}]"
            .format(cur=current, i=i, d=XFADE_SECONDS, o=offset, nxt=nxt)
        )
        current = nxt
        offset += SHOT_SECONDS - XFADE_SECONDS
    parts.append("[{cur}]trim=duration={total},setpts=PTS-STARTPTS[vout]"
                 .format(cur=current, total=TOTAL_SECONDS))
    return ";".join(parts)


def assemble_video():
    """Assemble video.mp4 from the 8 keyframes + ambient audio."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH")
    if not os.path.isfile(AUDIO_PATH):
        raise RuntimeError("audio missing: %s (run synth_audio first)" % AUDIO_PATH)

    cmd = ["ffmpeg", "-y"]
    # One still image per input (no -loop): zoompan emits FRAMES_PER_SHOT
    # frames from each single still, which sets each shot's duration.
    for i in range(N_SHOTS):
        cmd += ["-i", frame_path(i)]
    cmd += ["-i", AUDIO_PATH]
    cmd += [
        "-filter_complex", build_filtergraph(),
        "-map", "[vout]",
        "-map", "%d:a" % N_SHOTS,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-b:v", "2500k",
        "-maxrate", "2500k",
        "-bufsize", "5000k",
        "-c:a", "aac",
        "-b:a", "192k",
        "-t", str(TOTAL_SECONDS),
        "-movflags", "+faststart",
        VIDEO_PATH,
    ]
    run(cmd, "ffmpeg assembly")
    size = os.path.getsize(VIDEO_PATH)
    print("video written: %s (%.1f MiB)" % (VIDEO_PATH, size / 1024 / 1024), flush=True)
    if size >= 100 * 1024 * 1024:
        raise RuntimeError("video.mp4 exceeds the 100 MiB limit")


# ---------------------------------------------------------------- main

def main():
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step in ("all", "images"):
        generate_images()
    if step in ("all", "audio"):
        synth_audio()
    if step in ("all", "video"):
        assemble_video()
    if step == "all":
        print("done. Next step (coordinator): extract keyframes.jpg with "
              "the exact ffmpeg commands from RULES.txt, then run "
              "makefun check / bundle / submit.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
