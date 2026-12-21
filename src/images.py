"""Editorial photography fetcher using Pexels API (free tier) with topic-to-query mapping."""

from __future__ import annotations

import io
import os
import random
from typing import Any

import requests
from PIL import Image

PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"

# Map Spanish coaching topics to high-aesthetic English Pexels queries.
TOPIC_QUERY_MAP: list[tuple[tuple[str, ...], str]] = [
    (("pareja", "matrimonio", "discusión", "discusion", "relación", "relacion"), "couple talking calmly warm light coffee"),
    (("hijo", "hija", "adolescente", "niño", "nino", "crianza", "padre", "madre"), "parent child warm sunlight home"),
    (("empresa", "empresario", "trabajo", "ocupado", "exito", "éxito", "oficina"), "calm business person morning coffee window"),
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


def fetch_cover_image(
    topic_title: str,
    used_photo_ids: set[int] | None = None,
) -> tuple[Image.Image | None, int | None]:
    """Fetch a warm portrait photograph from Pexels API. Returns (PIL Image, photo_id)."""
    api_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not api_key:
        return None, None

    query = _pick_query(topic_title)
    try:
        resp = requests.get(
            PEXELS_SEARCH_URL,
            headers={"Authorization": api_key},
            params={
                "query": query,
                "orientation": "portrait",
                "size": "large",
                "per_page": 15,
            },
            timeout=15,
        )
        resp.raise_for_status()
        photos: list[dict[str, Any]] = resp.json().get("photos", [])
    except Exception as exc:
        print(f"[images] Aviso: no se pudo consultar Pexels ({exc}); usando portada limpia.")
        return None, None

    if not photos:
        return None, None

    used = used_photo_ids or set()
    fresh = [p for p in photos if p.get("id") not in used] or photos
    chosen = random.choice(fresh[:8])
    photo_id = chosen.get("id")
    src = chosen.get("src", {})
    img_url = src.get("large2x") or src.get("large") or src.get("original")
    if not img_url:
        return None, None

    try:
        img_resp = requests.get(img_url, timeout=20)
        img_resp.raise_for_status()
        img = Image.open(io.BytesIO(img_resp.content)).convert("RGB")
        print(f"[images] Foto Pexels seleccionada (id={photo_id}, query='{query}').")
        return img, photo_id
    except Exception as exc:
        print(f"[images] Aviso: fallo descargando foto Pexels ({exc}); usando portada limpia.")
        return None, None
