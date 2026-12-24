"""Threads API publisher supporting single image, text, or swipeable multi-image CAROUSEL."""

from __future__ import annotations

import os
import time
from typing import Any

import requests

THREADS_BASE = "https://graph.threads.net/v1.0"


def _publish_single(user_id: str, access_token: str, text: str, image_url: str | None) -> dict[str, Any]:
    payload: dict[str, str] = {
        "text": text[:500],
        "access_token": access_token,
    }
    if image_url:
        payload["media_type"] = "IMAGE"
        payload["image_url"] = image_url
    else:
        payload["media_type"] = "TEXT"

    create_resp = requests.post(f"{THREADS_BASE}/{user_id}/threads", data=payload, timeout=30)
    create_resp.raise_for_status()
    creation_id = create_resp.json()["id"]

    time.sleep(3)

    pub_resp = requests.post(
        f"{THREADS_BASE}/{user_id}/threads_publish",
        data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "threads", "status": "published", "id": pub_resp.json().get("id")}


def publish(
    text: str,
    image_urls: list[str] | None = None,
    attach_image: bool = True,
) -> dict[str, Any]:
    user_id = os.getenv("THREADS_USER_ID", "").strip() or "me"
    access_token = os.getenv("THREADS_ACCESS_TOKEN", "").strip()
    if not access_token:
        return {"platform": "threads", "status": "skipped", "reason": "Falta THREADS_ACCESS_TOKEN"}

    urls = [u for u in (image_urls or []) if u]
    if not attach_image or not urls:
        return _publish_single(user_id, access_token, text, None)

    if len(urls) == 1:
        return _publish_single(user_id, access_token, text, urls[0])

    # Swipeable Threads Carousel (2 to 20 images)
    children: list[str] = []
    for url in urls[:10]:
        child_resp = requests.post(
            f"{THREADS_BASE}/{user_id}/threads",
            data={
                "media_type": "IMAGE",
                "image_url": url,
                "is_carousel_item": "true",
                "access_token": access_token,
            },
            timeout=30,
        )
        child_resp.raise_for_status()
        children.append(str(child_resp.json()["id"]))

    time.sleep(3)

    carousel_resp = requests.post(
        f"{THREADS_BASE}/{user_id}/threads",
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "text": text[:500],
            "access_token": access_token,
        },
        timeout=30,
    )
    carousel_resp.raise_for_status()
    creation_id = carousel_resp.json()["id"]

    time.sleep(4)

    pub_resp = requests.post(
        f"{THREADS_BASE}/{user_id}/threads_publish",
        data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "threads_carousel", "status": "published", "id": pub_resp.json().get("id")}
