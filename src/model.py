"""Content modeling via Gemini API free tier (REST) with clean offline fallback."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

import requests

from src.research import ResearchItem


@dataclass
class Slide:
    tag: str
    headline: str
    body: str


@dataclass
class ContentPack:
    topic_id: str
    topic_title: str
    source_name: str
    source_url: str
    slides: list[Slide]
    instagram_caption: str
    threads_text: str
    x_text: str
    tiktok_caption: str


def _extract_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def _build_prompt(item: ResearchItem, config: dict[str, Any]) -> str:
    brand = config.get("brand", {})
    n_slides = int(config.get("content", {}).get("slides", 3))
    lang = brand.get("language", "es")
    niche = brand.get("niche", "tecnología e IA")
    tone = brand.get("tone", "directo, claro, minimalista")

    return f"""Eres la voz editorial de una coach ontológica y de PNL con décadas de experiencia real acompañando a adultos, empresarios, parejas, familias y jóvenes.
Marca: {brand.get('name', 'Licel')} ({brand.get('handle', '@licel.coach')})
Idioma: {lang}
Nicho: {niche}
Tono: {tone}

Tema base:
- Título: {item.title}
- Origen: {item.source}
- Contexto: {item.summary}
- URL: {item.url}

Genera un objeto JSON estricto (sin texto extra fuera del JSON) con esta estructura exacta:
{{
  "slides": [
    {{
      "tag": "ETIQUETA CORTA EN MAYÚSCULAS (1-2 palabras, ej: REFLEXIÓN, PAREJA, FAMILIA, PAZ, PREGUNTA)",
      "headline": "Titular sereno y profundo que conecte emocionalmente (máximo 11 palabras)",
      "body": "Explicación cálida, sabia y clara en 1 o 2 frases (máximo 28 palabras)"
    }}
  ],
  "instagram_caption": "Caption cálido y reflexivo de 3-5 líneas + una pregunta suave para comentar o guardar + 3 hashtags sobrios.",
  "threads_text": "Post cercano y conversacional para Threads (máximo 420 caracteres).",
  "x_text": "Pensamiento breve y memorable para X (máximo 250 caracteres).",
  "tiktok_caption": "Descripción cálida para TikTok + 3 hashtags."
}}

Reglas:
- Exactamente {n_slides} slides en "slides".
- Slide 1: espejo emocional (algo con lo que un adulto/empresario/padre se identifique de inmediato).
- Slide intermedio: mirada ontológica / PNL clara (cómo el lenguaje, la escucha o los límites transforman la situación).
- Último slide: una pregunta poderosa o un paso sencillo y amoroso para hoy.
- Cero promesas falsas, cero tono de venta agresivo, cero fanatismo religioso (si cabe, serenidad y propósito).
- Escribe siempre en español natural y cercano.
"""


def _call_gemini(prompt: str, api_key: str, model: str) -> dict[str, Any]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.6,
            "responseMimeType": "application/json",
        },
    }
    resp = requests.post(url, params={"key": api_key}, json=payload, timeout=45)
    resp.raise_for_status()
    data = resp.json()
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json(text)


def _fallback_content(item: ResearchItem, config: dict[str, Any]) -> dict[str, Any]:
    n_slides = int(config.get("content", {}).get("slides", 3))
    headline = item.title[:85].strip()
    summary = (item.summary or "Un cambio clave para observar esta semana.").strip()
    short_summary = (summary[:155].rsplit(" ", 1)[0] + "…") if len(summary) > 155 else summary

    base_slides = [
        {
            "tag": "REFLEXIÓN",
            "headline": headline,
            "body": short_summary,
        },
        {
            "tag": "MIRADA",
            "headline": "Lo que callamos también pesa en casa",
            "body": "Desde el coaching ontológico, cambiar una conversación a tiempo transforma la energía de toda la familia.",
        },
        {
            "tag": "PREGUNTA",
            "headline": "¿Qué conversación necesitas tener hoy?",
            "body": "Respira hondo, escucha sin defenderte y da un primer paso pequeño pero sincero.",
        },
    ]
    slides = base_slides[: max(1, n_slides)]

    source_line = f"\n\nFuente: {item.source}" if config.get("content", {}).get("include_source", False) else ""
    return {
        "slides": slides,
        "instagram_caption": f"{headline}\n\n{short_summary}{source_line}\n\n¿Te hace sentido esto hoy? Guárdalo para volver cuando lo necesites.\n\n#coachingontologico #familia #pazmental",
        "threads_text": f"{headline}\n\n{short_summary}\n\n¿Qué conversación estás posponiendo por evitar incomodidad?"[:450],
        "x_text": f"{headline}\n\n{short_summary}"[:260],
        "tiktok_caption": f"{headline} — una reflexión breve para hoy. #coachingontologico #familia #bienestar",
    }


def generate_content(
    item: ResearchItem,
    config: dict[str, Any],
    allow_fallback: bool = True,
) -> ContentPack:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip() or "gemini-2.0-flash"

    data: dict[str, Any]
    if api_key:
        try:
            prompt = _build_prompt(item, config)
            data = _call_gemini(prompt, api_key, model)
        except Exception as exc:
            if not allow_fallback:
                raise
            print(f"[model] Aviso: fallo Gemini API ({exc}); usando plantilla editorial.")
            data = _fallback_content(item, config)
    else:
        if not allow_fallback:
            raise RuntimeError("Falta GEMINI_API_KEY.")
        print("[model] Sin GEMINI_API_KEY; usando plantilla editorial local.")
        data = _fallback_content(item, config)

    slides = [
        Slide(
            tag=str(s.get("tag", "NOTA")).upper()[:24],
            headline=str(s.get("headline", item.title)).strip(),
            body=str(s.get("body", "")).strip(),
        )
        for s in data.get("slides", [])
    ]
    if not slides:
        slides = [Slide(tag="HOY", headline=item.title, body=item.summary[:160])]

    return ContentPack(
        topic_id=item.id,
        topic_title=item.title,
        source_name=item.source,
        source_url=item.url,
        slides=slides,
        instagram_caption=str(data.get("instagram_caption", "")).strip(),
        threads_text=str(data.get("threads_text", "")).strip()[:500],
        x_text=str(data.get("x_text", "")).strip()[:280],
        tiktok_caption=str(data.get("tiktok_caption", "")).strip(),
    )
