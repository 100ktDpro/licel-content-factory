"""Sunday Routine: pull real Instagram metrics, test series/cover styles, update learnings.json, and repackage #1 winner."""

from __future__ import annotations

import json
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from src.model import _call_gemini, _load_taste_guide

ROOT = Path(__file__).resolve().parent.parent
GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _fetch_recent_media(ig_user_id: str, access_token: str, days: int = 14) -> list[dict[str, Any]]:
    resp = requests.get(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        params={
            "fields": "id,caption,media_type,timestamp,like_count,comments_count,permalink",
            "limit": 40,
            "access_token": access_token,
        },
        timeout=30,
    )
    resp.raise_for_status()
    items: list[dict[str, Any]] = resp.json().get("data", [])

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    recent: list[dict[str, Any]] = []
    for item in items:
        ts_raw = str(item.get("timestamp", "")).replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(ts_raw)
            if dt < cutoff:
                continue
        except ValueError:
            pass
        recent.append(item)
    return recent


def _fetch_optional_insights(media_id: str, access_token: str) -> dict[str, int]:
    """Try to fetch reach/saved/shares; return empty dict gracefully if unsupported."""
    try:
        resp = requests.get(
            f"{GRAPH_BASE}/{media_id}/insights",
            params={"metric": "reach,saved,shares", "access_token": access_token},
            timeout=15,
        )
        if not resp.ok:
            return {}
        out: dict[str, int] = {}
        for row in resp.json().get("data", []):
            name = row.get("name")
            vals = row.get("values", [])
            if name and vals:
                out[str(name)] = int(vals[0].get("value", 0))
        return out
    except Exception:
        return {}


def _load_history_index() -> dict[str, dict[str, Any]]:
    """Map Instagram media_id -> history metadata (series_key, cover_style, framework)."""
    history_path = ROOT / "history.json"
    if not history_path.exists():
        return {}
    try:
        entries = json.loads(history_path.read_text(encoding="utf-8")).get("published", [])
    except Exception:
        return {}

    index: dict[str, dict[str, Any]] = {}
    for entry in entries:
        for res in entry.get("results", []):
            mid = res.get("id")
            if mid and str(res.get("platform", "")).startswith("instagram"):
                index[str(mid)] = {
                    "series_key": entry.get("series_key") or "general",
                    "cover_style": entry.get("cover_style") or "photo_dark",
                    "framework": entry.get("framework") or "general",
                    "avatar_segment": entry.get("avatar_segment") or "familia",
                    "quality_score": float(entry.get("quality_score") or 0.0),
                }
    return index


def _score_post(post: dict[str, Any]) -> int:
    likes = int(post.get("like_count", 0))
    comments = int(post.get("comments_count", 0))
    saved = int(post.get("insights", {}).get("saved", 0))
    shares = int(post.get("insights", {}).get("shares", 0))
    return likes + comments * 3 + saved * 4 + shares * 5


def _aggregate_tests(ranked: list[dict[str, Any]]) -> dict[str, dict[str, dict[str, Any]]]:
    """Compute average score by series_key, avatar_segment, and cover_style."""
    by_series: dict[str, list[int]] = defaultdict(list)
    by_avatar: dict[str, list[int]] = defaultdict(list)
    by_cover: dict[str, list[int]] = defaultdict(list)
    for p in ranked:
        by_series[str(p.get("series_key") or "general")].append(int(p["score"]))
        by_avatar[str(p.get("avatar_segment") or "familia")].append(int(p["score"]))
        by_cover[str(p.get("cover_style") or "photo_dark")].append(int(p["score"]))

    def summarize(groups: dict[str, list[int]]) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for k, scores in sorted(groups.items(), key=lambda kv: sum(kv[1]) / max(1, len(kv[1])), reverse=True):
            out[k] = {"count": len(scores), "avg_score": round(sum(scores) / max(1, len(scores)), 2)}
        return out

    return {
        "by_series": summarize(by_series),
        "by_avatar": summarize(by_avatar),
        "by_cover_style": summarize(by_cover),
    }


def _repackage_winner_to_queue(winner: dict[str, Any]) -> bool:
    """Scale what works: repackage the #1 weekly winner into a fresh 5-slide carousel in queue.json."""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or not winner or int(winner.get("score", 0)) <= 0:
        return False

    queue_path = ROOT / "queue.json"
    existing: list[dict[str, Any]] = []
    if queue_path.exists():
        try:
            existing = json.loads(queue_path.read_text(encoding="utf-8"))
        except Exception:
            existing = []

    repack_id = f"repack_{winner.get('id', 'winner')}"
    if any(item.get("topic_id") == repack_id for item in existing):
        print("[sunday] El ganador semanal ya estaba reempaquetado en queue.json.")
        return False

    taste_guide = _load_taste_guide()
    preferred = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"
    prompt = f"""Eres la directora editorial de Licel (@licel.coach, concepto propio «Paz en Casa»).
La publicación #1 más exitosa de esta semana fue:
- Titular/inicio: {winner.get('headline')}
- Puntaje: {winner.get('score')} (likes={winner.get('like_count')}, comentarios={winner.get('comments_count')})

Aplica la regla "Repackage, Don't Just Repurpose": toma esta MISMA idea ganadora y créale un carrusel NUEVO de 5 tarjetas desde un ángulo fresco (por ejemplo, contraste «En vez de... / Prueba...» en PNL o «3 señales silenciosas»). No repitas las mismas frases literales.

Guía de gusto:
{taste_guide}

Devuelve ÚNICAMENTE un JSON estricto con esta estructura:
{{
  "slides": [
    {{"role": "cover", "tag": "PAZ EN CASA · REMIX", "headline": "Titular nuevo con filo (máx 11 palabras)", "body": "Subtítulo breve (máx 18 palabras)"}},
    {{"role": "body", "tag": "ETIQUETA", "headline": "...", "body": "..."}},
    {{"role": "body", "tag": "ETIQUETA", "headline": "...", "body": "..."}},
    {{"role": "body", "tag": "ETIQUETA", "headline": "...", "body": "..."}},
    {{"role": "close", "tag": "PAZ EN CASA", "headline": "Pregunta o frase final memorable", "body": "Guarda esta publicación para volver cuando necesites Paz en Casa."}}
  ],
  "instagram_caption": "Caption cálido de 4-5 líneas + pregunta + 3 hashtags sobrios.",
  "threads_text": "Post conversacional breve (máx 380 caracteres).",
  "x_text": "Idea memorable (máx 240 caracteres).",
  "tiktok_caption": "Descripción breve + 3 hashtags."
}}
"""
    try:
        data, used = _call_gemini(prompt, api_key, preferred)
        slides = data.get("slides", [])
        if not isinstance(slides, list) or len(slides) < 3:
            return False
        existing.append(
            {
                "topic_id": repack_id,
                "topic_title": str(slides[0].get("headline", winner.get("headline", ""))),
                "framework": "repackage_winner",
                "series_key": winner.get("series_key") or "repackage",
                "series_label": "PAZ EN CASA",
                "episode_number": 0,
                "source": "Reempaquetado del ganador semanal",
                "source_url": "",
                "slides": slides,
                "instagram_caption": str(data.get("instagram_caption", "")).strip(),
                "threads_text": str(data.get("threads_text", "")).strip()[:500],
                "x_text": str(data.get("x_text", "")).strip()[:280],
                "tiktok_caption": str(data.get("tiktok_caption", "")).strip(),
            }
        )
        queue_path.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[sunday] Ganador semanal reempaquetado en queue.json con IA ({used}).")
        return True
    except Exception as exc:
        print(f"[sunday] Aviso: no se pudo reempaquetar ganador ({exc}).")
        return False


def _merge_validated_winners(
    existing_learnings: dict[str, Any],
    ranked: list[dict[str, Any]],
    max_items: int = 10,
) -> list[dict[str, Any]]:
    """Maintain a permanent all-time Top 10 memory of validated winning hooks/angles."""
    by_id: dict[str, dict[str, Any]] = {}
    for w in existing_learnings.get("validated_winners", []):
        wid = str(w.get("id", "")).strip()
        if wid:
            by_id[wid] = w

    for p in ranked:
        score = int(p.get("score", 0))
        if score <= 0:
            continue
        pid = str(p.get("id", "")).strip()
        if not pid:
            continue
        prev = by_id.get(pid)
        if prev is None or score >= int(prev.get("score", 0)):
            by_id[pid] = {
                "id": pid,
                "headline": p.get("headline", ""),
                "series_key": p.get("series_key", "general"),
                "avatar_segment": p.get("avatar_segment", "familia"),
                "score": score,
                "recorded_at": str(p.get("timestamp", ""))[:10],
            }

    merged = sorted(by_id.values(), key=lambda x: int(x.get("score", 0)), reverse=True)
    return merged[:max_items]


def _distill_learnings(ranked: list[dict[str, Any]], tests: dict[str, Any]) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    preferred = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"
    now_iso = datetime.now(timezone.utc).isoformat()

    top_posts = ranked[:5]
    bottom_posts = ranked[-3:] if len(ranked) > 5 else []

    if not api_key or not ranked:
        return {
            "updated_at": now_iso,
            "posts_analyzed": len(ranked),
            "tests": tests,
            "top_hooks": [p["headline"] for p in top_posts[:3] if p.get("headline")],
            "winning_topics": ["pareja y escucha sin ego", "padres ocupados y presencia", "límites sin culpa"],
            "avoid": ["titulares genéricos o abstractos"],
            "weekly_note": "Mantener ganchos concretos de espejo emocional y el sello Paz en Casa.",
        }

    summary_payload = {
        "tests_by_series_and_cover": tests,
        "top_posts": [
            {
                "headline": p["headline"],
                "series": p.get("series_key"),
                "cover_style": p.get("cover_style"),
                "score": p["score"],
                "likes": p.get("like_count", 0),
                "comments": p.get("comments_count", 0),
                "saved": p.get("insights", {}).get("saved", 0),
                "shares": p.get("insights", {}).get("shares", 0),
            }
            for p in top_posts
        ],
        "lower_posts": [
            {"headline": p["headline"], "score": p["score"]}
            for p in bottom_posts
        ],
    }

    prompt = f"""Eres estratega editorial analizando los resultados reales de @licel.coach (concepto propio «Paz en Casa»).

Datos reales de los últimos días en Instagram:
{json.dumps(summary_payload, ensure_ascii=False, indent=2)}

Devuelve ÚNICAMENTE un JSON estricto con esta estructura:
{{
  "top_hooks": ["3 patrones concretos de ganchos que mejor conectaron o conviene repetir"],
  "winning_topics": ["3 temas específicos de Licel para potenciar la próxima semana"],
  "avoid": ["2 cosas que conviene evitar según los posts con menor respuesta"],
  "weekly_note": "1 recomendación editorial directa y accionable para los próximos 7 días (máximo 35 palabras)"
}}
"""
    try:
        parsed, used = _call_gemini(prompt, api_key, preferred)
        print(f"[sunday] Aprendizajes destilados con IA ({used}).")
        parsed["updated_at"] = now_iso
        parsed["posts_analyzed"] = len(ranked)
        parsed["tests"] = tests
        return parsed
    except Exception as exc:
        print(f"[sunday] Aviso: fallo IA al resumir ({exc}); guardando resumen directo.")
        return {
            "updated_at": now_iso,
            "posts_analyzed": len(ranked),
            "tests": tests,
            "top_hooks": [p["headline"] for p in top_posts[:3] if p.get("headline")],
            "winning_topics": ["pareja y escucha sin ego", "padres ocupados y presencia", "límites sin culpa"],
            "avoid": ["titulares genéricos o abstractos"],
            "weekly_note": "Seguir priorizando escenas cotidianas y contrastes emocionales claros.",
        }


def _write_markdown_report(
    ranked: list[dict[str, Any]],
    tests: dict[str, Any],
    learnings: dict[str, Any],
    repackaged: bool,
) -> Path:
    report_path = ROOT / "reports" / "weekly_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    judged_scores = [float(p.get("quality_score", 0.0)) for p in ranked if float(p.get("quality_score", 0.0)) > 0]
    avg_q = f"{sum(judged_scores) / len(judged_scores):.2f}/10" if judged_scores else "Recién activado"

    lines = [
        f"# Reporte Semanal — `@licel.coach` ({date_str})",
        "",
        f"- **Publicaciones analizadas (últimos 14 días):** {len(ranked)}",
        f"- **Calidad promedio del Tribunal (5 Jueces):** {avg_q}",
        f"- **Ganador reempaquetado en `queue.json`:** {'Sí' if repackaged else 'No'}",
        f"- **Nota editorial para la próxima semana:** {learnings.get('weekly_note', '')}",
        "",
        "## Top 5 publicaciones",
        "",
        "| # | Titular / Inicio | Serie | Portada | Likes | Com. | Guard. | Puntaje |",
        "| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: |",
    ]

    for idx, p in enumerate(ranked[:5], start=1):
        ins = p.get("insights", {})
        hl = p["headline"].replace("|", " ")[:58]
        lines.append(
            f"| {idx} | {hl} | {p.get('series_key', '-')} | {p.get('cover_style', '-')} | "
            f"{p.get('like_count', 0)} | {p.get('comments_count', 0)} | {ins.get('saved', 0)} | **{p['score']}** |"
        )

    lines.extend(["", "## Testeo por Serie, Avatar y Estilo de Portada", "", "| Categoría | Publicaciones | Puntaje promedio |", "| :--- | ---: | ---: |"])
    for key, stats in tests.get("by_series", {}).items():
        lines.append(f"| Serie: `{key}` | {stats['count']} | {stats['avg_score']} |")
    for key, stats in tests.get("by_avatar", {}).items():
        lines.append(f"| Avatar: `{key}` | {stats['count']} | {stats['avg_score']} |")
    for key, stats in tests.get("by_cover_style", {}).items():
        lines.append(f"| Portada: `{key}` | {stats['count']} | {stats['avg_score']} |")

    trends_path = ROOT / "market_trends.json"
    if trends_path.exists():
        try:
            tdata = json.loads(trends_path.read_text(encoding="utf-8"))
            hooks = tdata.get("hot_hooks", [])
            if hooks:
                lines.extend(["", "## Espía del Mercado Hispano (`market_trends.json`)", ""])
                for hh in hooks[:5]:
                    lines.append(f"- **Tendencia / Gancho:** {hh}")
        except Exception:
            pass

    validated = learnings.get("validated_winners", [])
    if validated:
        lines.extend(["", "## Memoria Histórica de Ganadores Validados (Top 10 Permanente)", ""])
        for w in validated[:10]:
            lines.append(
                f"- **[{w.get('score', 0)} pts · `{w.get('avatar_segment', 'familia')}`]** {w.get('headline', '')}"
            )

    lines.extend(["", "## Patrones ganadores (`learnings.json`)", ""])
    for h in learnings.get("top_hooks", []):
        lines.append(f"- **Gancho:** {h}")
    for t in learnings.get("winning_topics", []):
        lines.append(f"- **Tema a potenciar:** {t}")
    for a in learnings.get("avoid", []):
        lines.append(f"- **Evitar:** {a}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def main() -> int:
    ig_user_id = os.getenv("IG_USER_ID", "").strip()
    access_token = os.getenv("IG_ACCESS_TOKEN", "").strip()
    if not ig_user_id or not access_token:
        print("[sunday] Faltan IG_USER_ID o IG_ACCESS_TOKEN.")
        return 1

    print("[sunday] Consultando publicaciones recientes de @licel.coach...")
    recent = _fetch_recent_media(ig_user_id, access_token, days=14)
    print(f"[sunday] Encontradas {len(recent)} publicaciones.")
    hist_index = _load_history_index()

    enriched: list[dict[str, Any]] = []
    for item in recent:
        caption = str(item.get("caption", "")).strip()
        first_line = caption.splitlines()[0].strip() if caption else "(sin texto)"
        mid = str(item.get("id", ""))
        meta = hist_index.get(mid, {})
        insights = _fetch_optional_insights(mid, access_token)
        row = {
            "id": mid,
            "headline": first_line[:110],
            "media_type": item.get("media_type"),
            "timestamp": item.get("timestamp"),
            "like_count": int(item.get("like_count", 0)),
            "comments_count": int(item.get("comments_count", 0)),
            "series_key": meta.get("series_key", "general"),
            "avatar_segment": meta.get("avatar_segment", "familia"),
            "quality_score": float(meta.get("quality_score", 0.0)),
            "cover_style": meta.get("cover_style", "photo_dark"),
            "framework": meta.get("framework", "general"),
            "insights": insights,
        }
        row["score"] = _score_post(row)
        enriched.append(row)

    learnings_path = ROOT / "learnings.json"
    existing_learnings: dict[str, Any] = {}
    if learnings_path.exists():
        try:
            existing_learnings = json.loads(learnings_path.read_text(encoding="utf-8"))
        except Exception:
            existing_learnings = {}

    enriched.sort(key=lambda x: x["score"], reverse=True)
    tests = _aggregate_tests(enriched)
    learnings = _distill_learnings(enriched, tests)
    learnings["validated_winners"] = _merge_validated_winners(existing_learnings, enriched, max_items=10)
    repackaged = _repackage_winner_to_queue(enriched[0]) if enriched else False

    learnings_path.write_text(json.dumps(learnings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report_path = _write_markdown_report(enriched, tests, learnings, repackaged)

    print(f"[sunday] Guardado {learnings_path.relative_to(ROOT)} y {report_path.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
