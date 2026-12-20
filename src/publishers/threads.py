"""Threads API publisher (text or image + text)."""

from __future__ import annotations

import os
import time
from typing import Any

import requests

THREADS_BASE = "https://graph.threads.net/v1.0"


def publish(text: str, image_url: str | None = None, attach_image: bool = True) -> dict[str, Any]:
    user_id = os.getenv("THREADS_USER_ID", "").strip()
    access_token = os.getenv("THREADS_ACCESS_TOKEN", "").strip()
    if not user_id or not access_token:
        return {"platform": "threads", "status": "skipped", "reason": "Faltan THREADS_USER_ID o THREADS_ACCESS_TOKEN"}

    payload: dict[str, str] = {
        "text": text[:500],
        "access_token": access_token,
    }
    if attach_image and image_url:
        payload["media_type"] = "IMAGE"
        payload["image_url"] = image_url
    else:
        payload["media_type"] = "TEXT"

    create_resp = requests.post(
        f"{THREADS_BASE}/{user_id}/threads",
        data=payload,
        timeout=30,
    )
    create_resp.raise_for_status()
    creation_id = create_resp.json()["id"]

    time.sleep(3)

    pub_resp = requests.post(
        f"{THREADS_BASE}/{user_id}/threads_publish",
        data={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "threads", "status": "published", "id": pub_resp.json().get("id")}
