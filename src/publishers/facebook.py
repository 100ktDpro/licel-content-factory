"""Facebook Page publisher via Meta Graph API (multi-photo post using existing Meta token)."""

from __future__ import annotations

import os
import time
from typing import Any

import requests

GRAPH_API_VERSION = "v21.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


def _resolve_page_credentials(page_name_hint: str = "") -> tuple[str, str]:
    """Return (page_id, page_access_token) from explicit env vars or via /me/accounts."""
    page_id = os.getenv("FB_PAGE_ID", "").strip()
    page_token = os.getenv("FB_PAGE_ACCESS_TOKEN", "").strip()
    if page_id and page_token:
        return page_id, page_token

    user_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not user_token:
        return "", ""

    resp = requests.get(
        f"{GRAPH_BASE}/me/accounts",
        params={"fields": "id,name,access_token", "access_token": user_token},
        timeout=25,
    )
    resp.raise_for_status()
    pages: list[dict[str, Any]] = resp.json().get("data", [])
    if not pages:
        return "", ""

    chosen = pages[0]
    if page_id:
        for p in pages:
            if str(p.get("id")) == page_id:
                chosen = p
                break
    elif page_name_hint:
        hint = page_name_hint.lower()
        for p in pages:
            if hint in str(p.get("name", "")).lower():
                chosen = p
                break

    return str(chosen.get("id", "")), str(chosen.get("access_token", ""))


def publish(image_urls: list[str], caption: str, page_name_hint: str = "Licel Terreros") -> dict[str, Any]:
    """Publish a multi-photo post (or text post) to the connected Facebook Page."""
    page_id, page_token = _resolve_page_credentials(page_name_hint=page_name_hint)
    if not page_id or not page_token:
        return {
            "platform": "facebook",
            "status": "skipped",
            "reason": "No se pudo obtener FB_PAGE_ID/token de página (revisa permisos pages_show_list y pages_manage_posts)",
        }

    if not image_urls:
        resp = requests.post(
            f"{GRAPH_BASE}/{page_id}/feed",
            data={"message": caption, "access_token": page_token},
            timeout=30,
        )
        resp.raise_for_status()
        return {"platform": "facebook", "status": "published", "id": resp.json().get("id")}

    # Upload each slide as an unpublished photo (with 1 retry on transient Meta fetch errors).
    attached_ids: list[str] = []
    for url in image_urls[:10]:
        pid = None
        for attempt in range(2):
            up = requests.post(
                f"{GRAPH_BASE}/{page_id}/photos",
                data={
                    "url": url,
                    "published": "false",
                    "access_token": page_token,
                },
                timeout=30,
            )
            if up.ok:
                pid = up.json().get("id")
                break
            if attempt == 0:
                time.sleep(5)
            else:
                up.raise_for_status()
        if pid:
            attached_ids.append(str(pid))

    payload: dict[str, Any] = {
        "message": caption,
        "access_token": page_token,
    }
    for idx, pid in enumerate(attached_ids):
        payload[f"attached_media[{idx}]"] = f'{{"media_fbid":"{pid}"}}'

    pub = requests.post(f"{GRAPH_BASE}/{page_id}/feed", data=payload, timeout=30)
    pub.raise_for_status()
    return {"platform": "facebook", "status": "published", "id": pub.json().get("id")}


def publish_story(image_url: str, page_name_hint: str = "Licel Terreros") -> dict[str, Any]:
    """Publish a 9:16 vertical photo Story directly to the connected Facebook Page."""
    page_id, page_token = _resolve_page_credentials(page_name_hint=page_name_hint)
    if not page_id or not page_token:
        return {
            "platform": "facebook_story",
            "status": "skipped",
            "reason": "No se pudo obtener FB_PAGE_ID/token de página",
        }
    if not image_url:
        return {"platform": "facebook_story", "status": "skipped", "reason": "No hay URL pública de story"}

    up = requests.post(
        f"{GRAPH_BASE}/{page_id}/photos",
        data={
            "url": image_url,
            "published": "false",
            "access_token": page_token,
        },
        timeout=30,
    )
    up.raise_for_status()
    photo_id = up.json().get("id")
    if not photo_id:
        raise RuntimeError(f"Facebook no devolvió photo_id para la Story: {up.text}")

    pub = requests.post(
        f"{GRAPH_BASE}/{page_id}/photo_stories",
        data={
            "photo_id": photo_id,
            "access_token": page_token,
        },
        timeout=30,
    )
    pub.raise_for_status()
    return {"platform": "facebook_story", "status": "published", "id": pub.json().get("post_id") or pub.json().get("id")}
