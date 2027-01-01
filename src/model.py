"""Content modeling via Gemini API free tier (REST) with 6 rotating editorial frameworks."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from src.judge import run_quality_gate
from src.research import ResearchItem

ROOT = Path(__file__).resolve().parent.parent

EDITORIAL_FRAMEWORKS = [
    {
        "key": "escena_real",
        "name": "Escena cotidiana",
        "guide": (
            "Abre con una escena concreta que ocurra en casa, en pareja o con los hijos (algo que "
            "el lector sienta en el cuerpo). Luego revela el patrón oculto desde el coaching "
            "ontológico, ofrece una mirada distinta y cierra con una pregunta honesta."
        ),
    },
    {
        "key": "antes_despues_pnl",
        "name": "Antes vs. Después (Lenguaje PNL)",
        "guide": (
            "En los slides intermedios contrasta frases reales: 'En vez de decir: ...' frente a "
            "'Prueba decir: ...'. Muestra cómo un cambio pequeño en el lenguaje baja defensas y "
            "abre conversación en pareja o familia. Muy práctico y guardable."
        ),
    },
    {
        "key": "verdad_con_ternura",
        "name": "Verdad incómoda con ternura",
        "guide": (
            "Di una verdad que casi nadie dice con honestidad, pero hazlo con serenidad, respeto "
            "y sin regañar. Desmonta una creencia común (ej. control, sacrificio extremo, perfeccionismo) "
            "y reemplázala por una postura más sana y madura."
        ),
    },
    {
        "key": "tres_senales",
        "name": "3 señales silenciosas",
        "guide": (
            "Estructura los slides intermedios como 3 señales claras y observables de la vida diaria "
            "que revelan un desgaste emocional, distancia en pareja o falta de límites. Cada señal "
            "debe sentirse precisa y real, nada genérico."
        ),
    },
    {
        "key": "pregunta_pausa",
        "name": "Pregunta ontológica de pausa",
        "guide": (
            "Construye todo el carrusel alrededor de UNA pregunta poderosa que detenga el piloto "
            "automático. Prepara el terreno, explica por qué duele responderla, da un ejemplo "
            "concreto de cómo usarla hoy y ciérrala como recordatorio."
        ),
    },
    {
        "key": "sabiduria_de_sala",
        "name": "Sabiduría de sala",
        "guide": (
            "Habla desde la experiencia real de haber acompañado a adultos, empresarios, parejas y "
            "familias en talleres presenciales. Usa un tono cercano y sereno ('Algo que he visto "
            "una y otra vez en talleres…') sin inventar cifras ni nombres falsos."
        ),
    },
]


@dataclass
class Slide:
    tag: str
    headline: str
    body: str
    role: str = "body"  # "cover" | "body" | "close"


@dataclass
class ContentPack:
    topic_id: str
    topic_title: str
    source_name: str
    source_url: str
    framework: str
    slides: list[Slide]
    instagram_caption: str
    threads_text: str
    x_text: str
    tiktok_caption: str
    series_key: str = ""
    series_label: str = ""
    episode_number: int = 0
    avatar_segment: str = "familia"
    quality_score: float = 0.0
    judge_summary: dict[str, Any] | None = None


def _extract_json(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def _pick_framework(framework_index: int) -> dict[str, str]:
    return EDITORIAL_FRAMEWORKS[framework_index % len(EDITORIAL_FRAMEWORKS)]


def _load_taste_guide() -> str:
    taste_path = ROOT / "taste.md"
    if not taste_path.exists():
        return ""
    return taste_path.read_text(encoding="utf-8").strip()[:3500]


def _load_learnings() -> str:
    learnings_path = ROOT / "learnings.json"
    if not learnings_path.exists():
        return ""
    try:
        data = json.loads(learnings_path.read_text(encoding="utf-8"))
        return json.dumps(data, ensure_ascii=False, indent=2)[:1500]
    except Exception:
        return ""


def _load_text_guide(filename: str, max_chars: int = 2400) -> str:
    path = ROOT / filename
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()[:max_chars]


def _load_market_trends() -> str:
    trends_path = ROOT / "market_trends.json"
    if not trends_path.exists():
        return ""
    try:
        data = json.loads(trends_path.read_text(encoding="utf-8"))
        return json.dumps(data, ensure_ascii=False, indent=2)[:1600]
    except Exception:
        return ""


def _detect_avatar_segment(text: str) -> str:
    low = (text or "").lower()
    if any(k in low for k in ("negocio", "empresa", "cliente", "socio", "equipo", "trabajo", "jefe", "cobrar", "empresario", "comerciante")):
        return "negocio"
    if any(k in low for k in ("pareja", "matrimonio", "esposo", "esposa", "novio", "novia")):
        return "pareja"
    return "familia"


def _build_prompt(item: ResearchItem, config: dict[str, Any], framework: dict[str, str]) -> str:
    brand = config.get("brand", {})
    content_cfg = config.get("content", {})
    n_slides = max(3, int(content_cfg.get("slides", 5)))
    cta_soft = content_cfg.get("cta_soft", "Guarda esta publicación para volver a ella cuando necesites Paz en Casa.")
    signature_term = brand.get("signature_term", "Paz en Casa")
    lang = brand.get("language", "es")
    niche = brand.get("niche", "coaching ontológico y familia")
    tone = brand.get("tone", "cálido, sabio, sereno y directo")
    taste_guide = _load_taste_guide()
    learnings_text = _load_learnings()
    avatar_guide = _load_text_guide("avatar.md", max_chars=2400)
    offers_guide = _load_text_guide("offers.md", max_chars=1400)
    market_trends = _load_market_trends()

    series_tag = (
        f"{item.series_label} · EP. {item.episode_number:02d}"
        if item.series_label and item.episode_number > 0
        else ""
    )
    series_block = (
        f"\nSERIE EDITORIAL DE HOY: {series_tag}\n"
        f"- Usa exactamente '{series_tag}' en el campo 'tag' del slide 1 (cover).\n"
        f"- Integra con naturalidad el concepto propio de Licel: «{signature_term}» (en el cierre o caption).\n"
        if series_tag
        else f"\nCONCEPTO PROPIO DE LICEL: «{signature_term}» (intégralo con naturalidad si encaja en el cierre o caption).\n"
    )

    taste_block = f"\nGUÍA DE GUSTO EDITORIAL (taste.md — cúmplela al pie de la letra):\n{taste_guide}\n" if taste_guide else ""
    avatar_block = f"\nMAPA DE AVATARES COMPRADORES (avatar.md — habla al dolor real de uno de estos perfiles):\n{avatar_guide}\n" if avatar_guide else ""
    offers_block = f"\nESCALERA DE OFERTAS ACTIVAS (offers.md):\n{offers_guide}\n" if offers_guide else ""
    trends_block = f"\nINTELIGENCIA FRESCA DEL MERCADO HISPANO (market_trends.json — úsala como inspiración sin copiar marcas):\n{market_trends}\n" if market_trends else ""
    learnings_block = (
        f"\nAPRENDIZAJES RECIENTES DE LA AUDIENCIA REAL (learnings.json — prioriza lo que más conecta):\n{learnings_text}\n"
        if learnings_text
        else ""
    )

    return f"""Eres la directora editorial de {brand.get('name', 'Licel')} ({brand.get('handle', '@licel.coach')}), coach ontológica y de PNL de 65 años con amplia experiencia real acompañando a adultos, empresarios, parejas, jóvenes y familias en talleres y sesiones 1 a 1.

La comunicación es TODO: el lector debe sentir que lee a una mujer sabia, serena, humana y con autoridad tranquila — jamás a una inteligencia artificial ni a un "gurú motivacional".

Idioma: {lang} (español natural, cálido y elegante)
Nicho: {niche}
Tono: {tone}
{series_block}{taste_block}{avatar_block}{offers_block}{trends_block}{learnings_block}
Formato editorial de HOY: {framework['name']}
Cómo construirlo: {framework['guide']}

Tema base:
- Título: {item.title}
- Origen: {item.source}
- Contexto: {item.summary}

Genera un objeto JSON estricto (sin texto fuera del JSON) con esta estructura exacta:
{{
  "slides": [
    {{
      "role": "cover",
      "tag": "ETIQUETA CORTA (1-2 palabras en mayúsculas, ej: PAREJA, FAMILIA, PAUSA, PNL, FE SERENA, EMPRESA Y CASA)",
      "headline": "Titular espejo editorial que detenga el scroll (máximo 11 palabras, concreto y humano)",
      "body": "Subtítulo breve y cercano que invite a deslizar (máximo 18 palabras)"
    }},
    {{
      "role": "body",
      "tag": "ETIQUETA CORTA",
      "headline": "Idea clara y potente (máximo 10 palabras)",
      "body": "Desarrollo humano, concreto y con ritmo en 1-2 frases (máximo 30 palabras)"
    }}
  ],
  "instagram_caption": "Caption editorial de 4-6 líneas (con saltos de línea naturales y 2-3 emojis sobrios y cálidos como 🤍, 🌿, 💬, ✨ para dar ritmo) que profundice el tema sin repetir literal las tarjetas + una pregunta serena para comentar + exactamente 3 hashtags sobrios.",
  "threads_text": "Pensamiento cercano y directo para Threads, como si Licel conversara con un café en mano (máximo 380 caracteres).",
  "x_text": "Una sola idea memorable y bien escrita para X (máximo 240 caracteres, sin hashtags innecesarios).",
  "tiktok_caption": "Descripción breve y cálida + 3 hashtags sobrios."
}}

REGLAS DE CALIDAD (OBLIGATORIAS):
1. Exactamente {n_slides} slides en "slides":
   - El slide 1 debe tener "role": "cover" con un GANCHO CON FILO: una verdad incómoda, contraste directo o frase que haga que alguien piense "eso me pasa a mí" en 1 segundo. Ejemplo de nivel: "Tu pareja no está cansada de tus defectos. Está cansada de que siempre tengas la razón." / "No eres 'buena persona' por callarte todo. Solo estás acumulando factura."
   - Los slides del medio deben tener "role": "body": cortos, directos, con tensión emocional real y un giro claro (contraste "En vez de... / Prueba..." cuando aplique).
   - El último slide ({n_slides}) debe tener "role": "close": una pregunta que duela un poquito con ternura o una frase memorable para guardar y compartir.
2. Estilo "picante con elegancia": di verdades que casi nadie se atreve a decir en voz alta, pero con la calma, respeto y autoridad de una coach ontológica de 65 años. Nunca seas tibia ni plana, nunca seas vulgar ni agresiva.
3. PROHIBIDO usar frases vacías o de IA: nada de "en un mundo cada vez más acelerado", "es importante recordar", "el primer paso es", "tú puedes lograrlo", "nunca es tarde", "transforma tu vida hoy", ni emojis dentro de las tarjetas (0 en las tarjetas; 2-4 sobrios y cálidos en el caption para dar ritmo).
4. Escribe con ejemplos reales de la vida adulta: llegar cansado a casa, discutir con la pareja, mirar el celular mientras habla un hijo, sostener una empresa y sonreír por fuera mientras se carga miedo por dentro.
5. NUNCA menciones nombres de medios, bancos, marcas, periódicos ni programas externos (ej. BBVA, El País, Infobae, Google News, Aprendemos juntos, etc.). Reescribe la idea 100% desde la voz y experiencia propia de Licel.
6. Si cabe de forma natural, aporta serenidad espiritual / fe respetuosa sin sermonear.
7. NUNCA copies ni recicles los titulares de los ejemplos de taste.md (como "No discuten por el problema de hoy..."). Crea SIEMPRE un titular 100% original y específico para el tema base de hoy.
8. Nunca uses exclamaciones exageradas ni tono de venta agresivo.
"""


DEFAULT_GEMINI_MODELS = [
    "gemini-flash-latest",
    "gemini-flash-lite-latest",
]


def _discover_gemini_models(api_key: str) -> list[str]:
    """Ask Gemini API which text generateContent Flash models are currently available."""
    try:
        resp = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": api_key},
            timeout=15,
        )
        resp.raise_for_status()
        names: list[str] = []
        skip_tokens = ("tts", "image", "audio", "embedding", "live", "native")
        for m in resp.json().get("models", []):
            methods = m.get("supportedGenerationMethods", [])
            name = str(m.get("name", "")).replace("models/", "")
            low = name.lower()
            if "generateContent" in methods and "flash" in low and not any(t in low for t in skip_tokens):
                names.append(name)
        return names
    except Exception:
        return []


def _call_gemini(prompt: str, api_key: str, preferred_model: str) -> tuple[dict[str, Any], str]:
    candidates = [preferred_model] + [m for m in DEFAULT_GEMINI_MODELS if m != preferred_model]
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.72,
            "responseMimeType": "application/json",
        },
    }
    last_exc: Exception | None = None
    tried: set[str] = set()

    def try_models(model_list: list[str]) -> tuple[dict[str, Any], str] | None:
        nonlocal last_exc
        for model_name in model_list:
            if not model_name or model_name in tried:
                continue
            tried.add(model_name)
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
            try:
                resp = requests.post(url, params={"key": api_key}, json=payload, timeout=90)
                if resp.status_code == 404:
                    print(f"[model] Modelo '{model_name}' no disponible (404); probando siguiente.")
                    continue
                resp.raise_for_status()
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return _extract_json(text), model_name
            except Exception as exc:
                last_exc = exc
                print(f"[model] Aviso con '{model_name}': {exc}")
        return None

    res = try_models(candidates)
    if res is not None:
        return res

    # Dynamic fallback: ask the API directly which Flash models exist right now.
    discovered = _discover_gemini_models(api_key)
    if discovered:
        print(f"[model] Modelos flash disponibles detectados: {discovered[:5]}")
        res = try_models(discovered[:4])
        if res is not None:
            return res

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("Ningún modelo de Gemini respondió.")


def _fallback_content(item: ResearchItem, config: dict[str, Any], framework: dict[str, str]) -> dict[str, Any]:
    n_slides = max(3, int(config.get("content", {}).get("slides", 5)))
    cta_soft = config.get("content", {}).get(
        "cta_soft", "Guarda esta publicación para volver a ella cuando necesites pausa."
    )
    headline = item.title[:88].strip()
    summary = (item.summary or "A veces lo que más pesa no es la agenda, sino lo que no nos damos permiso de nombrar.").strip()
    short_summary = (summary[:150].rsplit(" ", 1)[0] + "…") if len(summary) > 150 else summary

    all_slides = [
        {
            "role": "cover",
            "tag": "PAUSA",
            "headline": headline,
            "body": "Una mirada serena desde el coaching ontológico para volver a lo esencial.",
        },
        {
            "role": "body",
            "tag": "LO QUE PASA",
            "headline": "Por fuera cumples. Por dentro te agotas.",
            "body": short_summary,
        },
        {
            "role": "body",
            "tag": "MIRADA PNL",
            "headline": "El lenguaje que usas ordena tu calma",
            "body": "En vez de preguntarte «¿por qué no puedo con todo?», prueba «¿qué sí me toca sostener hoy?».",
        },
        {
            "role": "body",
            "tag": "UN PASO HOY",
            "headline": "Empieza por una conversación pequeña",
            "body": "Baja el ritmo cinco minutos, escucha sin defenderte y di con sencillez lo que estás necesitando.",
        },
        {
            "role": "close",
            "tag": "PREGUNTA",
            "headline": "¿Qué peso llevas hoy que ya puedes soltar?",
            "body": cta_soft,
        },
    ]

    if n_slides == 3:
        slides = [all_slides[0], all_slides[2], all_slides[4]]
    elif n_slides == 4:
        slides = [all_slides[0], all_slides[1], all_slides[2], all_slides[4]]
    else:
        slides = all_slides[:n_slides]
        slides[0]["role"] = "cover"
        slides[-1]["role"] = "close"

    return {
        "slides": slides,
        "instagram_caption": (
            f"{headline}\n\n"
            "No siempre hace falta hacer más. Muchas veces hace falta mirar con honestidad "
            "qué conversación estamos posponiendo.\n\n"
            "¿Qué te gustaría soltar o conversar esta semana?\n\n"
            f"{cta_soft}\n\n"
            "#coachingontologico #familia #pazmental"
        ),
        "threads_text": (
            f"{headline}\n\n"
            "Muchas veces el cansancio más hondo no viene del trabajo, sino de todo lo que callamos en casa. "
            "¿Qué conversación sientes que te daría paz esta semana?"
        )[:400],
        "x_text": f"{headline}\n\nA veces no falta fuerza: falta una pausa honesta y una conversación a tiempo."[:250],
        "tiktok_caption": f"{headline} — una reflexión serena para hoy. #coachingontologico #familia #pnl",
    }


def _normalize_role(raw_role: str | None, idx: int, total: int) -> str:
    if idx == 0:
        return "cover"
    if idx == total - 1:
        return "close"
    if raw_role in {"cover", "body", "close"}:
        return raw_role
    return "body"


def _self_correct(draft: dict[str, Any], api_key: str, preferred_model: str) -> dict[str, Any]:
    """Dan Martell-style self-correction loop: critique & sharpen draft against taste.md."""
    taste_guide = _load_taste_guide()
    critique_prompt = f"""Eres una editora jefe exigente revisando un carrusel antes de publicarlo en @licel.coach.

Revisa este borrador JSON contra la guía de gusto de Licel:
{taste_guide}

BORRADOR ACTUAL:
{json.dumps(draft, ensure_ascii=False, indent=2)}

AUDITORÍA OBLIGATORIA (corrige todo lo que falle):
1. Portada (slide 1): ¿frena el scroll en 1 segundo con contraste o verdad humana real? Si suena tibia, abstracta o larga (>11 palabras), reescríbela con más filo y elegancia.
2. Cero "AI slop": elimina cualquier frase genérica o robótica ("es importante recordar", "en el mundo actual", "tu mejor versión", etc.) y cualquier nombre de banco, medio o marca externa.
3. Ritmo en celular: recorta cualquier body que pase de 28 palabras para que se lea de un vistazo.
4. Cierre (último slide): asegúrate de que la pregunta o frase final duela bonito y dé ganas de guardar o compartir.
5. Mantén EXACTAMENTE la misma estructura JSON, número de slides y roles ("cover", "body", "close").

Devuelve ÚNICAMENTE el JSON final pulido (sin texto adicional).
"""
    improved, used_model = _call_gemini(critique_prompt, api_key, preferred_model)
    if isinstance(improved, dict) and isinstance(improved.get("slides"), list) and len(improved["slides"]) == len(draft.get("slides", [])):
        print(f"[model] Auto-corrección aplicada con éxito ({used_model}).")
        return improved
    return draft


def generate_content(
    item: ResearchItem,
    config: dict[str, Any],
    allow_fallback: bool = True,
    framework_index: int = 0,
) -> ContentPack:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    model = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"
    framework = _pick_framework(framework_index)
    print(f"    Formato editorial: {framework['name']}")

    data: dict[str, Any]
    quality_score = 0.0
    judge_summary: dict[str, Any] | None = None
    if api_key:
        try:
            prompt = _build_prompt(item, config, framework)
            data, used_model = _call_gemini(prompt, api_key, model)
            print(f"[model] Borrador generado con IA ({used_model}).")
            try:
                data, judge_rep = run_quality_gate(
                    draft=data,
                    call_gemini_fn=_call_gemini,
                    api_key=api_key,
                    preferred_model=used_model,
                    taste_guide=_load_taste_guide(),
                    avatar_guide=_load_text_guide("avatar.md", max_chars=1800),
                )
                quality_score = round(judge_rep.avg_score, 2)
                judge_summary = judge_rep.to_summary_dict()
            except Exception as exc:
                print(f"[model] Aviso en Tribunal de Jueces ({exc}); aplicando auto-corrección simple.")
                try:
                    data = _self_correct(data, api_key, used_model)
                except Exception as exc2:
                    print(f"[model] Aviso en auto-corrección ({exc2}); se conserva el borrador.")
        except Exception as exc:
            if not allow_fallback:
                raise
            print(f"[model] Aviso: fallo Gemini API ({exc}); usando plantilla editorial.")
            data = _fallback_content(item, config, framework)
    else:
        if not allow_fallback:
            raise RuntimeError("Falta GEMINI_API_KEY.")
        print("[model] Sin GEMINI_API_KEY; usando plantilla editorial local.")
        data = _fallback_content(item, config, framework)

    raw_slides = data.get("slides", [])
    if not raw_slides:
        raw_slides = _fallback_content(item, config, framework)["slides"]

    series_tag = (
        f"{item.series_label} · EP. {item.episode_number:02d}"
        if item.series_label and item.episode_number > 0
        else ""
    )

    total = len(raw_slides)
    slides = [
        Slide(
            tag=(series_tag if idx == 0 and series_tag else str(s.get("tag", "PAUSA")).upper())[:30],
            headline=str(s.get("headline", item.title)).strip(),
            body=str(s.get("body", "")).strip(),
            role=_normalize_role(s.get("role"), idx, total),
        )
        for idx, s in enumerate(raw_slides)
    ]

    # Guarantee clear CTA on closing slide & Instagram caption (never dropped by LLM).
    # 4 of 5 daily posts push the free PAZ DM guide; 1 of 5 (evening peak) invites directly to the $19 App.
    content_cfg = config.get("content", {})
    cta_soft = str(content_cfg.get("cta_soft", "")).strip()
    product_url = str(content_cfg.get("product_url", "")).strip()
    is_product_post = bool(product_url) and (framework_index % 5 == 4)

    ig_caption = str(data.get("instagram_caption", "")).strip()

    if is_product_post:
        if slides:
            slides[-1].body = "Si hoy necesitas saber exactamente qué decir en un momento difícil, entra al enlace de mi perfil."
        if "licel.pages.dev" not in ig_caption.lower() and "qué decir cuando todo se pone difícil" not in ig_caption.lower():
            cta_block = (
                "🌿 ¿Te pasa que en el momento tenso te callas para evitar pleito o contestas en caliente?\n"
                "Creé mi App Interactiva de 7 días + Botiquín de 12 situaciones reales (casa y negocio): «Qué Decir Cuando Todo Se Pone Difícil».\n"
                "👉 Entra hoy desde el enlace de mi perfil (licel.pages.dev) — acceso inmediato a precio de lanzamiento ($19 USD). 🤍"
            )
            hashtag_match = re.search(r"(\n+#\S+.*)$", ig_caption, flags=re.DOTALL)
            if hashtag_match:
                before = ig_caption[: hashtag_match.start()].rstrip()
                tags = hashtag_match.group(1).lstrip("\n")
                ig_caption = f"{before}\n\n{cta_block}\n\n{tags}"
            else:
                ig_caption = f"{ig_caption}\n\n{cta_block}"
    else:
        if slides and cta_soft:
            slides[-1].body = "Escríbeme PAZ por mensaje privado y recibe tu guía gratuita."

        if cta_soft and "mensaje privado" not in ig_caption.lower():
            cta_block = (
                "🎁 ¿Quieres mi guía gratuita «15 cambios de frase para recuperar Paz en Casa»?\n"
                "📩 Escríbeme la palabra PAZ por mensaje privado y te la envío al instante. 🤍"
            )
            # Insert CTA block cleanly right before trailing hashtags if present
            hashtag_match = re.search(r"(\n+#\S+.*)$", ig_caption, flags=re.DOTALL)
            if hashtag_match:
                before = ig_caption[: hashtag_match.start()].rstrip()
                tags = hashtag_match.group(1).lstrip("\n")
                ig_caption = f"{before}\n\n{cta_block}\n\n{tags}"
            else:
                ig_caption = f"{ig_caption}\n\n{cta_block}"

    avatar_seg = _detect_avatar_segment(
        f"{item.title} {slides[0].headline if slides else ''} {ig_caption}"
    )

    return ContentPack(
        topic_id=item.id,
        topic_title=item.title,
        source_name=item.source,
        source_url=item.url,
        framework=framework["key"],
        slides=slides,
        instagram_caption=ig_caption,
        threads_text=str(data.get("threads_text", "")).strip()[:500],
        x_text=str(data.get("x_text", "")).strip()[:280],
        tiktok_caption=str(data.get("tiktok_caption", "")).strip(),
        series_key=item.series_key,
        series_label=item.series_label,
        episode_number=item.episode_number,
        avatar_segment=avatar_seg,
        quality_score=quality_score,
        judge_summary=judge_summary,
    )
