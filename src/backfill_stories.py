"""One-shot backfill script: render and publish 9:16 Stories for the 6 valid posts."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

from src.images import fetch_cover_image
from src.model import Slide
from src.publishers import instagram
from src.render import render_story

ROOT = Path(__file__).resolve().parent.parent

# Curated Story slides for the 6 approved posts (excludes the BBVA news item).
STORY_ITEMS: list[dict[str, str]] = [
    {
        "id": "af0dd634dfedccdb",
        "tag": "FAMILIA",
        "headline": "Las 3 conversaciones que evitas en casa están drenando tu paz.",
        "body": "Postergarlas no protege a nadie: solo alarga el desgaste.",
    },
    {
        "id": "curated_pareja_razon",
        "tag": "PAREJA",
        "headline": "Tu pareja no está cansada de tus defectos. Está cansada de que siempre tengas la razón.",
        "body": "Ganar una discusión con lógica fría suele costar cercanía.",
    },
    {
        "id": "curated_padres_exitosos",
        "tag": "EMPRESA Y CASA",
        "headline": "El error caro que cometen los padres exitosos.",
        "body": "Quince minutos sin celular valen más que un fin de semana caro.",
    },
    {
        "id": "curated_limites_factura",
        "tag": "LÍMITES",
        "headline": "No eres «buena persona» por callarte todo.",
        "body": "Solo estás acumulando una factura que un día cobra tu cuerpo.",
    },
    {
        "id": "5a5caf693d1529be",
        "tag": "PAUSA",
        "headline": "Cuando por fuera todo se ve exitoso, pero por dentro cargas demasiado.",
        "body": "No siempre falta disciplina: a veces falta una conversación honesta.",
    },
    {
        "id": "de5539273d352cab",
        "tag": "HIJOS",
        "headline": "Cómo escuchar a un hijo adolescente sin reaccionar desde el miedo.",
        "body": "Bajar el tono un segundo puede abrir una puerta cerrada hace meses.",
    },
]


def load_config() -> dict[str, Any]:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def prepare() -> int:
    config = load_config()
    brand = config.get("brand", {})
    visual = config.get("visual", {})
    stories_dir = ROOT / "media" / "stories"
    stories_dir.mkdir(parents=True, exist_ok=True)

    used_photos: set[str] = set()
    manifest: list[dict[str, str]] = []

    for idx, item in enumerate(STORY_ITEMS, start=1):
        img, photo_id = fetch_cover_image(item["headline"], used_photo_ids=used_photos)
        if photo_id:
            used_photos.add(photo_id)

        out_path = stories_dir / f"story_{idx:02d}_{item['id']}.jpg"
        slide = Slide(
            tag=item["tag"],
            headline=item["headline"],
            body=item["body"],
            role="close",
        )
        render_story(
            slide=slide,
            brand_name=brand.get("name", "Licel"),
            handle=brand.get("handle", "@licel.coach"),
            visual_cfg=visual,
            output_path=out_path,
            bg_image=img,
            cta_label="Lee el carrusel completo en el perfil",
        )
        rel = out_path.resolve().relative_to(ROOT.resolve()).as_posix()
        manifest.append({"id": item["id"], "file": rel, "headline": item["headline"]})
        print(f"Story {idx}/6 generada: {rel}")

    manifest_path = stories_dir / "pending_stories.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def publish() -> int:
    manifest_path = ROOT / "media" / "stories" / "pending_stories.json"
    if not manifest_path.exists():
        print("No existe media/stories/pending_stories.json")
        return 1

    public_base = os.getenv("PUBLIC_MEDIA_BASE_URL", "").strip().rstrip("/")
    items: list[dict[str, str]] = json.loads(manifest_path.read_text(encoding="utf-8"))

    for idx, item in enumerate(items, start=1):
        url = f"{public_base}/{item['file'].lstrip('/')}"
        try:
            res = instagram.publish_story(image_url=url)
            print(f"[{idx}/{len(items)}] {item['id']} -> {res}")
        except Exception as exc:
            print(f"[{idx}/{len(items)}] {item['id']} -> ERROR: {exc}")
        if idx < len(items):
            time.sleep(5)

    manifest_path.unlink(missing_ok=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    return prepare() if args.prepare else publish()


if __name__ == "__main__":
    raise SystemExit(main())
