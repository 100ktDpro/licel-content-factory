"""Generate gentle, warm, 100% royalty-free ambient music pads (no copyright claims).

If custom .mp3/.m4a/.wav tracks are placed in assets/music/, those are used automatically.
Otherwise, generates a calm harmonic chord progression WAV on the fly in <1 second.
"""

from __future__ import annotations

import math
import random
import struct
import wave
from pathlib import Path

SAMPLE_RATE = 22050

# Three calm, warm chord progressions (frequencies in Hz) suited for reflection & coaching.
PROGRESSIONS: list[tuple[str, list[list[float]]]] = [
    (
        "calma_manana",
        [
            [261.63, 329.63, 392.00, 493.88],  # Cmaj7
            [220.00, 261.63, 329.63, 392.00],  # Am7
            [174.61, 220.00, 261.63, 329.63],  # Fmaj7
            [196.00, 246.94, 293.66, 392.00],  # G
        ],
    ),
    (
        "serenidad_tarde",
        [
            [220.00, 277.18, 329.63, 415.30],  # Amaj7
            [185.00, 220.00, 277.18, 329.63],  # F#m7
            [146.83, 185.00, 220.00, 277.18],  # Dmaj7
            [164.81, 207.65, 246.94, 329.63],  # E
        ],
    ),
    (
        "paz_noche",
        [
            [196.00, 246.94, 293.66, 369.99],  # Gmaj7
            [164.81, 196.00, 246.94, 293.66],  # Em7
            [130.81, 164.81, 196.00, 246.94],  # Cmaj7
            [146.83, 185.00, 220.00, 293.66],  # D
        ],
    ),
]


def _synthesize_pad_wav(output_path: Path, chords: list[list[float]], duration_s: float) -> Path:
    total_samples = int(SAMPLE_RATE * duration_s)
    chord_len = total_samples / len(chords)
    fade_in = int(SAMPLE_RATE * 1.4)
    fade_out = int(SAMPLE_RATE * 2.0)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)

        frames = bytearray()
        for i in range(total_samples):
            t = i / SAMPLE_RATE
            chord_idx = min(len(chords) - 1, int(i // chord_len))
            local_pos = (i - chord_idx * chord_len) / chord_len

            # Smooth swell per chord so transitions feel soft and meditative.
            chord_env = math.sin(math.pi * max(0.0, min(1.0, local_pos))) ** 0.55

            sample = 0.0
            freqs = chords[chord_idx]
            for f_idx, freq in enumerate(freqs):
                # Warm fundamental + subtle soft octave shimmer
                detune = 1.0 + (0.002 if f_idx % 2 == 0 else -0.002)
                sample += math.sin(2.0 * math.pi * freq * t) * 0.55
                sample += math.sin(2.0 * math.pi * (freq * 0.5 * detune) * t) * 0.28
                sample += math.sin(2.0 * math.pi * (freq * 2.0) * t) * 0.07

            # Very gentle breathing tremolo
            breath = 0.88 + 0.12 * math.sin(2.0 * math.pi * 0.18 * t)

            env = chord_env * breath
            if i < fade_in:
                env *= i / max(1, fade_in)
            elif i > total_samples - fade_out:
                env *= (total_samples - i) / max(1, fade_out)

            val = (sample / max(1, len(freqs))) * env * 0.24
            val = max(-0.98, min(0.98, val))
            frames.extend(struct.pack("<h", int(val * 32767)))

        wf.writeframes(bytes(frames))

    return output_path


def get_background_audio(assets_dir: Path, output_dir: Path, duration_s: float = 16.0) -> Path:
    """Return a custom royalty-free track from assets/music if present, else synthesize one."""
    custom_tracks = []
    if assets_dir.exists():
        custom_tracks = [
            p for p in assets_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".mp3", ".m4a", ".wav"}
        ]
    if custom_tracks:
        chosen = random.choice(custom_tracks)
        print(f"[audio] Usando pista personalizada: {chosen.name}")
        return chosen

    name, chords = random.choice(PROGRESSIONS)
    out_wav = output_dir / f"_ambient_{name}.wav"
    _synthesize_pad_wav(out_wav, chords, duration_s=duration_s)
    print(f"[audio] Pista ambiental cálida generada: {name} ({duration_s:.0f}s)")
    return out_wav
