"""Dynamic royalty-free background music: Jamendo API -> Freesound CC0 -> custom MP3 -> synthesized piano.

Tracks used audio IDs via history.json so songs never repeat consecutively.
"""

from __future__ import annotations

import math
import os
import random
import struct
import wave
from pathlib import Path
from typing import Any

import requests

SAMPLE_RATE = 44100
JAMENDO_TRACKS_URL = "https://api.jamendo.com/v3.0/tracks/"
FREESOUND_SEARCH_URL = "https://freesound.org/apiv2/search/text/"

# Warm lo-fi & modern chill instrumental tags suited to Licel's Paz en Casa editorial brand.
JAMENDO_TAG_ROTATION = [
    "lofi",
    "chillout",
    "lofi+piano",
    "acoustic",
    "lofi+chill",
    "ambient",
]

FREESOUND_QUERIES = [
    "calm piano music",
    "warm acoustic guitar melody",
    "soft ambient peaceful music",
    "gentle lo-fi chill loop",
]

# Six distinct musical moods for offline fallback: (name, tempo_bpm, chords_hz)
MOODS: list[tuple[str, float, list[list[float]]]] = [
    (
        "piano_amanecer",
        78.0,
        [
            [261.63, 329.63, 392.00, 523.25],
            [220.00, 261.63, 329.63, 440.00],
            [174.61, 220.00, 261.63, 349.23],
            [196.00, 246.94, 293.66, 392.00],
        ],
    ),
    (
        "brisa_tarde",
        84.0,
        [
            [293.66, 369.99, 440.00, 587.33],
            [246.94, 293.66, 369.99, 493.88],
            [196.00, 246.94, 329.63, 392.00],
            [220.00, 277.18, 329.63, 440.00],
        ],
    ),
    (
        "calma_hogar",
        72.0,
        [
            [196.00, 246.94, 293.66, 392.00],
            [164.81, 196.00, 246.94, 329.63],
            [261.63, 329.63, 392.00, 493.88],
            [293.66, 369.99, 440.00, 587.33],
        ],
    ),
    (
        "luz_serena",
        88.0,
        [
            [220.00, 277.18, 329.63, 440.00],
            [185.00, 220.00, 277.18, 369.99],
            [293.66, 369.99, 440.00, 554.37],
            [164.81, 207.65, 246.94, 329.63],
        ],
    ),
    (
        "reflexion_suave",
        68.0,
        [
            [174.61, 220.00, 261.63, 329.63],
            [261.63, 329.63, 392.00, 493.88],
            [293.66, 349.23, 440.00, 523.25],
            [196.00, 246.94, 293.66, 392.00],
        ],
    ),
    (
        "pausa_noche",
        74.0,
        [
            [164.81, 196.00, 246.94, 293.66],
            [261.63, 329.63, 392.00, 493.88],
            [293.66, 369.99, 440.00, 587.33],
            [196.00, 246.94, 293.66, 369.99],
        ],
    ),
]

ARPEGGIO_PATTERN = [0, 1, 2, 3, 2, 1, 3, 2]


def _fetch_jamendo(
    client_id: str,
    output_dir: Path,
    rotation_index: int,
    used_ids: set[str],
) -> tuple[Path | None, str | None]:
    tag = JAMENDO_TAG_ROTATION[rotation_index % len(JAMENDO_TAG_ROTATION)]
    resp = requests.get(
        JAMENDO_TRACKS_URL,
        params={
            "client_id": client_id,
            "format": "json",
            "limit": 25,
            "tags": tag,
            "vocalinstrumental": "instrumental",
            "audioformat": "mp32",
            "order": "popularity_week",
        },
        timeout=20,
    )
    resp.raise_for_status()
    tracks: list[dict[str, Any]] = resp.json().get("results", [])
    valid = [t for t in tracks if t.get("audio") and int(t.get("duration", 0)) >= 35]
    if not valid:
        return None, None

    fresh = [t for t in valid if f"jamendo:{t.get('id')}" not in used_ids] or valid
    chosen = random.choice(fresh[:10])
    track_id = f"jamendo:{chosen.get('id')}"
    audio_url = str(chosen.get("audio"))
    title = str(chosen.get("name", ""))
    artist = str(chosen.get("artist_name", ""))

    mp3_resp = requests.get(audio_url, timeout=30)
    mp3_resp.raise_for_status()
    out_mp3 = output_dir / f"_temp_jamendo_{chosen.get('id')}.mp3"
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    out_mp3.write_bytes(mp3_resp.content)
    print(f"[audio] Pista real Jamendo ({tag}): '{title}' - {artist} ({track_id})")
    return out_mp3, track_id


def _fetch_freesound(
    api_key: str,
    output_dir: Path,
    rotation_index: int,
    used_ids: set[str],
) -> tuple[Path | None, str | None]:
    query = FREESOUND_QUERIES[rotation_index % len(FREESOUND_QUERIES)]
    resp = requests.get(
        FREESOUND_SEARCH_URL,
        params={
            "query": query,
            "filter": 'license:"Creative Commons 0" duration:[30 TO 300]',
            "fields": "id,name,previews,duration",
            "page_size": 15,
            "token": api_key,
        },
        timeout=20,
    )
    resp.raise_for_status()
    results: list[dict[str, Any]] = resp.json().get("results", [])
    valid = [r for r in results if r.get("previews", {}).get("preview-hq-mp3")]
    if not valid:
        return None, None

    fresh = [r for r in valid if f"freesound:{r.get('id')}" not in used_ids] or valid
    chosen = random.choice(fresh[:8])
    sound_id = f"freesound:{chosen.get('id')}"
    mp3_url = str(chosen["previews"]["preview-hq-mp3"])

    mp3_resp = requests.get(mp3_url, timeout=30)
    mp3_resp.raise_for_status()
    out_mp3 = output_dir / f"_temp_freesound_{chosen.get('id')}.mp3"
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    out_mp3.write_bytes(mp3_resp.content)
    print(f"[audio] Pista CC0 Freesound: '{chosen.get('name')}' ({sound_id})")
    return out_mp3, sound_id


def _synthesize_piano_arpeggio_wav(
    output_path: Path,
    chords: list[list[float]],
    tempo_bpm: float,
    duration_s: float,
) -> Path:
    total_samples = int(SAMPLE_RATE * duration_s)
    beat_s = 60.0 / tempo_bpm
    step_s = beat_s * 0.5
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

            root = freqs[0] * 0.5
            pad = (
                math.sin(2.0 * math.pi * root * t) * 0.35
                + math.sin(2.0 * math.pi * freqs[1] * 0.5 * t) * 0.16
            ) * (0.85 + 0.15 * math.sin(2.0 * math.pi * 0.25 * t))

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
    used_audio_ids: set[str] | None = None,
) -> tuple[Path, str | None, bool]:
    """Return (audio_path, audio_id, is_temp_file).

    Blends custom brand tracks in assets/music/ (1 of every 3 posts, rotating
    sequentially so they never repeat back-to-back) with dynamic royalty-free
    lo-fi from Jamendo API -> Freesound CC0 -> custom fallback -> synthesized piano.
    """
    used = {str(x) for x in (used_audio_ids or set())}

    custom_tracks: list[Path] = []
    if assets_dir.exists():
        custom_tracks = sorted(
            p for p in assets_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".mp3", ".m4a", ".wav"}
        )

    # Rotate custom Licel brand tracks regularly (1 of every 3 posts) alongside Jamendo lo-fi.
    if custom_tracks and (rotation_index % 3 == 0):
        idx = (rotation_index // 3) % len(custom_tracks)
        chosen = custom_tracks[idx]
        print(f"[audio] Pista propia de marca ({idx + 1}/{len(custom_tracks)}): {chosen.name}")
        return chosen, f"local:{chosen.name}", False

    jamendo_id = os.getenv("JAMENDO_CLIENT_ID", "").strip()
    if jamendo_id:
        try:
            path, aid = _fetch_jamendo(jamendo_id, output_dir, rotation_index, used)
            if path is not None:
                return path, aid, True
        except Exception as exc:
            print(f"[audio] Aviso Jamendo ({exc}); probando siguiente fuente.")

    freesound_key = os.getenv("FREESOUND_API_KEY", "").strip()
    if freesound_key:
        try:
            path, aid = _fetch_freesound(freesound_key, output_dir, rotation_index, used)
            if path is not None:
                return path, aid, True
        except Exception as exc:
            print(f"[audio] Aviso Freesound ({exc}); probando siguiente fuente.")

    if custom_tracks:
        idx = rotation_index % len(custom_tracks)
        chosen = custom_tracks[idx]
        print(f"[audio] Usando pista personalizada ({idx + 1}/{len(custom_tracks)}): {chosen.name}")
        return chosen, f"local:{chosen.name}", False

    name, bpm, chords = MOODS[rotation_index % len(MOODS)]
    out_wav = output_dir / f"_ambient_{name}.wav"
    _synthesize_piano_arpeggio_wav(out_wav, chords, tempo_bpm=bpm, duration_s=duration_s)
    print(f"[audio] Melodía piano/ambiente generada: {name} ({bpm:.0f} BPM, {duration_s:.0f}s)")
    return out_wav, f"synth:{name}", True
