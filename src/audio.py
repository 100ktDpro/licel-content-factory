"""Dynamic royalty-free background audio with non-repeating rotation.

- If custom .mp3/.m4a/.wav tracks exist in assets/music/, rotates through them in order
  without repeating consecutive posts.
- Otherwise, synthesizes 6 distinct warm piano-arpeggio + soft pad moods (100% copyright-free).
"""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 44100

# Six distinct musical moods: (name, tempo_bpm, chords_hz)
MOODS: list[tuple[str, float, list[list[float]]]] = [
    (
        "piano_amanecer",
        78.0,
        [
            [261.63, 329.63, 392.00, 523.25],  # C
            [220.00, 261.63, 329.63, 440.00],  # Am
            [174.61, 220.00, 261.63, 349.23],  # F
            [196.00, 246.94, 293.66, 392.00],  # G
        ],
    ),
    (
        "brisa_tarde",
        84.0,
        [
            [293.66, 369.99, 440.00, 587.33],  # D
            [246.94, 293.66, 369.99, 493.88],  # Bm
            [196.00, 246.94, 293.66, 392.00],  # G
            [220.00, 277.18, 329.63, 440.00],  # A
        ],
    ),
    (
        "calma_hogar",
        72.0,
        [
            [196.00, 246.94, 293.66, 392.00],  # G
            [164.81, 196.00, 246.94, 329.63],  # Em
            [261.63, 329.63, 392.00, 493.88],  # Cmaj7
            [293.66, 369.99, 440.00, 587.33],  # D
        ],
    ),
    (
        "luz_serena",
        88.0,
        [
            [220.00, 277.18, 329.63, 440.00],  # A
            [185.00, 220.00, 277.18, 369.99],  # F#m
            [293.66, 369.99, 440.00, 554.37],  # Dmaj7
            [164.81, 207.65, 246.94, 329.63],  # E
        ],
    ),
    (
        "reflexion_suave",
        68.0,
        [
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [261.63, 329.63, 392.00, 493.88],  # Cmaj7
            [293.66, 349.23, 440.00, 523.25],  # Dm7
            [196.00, 246.94, 293.66, 392.00],  # G
        ],
    ),
    (
        "pausa_noche",
        74.0,
        [
            [164.81, 196.00, 246.94, 293.66],  # Em7
            [261.63, 329.63, 392.00, 493.88],  # Cmaj7
            [196.00, 246.94, 293.66, 369.99],  # Gmaj7
            [293.66, 369.99, 440.00, 587.33],  # D
        ],
    ),
]

ARPEGGIO_PATTERN = [0, 1, 2, 3, 2, 1, 3, 2]


def _synthesize_piano_arpeggio_wav(
    output_path: Path,
    chords: list[list[float]],
    tempo_bpm: float,
    duration_s: float,
) -> Path:
    total_samples = int(SAMPLE_RATE * duration_s)
    beat_s = 60.0 / tempo_bpm
    step_s = beat_s * 0.5  # eighth-note gentle arpeggio
    chord_s = step_s * len(ARPEGGIO_PATTERN)
    fade_in = int(SAMPLE_RATE * 0.9)
    fade_out = int(SAMPLE_RATE * 1.6)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)

        frames = bytearray()
        for i in range(total_samples):
            t = i / SAMPLE_RATE
            chord_idx = int(t // chord_s) % len(chords)
            freqs = chords[chord_idx]

            # 1) Soft warm bass pad (very gentle foundation)
            root = freqs[0] * 0.5
            pad = (
                math.sin(2.0 * math.pi * root * t) * 0.35
                + math.sin(2.0 * math.pi * freqs[1] * 0.5 * t) * 0.16
            ) * (0.85 + 0.15 * math.sin(2.0 * math.pi * 0.25 * t))

            # 2) Soft felt-piano arpeggio note with natural exponential decay
            step_idx = int(t // step_s)
            note_age = t - step_idx * step_s
            note_freq = freqs[ARPEGGIO_PATTERN[step_idx % len(ARPEGGIO_PATTERN)]]
            attack = min(1.0, note_age / 0.018)
            decay = math.exp(-3.4 * note_age)
            piano = (
                math.sin(2.0 * math.pi * note_freq * t) * 0.65
                + math.sin(2.0 * math.pi * (note_freq * 2.0) * t) * 0.18 * math.exp(-6.0 * note_age)
                + math.sin(2.0 * math.pi * (note_freq * 3.0) * t) * 0.05 * math.exp(-9.0 * note_age)
            ) * attack * decay

            # 3) Subtle melody accent on bar downbeat
            bar_age = t % chord_s
            top_note = freqs[-1] * 2.0
            shimmer = (
                math.sin(2.0 * math.pi * top_note * t)
                * min(1.0, bar_age / 0.03)
                * math.exp(-2.2 * bar_age)
                * 0.14
            )

            env = 1.0
            if i < fade_in:
                env *= i / max(1, fade_in)
            elif i > total_samples - fade_out:
                env *= (total_samples - i) / max(1, fade_out)

            val = (pad * 0.42 + piano * 0.52 + shimmer) * env * 0.68
            val = max(-0.95, min(0.95, val))
            frames.extend(struct.pack("<h", int(val * 32767)))

        wf.writeframes(bytes(frames))

    return output_path


def get_background_audio(
    assets_dir: Path,
    output_dir: Path,
    duration_s: float = 32.0,
    rotation_index: int = 0,
) -> Path:
    """Rotate custom tracks from assets/music without repeating, or synthesize 6 varied moods."""
    custom_tracks: list[Path] = []
    if assets_dir.exists():
        custom_tracks = sorted(
            p for p in assets_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".mp3", ".m4a", ".wav"}
        )
    if custom_tracks:
        chosen = custom_tracks[rotation_index % len(custom_tracks)]
        print(f"[audio] Usando pista personalizada ({rotation_index % len(custom_tracks) + 1}/{len(custom_tracks)}): {chosen.name}")
        return chosen

    name, bpm, chords = MOODS[rotation_index % len(MOODS)]
    out_wav = output_dir / f"_ambient_{name}.wav"
    _synthesize_piano_arpeggio_wav(out_wav, chords, tempo_bpm=bpm, duration_s=duration_s)
    print(f"[audio] Melodía piano/ambiente generada: {name} ({bpm:.0f} BPM, {duration_s:.0f}s)")
    return out_wav
