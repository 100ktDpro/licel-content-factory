"""FFmpeg video builders for Instagram Stories (1080x1920) and Reels (1080x1920)."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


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
