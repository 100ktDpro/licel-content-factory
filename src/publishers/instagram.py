"""Instagram Graph API publisher (single image or carousel, JPEG via public HTTPS URL)."""

from __future__ import annotations

import os
import time
from typing import Any

import requests

GRAPH_API_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


def _wait_container_ready(creation_id: str, access_token: str, timeout_s: int = 60) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        resp = requests.get(
            f"{GRAPH_BASE}/{creation_id}",
            params={"fields": "status_code", "access_token": access_token},
            timeout=20,
        )
        resp.raise_for_status()
        status = resp.json().get("status_code")
        if status == "FINISHED":
            return
        if status == "ERROR":
            raise RuntimeError(f"Contenedor IG en estado ERROR: {resp.text}")
        time.sleep(3)


def publish(image_urls: list[str], caption: str, mode: str = "carousel") -> dict[str, Any]:
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token:
        return {"platform": "instagram", "status": "skipped", "reason": "Faltan IG_USER_ID o IG_ACCESS_TOKEN"}
    if not image_urls:
        return {"platform": "instagram", "status": "skipped", "reason": "No hay URLs públicas de imagen"}

    if mode == "single" or len(image_urls) == 1:
        create_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media",
            data={
                "image_url": image_urls[0],
                "caption": caption,
                "access_token": access_token,
            },
            timeout=30,
        )
        create_resp.raise_for_status()
        creation_id = create_resp.json()["id"]
    else:
        children: list[str] = []
        for url in image_urls[:10]:
            child_resp = requests.post(
                f"{GRAPH_BASE}/{ig_user_id}/media",
                data={
                    "image_url": url,
                    "is_carousel_item": "true",
                    "access_token": access_token,
                },
                timeout=30,
            )
            child_resp.raise_for_status()
            child_id = child_resp.json()["id"]
            _wait_container_ready(child_id, access_token)
            children.append(child_id)

        carousel_resp = requests.post(
            f"{GRAPH_BASE}/{ig_user_id}/media",
            data={
                "media_type": "CAROUSEL",
                "children": ",".join(children),
                "caption": caption,
                "access_token": access_token,
            },
            timeout=30,
        )
        carousel_resp.raise_for_status()
        creation_id = carousel_resp.json()["id"]

    _wait_container_ready(creation_id, access_token)

    pub_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "instagram", "status": "published", "id": pub_resp.json().get("id")}


def publish_video_carousel(video_urls: list[str], caption: str) -> dict[str, Any]:
    """Publish a swipeable Instagram carousel made of short MP4 videos with audio."""
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token:
        return {"platform": "instagram", "status": "skipped", "reason": "Faltan IG_USER_ID o IG_ACCESS_TOKEN"}
    if not video_urls:
        return {"platform": "instagram", "status": "skipped", "reason": "No hay URLs públicas de video"}

    children: list[str] = []
    for url in video_urls[:10]:
        child_id = None
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                child_resp = requests.post(
                    f"{GRAPH_BASE}/{ig_user_id}/media",
                    data={
                        "media_type": "VIDEO",
                        "video_url": url,
                        "is_carousel_item": "true",
                        "access_token": access_token,
                    },
                    timeout=40,
                )
                child_resp.raise_for_status()
                cid = child_resp.json()["id"]
                _wait_container_ready(cid, access_token, timeout_s=180)
                child_id = cid
                break
            except Exception as exc:
                last_err = exc
                if attempt == 0:
                    time.sleep(6)
        if not child_id:
            raise last_err or RuntimeError(f"No se pudo procesar el clip de video: {url}")
        children.append(child_id)

    carousel_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "caption": caption,
            "access_token": access_token,
        },
        timeout=40,
    )
    carousel_resp.raise_for_status()
    creation_id = carousel_resp.json()["id"]

    _wait_container_ready(creation_id, access_token, timeout_s=180)

    pub_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "instagram_video_carousel", "status": "published", "id": pub_resp.json().get("id")}


def publish_story_video(video_url: str) -> dict[str, Any]:
    """Publish a 9:16 MP4 video with music as an Instagram Story."""
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token:
        return {"platform": "instagram_story", "status": "skipped", "reason": "Faltan IG_USER_ID o IG_ACCESS_TOKEN"}
    if not video_url:
        return {"platform": "instagram_story", "status": "skipped", "reason": "No hay URL pública de video"}

    create_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        data={
            "media_type": "STORIES",
            "video_url": video_url,
            "access_token": access_token,
        },
        timeout=40,
    )
    create_resp.raise_for_status()
    creation_id = create_resp.json()["id"]

    _wait_container_ready(creation_id, access_token, timeout_s=150)

    pub_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "instagram_story_video", "status": "published", "id": pub_resp.json().get("id")}


def publish_reel(video_url: str, caption: str, share_to_feed: bool = False) -> dict[str, Any]:
    """Publish a 9:16 MP4 video with music as an Instagram Reel."""
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token:
        return {"platform": "instagram_reel", "status": "skipped", "reason": "Faltan IG_USER_ID o IG_ACCESS_TOKEN"}
    if not video_url:
        return {"platform": "instagram_reel", "status": "skipped", "reason": "No hay URL pública de reel"}

    create_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true" if share_to_feed else "false",
            "access_token": access_token,
        },
        timeout=40,
    )
    create_resp.raise_for_status()
    creation_id = create_resp.json()["id"]

    _wait_container_ready(creation_id, access_token, timeout_s=180)

    pub_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "instagram_reel", "status": "published", "id": pub_resp.json().get("id")}


def publish_story(image_url: str) -> dict[str, Any]:
    """Publish a 9:16 JPEG image as an Instagram Story using the same IG credentials."""
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token:
        return {"platform": "instagram_story", "status": "skipped", "reason": "Faltan IG_USER_ID o IG_ACCESS_TOKEN"}
    if not image_url:
        return {"platform": "instagram_story", "status": "skipped", "reason": "No hay URL pública de story"}

    create_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        data={
            "media_type": "STORIES",
            "image_url": image_url,
            "access_token": access_token,
        },
        timeout=30,
    )
    create_resp.raise_for_status()
    creation_id = create_resp.json()["id"]

    _wait_container_ready(creation_id, access_token)

    pub_resp = requests.post(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        data={
            "creation_id": creation_id,
            "access_token": access_token,
        },
        timeout=30,
    )
    pub_resp.raise_for_status()
    return {"platform": "instagram_story", "status": "published", "id": pub_resp.json().get("id")}
