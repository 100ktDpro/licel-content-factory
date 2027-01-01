"""FFmpeg video builders for Instagram Carousel Video (4:5), Stories (9:16), and Cinematic Reels (9:16)."""

from __future__ import annotations

import os
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

import requests

PIXABAY_VIDEOS_URL = "https://pixabay.com/api/videos/"

VIDEO_TOPIC_QUERIES: list[tuple[tuple[str, ...], str]] = [
    (("negocio", "empresa", "cliente", "socio", "trabajo", "jefe", "dinero", "cobrar"), "office coffee notebook calm"),
    (("pareja", "matrimonio", "amor", "esposo", "esposa", "abrazo"), "couple walking sunset warm"),
    (("hijo", "hijos", "adolescente", "familia", "casa", "hogar", "madre", "padre"), "warm home morning light"),
    (("cansado", "cuerpo", "descansar", "ansiedad", "calma", "pausa", "silencio"), "morning coffee sunlight window"),
    (("límite", "limite", "culpa", "decir no", "respeto", "orgullo"), "peaceful nature walk sunlight"),
]

DEFAULT_VIDEO_QUERIES = [
    "morning coffee warm light",
    "peaceful sunlight window home",
    "calm nature forest sunlight",
    "person writing journal tea",
]


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def fetch_pixabay_video(
    topic_title: str,
    output_dir: Path,
    used_video_ids: set[str] | None = None,
) -> tuple[Path | None, str | None]:
    """Fetch a fresh royalty-free HD b-roll video from Pixabay Video API ($0/month)."""
    api_key = os.getenv("PIXABAY_API_KEY", "").strip()
    if not api_key:
        return None, None

    low = (topic_title or "").lower()
    query = random.choice(DEFAULT_VIDEO_QUERIES)
    for keywords, q in VIDEO_TOPIC_QUERIES:
        if any(k in low for k in keywords):
            query = q
            break

    used = {str(x) for x in (used_video_ids or set())}
    try:
        resp = requests.get(
            PIXABAY_VIDEOS_URL,
            params={
                "key": api_key,
                "q": query,
                "per_page": 20,
                "safesearch": "true",
                "order": "popular",
            },
            timeout=20,
        )
        resp.raise_for_status()
        hits: list[dict[str, Any]] = resp.json().get("hits", [])
        valid = []
        for h in hits:
            vids = h.get("videos", {})
            mp4_url = (
                vids.get("medium", {}).get("url")
                or vids.get("small", {}).get("url")
                or vids.get("large", {}).get("url")
            )
            if mp4_url and int(h.get("duration", 0)) >= 8:
                valid.append((str(h.get("id")), mp4_url))
        if not valid:
            return None, None

        fresh = [v for v in valid if f"pixabay_vid:{v[0]}" not in used] or valid
        vid_id, mp4_url = random.choice(fresh[:8])
        dl = requests.get(mp4_url, timeout=45)
        dl.raise_for_status()
        out_path = output_dir / f"_temp_bg_pixabay_{vid_id}.mp4"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(dl.content)
        print(f"[video] Video real HD Pixabay ({query}): pixabay_vid:{vid_id}")
        return out_path, f"pixabay_vid:{vid_id}"
    except Exception as exc:
        print(f"[video] Aviso Pixabay Video ({exc}); se usará Reel de tarjetas.")
        return None, None


def make_slide_video(
    slide_jpg: Path,
    audio_path: Path,
    output_mp4: Path,
    duration_s: float = 6.0,
    audio_offset_s: float = 0.0,
) -> Path:
    """Turn a single 1080x1350 (4:5) slide JPG + audio slice into an Instagram carousel video MP4."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg no está instalado en este entorno.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    fade_out_start = max(0.0, duration_s - 0.8)
    cmd = [
        "ffmpeg",
        "-y",
        "-loop", "1",
        "-i", str(slide_jpg),
        "-stream_loop", "-1",
        "-ss", f"{audio_offset_s:.2f}",
        "-i", str(audio_path),
        "-t", f"{duration_s:.2f}",
        "-vf", "scale=1080:1350:force_original_aspect_ratio=increase,crop=1080:1350,format=yuv420p",
        "-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=0.8",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-r", "24",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(output_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_mp4


def make_story_video(
    story_jpg: Path,
    audio_path: Path,
    output_mp4: Path,
    duration_s: float = 10.0,
) -> Path:
    """Turn a 1080x1920 Story JPG + audio track into an Instagram-ready MP4."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg no está instalado en este entorno.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    fade_out_start = max(0.0, duration_s - 1.5)
    cmd = [
        "ffmpeg",
        "-y",
        "-loop", "1",
        "-i", str(story_jpg),
        "-stream_loop", "-1",
        "-i", str(audio_path),
        "-t", f"{duration_s:.2f}",
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=yuv420p",
        "-af", f"afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_start:.2f}:d=1.5",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-r", "24",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "128k",
        "-movflags", "+faststart",
        str(output_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_mp4


def make_reel_video(
    slide_jpgs: list[Path],
    audio_path: Path,
    output_mp4: Path,
    seconds_per_slide: float = 3.2,
    bg_hex: str = "0x231F1D",
) -> Path:
    """Convert carousel slides (4:5) + audio into a clean 1080x1920 vertical Reel MP4."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg no está instalado en este entorno.")
    if not slide_jpgs:
        raise ValueError("No hay slides para construir el Reel.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    total_duration = len(slide_jpgs) * seconds_per_slide
    fade_out_start = max(0.0, total_duration - 1.8)

    cmd: list[str] = ["ffmpeg", "-y"]
    for img in slide_jpgs:
        cmd.extend(["-loop", "1", "-t", f"{seconds_per_slide:.2f}", "-i", str(img)])
    cmd.extend(["-stream_loop", "-1", "-i", str(audio_path)])

    filter_parts: list[str] = []
    concat_inputs = []
    for idx in range(len(slide_jpgs)):
        filter_parts.append(
            f"[{idx}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
            f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color={bg_hex},setsar=1,format=yuv420p[v{idx}]"
        )
        concat_inputs.append(f"[v{idx}]")

    filter_parts.append(f"{''.join(concat_inputs)}concat=n={len(slide_jpgs)}:v=1:a=0[vout]")
    audio_idx = len(slide_jpgs)
    filter_parts.append(
        f"[{audio_idx}:a]afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_start:.2f}:d=1.8[aout]"
    )

    cmd.extend(
        [
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]",
            "-map", "[aout]",
            "-t", f"{total_duration:.2f}",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "23",
            "-r", "24",
            "-c:a", "aac",
            "-ar", "44100",
            "-ac", "2",
            "-b:a", "128k",
            "-movflags", "+faststart",
            str(output_mp4),
        ]
    )
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_mp4


def make_cinematic_reel_video(
    overlay_pngs: list[Path],
    bg_video_mp4: Path,
    audio_path: Path,
    output_mp4: Path,
    seconds_per_slide: float = 3.5,
) -> Path:
    """Composite silky-smooth fading editorial typography over steady dark-tinted moving HD video + music (1080x1920)."""
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg no está instalado en este entorno.")
    if not overlay_pngs:
        raise ValueError("No hay overlays para construir el Reel cinematográfico.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    n = len(overlay_pngs)
    total_duration = n * seconds_per_slide
    fade_out_audio = max(0.0, total_duration - 1.8)
    txt_fade = 0.35
    txt_fade_out_st = max(0.1, seconds_per_slide - txt_fade)

    cmd: list[str] = [
        "ffmpeg",
        "-y",
        "-stream_loop", "-1",
        "-i", str(bg_video_mp4),
    ]
    for png in overlay_pngs:
        cmd.extend(["-loop", "1", "-t", f"{seconds_per_slide:.2f}", "-i", str(png)])
    cmd.extend(["-stream_loop", "-1", "-i", str(audio_path)])

    # Steady warm-dark cinematic tint applied ONCE to the continuous moving background video (zero flicker!).
    filter_parts: list[str] = [
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,eq=brightness=-0.22:contrast=1.06:saturation=0.80,setsar=1,fps=24[bg]"
    ]

    # Each transparent text slide glides in and dissolves out smoothly via alpha fade, then concatenates seamlessly.
    txt_labels: list[str] = []
    for idx in range(n):
        in_idx = idx + 1
        filter_parts.append(
            f"[{in_idx}:v]format=rgba,fps=24,"
            f"fade=t=in:st=0:d={txt_fade:.2f}:alpha=1,"
            f"fade=t=out:st={txt_fade_out_st:.2f}:d={txt_fade:.2f}:alpha=1[t{idx}]"
        )
        txt_labels.append(f"[t{idx}]")

    filter_parts.append(f"{''.join(txt_labels)}concat=n={n}:v=1:a=0[txt]")
    filter_parts.append("[bg][txt]overlay=0:0:shortest=1,format=yuv420p[vout]")

    audio_idx = n + 1
    filter_parts.append(
        f"[{audio_idx}:a]afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_audio:.2f}:d=1.8[aout]"
    )

    cmd.extend(
        [
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]",
            "-map", "[aout]",
            "-t", f"{total_duration:.2f}",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "22",
            "-r", "24",
            "-c:a", "aac",
            "-ar", "44100",
            "-ac", "2",
            "-b:a", "128k",
            "-movflags", "+faststart",
            str(output_mp4),
        ]
    )
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return output_mp4
