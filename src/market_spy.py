"""Autonomous Hispanic Market Spy (Ad/Content Intelligence — $0/month).

Scans live Spanish-language Google News & YouTube trends across Licel's 3 buyer avatars
(negocio, pareja, familia), distills winning hooks, unspoken pain points, and fresh topic angles
strictly rewritten in Licel's voice (zero external brands/creators), and saves market_trends.json.
"""

from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.model import _call_gemini

ROOT = Path(__file__).resolve().parent.parent

# Targeted Hispanic market listening queries mapped to Licel's 3 real buyer avatars.
SPY_FEEDS: list[tuple[str, str]] = [
    (
        "negocio",
        "https://news.google.com/rss/search?q=poner+limites+trabajo+clientes+estres+empresario&hl=es-419&gl=US&ceid=US:es-419",
    ),
    (
        "negocio",
        "https://news.google.com/rss/search?q=conversaciones+dificiles+liderazgo+equipos+agotamiento&hl=es-419&gl=US&ceid=US:es-419",
    ),
    (
        "pareja",
        "https://news.google.com/rss/search?q=discusiones+pareja+comunicacion+silencio+orgullo&hl=es-419&gl=US&ceid=US:es-419",
    ),
    (
        "familia",
        "https://news.google.com/rss/search?q=poner+limites+familia+culpa+crianza+adolescentes&hl=es-419&gl=US&ceid=US:es-419",
    ),
]


def _clean_headline(raw: str) -> str:
    """Remove publisher suffixes like ' - Infobae' or ' | BBVA Aprendemos juntos'."""
    text = re.sub(r"\s+[-|—–]\s+[^-|—–]{2,60}$", "", raw or "").strip()
    return re.sub(r"\s+", " ", text)


def _fetch_rss_signals(max_per_feed: int = 8) -> list[dict[str, str]]:
    signals: list[dict[str, str]] = []
    seen: set[str] = set()
    headers = {"User-Agent": "Mozilla/5.0 (compatible; LicelMarketSpy/1.0)"}

    for avatar, url in SPY_FEEDS:
        try:
            resp = requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            count = 0
            for item in root.findall(".//item"):
                raw_title = (item.findtext("title") or "").strip()
                title = _clean_headline(raw_title)
                if not title or len(title) < 18:
                    continue
                key = title.lower()
                if key in seen:
                    continue
                seen.add(key)
                signals.append({"avatar": avatar, "signal": title})
                count += 1
                if count >= max_per_feed:
                    break
        except Exception as exc:
            print(f"[market_spy] Aviso leyendo feed ({avatar}): {exc}")

    return signals


def run_market_spy() -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    signals = _fetch_rss_signals(max_per_feed=7)
    print(f"[market_spy] Señales frescas captadas del mercado hispano: {len(signals)}")

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    preferred = os.getenv("GEMINI_MODEL", "gemini-flash-latest").strip() or "gemini-flash-latest"

    fallback_data: dict[str, Any] = {
        "updated_at": now_iso,
        "signals_scanned": len(signals),
        "hot_hooks": [
            "No estás cansado de trabajar: estás cansado de cargar con lo que no te corresponde.",
            "Decir que sí por miedo a quedar mal siempre te termina cobrando factura en silencio.",
            "Cuando callas para evitar una pelea hoy, estás firmando una más grande el mes que viene.",
        ],
        "angles_by_avatar": {
            "negocio": "Cómo poner límites firmes a clientes y socios sin perder respeto ni desgaste mental.",
            "pareja": "Cómo pasar de discusiones repetidas o silencios fríos a acuerdos claros sin orgullo.",
            "familia": "Cómo decir no a familiares y guiar a hijos sin gritar ni acostarte con culpa.",
        },
        "suggested_topics": [
            {"avatar": "negocio", "topic": "Cómo cobrar o poner condiciones a un cliente sin pedir disculpas"},
            {"avatar": "pareja", "topic": "Por qué responder en caliente arruina conversaciones donde tenías razón"},
            {"avatar": "familia", "topic": "Cómo frenar comentarios invasivos de familiares en una sola frase serena"},
        ],
    }

    if not api_key or not signals:
        out_path = ROOT / "market_trends.json"
        out_path.write_text(json.dumps(fallback_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[market_spy] Guardado {out_path.relative_to(ROOT)} (modo base).")
        return fallback_data

    prompt = f"""Eres estratega de inteligencia de mercado para Licel (@licel.coach), coach ontológica y de PNL que ayuda a:
1) negocio: empresarios, comerciantes y emprendedores saturados (límites con clientes, socios, equipo y estrés).
2) pareja: parejas atrapadas entre discusiones repetidas y silencios fríos.
3) familia: padres/madres y adultos que cargan culpa o desgaste familiar.

Estas son señales reales que están circulando HOY en el mercado hispano:
{json.dumps(signals[:24], ensure_ascii=False, indent=2)}

REGLAS ESTRICTAS:
- NUNCA menciones nombres de medios, bancos, marcas, estudios ni creadores externos.
- Transforma las señales en ángulos 100% originales, humanos, concretos y con filo emocional (cero clichés de IA).
- Enfoque orientado a conectar profundamente con clientes reales que luego quieran la guía gratis o la app «Qué Decir Cuando Todo Se Pone Difícil» ($19).

Devuelve ÚNICAMENTE un JSON estricto con esta estructura:
{{
  "hot_hooks": [
    "5 ganchos virales cortos (máx 13 palabras) inspirados en lo que hoy duele en el mercado hispano"
  ],
  "angles_by_avatar": {{
    "negocio": "Ángulo ganador esta semana para empresarios/comerciantes (1 frase clara)",
    "pareja": "Ángulo ganador esta semana para parejas (1 frase clara)",
    "familia": "Ángulo ganador esta semana para familia y crianza (1 frase clara)"
  }},
  "suggested_topics": [
    {{"avatar": "negocio", "topic": "Tema concreto y cotidiano 1"}},
    {{"avatar": "pareja", "topic": "Tema concreto y cotidiano 2"}},
    {{"avatar": "familia", "topic": "Tema concreto y cotidiano 3"}},
    {{"avatar": "negocio", "topic": "Tema concreto y cotidiano 4"}}
  ]
}}
"""
    try:
        parsed, used = _call_gemini(prompt, api_key, preferred)
        parsed["updated_at"] = now_iso
        parsed["signals_scanned"] = len(signals)
        out_path = ROOT / "market_trends.json"
        out_path.write_text(json.dumps(parsed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[market_spy] Inteligencia de mercado actualizada con IA ({used}) en {out_path.relative_to(ROOT)}.")
        return parsed
    except Exception as exc:
        print(f"[market_spy] Aviso: fallo IA ({exc}); guardando respaldo.")
        out_path = ROOT / "market_trends.json"
        out_path.write_text(json.dumps(fallback_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return fallback_data


def main() -> int:
    run_market_spy()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
