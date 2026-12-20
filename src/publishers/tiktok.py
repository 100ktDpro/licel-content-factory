"""TikTok Content Posting API publisher (photo post in draft/SELF_ONLY mode until app audit)."""

from __future__ import annotations

import os
from typing import Any

import requests

TIKTOK_PHOTO_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/content/init/"


def publish(image_urls: list[str], caption: str) -> dict[str, Any]:
    access_token = os.getenv("TIKTOK_ACCESS_TOKEN", "").strip()
    if not access_token:
        return {"platform": "tiktok", "status": "skipped", "reason": "Falta TIKTOK_ACCESS_TOKEN"}
    if not image_urls:
        return {"platform": "tiktok", "status": "skipped", "reason": "No hay URLs públicas de imagen"}

    payload = {
        "post_info": {
            "title": caption[:150],
            "description": caption[:4000],
            "privacy_level": "SELF_ONLY",
            "disable_comment": False,
        },
        "source_info": {
            "source": "PULL_FROM_URL",
            "photo_cover_index": 0,
            "photo_images": image_urls[:35],
        },
        "post_mode": "DIRECT_POST",
        "media_type": "PHOTO",
    }

    resp = requests.post(
        TIKTOK_PHOTO_INIT_URL,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return {
        "platform": "tiktok",
        "status": "published_private",
        "data": resp.json().get("data", {}),
    }
