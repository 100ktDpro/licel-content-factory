"""Official YouTube Data API v3 Shorts publisher ($0/month, pure requests, zero extra SDK bloat).

Uses OAuth2 refresh token (YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN)
to upload the daily vertical 9:16 cinematic Reel MP4 directly as a public YouTube Short.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_INIT_URL = "https://www.googleapis.com/upload/youtube/v3/videos"


def _get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    resp.raise_for_status()
    token = str(resp.json().get("access_token", "")).strip()
    if not token:
        raise RuntimeError("No se obtuvo access_token de Google OAuth2.")
    return token


def _clean_title(raw_title: str) -> str:
    base = " ".join((raw_title or "Paz en Casa · Licel Coach").split()).strip()
    suffix = " #Shorts"
    if "#shorts" in base.lower():
        return base[:100]
    max_len = 100 - len(suffix)
    if len(base) > max_len:
        base = base[:max_len].rsplit(" ", 1)[0].rstrip(".,;:")
    return f"{base}{suffix}"


def publish_short(
    video_path: Path,
    title: str,
    description: str,
    privacy_status: str = "public",
) -> dict[str, Any]:
    """Upload a local 9:16 MP4 video as a YouTube Short via official resumable upload."""
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()

    if not client_id or not client_secret or not refresh_token:
        return {
            "platform": "youtube_shorts",
            "status": "skipped",
            "reason": "Faltan YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET o YOUTUBE_REFRESH_TOKEN",
        }

    if not video_path.exists():
        return {
            "platform": "youtube_shorts",
            "status": "skipped",
            "reason": f"No existe archivo de video: {video_path}",
        }

    access_token = _get_access_token(client_id, client_secret, refresh_token)
    video_bytes = video_path.read_bytes()

    metadata = {
        "snippet": {
            "title": _clean_title(title),
            "description": description[:4900],
            "tags": ["PazEnCasa", "LicelCoach", "CoachingOntologico", "PNL", "Shorts"],
            "categoryId": "22",
            "defaultLanguage": "es",
            "defaultAudioLanguage": "es",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    init_resp = requests.post(
        UPLOAD_INIT_URL,
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(len(video_bytes)),
            "X-Upload-Content-Type": "video/mp4",
        },
        data=json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
        timeout=30,
    )
    init_resp.raise_for_status()
    upload_url = init_resp.headers.get("Location", "").strip()
    if not upload_url:
        raise RuntimeError("YouTube API no devolvió cabecera Location para subida resumable.")

    put_resp = requests.put(
        upload_url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "video/mp4",
            "Content-Length": str(len(video_bytes)),
        },
        data=video_bytes,
        timeout=180,
    )
    put_resp.raise_for_status()
    vid_id = str(put_resp.json().get("id", ""))
    return {
        "platform": "youtube_shorts",
        "status": "published",
        "id": vid_id,
        "url": f"https://youtube.com/shorts/{vid_id}" if vid_id else "",
    }
