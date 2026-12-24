"""Sunday Routine: pull real Instagram metrics, rank winners, and update learnings.json."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from src.model import _call_gemini

ROOT = Path(__file__).resolve().parent.parent
GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _fetch_recent_media(ig_user_id: str, access_token: str, days: int = 14) -> list[dict[str, Any]]:
    resp = requests.get(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        params={
            "fields": "id,caption,media_type,timestamp,like_count,comments_count,permalink",
            "limit": 35,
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


def _score_post(post: dict[str, Any]) -> int:
    likes = int(post.get("like_count", 0))
    comments = int(post.get("comments_count", 0))
    saved = int(post.get("insights", {}).get("saved", 0))
    shares = int(post.get("insights", {}).get("shares", 0))
    return likes + comments * 3 + saved * 4 + shares * 5


def _distill_learnings(ranked: list[dict[str, Any]]) -> dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    preferred = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"
    now_iso = datetime.now(timezone.utc).isoformat()

    top_posts = ranked[:5]
    bottom_posts = ranked[-3:] if len(ranked) > 5 else []

    if not api_key or not ranked:
        return {
            "updated_at": now_iso,
            "posts_analyzed": len(ranked),
            "top_hooks": [p["headline"] for p in top_posts[:3] if p.get("headline")],
            "winning_topics": ["pareja y escucha sin ego", "padres ocupados y presencia", "límites sin culpa"],
            "avoid": ["titulares genéricos o abstractos"],
            "weekly_note": "Mantener ganchos concretos de espejo emocional y preguntas directas al final.",
        }

    summary_payload = {
        "top_posts": [
            {
                "headline": p["headline"],
                "score": p["score"],
                "likes": p.get("like_count", 0),
                "comments": p.get("comments_count", 0),
                "saved": p.get("insights", {}).get("saved", 0),
                "shares": p.get("insights", {}).get("shares", 0),
                "media_type": p.get("media_type"),
            }
            for p in top_posts
        ],
        "lower_posts": [
            {
                "headline": p["headline"],
                "score": p["score"],
                "likes": p.get("like_count", 0),
                "comments": p.get("comments_count", 0),
            }
            for p in bottom_posts
        ],
    }

    prompt = f"""Eres estratega editorial analizando los resultados reales de @licel.coach (coaching ontológico, PNL, pareja, familia y paz mental).

Datos de los últimos días en Instagram:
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
        return parsed
    except Exception as exc:
        print(f"[sunday] Aviso: fallo IA al resumir ({exc}); guardando resumen directo.")
        return {
            "updated_at": now_iso,
            "posts_analyzed": len(ranked),
            "top_hooks": [p["headline"] for p in top_posts[:3] if p.get("headline")],
            "winning_topics": ["pareja y escucha sin ego", "padres ocupados y presencia", "límites sin culpa"],
            "avoid": ["titulares genéricos o abstractos"],
            "weekly_note": "Seguir priorizando escenas cotidianas y contrastes emocionales claros.",
        }


def _write_markdown_report(ranked: list[dict[str, Any]], learnings: dict[str, Any]) -> Path:
    report_path = ROOT / "reports" / "weekly_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    lines = [
        f"# Reporte Semanal — `@licel.coach` ({date_str})",
        "",
        f"- **Publicaciones analizadas (últimos 14 días):** {len(ranked)}",
        f"- **Nota editorial para la próxima semana:** {learnings.get('weekly_note', '')}",
        "",
        "## Top 5 publicaciones",
        "",
        "| # | Titular / Inicio | Tipo | Likes | Comentarios | Guardados | Compartidos | Puntaje |",
        "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
    ]

    for idx, p in enumerate(ranked[:5], start=1):
        ins = p.get("insights", {})
        hl = p["headline"].replace("|", " ")[:68]
        lines.append(
            f"| {idx} | {hl} | {p.get('media_type', '')} | {p.get('like_count', 0)} | "
            f"{p.get('comments_count', 0)} | {ins.get('saved', 0)} | {ins.get('shares', 0)} | **{p['score']}** |"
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

    enriched: list[dict[str, Any]] = []
    for item in recent:
        caption = str(item.get("caption", "")).strip()
        first_line = caption.splitlines()[0].strip() if caption else "(sin texto)"
        insights = _fetch_optional_insights(str(item.get("id", "")), access_token)
        row = {
            "id": item.get("id"),
            "headline": first_line[:110],
            "media_type": item.get("media_type"),
            "timestamp": item.get("timestamp"),
            "like_count": int(item.get("like_count", 0)),
            "comments_count": int(item.get("comments_count", 0)),
            "insights": insights,
        }
        row["score"] = _score_post(row)
        enriched.append(row)

    enriched.sort(key=lambda x: x["score"], reverse=True)
    learnings = _distill_learnings(enriched)

    learnings_path = ROOT / "learnings.json"
    learnings_path.write_text(json.dumps(learnings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report_path = _write_markdown_report(enriched, learnings)

    print(f"[sunday] Guardado {learnings_path.relative_to(ROOT)} y {report_path.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
