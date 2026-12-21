"""Editorial photography fetcher with automatic fallback: Unsplash -> Pexels -> Pixabay."""

from __future__ import annotations

import io
import os
import random
from typing import Any

import requests
from PIL import Image

UNSPLASH_SEARCH_URL = "https://api.unsplash.com/search/photos"
PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"
PIXABAY_SEARCH_URL = "https://pixabay.com/api/"

# Map Spanish coaching topics to high-aesthetic English queries.
TOPIC_QUERY_MAP: list[tuple[tuple[str, ...], str]] = [
    (("pareja", "matrimonio", "discusión", "discusion", "relación", "relacion"), "couple talking calmly warm light coffee"),
    (("hijo", "hija", "adolescente", "niño", "nino", "crianza", "padre", "madre"), "parent child warm sunlight home"),
    (("empresa", "empresario", "trabajo", "ocupado", "exito", "éxito", "oficina"), "calm business morning coffee window"),
    (("límite", "limite", "límites", "limites", "decir que no", "callarte", "culpa"), "woman calm tea window sunlight minimal"),
    (("dios", "fe", "silencio", "orar", "esperanza", "alma"), "peaceful morning sunlight hands journal warm"),
    (("descanso", "cansancio", "agot", "pausa", "ansiedad", "calma", "paz"), "minimal warm coffee cup morning sunlight"),
    (("perdón", "perdon", "confianza", "sanar", "soltar", "control"), "open window linen curtains warm morning light"),
    (("taller", "sala", "conversaci", "escuchar", "hablar"), "two people warm conversation coffee cafe"),
]

DEFAULT_QUERIES = [
    "minimal warm coffee cup sunlight journal",
    "calm morning sunlight linen curtains home",
    "warm editorial notebook pen coffee desk",
    "serene woman coffee window natural light",
]


def _pick_query(topic_title: str) -> str:
    lower = topic_title.lower()
    for keywords, query in TOPIC_QUERY_MAP:
        if any(kw in lower for kw in keywords):
            return query
    return random.choice(DEFAULT_QUERIES)


def _download_image(url: str) -> Image.Image:
    resp = requests.get(url, timeout=20)
    resp.raise_for_status()
    return Image.open(io.BytesIO(resp.content)).convert("RGB")


def _fetch_unsplash(query: str, access_key: str, used: set[str]) -> tuple[Image.Image | None, str | None]:
    resp = requests.get(
        UNSPLASH_SEARCH_URL,
        headers={"Authorization": f"Client-ID {access_key}", "Accept-Version": "v1"},
        params={"query": query, "orientation": "portrait", "per_page": 15},
        timeout=15,
    )
    resp.raise_for_status()
    results: list[dict[str, Any]] = resp.json().get("results", [])
    if not results:
        return None, None
    fresh = [p for p in results if f"unsplash:{p.get('id')}" not in used] or results
    chosen = random.choice(fresh[:8])
    img_url = chosen.get("urls", {}).get("regular") or chosen.get("urls", {}).get("full")
    if not img_url:
        return None, None
    photo_id = f"unsplash:{chosen.get('id')}"
    return _download_image(img_url), photo_id


def _fetch_pexels(query: str, api_key: str, used: set[str]) -> tuple[Image.Image | None, str | None]:
    resp = requests.get(
        PEXELS_SEARCH_URL,
        headers={"Authorization": api_key},
        params={"query": query, "orientation": "portrait", "size": "large", "per_page": 15},
        timeout=15,
    )
    resp.raise_for_status()
    photos: list[dict[str, Any]] = resp.json().get("photos", [])
    if not photos:
        return None, None
    fresh = [p for p in photos if f"pexels:{p.get('id')}" not in used and str(p.get("id")) not in used] or photos
    chosen = random.choice(fresh[:8])
    src = chosen.get("src", {})
    img_url = src.get("large2x") or src.get("large") or src.get("original")
    if not img_url:
        return None, None
    photo_id = f"pexels:{chosen.get('id')}"
    return _download_image(img_url), photo_id


def _fetch_pixabay(query: str, api_key: str, used: set[str]) -> tuple[Image.Image | None, str | None]:
    resp = requests.get(
        PIXABAY_SEARCH_URL,
        params={
            "key": api_key,
            "q": query,
            "image_type": "photo",
            "orientation": "vertical",
            "safesearch": "true",
            "per_page": 15,
        },
        timeout=15,
    )
    resp.raise_for_status()
    hits: list[dict[str, Any]] = resp.json().get("hits", [])
    if not hits:
        return None, None
    fresh = [p for p in hits if f"pixabay:{p.get('id')}" not in used] or hits
    chosen = random.choice(fresh[:8])
    img_url = chosen.get("largeImageURL") or chosen.get("webformatURL")
    if not img_url:
        return None, None
    photo_id = f"pixabay:{chosen.get('id')}"
    return _download_image(img_url), photo_id


def fetch_cover_image(
    topic_title: str,
    used_photo_ids: set[Any] | None = None,
) -> tuple[Image.Image | None, str | None]:
    """Try Unsplash, then Pexels, then Pixabay. Returns (PIL Image, photo_id) or (None, None)."""
    query = _pick_query(topic_title)
    used = {str(x) for x in (used_photo_ids or set())}

    providers = [
        ("unsplash", os.getenv("UNSPLASH_ACCESS_KEY", "").strip(), _fetch_unsplash),
        ("pexels", os.getenv("PEXELS_API_KEY", "").strip(), _fetch_pexels),
        ("pixabay", os.getenv("PIXABAY_API_KEY", "").strip(), _fetch_pixabay),
    ]

    for name, key, fn in providers:
        if not key:
            continue
        try:
            img, photo_id = fn(query, key, used)
            if img is not None:
                print(f"[images] Foto {name} seleccionada (id={photo_id}, query='{query}').")
                return img, photo_id
        except Exception as exc:
            print(f"[images] Aviso: fallo {name} ({exc}); probando siguiente fuente.")

    return None, None
