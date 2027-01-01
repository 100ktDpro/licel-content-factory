"""5-Judge Adversarial Quality Gate ($0/month via Gemini REST API).

Evaluates every draft BEFORE rendering/publishing from 5 independent buyer & craft perspectives:
  1. negocio          — Skeptical business owner / merchant ("Is this practical today?")
  2. pareja_familia   — Exhausted partner / parent at 11 p.m. ("Do I feel truly understood?")
  3. voz_anti_ia      — Licel's 65yo ontological coach voice ("Zero AI clichés or generic fluff?")
  4. retencion_viral  — Scroll-stopper & shareability ("Would I save or forward this?")
  5. conversion_profit— Natural bridge to PAZ DM or $19 App ("Desirable, zero pushy hype?")

Pass rule: average >= 8.0 AND no single judge < 7.0 (automatic veto).
If rejected, returns targeted objections so the writer rewrites (up to 2 rounds max).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

PASS_AVG_THRESHOLD = 8.0
VETO_MIN_SCORE = 7.0
MAX_REWRITE_ROUNDS = 2


@dataclass
class JudgeReport:
    passed: bool
    avg_score: float
    min_score: float
    scores: dict[str, float]
    weakest_judge: str
    objections: list[str]
    rounds_used: int = 1

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "avg_score": round(self.avg_score, 2),
            "min_score": round(self.min_score, 2),
            "weakest_judge": self.weakest_judge,
            "scores": {k: round(v, 2) for k, v in self.scores.items()},
            "rounds_used": self.rounds_used,
        }


def _evaluate_once(
    draft: dict[str, Any],
    call_gemini_fn: Any,
    api_key: str,
    preferred_model: str,
    taste_guide: str,
    avatar_guide: str,
) -> JudgeReport:
    prompt = f"""Eres un Tribunal Independiente de 5 Jueces Estrictos evaluando un borrador de contenido de @licel.coach (Licel, coach ontológica & PNL de 65 años; producto estrella: App «Qué Decir Cuando Todo Se Pone Difícil» $19 USD; guía gratis: PAZ por DM).

IMPORTANTE: Sé DURO y HONESTO como un director creativo de élite. Un texto "bonito pero tibio" merece 6.5, NO 8.5. Solo da >= 8.0 si realmente frena el scroll, suena 100% humano y mueve al cliente.

Cada uno de los 5 jueces evalúa de forma INDEPENDIENTE del 1.0 al 10.0:
1. "negocio": Empresario o comerciante escéptico y ocupado. ¿Esto tiene sustancia real para alguien que lidia con clientes, socios, presión o equipo, o suena a frase vacía de autoayuda?
2. "pareja_familia": Pareja o padre/madre cansado a las 11 p.m. ¿Siente una punzada real de empatía ("esto me pasa a mí") o suena a sermón frío?
3. "voz_anti_ia": Detector implacable de clichés de IA, jerga corporativa fría ("alcance", "estándar", "plan alterno", "sinergia", "tarifa preferencial") o modismos ajenos a LATAM ("a tope"), y guardián de la voz de Licel (65 años, sabia, serena, directa, español latino cotidiano y clarísimo, 0 emojis en slides). Verifica además coherencia lógica 100%: si se plantea una situación concreta, la frase sugerida debe responder EXACTAMENTE a esa situación sin ambigüedad. ¿Una persona común lo entiende a la primera lectura?
4. "retencion_viral": Estratega de retención en Instagram/YouTube Shorts. ¿El Slide 1 detiene el pulgar en 1 segundo? ¿El ritmo invita a deslizar hasta el final, guardar y compartir?
5. "conversion_profit": Estratega de conversión. ¿El cierre despierta deseo natural de escribir PAZ o entrar a licel.pages.dev sin sonar agresivo ni vendedor barato?

GUÍA DE VOZ (resumen):
{taste_guide[:1200]}

AVATARES COMPRADORES (resumen):
{avatar_guide[:1200]}

BORRADOR A JUZGAR:
{json.dumps(draft, ensure_ascii=False, indent=2)}

Devuelve ÚNICAMENTE un JSON estricto con esta estructura exacta:
{{
  "judges": {{
    "negocio": {{"score": 8.0, "objection": "Crítica concreta o punto débil", "fix": "Cambio exacto sugerido"}},
    "pareja_familia": {{"score": 8.0, "objection": "...", "fix": "..."}},
    "voz_anti_ia": {{"score": 8.0, "objection": "...", "fix": "..."}},
    "retencion_viral": {{"score": 8.0, "objection": "...", "fix": "..."}},
    "conversion_profit": {{"score": 8.0, "objection": "...", "fix": "..."}}
  }}
}}
"""
    raw, _used = call_gemini_fn(prompt, api_key, preferred_model)
    judges_raw = raw.get("judges", {}) if isinstance(raw, dict) else {}

    expected = ["negocio", "pareja_familia", "voz_anti_ia", "retencion_viral", "conversion_profit"]
    scores: dict[str, float] = {}
    objections: list[str] = []

    for key in expected:
        j = judges_raw.get(key, {}) if isinstance(judges_raw, dict) else {}
        try:
            sc = float(j.get("score", 7.5))
        except (TypeError, ValueError):
            sc = 7.5
        sc = max(1.0, min(10.0, sc))
        scores[key] = sc
        obj = str(j.get("objection", "")).strip()
        fix = str(j.get("fix", "")).strip()
        if sc < 8.2 and (obj or fix):
            objections.append(f"[{key} ({sc:.1f}/10)] Objeción: {obj} | Mejora: {fix}")

    avg_score = sum(scores.values()) / max(1, len(scores))
    weakest_judge = min(scores, key=lambda k: scores[k])
    min_score = scores[weakest_judge]
    passed = (avg_score >= PASS_AVG_THRESHOLD) and (min_score >= VETO_MIN_SCORE)

    return JudgeReport(
        passed=passed,
        avg_score=avg_score,
        min_score=min_score,
        scores=scores,
        weakest_judge=weakest_judge,
        objections=objections,
    )


def run_quality_gate(
    draft: dict[str, Any],
    call_gemini_fn: Any,
    api_key: str,
    preferred_model: str,
    taste_guide: str = "",
    avatar_guide: str = "",
    max_rounds: int = MAX_REWRITE_ROUNDS,
) -> tuple[dict[str, Any], JudgeReport]:
    """Run the 5-Judge Panel and iteratively rewrite until avg >= 8.0 and min >= 7.0 (max 2 rewrites)."""
    best_draft = draft
    best_report = _evaluate_once(draft, call_gemini_fn, api_key, preferred_model, taste_guide, avatar_guide)
    print(
        f"[judge] Ronda 1 -> promedio={best_report.avg_score:.2f}/10, "
        f"mín={best_report.min_score:.1f} ({best_report.weakest_judge}) -> "
        f"{'APROBADO' if best_report.passed else 'RECHAZADO'}"
    )

    if best_report.passed or max_rounds <= 0:
        return best_draft, best_report

    current_draft = draft
    current_report = best_report

    for round_idx in range(1, max_rounds + 1):
        feedback_text = "\n".join(f"- {o}" for o in current_report.objections) or (
            f"- Sube el nivel de {current_report.weakest_judge} (actual {current_report.min_score:.1f}/10) "
            "haciendo el titular más filoso, concreto y humano."
        )
        rewrite_prompt = f"""Eres la directora editorial de Licel (@licel.coach).
El Tribunal de 5 Jueces RECHAZÓ el borrador actual (promedio {current_report.avg_score:.2f}/10, mínimo {current_report.min_score:.1f}/10).

OBJECIONES EXACTAS QUE DEBES RESOLVER EN ESTA REESCRITURA:
{feedback_text}

BORRADOR ACTUAL:
{json.dumps(current_draft, ensure_ascii=False, indent=2)}

REGLAS:
- Mantén el mismo JSON estricto (exactamente {len(current_draft.get('slides', []))} slides con roles cover/body/close, instagram_caption, threads_text, x_text, tiktok_caption).
- 0 emojis dentro de los slides (sí 2-4 sobrios en instagram_caption).
- 0 clichés de IA, 0 marcas externas, máxima verdad humana y claridad.
- Ataca frontalmente cada objeción listada arriba para superar 8.5/10 en todos los jueces.

Devuelve ÚNICAMENTE el JSON mejorado:"""

        try:
            improved, _used = call_gemini_fn(rewrite_prompt, api_key, preferred_model)
            if not isinstance(improved, dict) or not improved.get("slides"):
                break
            new_report = _evaluate_once(improved, call_gemini_fn, api_key, preferred_model, taste_guide, avatar_guide)
            new_report.rounds_used = round_idx + 1
            print(
                f"[judge] Ronda {round_idx + 1} -> promedio={new_report.avg_score:.2f}/10, "
                f"mín={new_report.min_score:.1f} ({new_report.weakest_judge}) -> "
                f"{'APROBADO' if new_report.passed else 'AJUSTAR'}"
            )
            if new_report.avg_score > best_report.avg_score or (new_report.passed and not best_report.passed):
                best_draft = improved
                best_report = new_report
            current_draft = improved
            current_report = new_report
            if new_report.passed:
                break
        except Exception as exc:
            print(f"[judge] Aviso en ronda de reescritura {round_idx}: {exc}")
            break

    return best_draft, best_report
