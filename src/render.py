"""Minimalist editorial slide renderer using Pillow (JPEG 1080x1350)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from src.model import ContentPack, Slide

BOLD_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial Bold.ttf",
]

REGULAR_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial.ttf",
]


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _render_single_slide(
    slide: Slide,
    index: int,
    total: int,
    brand_name: str,
    handle: str,
    source_name: str,
    visual_cfg: dict[str, Any],
    output_path: Path,
) -> Path:
    width = int(visual_cfg.get("width", 1080))
    height = int(visual_cfg.get("height", 1350))
    colors = visual_cfg.get("colors", {})

    bg = colors.get("background", "#0E0F11")
    surface = colors.get("surface", "#16181D")
    text_color = colors.get("text", "#F5F5F7")
    muted = colors.get("muted", "#9CA3AF")
    accent = colors.get("accent", "#E8FF59")
    border = colors.get("border", "#262930")

    img = Image.new("RGB", (width, height), color=bg)
    draw = ImageDraw.Draw(img)

    outer_pad = 64
    draw.rounded_rectangle(
        [outer_pad, outer_pad, width - outer_pad, height - outer_pad],
        radius=36,
        fill=surface,
        outline=border,
        width=2,
    )

    inner_left = outer_pad + 72
    inner_right = width - outer_pad - 72
    max_text_width = inner_right - inner_left

    font_tag = _load_font(BOLD_FONT_CANDIDATES, 28)
    font_counter = _load_font(REGULAR_FONT_CANDIDATES, 28)
    font_headline = _load_font(BOLD_FONT_CANDIDATES, 76 if index == 1 else 66)
    font_body = _load_font(REGULAR_FONT_CANDIDATES, 38)
    font_footer = _load_font(REGULAR_FONT_CANDIDATES, 26)
    font_footer_bold = _load_font(BOLD_FONT_CANDIDATES, 26)

    # Top bar: accent pill + tag on left, index counter on right
    top_y = outer_pad + 76
    draw.rounded_rectangle([inner_left, top_y + 8, inner_left + 12, top_y + 36], radius=6, fill=accent)
    draw.text((inner_left + 28, top_y), slide.tag.upper(), font=font_tag, fill=accent)

    counter_text = f"{index:02d} / {total:02d}"
    cbbox = draw.textbbox((0, 0), counter_text, font=font_counter)
    draw.text((inner_right - (cbbox[2] - cbbox[0]), top_y), counter_text, font=font_counter, fill=muted)

    # Subtle divider under header
    draw.line([(inner_left, top_y + 72), (inner_right, top_y + 72)], fill=border, width=2)

    # Center block: headline + body
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_text_width)[:5]
    body_lines = _wrap_text(draw, slide.body, font_body, max_text_width)[:7]

    headline_line_h = int((76 if index == 1 else 66) * 1.18)
    body_line_h = int(38 * 1.42)

    content_h = len(headline_lines) * headline_line_h + (44 if body_lines else 0) + len(body_lines) * body_line_h
    center_top = top_y + 110
    center_bottom = height - outer_pad - 160
    start_y = center_top + max(0, (center_bottom - center_top - content_h) // 2)

    y = start_y
    for line in headline_lines:
        draw.text((inner_left, y), line, font=font_headline, fill=text_color)
        y += headline_line_h

    if body_lines:
        y += 44
        draw.rounded_rectangle([inner_left, y - 22, inner_left + 88, y - 16], radius=3, fill=accent)
        for line in body_lines:
            draw.text((inner_left, y), line, font=font_body, fill=muted)
            y += body_line_h

    # Footer
    footer_y = height - outer_pad - 108
    draw.line([(inner_left, footer_y - 30), (inner_right, footer_y - 30)], fill=border, width=2)
    draw.text((inner_left, footer_y), f"{brand_name}  ·  {handle}", font=font_footer_bold, fill=text_color)

    date_label = datetime.now(timezone.utc).strftime("%d %b %Y")
    right_label = f"{date_label}" if index == 1 else (source_name[:28] if source_name else date_label)
    rbbox = draw.textbbox((0, 0), right_label, font=font_footer)
    draw.text((inner_right - (rbbox[2] - rbbox[0]), footer_y), right_label, font=font_footer, fill=muted)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="JPEG", quality=92, optimize=True)
    return output_path


def cleanup_old_media(media_dir: Path, keep_last: int = 40) -> None:
    if not media_dir.exists() or keep_last <= 0:
        return
    files = sorted(
        (p for p in media_dir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old_file in files[keep_last:]:
        try:
            old_file.unlink()
        except OSError:
            pass


def render_pack(pack: ContentPack, config: dict[str, Any], media_dir: Path) -> list[Path]:
    """Render all slides of a ContentPack to JPEG files and return their paths."""
    brand = config.get("brand", {})
    visual = config.get("visual", {})
    brand_name = brand.get("name", "Minimal Studio")
    handle = brand.get("handle", "@tuusuario")
    keep_last = int(config.get("media", {}).get("keep_last_files", 40))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    total = len(pack.slides)
    paths: list[Path] = []

    for idx, slide in enumerate(pack.slides, start=1):
        filename = f"{stamp}_{pack.topic_id}_{idx:02d}.jpg"
        out_path = media_dir / filename
        _render_single_slide(
            slide=slide,
            index=idx,
            total=total,
            brand_name=brand_name,
            handle=handle,
            source_name=pack.source_name,
            visual_cfg=visual,
            output_path=out_path,
        )
        paths.append(out_path)

    cleanup_old_media(media_dir, keep_last=keep_last)
    return paths
