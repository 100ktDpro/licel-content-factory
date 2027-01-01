"""Main orchestrator for the minimalist automated content factory."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from src.audio import get_background_audio
from src.images import fetch_cover_image
from src.model import ContentPack, Slide, generate_content
from src.publishers import facebook, instagram, threads, tiktok, x, youtube
from src.render import render_pack, render_reel_overlay_png, render_story
from src.research import find_next_topic, load_history, save_history
from src.video import (
    fetch_pixabay_video,
    ffmpeg_available,
    make_cinematic_reel_video,
    make_reel_video,
    make_slide_video,
    make_story_video,
)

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
        series_key=str(raw.get("series_key", "")),
        series_label=str(raw.get("series_label", "")),
        episode_number=int(raw.get("episode_number", 0) or 0),
    )


def is_slot_due(config: dict[str, Any], history_path: Path) -> tuple[bool, str]:
    """Self-healing schedule guard: ensures all 4 daily local slots get published even if GitHub delays a cron."""
    sched = config.get("schedule", {})
    offset_h = int(sched.get("timezone_offset_hours", -5))
    slots: list[str] = sorted(sched.get("slots", ["08:00", "12:00", "16:00", "20:00"]))

    tz = timezone(timedelta(hours=offset_h))
    now_local = datetime.now(timezone.utc).astimezone(tz)
    today_str = now_local.strftime("%Y-%m-%d")
    now_hhmm = now_local.strftime("%H:%M")

    due_slots = [s for s in slots if s <= now_hhmm]
    if not due_slots:
        return False, f"Hora local {now_hhmm} (UTC{offset_h:+d}): primer turno es {slots[0]}."

    history = load_history(history_path)
    published_today = 0
    for entry in history.get("published", []):
        raw_ts = str(entry.get("published_at", "")).replace("Z", "+00:00")
        if not raw_ts:
            continue
        try:
            dt_local = datetime.fromisoformat(raw_ts).astimezone(tz)
            if dt_local.strftime("%Y-%m-%d") == today_str:
                published_today += 1
        except ValueError:
            continue

    if published_today < len(due_slots):
        next_slot = due_slots[published_today]
        return True, f"Turno pendiente {next_slot} (hora local {now_hhmm}, publicados hoy: {published_today}/{len(due_slots)})."

    return False, f"Al día (hora local {now_hhmm}, publicados hoy: {published_today}/{len(due_slots)})."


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
    published_so_far = len(history_for_photos.get("published", []))
    used_photo_ids = {
        str(entry["photo_id"])
        for entry in history_for_photos.get("published", [])
        if entry.get("photo_id") is not None
    }
    cover_image, photo_id = fetch_cover_image(pack.topic_title, used_photo_ids=used_photo_ids)

    # Pattern interrupt: alternate dark photo cover <-> clean editorial cream cover on the grid.
    alternate_covers = bool(config.get("visual", {}).get("alternate_cover_styles", True))
    use_cream_cover = alternate_covers and (published_so_far % 2 == 1)
    cover_style = "editorial_cream" if use_cream_cover else ("photo_dark" if cover_image is not None else "editorial_cream")
    print(f"    Estilo de portada: {cover_style}")

    rendered_paths = render_pack(
        pack,
        config,
        media_dir,
        cover_image=None if use_cream_cover else cover_image,
    )
    rel_files = [p.resolve().relative_to(ROOT.resolve()).as_posix() for p in rendered_paths]
    for p in rel_files:
        print(f"    Generado: {p}")

    story_rel_file: str | None = None
    story_video_rel_file: str | None = None
    reel_video_rel_file: str | None = None
    video_carousel_rel_files: list[str] = []
    video_id: str | None = None
    ig_cfg = config.get("platforms", {}).get("instagram", {})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    assets_music_dir = ROOT / "assets" / "music"

    if ig_cfg.get("publish_story", False) and pack.slides:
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

    # Build swipeable video carousel, Story video & strategic peak-hour Reels (13:00 & 20:00 local)
    sched_cfg = config.get("schedule", {})
    offset_h = int(sched_cfg.get("timezone_offset_hours", -5))
    tz_local = timezone(timedelta(hours=offset_h))
    now_local = datetime.now(timezone.utc).astimezone(tz_local)
    today_local_str = now_local.strftime("%Y-%m-%d")
    now_hhmm = now_local.strftime("%H:%M")

    reels_today = 0
    for entry in history_for_photos.get("published", []):
        raw_ts = str(entry.get("published_at", "")).replace("Z", "+00:00")
        if not raw_ts:
            continue
        try:
            dt_loc = datetime.fromisoformat(raw_ts).astimezone(tz_local)
        except ValueError:
            continue
        if dt_loc.strftime("%Y-%m-%d") == today_local_str and any(
            r.get("platform") == "instagram_reel" and r.get("status") == "published"
            for r in entry.get("results", [])
        ):
            reels_today += 1

    want_video_carousel = ig_cfg.get("mode") == "video_carousel" and len(rendered_paths) >= 2
    want_story_video = bool(ig_cfg.get("story_video", False) and story_rel_file)
    reel_max = int(ig_cfg.get("reel_max_per_day", 2))
    reel_slots: list[str] = sorted(ig_cfg.get("reel_slots", []))
    if reel_slots:
        due_reel_slots = [s for s in reel_slots if s <= now_hhmm]
        reel_slot_open = reels_today < len(due_reel_slots)
    else:
        reel_slot_open = True

    want_reel = bool(
        ig_cfg.get("publish_reel", False)
        and len(rendered_paths) >= 2
        and reels_today < reel_max
        and reel_slot_open
    )

    audio_id: str | None = None
    if (want_video_carousel or want_story_video or want_reel) and ffmpeg_available():
        temp_audio: Path | None = None
        try:
            audio_rotation_idx = len(history_for_photos.get("published", []))
            used_audio_ids = {
                str(entry["audio_id"])
                for entry in history_for_photos.get("published", [])
                if entry.get("audio_id") is not None
            }
            audio_path, audio_id, is_temp = get_background_audio(
                assets_music_dir,
                media_dir,
                duration_s=32.0,
                rotation_index=audio_rotation_idx,
                used_audio_ids=used_audio_ids,
            )
            if is_temp:
                temp_audio = audio_path

            if want_video_carousel:
                for idx, slide_jpg in enumerate(rendered_paths, start=1):
                    out_mp4 = media_dir / f"{stamp}_{pack.topic_id}_{idx:02d}.mp4"
                    offset_s = (idx - 1) * 5.0
                    make_slide_video(slide_jpg, audio_path, out_mp4, duration_s=6.0, audio_offset_s=offset_s)
                    rel = out_mp4.resolve().relative_to(ROOT.resolve()).as_posix()
                    video_carousel_rel_files.append(rel)
                print(f"    Carrusel de videos con música: {len(video_carousel_rel_files)} clips MP4")

            if want_story_video and story_rel_file:
                story_mp4 = media_dir / f"{stamp}_{pack.topic_id}_story.mp4"
                make_story_video(ROOT / story_rel_file, audio_path, story_mp4, duration_s=10.0)
                story_video_rel_file = story_mp4.resolve().relative_to(ROOT.resolve()).as_posix()
                print(f"    Story video con música: {story_video_rel_file}")

            if want_reel:
                reel_mp4 = media_dir / f"{stamp}_{pack.topic_id}_reel.mp4"
                used_video_ids = {
                    str(entry["video_id"])
                    for entry in history_for_photos.get("published", [])
                    if entry.get("video_id") is not None
                }
                bg_video_path, fetched_vid_id = fetch_pixabay_video(
                    pack.topic_title,
                    output_dir=media_dir,
                    used_video_ids=used_video_ids,
                )
                temp_overlays: list[Path] = []
                try:
                    if bg_video_path is not None and pack.slides:
                        brand = config.get("brand", {})
                        for s_idx, slide in enumerate(pack.slides, start=1):
                            ov_path = media_dir / f"_temp_ov_{stamp}_{s_idx:02d}.png"
                            render_reel_overlay_png(
                                slide=slide,
                                index=s_idx,
                                total=len(pack.slides),
                                brand_name=brand.get("name", "Licel"),
                                handle=brand.get("handle", "@licel.coach"),
                                visual_cfg=config.get("visual", {}),
                                output_path=ov_path,
                            )
                            temp_overlays.append(ov_path)
                        make_cinematic_reel_video(
                            overlay_pngs=temp_overlays,
                            bg_video_mp4=bg_video_path,
                            audio_path=audio_path,
                            output_mp4=reel_mp4,
                            seconds_per_slide=3.5,
                        )
                        video_id = fetched_vid_id
                        reel_video_rel_file = reel_mp4.resolve().relative_to(ROOT.resolve()).as_posix()
                        print(f"    Reel cinematográfico con video real + música: {reel_video_rel_file}")
                    else:
                        make_reel_video(rendered_paths, audio_path, reel_mp4, seconds_per_slide=3.2)
                        reel_video_rel_file = reel_mp4.resolve().relative_to(ROOT.resolve()).as_posix()
                        print(f"    Reel video con música: {reel_video_rel_file}")
                except Exception as reel_exc:
                    print(f"[video] Aviso Reel cinematográfico ({reel_exc}); usando respaldo de tarjetas.")
                    make_reel_video(rendered_paths, audio_path, reel_mp4, seconds_per_slide=3.2)
                    reel_video_rel_file = reel_mp4.resolve().relative_to(ROOT.resolve()).as_posix()
                    print(f"    Reel video con música (respaldo): {reel_video_rel_file}")
                finally:
                    for ov in temp_overlays:
                        ov.unlink(missing_ok=True)
                    if bg_video_path is not None and bg_video_path.exists():
                        bg_video_path.unlink(missing_ok=True)
        except Exception as exc:
            print(f"[video] Aviso: fallo generando video con música ({exc}); se continúa con imágenes.")
        finally:
            if temp_audio and temp_audio.exists():
                temp_audio.unlink(missing_ok=True)
    elif want_video_carousel or want_story_video or want_reel:
        print("[video] Aviso: ffmpeg no disponible; se publicará en modo imagen.")

    product_url_cfg = str(config.get("content", {}).get("product_url", "")).strip()
    is_product_post = bool(product_url_cfg) and (published_so_far % 5 == 4)

    pending = {
        "topic_id": pack.topic_id,
        "topic_title": pack.topic_title,
        "framework": pack.framework,
        "series_key": pack.series_key,
        "episode_number": pack.episode_number,
        "avatar_segment": getattr(pack, "avatar_segment", "familia"),
        "quality_score": getattr(pack, "quality_score", 0.0),
        "judge_summary": getattr(pack, "judge_summary", None),
        "is_product_post": is_product_post,
        "cover_style": cover_style,
        "photo_id": photo_id,
        "audio_id": audio_id,
        "video_id": video_id,
        "source": pack.source_name,
        "source_url": pack.source_url,
        "files": rel_files,
        "video_carousel_files": video_carousel_rel_files,
        "story_file": story_rel_file,
        "story_video_file": story_video_rel_file,
        "reel_video_file": reel_video_rel_file,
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
        ig_mode = platforms_cfg.get("instagram", {}).get("mode", "carousel")
        vc_files = pending.get("video_carousel_files", [])
        if ig_mode == "video_carousel" and vc_files:
            vc_urls = build_public_urls(vc_files, public_base)
            try:
                res = instagram.publish_video_carousel(
                    video_urls=vc_urls,
                    caption=pending.get("instagram_caption", ""),
                )
                results.append(res)
            except Exception as exc:
                results.append({"platform": "instagram_video_carousel", "status": "error", "error": str(exc)})
                # Graceful fallback to standard photo carousel so the slot is never lost
                try:
                    res = instagram.publish(
                        image_urls=image_urls,
                        caption=pending.get("instagram_caption", ""),
                        mode="carousel",
                    )
                    results.append(res)
                except Exception as exc2:
                    results.append({"platform": "instagram", "status": "error", "error": str(exc2)})
        else:
            try:
                res = instagram.publish(
                    image_urls=image_urls,
                    caption=pending.get("instagram_caption", ""),
                    mode=ig_mode if ig_mode != "video_carousel" else "carousel",
                )
                results.append(res)
            except Exception as exc:
                results.append({"platform": "instagram", "status": "error", "error": str(exc)})

        story_video_file = pending.get("story_video_file")
        story_file = pending.get("story_file")
        if platforms_cfg.get("instagram", {}).get("publish_story", False):
            if story_video_file:
                sv_urls = build_public_urls([story_video_file], public_base)
                if sv_urls:
                    try:
                        sres = instagram.publish_story_video(video_url=sv_urls[0])
                        results.append(sres)
                    except Exception as exc:
                        results.append({"platform": "instagram_story_video", "status": "error", "error": str(exc)})
            elif story_file:
                story_urls = build_public_urls([story_file], public_base)
                if story_urls:
                    try:
                        sres = instagram.publish_story(image_url=story_urls[0])
                        results.append(sres)
                    except Exception as exc:
                        results.append({"platform": "instagram_story", "status": "error", "error": str(exc)})

        reel_video_file = pending.get("reel_video_file")
        if platforms_cfg.get("instagram", {}).get("publish_reel", False) and reel_video_file:
            reel_urls = build_public_urls([reel_video_file], public_base)
            if reel_urls:
                try:
                    rres = instagram.publish_reel(
                        video_url=reel_urls[0],
                        caption=pending.get("instagram_caption", ""),
                    )
                    results.append(rres)
                except Exception as exc:
                    results.append({"platform": "instagram_reel", "status": "error", "error": str(exc)})

    free_guide_url = str(config.get("content", {}).get("free_guide_url", "")).strip()
    product_url = str(config.get("content", {}).get("product_url", "")).strip()
    is_product_post = bool(pending.get("is_product_post", False)) and bool(product_url)

    def _with_src(url: str, src: str) -> str:
        if not url:
            return ""
        sep = "&" if "?" in url else "?"
        return f"{url}{sep}src={src}"

    if should_run("facebook"):
        fb_page_name = platforms_cfg.get("facebook", {}).get("page_name", "Licel Terreros")
        fb_caption = pending.get("instagram_caption", "")
        if is_product_post:
            fb_prod = _with_src(product_url, "fb")
            if product_url not in fb_caption:
                fb_caption = (
                    f"{fb_caption}\n\n"
                    f"App Interactiva «Qué Decir Cuando Todo Se Pone Difícil» ($19 USD lanzamiento):\n{fb_prod}"
                )
        elif free_guide_url and free_guide_url not in fb_caption:
            fb_guide = _with_src(free_guide_url, "fb")
            fb_caption = f"{fb_caption}\n\nGuía gratuita «20 cambios de frase para tu casa y tu negocio»:\n{fb_guide}"
        try:
            res = facebook.publish(
                image_urls=image_urls,
                caption=fb_caption,
                page_name_hint=fb_page_name,
            )
            results.append(res)
        except Exception as exc:
            results.append({"platform": "facebook", "status": "error", "error": str(exc)})

        fb_story_file = pending.get("story_file")
        if platforms_cfg.get("facebook", {}).get("publish_story", True) and fb_story_file:
            fb_story_urls = build_public_urls([fb_story_file], public_base)
            if fb_story_urls:
                try:
                    fb_sres = facebook.publish_story(image_url=fb_story_urls[0], page_name_hint=fb_page_name)
                    results.append(fb_sres)
                except Exception as exc:
                    results.append({"platform": "facebook_story", "status": "error", "error": str(exc)})

    if should_run("threads"):
        th_text = pending.get("threads_text", "").strip()
        if is_product_post:
            th_prod = _with_src(product_url, "threads")
            if product_url not in th_text:
                suffix = f"\n\nApp 7 días «Qué Decir Cuando Todo Se Pone Difícil» ($19):\n{th_prod}"
                max_base = 500 - len(suffix)
                if max_base > 60:
                    base = th_text[:max_base].rsplit(" ", 1)[0].rstrip(".,;:") if len(th_text) > max_base else th_text
                    th_text = f"{base}{suffix}"
        elif free_guide_url and free_guide_url not in th_text:
            th_guide = _with_src(free_guide_url, "threads")
            suffix = f"\n\nGuía gratis Paz en Casa:\n{th_guide}"
            max_base = 500 - len(suffix)
            if max_base > 60:
                base = th_text[:max_base].rsplit(" ", 1)[0].rstrip(".,;:") if len(th_text) > max_base else th_text
                th_text = f"{base}{suffix}"
        try:
            res = threads.publish(
                text=th_text,
                image_urls=image_urls,
                attach_image=bool(platforms_cfg.get("threads", {}).get("attach_image", True)),
            )
            results.append(res)
        except Exception as exc:
            results.append({"platform": "threads", "status": "error", "error": str(exc)})

    if should_run("youtube"):
        reel_rel = pending.get("reel_video_file")
        if reel_rel:
            yt_privacy = str(platforms_cfg.get("youtube", {}).get("privacy_status", "public"))
            yt_prod = _with_src(product_url, "yt") if product_url else "https://licel.pages.dev/?src=yt"
            yt_guide = _with_src(free_guide_url, "yt") if free_guide_url else "https://licel.pages.dev/guia-paz-en-casa?src=yt"
            yt_desc = (
                f"{pending.get('instagram_caption', '').strip()}\n\n"
                f"📱 App Interactiva 7 Días «Qué Decir Cuando Todo Se Pone Difícil» ($19 USD):\n{yt_prod}\n\n"
                f"🎁 Guía Gratuita (20 cambios de frase para tu casa y tu negocio):\n{yt_guide}\n\n"
                f"💬 Sesiones 1 a 1 con Licel:\nhttps://wa.me/519777708564\n\n"
                f"#Shorts #PazEnCasa #LicelCoach #CoachingOntologico #PNL"
            )
            try:
                res = youtube.publish_short(
                    video_path=ROOT / reel_rel,
                    title=str(pending.get("topic_title", "Paz en Casa · Licel Coach")),
                    description=yt_desc,
                    privacy_status=yt_privacy,
                )
                results.append(res)
            except Exception as exc:
                results.append({"platform": "youtube_shorts", "status": "error", "error": str(exc)})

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
                "framework": pending.get("framework"),
                "series_key": pending.get("series_key"),
                "episode_number": pending.get("episode_number"),
                "avatar_segment": pending.get("avatar_segment", "familia"),
                "quality_score": pending.get("quality_score", 0.0),
                "judge_summary": pending.get("judge_summary"),
                "cover_style": pending.get("cover_style"),
                "photo_id": pending.get("photo_id"),
                "audio_id": pending.get("audio_id"),
                "video_id": pending.get("video_id"),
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
        choices=["instagram", "facebook", "threads", "x", "tiktok"],
        default=None,
        help="Publicar solo en una plataforma específica",
    )
    parser.add_argument(
        "--respect-schedule",
        action="store_true",
        help="Solo prepara/publica si hay un turno local pendiente en config.json",
    )
    args = parser.parse_args()

    config = load_config(ROOT / "config.json")
    media_dir = ROOT / config.get("media", {}).get("output_dir", "media")

    if args.respect_schedule and not args.publish_pending:
        due, msg = is_slot_due(config, ROOT / "history.json")
        print(f"[schedule] {msg}")
        if not due:
            pending_path = media_dir / "pending_pack.json"
            if pending_path.exists():
                pending_path.unlink()
            return 0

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
