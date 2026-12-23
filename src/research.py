"""Free RSS/Atom research module with deduplication via history.json."""

from __future__ import annotations

import hashlib
import html
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import requests

USER_AGENT = "MinimalContentFactory/1.0 (+https://github.com/)"


@dataclass
class ResearchItem:
    id: str
    title: str
    summary: str
    url: str
    source: str
    published_at: str


def _strip_html(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", text)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def _clean_news_title(title: str) -> str:
    """Remove trailing publisher/brand attribution added by Google News RSS (e.g. ' - BBVA Aprendemos juntos')."""
    if not title:
        return ""
    cleaned = re.sub(r"\s+[-–—|]\s+[^-–—|]{2,60}$", "", title).strip()
    return cleaned or title.strip()


def _make_id(url: str, title: str) -> str:
    key = (url or title).strip().lower().encode("utf-8")
    return hashlib.sha256(key).hexdigest()[:16]


def _parse_date(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass
    try:
        iso = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def _parse_feed_xml(xml_text: str, source_name: str) -> list[ResearchItem]:
    items: list[ResearchItem] = []
    root = ET.fromstring(xml_text)

    # RSS 2.0 <item>
    for elem in root.findall(".//item"):
        title = _clean_news_title(_strip_html(elem.findtext("title") or ""))
        link = (elem.findtext("link") or "").strip()
        desc = _strip_html(elem.findtext("description") or "")
        pub_raw = elem.findtext("pubDate")
        pub_dt = _parse_date(pub_raw)
        if not title:
            continue
        items.append(
            ResearchItem(
                id=_make_id(link, title),
                title=title,
                summary=desc[:500],
                url=link,
                source=source_name,
                published_at=pub_dt.isoformat() if pub_dt else "",
            )
        )

    if items:
        return items

    # Atom <entry>
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for elem in root.findall(".//atom:entry", ns) or root.findall(".//entry"):
        title = _clean_news_title(
            _strip_html(elem.findtext("atom:title", default="", namespaces=ns) or elem.findtext("title") or "")
        )
        summary = _strip_html(
            elem.findtext("atom:summary", default="", namespaces=ns)
            or elem.findtext("atom:content", default="", namespaces=ns)
            or elem.findtext("summary")
            or ""
        )
        link_elem = elem.find("atom:link", ns)
        if link_elem is None:
            link_elem = elem.find("link")
        link = (link_elem.attrib.get("href", "") if link_elem is not None else "").strip()
        pub_raw = (
            elem.findtext("atom:published", default="", namespaces=ns)
            or elem.findtext("atom:updated", default="", namespaces=ns)
            or elem.findtext("updated")
        )
        pub_dt = _parse_date(pub_raw)
        if not title:
            continue
        items.append(
            ResearchItem(
                id=_make_id(link, title),
                title=title,
                summary=summary[:500],
                url=link,
                source=source_name,
                published_at=pub_dt.isoformat() if pub_dt else "",
            )
        )

    return items


def load_history(history_path: Path) -> dict[str, Any]:
    if not history_path.exists():
        return {"published": []}
    try:
        return json.loads(history_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"published": []}


def save_history(history_path: Path, history: dict[str, Any], max_entries: int = 500) -> None:
    history["published"] = history.get("published", [])[-max_entries:]
    history_path.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _fallback_item(config: dict[str, Any]) -> ResearchItem:
    now = datetime.now(timezone.utc).isoformat()
    title = "Una pausa honesta hoy vale más que correr en piloto automático"
    return ResearchItem(
        id=_make_id(f"fallback-licel-{now[:13]}", title),
        title=title,
        summary=(
            "Desde el coaching ontológico y la PNL, detenerte cinco minutos a escuchar "
            "qué sientes y qué conversación necesitas tener transforma la paz de tu hogar."
        ),
        url="",
        source="Reflexión Licel",
        published_at=now,
    )


def find_next_topic(
    config: dict[str, Any],
    history_path: Path,
    allow_fallback: bool = True,
) -> ResearchItem:
    """Fetch configured RSS/Atom feeds and pick the freshest unseen item."""
    history = load_history(history_path)
    seen_ids = {entry.get("id") for entry in history.get("published", [])}
    seen_titles = {entry.get("title", "").lower().strip() for entry in history.get("published", [])}

    research_cfg = config.get("research", {})
    pillars = research_cfg.get("pillars", [])
    feeds = research_cfg.get("feeds", [])
    max_age_hours = int(research_cfg.get("max_age_hours", 72))
    now = datetime.now(timezone.utc)

    # Alternate evergreen coaching pillars with RSS news so content stays timeless & on-brand.
    published_count = len(history.get("published", []))
    prefer_pillar = bool(pillars) and (published_count % 2 == 0)

    if prefer_pillar:
        for idx, pillar_title in enumerate(pillars):
            pid = _make_id(f"pillar-{idx}", pillar_title)
            if pid not in seen_ids and pillar_title.lower().strip() not in seen_titles:
                return ResearchItem(
                    id=pid,
                    title=pillar_title,
                    summary=(
                        "Reflexión práctica desde el coaching ontológico y la PNL para "
                        "fortalecer la paz mental, la pareja, la familia y el equilibrio personal."
                    ),
                    url="",
                    source="Reflexión Licel",
                    published_at=now.isoformat(),
                )

    candidates: list[ResearchItem] = []

    for feed in feeds:
        url = feed.get("url", "").strip()
        name = feed.get("name", url)
        if not url:
            continue
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=15)
            resp.raise_for_status()
            parsed = _parse_feed_xml(resp.text, name)
        except Exception as exc:
            print(f"[research] Aviso: no se pudo leer feed '{name}': {exc}")
            continue

        for item in parsed:
            if item.id in seen_ids or item.title.lower().strip() in seen_titles:
                continue
            if item.published_at:
                dt = _parse_date(item.published_at)
                if dt and (now - dt).total_seconds() > max_age_hours * 3600:
                    continue
            candidates.append(item)

    if candidates:
        # Sort newest first; items without date go last
        candidates.sort(key=lambda x: x.published_at or "", reverse=True)
        return candidates[0]

    # If RSS feeds have no fresh unseen news, always use the next unseen Licel pillar!
    for idx, pillar_title in enumerate(pillars):
        pid = _make_id(f"pillar-{idx}", pillar_title)
        if pid not in seen_ids and pillar_title.lower().strip() not in seen_titles:
            return ResearchItem(
                id=pid,
                title=pillar_title,
                summary=(
                    "Reflexión práctica desde el coaching ontológico y la PNL para "
                    "fortalecer la paz mental, la pareja, la familia y el equilibrio personal."
                ),
                url="",
                source="Reflexión Licel",
                published_at=now.isoformat(),
            )

    if allow_fallback:
        print("[research] Sin novedades en feeds ni pilares pendientes; usando reflexión de respaldo.")
        return _fallback_item(config)

    raise RuntimeError("No se encontraron temas nuevos en los feeds configurados.")
