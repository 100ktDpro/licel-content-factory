"""Minimalist warm-editorial slide renderer using Pillow (JPEG 1080x1350).

Features distinct visual hierarchy for cover, body, and closing slides:
- Cover: magazine-style serif headline, generous whitespace, subtle swipe cue.
- Body: warm linen card, oversized slide numeral, clean accent bar & progress indicator.
- Close: inverted deep espresso card with ivory typography and calm signature.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

from src.model import ContentPack, Slide

SERIF_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSerif-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
    "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

SANS_BOLD_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial Bold.ttf",
]

SANS_REGULAR_CANDIDATES = [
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


def _draw_progress_bar(
    draw: ImageDraw.ImageDraw,
    left: int,
    right: int,
    y: int,
    index: int,
    total: int,
    track_color: str,
    fill_color: str,
) -> None:
    gap = 12
    seg_w = (right - left - gap * (total - 1)) // max(1, total)
    for i in range(total):
        x0 = left + i * (seg_w + gap)
        x1 = x0 + seg_w
        color = fill_color if i < index else track_color
        draw.rounded_rectangle([x0, y, x1, y + 6], radius=3, fill=color)


def _prepare_photo_background(photo: Image.Image, width: int, height: int) -> Image.Image:
    """Center-crop photo, soften saturation slightly, and apply a warm espresso gradient overlay."""
    fitted = ImageOps.fit(photo.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
    fitted = ImageEnhance.Color(fitted).enhance(0.78)
    fitted = ImageEnhance.Brightness(fitted).enhance(0.72)

    # Vertical espresso gradient overlay: breathable top, high-contrast middle/bottom.
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    r, g, b = 26, 21, 18
    for y in range(height):
        t = y / max(1, height - 1)
        if t < 0.25:
            alpha = int(120 - (t / 0.25) * 20)  # 120 -> 100 at top for crisp tag
        elif t < 0.55:
            alpha = int(100 + ((t - 0.25) / 0.30) * 95)  # 100 -> 195 behind headline
        else:
            alpha = int(195 + ((t - 0.55) / 0.45) * 40)  # 195 -> 235 at bottom/footer
        odraw.line([(0, y), (width, y)], fill=(r, g, b, alpha))

    return Image.alpha_composite(fitted.convert("RGBA"), overlay).convert("RGB")


def _render_cover(
    slide: Slide,
    total: int,
    brand_name: str,
    handle: str,
    visual_cfg: dict[str, Any],
    output_path: Path,
    bg_image: Image.Image | None = None,
) -> Path:
    width = int(visual_cfg.get("width", 1080))
    height = int(visual_cfg.get("height", 1350))
    c = visual_cfg.get("colors", {})

    pad = 58
    left = pad + 82
    right = width - pad - 82
    max_w = right - left

    if bg_image is not None:
        img = _prepare_photo_background(bg_image, width, height)
        draw = ImageDraw.Draw(img)
        text_color = "#F7F3ED"
        muted = "#DCD3CA"
        accent = c.get("close_accent", "#D4A373")
        border = "#6B6058"
        track = "#574E47"
    else:
        bg = c.get("background", "#F7F3ED")
        surface = c.get("surface", "#FFFDF9")
        text_color = c.get("text", "#231F1D")
        muted = c.get("muted", "#6E655E")
        accent = c.get("accent", "#B07D4F")
        border = c.get("border", "#E5DDD2")
        track = border
        img = Image.new("RGB", (width, height), color=bg)
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle(
            [pad, pad, width - pad, height - pad],
            radius=32,
            fill=surface,
            outline=border,
            width=2,
        )

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 24)
    font_counter = _load_font(SANS_REGULAR_CANDIDATES, 24)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 78)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 36)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 30)
    font_meta = _load_font(SANS_REGULAR_CANDIDATES, 26)

    # Top header
    top_y = pad + 82
    draw.line([(left, top_y + 15), (left + 44, top_y + 15)], fill=accent, width=4)
    draw.text((left + 60, top_y), slide.tag.upper(), font=font_tag, fill=accent)

    counter_text = f"01 / {total:02d}"
    cb = draw.textbbox((0, 0), counter_text, font=font_counter)
    draw.text((right - (cb[2] - cb[0]), top_y), counter_text, font=font_counter, fill=muted)

    # Centerpiece headline (slightly lower when photo is present so top image breathes)
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w)[:4]

    h_line_h = int(78 * 1.22)
    b_line_h = int(36 * 1.44)
    block_h = len(headline_lines) * h_line_h + (54 + len(body_lines) * b_line_h if body_lines else 0)
    area_top = top_y + 100
    area_bottom = height - pad - 200
    if bg_image is not None:
        y = max(area_top, area_bottom - block_h - 36)
    else:
        y = area_top + max(0, (area_bottom - area_top - block_h) // 2)

    for line in headline_lines:
        draw.text((left, y), line, font=font_headline, fill=text_color)
        y += h_line_h

    if body_lines:
        y += 30
        draw.line([(left, y), (left + 110, y)], fill=accent, width=4)
        y += 30
        for line in body_lines:
            draw.text((left, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Footer with swipe cue
    footer_y = height - pad - 122
    draw.line([(left, footer_y - 34), (right, footer_y - 34)], fill=border, width=2)
    draw.text((left, footer_y), brand_name, font=font_brand, fill=text_color)
    draw.text((left, footer_y + 38), handle, font=font_meta, fill=muted)

    swipe = "Desliza  →"
    sb = draw.textbbox((0, 0), swipe, font=font_tag)
    draw.text((right - (sb[2] - sb[0]), footer_y + 18), swipe, font=font_tag, fill=accent)

    _draw_progress_bar(draw, left, right, height - pad - 42, 1, total, track, accent)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="JPEG", quality=93, optimize=True)
    return output_path


def _render_body(
    slide: Slide,
    index: int,
    total: int,
    brand_name: str,
    handle: str,
    visual_cfg: dict[str, Any],
    output_path: Path,
) -> Path:
    width = int(visual_cfg.get("width", 1080))
    height = int(visual_cfg.get("height", 1350))
    c = visual_cfg.get("colors", {})

    bg = c.get("background", "#F7F3ED")
    surface = c.get("surface", "#FFFDF9")
    text_color = c.get("text", "#231F1D")
    muted = c.get("muted", "#6E655E")
    accent = c.get("accent", "#B07D4F")
    border = c.get("border", "#E5DDD2")

    img = Image.new("RGB", (width, height), color=bg)
    draw = ImageDraw.Draw(img)

    pad = 58
    draw.rounded_rectangle(
        [pad, pad, width - pad, height - pad],
        radius=32,
        fill=surface,
        outline=border,
        width=2,
    )

    left = pad + 82
    right = width - pad - 82
    max_w = right - left

    font_num = _load_font(SERIF_BOLD_CANDIDATES, 96)
    font_tag = _load_font(SANS_BOLD_CANDIDATES, 24)
    font_counter = _load_font(SANS_REGULAR_CANDIDATES, 24)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 60)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 40)
    font_footer = _load_font(SANS_REGULAR_CANDIDATES, 25)
    font_footer_bold = _load_font(SANS_BOLD_CANDIDATES, 25)

    # Top bar
    top_y = pad + 78
    draw.rounded_rectangle([left, top_y + 4, left + 10, top_y + 28], radius=5, fill=accent)
    draw.text((left + 26, top_y), slide.tag.upper(), font=font_tag, fill=accent)

    counter_text = f"{index:02d} / {total:02d}"
    cb = draw.textbbox((0, 0), counter_text, font=font_counter)
    draw.text((right - (cb[2] - cb[0]), top_y), counter_text, font=font_counter, fill=muted)

    draw.line([(left, top_y + 62), (right, top_y + 62)], fill=border, width=2)

    # Oversized chapter numeral + content
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:5]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w)[:8]

    h_line_h = int(60 * 1.24)
    b_line_h = int(40 * 1.48)
    content_h = 128 + len(headline_lines) * h_line_h + (48 + len(body_lines) * b_line_h if body_lines else 0)
    area_top = top_y + 92
    area_bottom = height - pad - 170
    y = area_top + max(0, (area_bottom - area_top - content_h) // 2)

    draw.text((left, y), f"{index:02d}", font=font_num, fill=border)
    y += 128

    for line in headline_lines:
        draw.text((left, y), line, font=font_headline, fill=text_color)
        y += h_line_h

    if body_lines:
        y += 42
        for line in body_lines:
            draw.text((left, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Footer
    footer_y = height - pad - 108
    draw.line([(left, footer_y - 30), (right, footer_y - 30)], fill=border, width=2)
    draw.text((left, footer_y), f"{brand_name}  ·  {handle}", font=font_footer_bold, fill=text_color)

    date_label = datetime.now(timezone.utc).strftime("%d %b %Y")
    db = draw.textbbox((0, 0), date_label, font=font_footer)
    draw.text((right - (db[2] - db[0]), footer_y), date_label, font=font_footer, fill=muted)

    _draw_progress_bar(draw, left, right, height - pad - 42, index, total, border, accent)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="JPEG", quality=93, optimize=True)
    return output_path


def _render_close(
    slide: Slide,
    total: int,
    brand_name: str,
    handle: str,
    visual_cfg: dict[str, Any],
    output_path: Path,
) -> Path:
    width = int(visual_cfg.get("width", 1080))
    height = int(visual_cfg.get("height", 1350))
    c = visual_cfg.get("colors", {})

    bg = c.get("close_background", "#231F1D")
    text_color = c.get("close_text", "#F7F3ED")
    muted = c.get("close_muted", "#C9BFB6")
    accent = c.get("close_accent", "#D4A373")
    border = "#3A3431"

    img = Image.new("RGB", (width, height), color=bg)
    draw = ImageDraw.Draw(img)

    pad = 64
    draw.rounded_rectangle(
        [pad, pad, width - pad, height - pad],
        radius=32,
        outline=border,
        width=2,
    )

    left = pad + 82
    right = width - pad - 82
    max_w = right - left
    center_x = width // 2

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 24)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 66)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 34)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 38)
    font_handle = _load_font(SANS_REGULAR_CANDIDATES, 28)

    # Centered tag
    tag_text = slide.tag.upper()
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    draw.text((center_x - (tb[2] - tb[0]) // 2, pad + 110), tag_text, font=font_tag, fill=accent)

    # Centered closing headline & soft CTA
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w - 40)[:4]

    h_line_h = int(66 * 1.25)
    b_line_h = int(34 * 1.45)
    block_h = len(headline_lines) * h_line_h + (86 + len(body_lines) * b_line_h if body_lines else 0)
    y = (height - block_h) // 2 - 40

    for line in headline_lines:
        lb = draw.textbbox((0, 0), line, font=font_headline)
        draw.text((center_x - (lb[2] - lb[0]) // 2, y), line, font=font_headline, fill=text_color)
        y += h_line_h

    if body_lines:
        y += 38
        draw.line([(center_x - 56, y), (center_x + 56, y)], fill=accent, width=3)
        y += 38
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=font_body)
            draw.text((center_x - (bb[2] - bb[0]) // 2, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Signature at bottom
    sig_y = height - pad - 170
    draw.line([(center_x - 120, sig_y - 34), (center_x + 120, sig_y - 34)], fill=border, width=2)
    nb = draw.textbbox((0, 0), brand_name, font=font_brand)
    draw.text((center_x - (nb[2] - nb[0]) // 2, sig_y), brand_name, font=font_brand, fill=text_color)

    hb = draw.textbbox((0, 0), handle, font=font_handle)
    draw.text((center_x - (hb[2] - hb[0]) // 2, sig_y + 52), handle, font=font_handle, fill=accent)

    _draw_progress_bar(draw, left, right, height - pad - 42, total, total, border, accent)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="JPEG", quality=93, optimize=True)
    return output_path


def cleanup_old_media(media_dir: Path, keep_last: int = 60) -> None:
    if not media_dir.exists() or keep_last <= 0:
        return
    files = sorted(
        (p for p in media_dir.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".mp4"}),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old_file in files[keep_last:]:
        try:
            old_file.unlink()
        except OSError:
            pass


def render_story(
    slide: Slide,
    brand_name: str,
    handle: str,
    visual_cfg: dict[str, Any],
    output_path: Path,
    bg_image: Image.Image | None = None,
    cta_label: str = "Lee el carrusel completo en el perfil",
) -> Path:
    """Render a vertical 9:16 (1080x1920) editorial Instagram Story with safe UI margins."""
    width = 1080
    height = 1920
    c = visual_cfg.get("colors", {})

    if bg_image is not None:
        img = _prepare_photo_background(bg_image, width, height)
        text_color = "#F7F3ED"
        muted = "#E2D9CF"
        accent = c.get("close_accent", "#D4A373")
        pill_border = "#D4A373"
        frame_border = "#6B6058"
    else:
        bg = c.get("close_background", "#231F1D")
        text_color = c.get("close_text", "#F7F3ED")
        muted = c.get("close_muted", "#C9BFB6")
        accent = c.get("close_accent", "#D4A373")
        pill_border = accent
        frame_border = "#3A3431"
        img = Image.new("RGB", (width, height), color=bg)

    draw = ImageDraw.Draw(img)
    pad = 72
    max_w = width - (pad + 54) * 2
    center_x = width // 2

    # Subtle inner frame respecting Story top/bottom safe zones
    draw.rounded_rectangle(
        [pad, 210, width - pad, height - 230],
        radius=36,
        outline=frame_border,
        width=2,
    )

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 26)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 76)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 36)
    font_cta = _load_font(SANS_BOLD_CANDIDATES, 28)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 38)
    font_handle = _load_font(SANS_REGULAR_CANDIDATES, 28)

    # Top tag inside safe zone
    tag_text = slide.tag.upper()
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tag_y = 290
    draw.text((center_x - (tb[2] - tb[0]) // 2, tag_y), tag_text, font=font_tag, fill=accent)
    draw.line([(center_x - 42, tag_y + 46), (center_x + 42, tag_y + 46)], fill=accent, width=3)

    # Centered editorial headline & warm subtitle
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w - 20)[:4]

    h_line_h = int(76 * 1.24)
    b_line_h = int(36 * 1.46)
    block_h = len(headline_lines) * h_line_h + (56 + len(body_lines) * b_line_h if body_lines else 0)
    y = 430 + max(0, (1320 - 430 - block_h) // 2)

    for line in headline_lines:
        lb = draw.textbbox((0, 0), line, font=font_headline)
        draw.text((center_x - (lb[2] - lb[0]) // 2, y), line, font=font_headline, fill=text_color)
        y += h_line_h

    if body_lines:
        y += 40
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=font_body)
            draw.text((center_x - (bb[2] - bb[0]) // 2, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Clean CTA pill above signature
    cb = draw.textbbox((0, 0), cta_label, font=font_cta)
    cta_w = (cb[2] - cb[0]) + 76
    cta_h = 74
    cta_y = height - 470
    draw.rounded_rectangle(
        [center_x - cta_w // 2, cta_y, center_x + cta_w // 2, cta_y + cta_h],
        radius=37,
        outline=pill_border,
        width=2,
    )
    draw.text(
        (center_x - (cb[2] - cb[0]) // 2, cta_y + (cta_h - (cb[3] - cb[1])) // 2 - 4),
        cta_label,
        font=font_cta,
        fill=text_color,
    )

    # Signature inside safe bottom zone
    sig_y = height - 355
    nb = draw.textbbox((0, 0), brand_name, font=font_brand)
    draw.text((center_x - (nb[2] - nb[0]) // 2, sig_y), brand_name, font=font_brand, fill=text_color)
    hb = draw.textbbox((0, 0), handle, font=font_handle)
    draw.text((center_x - (hb[2] - hb[0]) // 2, sig_y + 48), handle, font=font_handle, fill=accent)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="JPEG", quality=93, optimize=True)
    return output_path


def render_pack(
    pack: ContentPack,
    config: dict[str, Any],
    media_dir: Path,
    cover_image: Image.Image | None = None,
) -> list[Path]:
    """Render all slides of a ContentPack to JPEG files and return their paths."""
    brand = config.get("brand", {})
    visual = config.get("visual", {})
    brand_name = brand.get("name", "Licel")
    handle = brand.get("handle", "@licel.coach")
    keep_last = int(config.get("media", {}).get("keep_last_files", 60))

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    total = len(pack.slides)
    paths: list[Path] = []

    for idx, slide in enumerate(pack.slides, start=1):
        filename = f"{stamp}_{pack.topic_id}_{idx:02d}.jpg"
        out_path = media_dir / filename

        if slide.role == "cover" or idx == 1:
            _render_cover(slide, total, brand_name, handle, visual, out_path, bg_image=cover_image)
        elif slide.role == "close" or idx == total:
            _render_close(slide, total, brand_name, handle, visual, out_path)
        else:
            _render_body(slide, idx, total, brand_name, handle, visual, out_path)

        paths.append(out_path)

    cleanup_old_media(media_dir, keep_last=keep_last)
    return paths


def render_reel_overlay_png(
    slide: Slide,
    index: int,
    total: int,
    brand_name: str,
    handle: str,
    visual_cfg: dict[str, Any],
    output_path: Path,
) -> Path:
    """Render a transparent 1080x1920 RGBA editorial text overlay for cinematic moving-video Reels."""
    width, height = 1080, 1920
    c = visual_cfg.get("colors", {})
    accent_hex = c.get("close_accent", "#D4A373")
    text_color = (247, 243, 237, 255)
    muted_color = (224, 216, 207, 245)

    r_a = int(accent_hex[1:3], 16)
    g_a = int(accent_hex[3:5], 16)
    b_a = int(accent_hex[5:7], 16)
    accent_rgba = (r_a, g_a, b_a, 255)

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Subtle warm dark espresso gradient scrim so white serif text pops cleanly over any moving video.
    for y in range(height):
        # Slightly darker in the middle text zone and top/bottom safe zones
        dist_center = abs(y - height * 0.48) / (height * 0.52)
        alpha = int(170 - 45 * min(1.0, dist_center))
        if y < 220 or y > height - 340:
            alpha = max(alpha, 155)
        draw.line([(0, y), (width, y)], fill=(28, 23, 20, alpha))

    left = 108
    right = width - 108
    max_w = right - left
    center_x = width // 2

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 26)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 68 if index == 1 else 62)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 36)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 34)
    font_handle = _load_font(SANS_REGULAR_CANDIDATES, 26)

    # Top tag inside safe zone (below IG Reels header)
    tag_text = f"—  {slide.tag.upper()}  —"
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    draw.text((center_x - (tb[2] - tb[0]) // 2, 310), tag_text, font=font_tag, fill=accent_rgba)

    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w - 30)[:4]

    h_line_h = int((68 if index == 1 else 62) * 1.24)
    b_line_h = int(36 * 1.44)
    block_h = len(headline_lines) * h_line_h + (84 + len(body_lines) * b_line_h if body_lines else 0)
    y = max(430, (height - block_h) // 2 - 40)

    for line in headline_lines:
        lb = draw.textbbox((0, 0), line, font=font_headline)
        lx = center_x - (lb[2] - lb[0]) // 2
        draw.text((lx + 2, y + 3), line, font=font_headline, fill=(15, 12, 10, 140))
        draw.text((lx, y), line, font=font_headline, fill=text_color)
        y += h_line_h

    if body_lines:
        y += 34
        draw.line([(center_x - 52, y), (center_x + 52, y)], fill=accent_rgba, width=4)
        y += 38
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=font_body)
            bx = center_x - (bb[2] - bb[0]) // 2
            draw.text((bx, y), line, font=font_body, fill=muted_color)
            y += b_line_h

    # Clean progress indicator & signature above IG Reels bottom caption zone (y ~ 1520)
    sig_y = height - 410
    nb = draw.textbbox((0, 0), f"{brand_name}  ·  {handle}", font=font_brand)
    draw.text((center_x - (nb[2] - nb[0]) // 2, sig_y), f"{brand_name}  ·  {handle}", font=font_brand, fill=text_color)

    bar_y = sig_y + 68
    bar_left = 260
    bar_right = width - 260
    gap = 12
    seg_w = (bar_right - bar_left - gap * (total - 1)) // max(1, total)
    for i in range(total):
        x0 = bar_left + i * (seg_w + gap)
        x1 = x0 + seg_w
        fill = accent_rgba if i < index else (255, 255, 255, 70)
        draw.rounded_rectangle([x0, bar_y, x1, bar_y + 7], radius=4, fill=fill)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")
    return output_path
