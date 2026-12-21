"""Main orchestrator for the minimalist automated content factory."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.images import fetch_cover_image
from src.model import ContentPack, Slide, generate_content
from src.publishers import instagram, threads, tiktok, x
from src.render import render_pack, render_story
from src.research import find_next_topic, load_history, save_history

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent


def load_config(config_path: Path) -> dict[str, Any]:
    return json.loads(config_path.read_text(encoding="utf-8"))


def build_public_urls(rel_files: list[str], base_url: str) -> list[str]:
    clean_base = base_url.rstrip("/")
    if not clean_base:
        return []
    return [f"{clean_base}/{rel.lstrip('/')}" for rel in rel_files]


def _pop_queued_pack(queue_path: Path) -> ContentPack | None:
    if not queue_path.exists():
        return None
    try:
        items = json.loads(queue_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if not isinstance(items, list) or not items:
        return None

    raw = items.pop(0)
    queue_path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    slides = [
        Slide(
            tag=str(s.get("tag", "PAUSA")).upper()[:26],
            headline=str(s.get("headline", "")).strip(),
            body=str(s.get("body", "")).strip(),
            role=str(s.get("role", "body")),
        )
        for s in raw.get("slides", [])
    ]
    return ContentPack(
        topic_id=str(raw.get("topic_id", "queued_post")),
        topic_title=str(raw.get("topic_title", "")),
        source_name=str(raw.get("source", "Editorial Licel")),
        source_url=str(raw.get("source_url", "")),
        framework=str(raw.get("framework", "curated")),
        slides=slides,
        instagram_caption=str(raw.get("instagram_caption", "")).strip(),
        threads_text=str(raw.get("threads_text", "")).strip()[:500],
        x_text=str(raw.get("x_text", "")).strip()[:280],
        tiktok_caption=str(raw.get("tiktok_caption", "")).strip(),
    )


def prepare_pack(config: dict[str, Any], allow_fallback: bool = True) -> dict[str, Any]:
    history_path = ROOT / "history.json"
    queue_path = ROOT / "queue.json"
    media_dir = ROOT / config.get("media", {}).get("output_dir", "media")

    queued = _pop_queued_pack(queue_path)
    if queued is not None:
        print("1/3 Usando publicación curada desde queue.json...")
        print(f"    Tema: {queued.topic_title}")
        pack = queued
    else:
        history = load_history(history_path)
        framework_index = len(history.get("published", []))

        print("1/3 Investigando tema nuevo...")
        topic = find_next_topic(config, history_path, allow_fallback=allow_fallback)
        print(f"    Tema: {topic.title} ({topic.source})")

        print("2/3 Modelando contenido...")
        pack = generate_content(topic, config, allow_fallback=allow_fallback, framework_index=framework_index)

    print("3/3 Renderizando tarjetas minimalistas...")
    history_for_photos = load_history(history_path)
    used_photo_ids = {
        str(entry["photo_id"])
        for entry in history_for_photos.get("published", [])
        if entry.get("photo_id") is not None
    }
    cover_image, photo_id = fetch_cover_image(pack.topic_title, used_photo_ids=used_photo_ids)
    rendered_paths = render_pack(pack, config, media_dir, cover_image=cover_image)
    rel_files = [p.resolve().relative_to(ROOT.resolve()).as_posix() for p in rendered_paths]
    for p in rel_files:
        print(f"    Generado: {p}")

    story_rel_file: str | None = None
    if config.get("platforms", {}).get("instagram", {}).get("publish_story", False) and pack.slides:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        story_path = media_dir / f"{stamp}_{pack.topic_id}_story.jpg"
        brand = config.get("brand", {})
        render_story(
            slide=pack.slides[0],
            brand_name=brand.get("name", "Licel"),
            handle=brand.get("handle", "@licel.coach"),
            visual_cfg=config.get("visual", {}),
            output_path=story_path,
            bg_image=cover_image,
        )
        story_rel_file = story_path.resolve().relative_to(ROOT.resolve()).as_posix()
        print(f"    Story generada: {story_rel_file}")

    pending = {
        "topic_id": pack.topic_id,
        "topic_title": pack.topic_title,
        "framework": pack.framework,
        "photo_id": photo_id,
        "source": pack.source_name,
        "source_url": pack.source_url,
        "files": rel_files,
        "story_file": story_rel_file,
        "instagram_caption": pack.instagram_caption,
        "threads_text": pack.threads_text,
        "x_text": pack.x_text,
        "tiktok_caption": pack.tiktok_caption,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    pending_path = media_dir / "pending_pack.json"
    pending_path.write_text(json.dumps(pending, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (media_dir / "latest_preview.json").write_text(
        json.dumps(pending, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"    Paquete listo en: {pending_path.relative_to(ROOT)}")
    return pending


def publish_pack(pending: dict[str, Any], config: dict[str, Any], only_platform: str | None = None) -> int:
    history_path = ROOT / "history.json"
    media_dir = ROOT / config.get("media", {}).get("output_dir", "media")
    public_base = os.getenv("PUBLIC_MEDIA_BASE_URL", "").strip()
    image_urls = build_public_urls(pending.get("files", []), public_base)

    print("Publicando en plataformas activas...")
    platforms_cfg = config.get("platforms", {})
    results: list[dict[str, Any]] = []

    def should_run(name: str) -> bool:
        if only_platform and only_platform != name:
            return False
        return bool(platforms_cfg.get(name, {}).get("enabled", False))

    if should_run("instagram"):
        try:
            res = instagram.publish(
                image_urls=image_urls,
                caption=pending.get("instagram_caption", ""),
                mode=platforms_cfg.get("instagram", {}).get("mode", "carousel"),
            )
            results.append(res)
        except Exception as exc:
            results.append({"platform": "instagram", "status": "error", "error": str(exc)})

        story_file = pending.get("story_file")
        if platforms_cfg.get("instagram", {}).get("publish_story", False) and story_file:
            story_urls = build_public_urls([story_file], public_base)
            if story_urls:
                try:
                    sres = instagram.publish_story(image_url=story_urls[0])
                    results.append(sres)
                except Exception as exc:
                    results.append({"platform": "instagram_story", "status": "error", "error": str(exc)})

    if should_run("threads"):
        try:
            res = threads.publish(
                text=pending.get("threads_text", ""),
                image_url=image_urls[0] if image_urls else None,
                attach_image=bool(platforms_cfg.get("threads", {}).get("attach_image", True)),
            )
            results.append(res)
        except Exception as exc:
            results.append({"platform": "threads", "status": "error", "error": str(exc)})

    if should_run("x"):
        try:
            res = x.publish(text=pending.get("x_text", ""))
            results.append(res)
        except Exception as exc:
            results.append({"platform": "x", "status": "error", "error": str(exc)})

    if should_run("tiktok"):
        try:
            res = tiktok.publish(image_urls=image_urls, caption=pending.get("tiktok_caption", ""))
            results.append(res)
        except Exception as exc:
            results.append({"platform": "tiktok", "status": "error", "error": str(exc)})

    for res in results:
        print(f"    -> {res}")

    any_published = any(r.get("status") in {"published", "published_private"} for r in results)
    if any_published:
        history = load_history(history_path)
        history.setdefault("published", []).append(
            {
                "id": pending.get("topic_id"),
                "title": pending.get("topic_title"),
                "photo_id": pending.get("photo_id"),
                "source": pending.get("source"),
                "url": pending.get("source_url"),
                "published_at": datetime.now(timezone.utc).isoformat(),
                "results": results,
            }
        )
        save_history(history_path, history)
        print("    Historial actualizado.")
    else:
        print("    Aviso: no se publicó en ninguna red (revisa tokens en GitHub Secrets o PUBLIC_MEDIA_BASE_URL).")

    pending_path = media_dir / "pending_pack.json"
    if pending_path.exists():
        pending_path.unlink()

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Fábrica minimalista de contenido automatizado")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Investiga, modela y renderiza sin publicar")
    mode.add_argument("--prepare", action="store_true", help="Genera imágenes y pending_pack.json para CI")
    mode.add_argument("--publish-pending", action="store_true", help="Publica el paquete en pending_pack.json")
    parser.add_argument(
        "--platform",
        choices=["instagram", "threads", "x", "tiktok"],
        default=None,
        help="Publicar solo en una plataforma específica",
    )
    args = parser.parse_args()

    config = load_config(ROOT / "config.json")
    media_dir = ROOT / config.get("media", {}).get("output_dir", "media")

    if args.prepare:
        prepare_pack(config, allow_fallback=True)
        return 0

    if args.publish_pending:
        pending_path = media_dir / "pending_pack.json"
        if not pending_path.exists():
            print("No existe media/pending_pack.json. Ejecuta primero con --prepare.")
            return 1
        pending = json.loads(pending_path.read_text(encoding="utf-8"))
        return publish_pack(pending, config, only_platform=args.platform)

    pending = prepare_pack(config, allow_fallback=True)
    if args.dry_run:
        print("Modo --dry-run activo: no se publica en redes ni se modifica history.json.")
        return 0

    return publish_pack(pending, config, only_platform=args.platform)


if __name__ == "__main__":
    raise SystemExit(main())
