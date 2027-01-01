"""Liquid Glass Warm-Editorial Renderer using Pillow (JPEG 1080x1350, Stories 1080x1920, Reel Overlays PNG).

Matches the exact visual DNA of Licel's landing page (https://licel.pages.dev):
- Deep espresso ambient gradient (#14100E -> #2A2018) with warm amber radial glow (#D49E6A).
- Warm sand/cream ambient canvas (#E7D5C1 -> #F4E9DC) for body slides.
- True Liquid Glass cards (real GaussianBlur behind translucent panels + crisp specular top highlight).
- Golden gradient CTA pills (#E0AE7B -> #C08B55) and frosted dark glass pills.
- Licel's circular gold-ringed portrait in headers/signatures for instant brand recognition.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from src.model import ContentPack, Slide

ROOT = Path(__file__).resolve().parent.parent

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

AVATAR_CANDIDATES = [
    ROOT / "resources" / "img" / "licel-estudio.jpg",
    ROOT / "resources" / "img" / "licel.jpg",
]


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _hex_to_rgb(hex_color: str, fallback: tuple[int, int, int] = (212, 158, 106)) -> tuple[int, int, int]:
    h = (hex_color or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            pass
    return fallback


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


def _create_ambient_canvas(width: int, height: int, mode: str = "dark") -> Image.Image:
    """Create a rich ambient gradient canvas matching Licel's landing page (fast downsampled glow)."""
    sw, sh = max(1, width // 6), max(1, height // 6)
    base = Image.new("RGBA", (sw, sh))
    draw = ImageDraw.Draw(base)

    if mode == "dark":
        # Espresso vertical gradient (#16110E -> #231A14 -> #120E0C)
        for y in range(sh):
            t = y / max(1, sh - 1)
            if t < 0.5:
                k = t / 0.5
                r = int(22 + (36 - 22) * k)
                g = int(17 + (27 - 17) * k)
                b = int(14 + (20 - 14) * k)
            else:
                k = (t - 0.5) / 0.5
                r = int(36 + (18 - 36) * k)
                g = int(27 + (14 - 27) * k)
                b = int(20 + (12 - 20) * k)
            draw.line([(0, y), (sw, y)], fill=(r, g, b, 255))

        # Warm amber radial glow (top-right, like landing hero) + subtle terracotta glow (bottom-left)
        glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        gdraw.ellipse([int(sw * 0.35), int(-sh * 0.15), int(sw * 1.25), int(sh * 0.58)], fill=(198, 138, 82, 115))
        gdraw.ellipse([int(-sw * 0.28), int(sh * 0.58), int(sw * 0.52), int(sh * 1.15)], fill=(142, 91, 45, 72))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(18, sw // 4)))
        comp = Image.alpha_composite(base, glow)
    else:
        # Warm sand/cream gradient (#E5D1BC -> #EFE0CF -> #DFC8B0) matching landing body
        for y in range(sh):
            t = y / max(1, sh - 1)
            r = int(231 + (222 - 231) * t)
            g = int(212 + (199 - 212) * t)
            b = int(191 + (175 - 191) * t)
            draw.line([(0, y), (sw, y)], fill=(r, g, b, 255))

        glow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(glow)
        gdraw.ellipse([int(sw * 0.45), int(-sh * 0.12), int(sw * 1.20), int(sh * 0.52)], fill=(255, 248, 238, 185))
        gdraw.ellipse([int(-sw * 0.20), int(sh * 0.62), int(sw * 0.60), int(sh * 1.12)], fill=(212, 158, 106, 125))
        gdraw.ellipse([int(sw * 0.58), int(sh * 0.70), int(sw * 1.15), int(sh * 1.15)], fill=(176, 125, 79, 85))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=max(18, sw // 4)))
        comp = Image.alpha_composite(base, glow)

    return comp.resize((width, height), Image.Resampling.BICUBIC)


def _draw_liquid_glass_card(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    radius: int = 36,
    mode: str = "light",
    blur_radius: int = 24,
) -> Image.Image:
    """Composite a true frosted Liquid Glass card with soft drop shadow and bright top specular edge."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    out = canvas.convert("RGBA")

    # 1. Soft drop shadow beneath card
    shadow_pad = 36
    shadow_layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow_layer)
    shadow_alpha = 52 if mode == "light" else 110
    sdraw.rounded_rectangle([x0, y0 + 14, x1, y1 + 14], radius=radius, fill=(20, 14, 10, shadow_alpha))
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=22))
    out = Image.alpha_composite(out, shadow_layer)

    # 2. Frosted blurred backdrop cropped from canvas
    crop = out.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(radius=blur_radius))
    if mode == "light":
        crop = ImageEnhance.Brightness(crop).enhance(1.06)
        tint_fill = (255, 252, 248, 178)
        border_col = (255, 255, 255, 215)
        top_spec = (255, 255, 255, 245)
    else:
        tint_fill = (30, 24, 20, 138)
        border_col = (255, 255, 255, 62)
        top_spec = (255, 245, 232, 125)

    tint = Image.new("RGBA", (w, h), tint_fill)
    frosted = Image.alpha_composite(crop, tint)

    # Subtle internal vertical sheen (top lighter, bottom slightly deeper)
    sheen = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shdraw = ImageDraw.Draw(sheen)
    sheen_h = max(1, int(h * 0.32))
    for sy in range(sheen_h):
        a = int((28 if mode == "light" else 22) * (1 - sy / sheen_h))
        shdraw.line([(0, sy), (w, sy)], fill=(255, 255, 255, a))
    frosted = Image.alpha_composite(frosted, sheen)

    # Rounded mask
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    out.paste(frosted, (x0, y0), mask)

    # 3. Crisp glass outline + bright specular top highlight
    b_layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(b_layer)
    bdraw.rounded_rectangle([x0, y0, x1, y1], radius=radius, outline=border_col, width=2)
    bdraw.line([(x0 + radius, y0 + 1), (x1 - radius, y0 + 1)], fill=top_spec, width=2)
    out = Image.alpha_composite(out, b_layer)
    return out


def _draw_gold_pill(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.ImageFont,
    text_color: tuple[int, int, int, int] = (24, 20, 18, 255),
) -> Image.Image:
    """Draw the signature golden gradient CTA pill from Licel's landing page."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    r = h // 2
    out = canvas.convert("RGBA")

    # Warm gold glow shadow
    glow = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([x0, y0 + 8, x1, y1 + 8], radius=r, fill=(212, 158, 106, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=16))
    out = Image.alpha_composite(out, glow)

    # Vertical gold gradient (#E2B382 -> #C08B55)
    grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(grad)
    for y in range(h):
        k = y / max(1, h - 1)
        cr = int(226 + (192 - 226) * k)
        cg = int(179 + (139 - 179) * k)
        cb = int(130 + (85 - 130) * k)
        gdraw.line([(0, y), (w, y)], fill=(cr, cg, cb, 255))

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
    out.paste(grad, (x0, y0), mask)

    draw = ImageDraw.Draw(out)
    draw.line([(x0 + r, y0 + 2), (x1 - r, y0 + 2)], fill=(255, 244, 228, 160), width=2)
    tb = draw.textbbox((0, 0), text, font=font)
    tx = x0 + (w - (tb[2] - tb[0])) // 2
    ty = y0 + (h - (tb[3] - tb[1])) // 2 - tb[1]
    draw.text((tx, ty), text, font=font, fill=text_color)
    return out


def _draw_frosted_pill(
    canvas: Image.Image,
    box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.ImageFont,
    dark_bg: bool = True,
) -> Image.Image:
    """Draw a sleek translucent glass tag pill (like the checkmark pills in Licel's landing hero)."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    r = h // 2
    out = canvas.convert("RGBA")

    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ldraw = ImageDraw.Draw(layer)
    if dark_bg:
        fill = (255, 255, 255, 28)
        outline = (255, 255, 255, 68)
        tcol = (242, 234, 225, 255)
    else:
        fill = (255, 253, 249, 175)
        outline = (142, 91, 45, 75)
        tcol = (142, 91, 45, 255)

    ldraw.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=fill, outline=outline, width=2)
    out = Image.alpha_composite(out, layer)

    draw = ImageDraw.Draw(out)
    tb = draw.textbbox((0, 0), text, font=font)
    tx = x0 + (w - (tb[2] - tb[0])) // 2
    ty = y0 + (h - (tb[3] - tb[1])) // 2 - tb[1]
    draw.text((tx, ty), text, font=font, fill=tcol)
    return out


def _paste_avatar(
    canvas: Image.Image,
    x: int,
    y: int,
    size: int = 58,
    ring_color: tuple[int, int, int, int] = (212, 158, 106, 255),
) -> Image.Image:
    """Paste Licel's circular avatar with a subtle golden ring if the local photo exists."""
    avatar_path = next((p for p in AVATAR_CANDIDATES if p.exists()), None)
    if not avatar_path:
        return canvas
    try:
        av = ImageOps.fit(Image.open(avatar_path).convert("RGBA"), (size, size), method=Image.Resampling.LANCZOS)
    except Exception:
        return canvas

    out = canvas.convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    out.paste(av, (x, y), mask)

    ring = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([x - 2, y - 2, x + size + 1, y + size + 1], outline=ring_color, width=3)
    return Image.alpha_composite(out, ring)


def _draw_progress_bar(
    draw: ImageDraw.ImageDraw,
    left: int,
    right: int,
    y: int,
    index: int,
    total: int,
    track_color: tuple[int, int, int, int],
    fill_color: tuple[int, int, int, int],
) -> None:
    gap = 12
    seg_w = (right - left - gap * (total - 1)) // max(1, total)
    for i in range(total):
        x0 = left + i * (seg_w + gap)
        x1 = x0 + seg_w
        color = fill_color if i < index else track_color
        draw.rounded_rectangle([x0, y, x1, y + 6], radius=3, fill=color)


def _prepare_photo_background(photo: Image.Image, width: int, height: int) -> Image.Image:
    """Center-crop photo, soften saturation slightly, and apply a rich warm espresso + amber gradient."""
    fitted = ImageOps.fit(photo.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
    fitted = ImageEnhance.Color(fitted).enhance(0.80)
    fitted = ImageEnhance.Brightness(fitted).enhance(0.76)

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    r, g, b = 22, 17, 14
    for y in range(height):
        t = y / max(1, height - 1)
        if t < 0.28:
            alpha = int(125 - (t / 0.28) * 25)
        elif t < 0.56:
            alpha = int(100 + ((t - 0.28) / 0.28) * 100)
        else:
            alpha = int(200 + ((t - 0.56) / 0.44) * 38)
        odraw.line([(0, y), (width, y)], fill=(r, g, b, alpha))

    return Image.alpha_composite(fitted.convert("RGBA"), overlay)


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

    gold_rgb = _hex_to_rgb(c.get("close_accent", "#D49E6A"))
    gold_rgba = (*gold_rgb, 255)
    ivory = (255, 253, 249, 255)
    muted = (226, 217, 208, 255)
    track = (255, 255, 255, 52)
    divider = (255, 255, 255, 38)

    if bg_image is not None:
        img = _prepare_photo_background(bg_image, width, height)
    else:
        img = _create_ambient_canvas(width, height, mode="dark")

    # Frosted dark glass header bar (matching landing topbar)
    pad = 64
    left = pad + 26
    right = width - pad - 26
    max_w = right - left

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 22)
    font_counter = _load_font(SANS_BOLD_CANDIDATES, 22)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 76)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 35)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 30)
    font_meta = _load_font(SANS_REGULAR_CANDIDATES, 24)

    # Top brand row with Licel avatar + counter pill
    img = _paste_avatar(img, left, pad + 6, size=56, ring_color=gold_rgba)
    draw = ImageDraw.Draw(img)
    draw.text((left + 72, pad + 18), f"{brand_name}  ·  {handle}", font=font_brand, fill=ivory)

    counter_text = f"01 / {total:02d}"
    cb = draw.textbbox((0, 0), counter_text, font=font_counter)
    cw = (cb[2] - cb[0]) + 40
    img = _draw_frosted_pill(img, (right - cw, pad + 12, right, pad + 56), counter_text, font_counter, dark_bg=True)

    # Measure headline & body to position an editorial Liquid Glass panel cleanly
    draw = ImageDraw.Draw(img)
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w - 64)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w - 64)[:4]

    h_line_h = int(76 * 1.18)
    b_line_h = int(35 * 1.44)
    inner_h = 60 + len(headline_lines) * h_line_h + (44 + len(body_lines) * b_line_h if body_lines else 0) + 56

    card_bottom = height - pad - 148
    if bg_image is not None:
        card_top = max(pad + 150, card_bottom - inner_h)
    else:
        avail_top = pad + 140
        card_top = avail_top + max(0, (card_bottom - avail_top - inner_h) // 2)
        card_bottom = card_top + inner_h

    # True Liquid Glass dark card over photo or espresso-amber ambient canvas
    img = _draw_liquid_glass_card(img, (pad, card_top, width - pad, card_bottom), radius=38, mode="dark", blur_radius=24)

    draw = ImageDraw.Draw(img)
    cx = pad + 48
    y = card_top + 44

    # Gold eyebrow tag (matching "APP INTERACTIVA · CASA Y NEGOCIO" on landing)
    draw.text((cx, y), slide.tag.upper(), font=font_tag, fill=gold_rgba)
    y += 46

    for line in headline_lines:
        draw.text((cx, y), line, font=font_headline, fill=ivory)
        y += h_line_h

    if body_lines:
        y += 22
        draw.line([(cx, y), (cx + 96, y)], fill=gold_rgba, width=4)
        y += 24
        for line in body_lines:
            draw.text((cx, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Bottom swipe pill (golden gradient, matching landing CTA button!)
    swipe = "Desliza  →"
    sb = draw.textbbox((0, 0), swipe, font=font_tag)
    sw = (sb[2] - sb[0]) + 56
    pill_y = height - pad - 108
    img = _draw_gold_pill(img, (right - sw, pill_y, right, pill_y + 54), swipe, font_tag)

    draw = ImageDraw.Draw(img)
    draw.text((left, pill_y + 12), "Guarda este recordatorio", font=font_meta, fill=muted)
    _draw_progress_bar(draw, left, right, height - pad - 30, 1, total, track, gold_rgba)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, format="JPEG", quality=93, optimize=True)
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

    ink = (*_hex_to_rgb(c.get("text", "#1A1613"), (26, 22, 19)), 255)
    muted = (*_hex_to_rgb(c.get("muted", "#4B423C"), (75, 66, 60)), 255)
    accent = (*_hex_to_rgb(c.get("accent", "#8E5B2D"), (142, 91, 45)), 255)
    track = (142, 91, 45, 52)
    divider = (26, 22, 19, 28)

    # Warm sand/cream ambient canvas matching the bottom section of the landing page
    img = _create_ambient_canvas(width, height, mode="sand")

    pad = 58
    # Main Liquid Glass light card floating on warm sand
    img = _draw_liquid_glass_card(
        img,
        (pad, pad, width - pad, height - pad),
        radius=40,
        mode="light",
        blur_radius=26,
    )

    left = pad + 68
    right = width - pad - 68
    max_w = right - left

    font_num = _load_font(SERIF_BOLD_CANDIDATES, 96)
    font_tag = _load_font(SANS_BOLD_CANDIDATES, 22)
    font_counter = _load_font(SANS_BOLD_CANDIDATES, 22)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 60)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 39)
    font_footer = _load_font(SANS_REGULAR_CANDIDATES, 24)
    font_footer_bold = _load_font(SANS_BOLD_CANDIDATES, 24)

    # Top bar inside glass card
    top_y = pad + 64
    draw = ImageDraw.Draw(img)
    tag_text = slide.tag.upper()
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw = (tb[2] - tb[0]) + 38
    img = _draw_frosted_pill(img, (left, top_y, left + tw, top_y + 44), tag_text, font_tag, dark_bg=False)

    counter_text = f"{index:02d} / {total:02d}"
    cb = draw.textbbox((0, 0), counter_text, font=font_counter)
    draw = ImageDraw.Draw(img)
    draw.text((right - (cb[2] - cb[0]), top_y + 9), counter_text, font=font_counter, fill=muted)

    draw.line([(left, top_y + 72), (right, top_y + 72)], fill=divider, width=2)

    # Oversized warm sand numeral + serif headline + clean body
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:5]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w)[:8]

    h_line_h = int(60 * 1.22)
    b_line_h = int(39 * 1.48)
    content_h = 122 + len(headline_lines) * h_line_h + (44 + len(body_lines) * b_line_h if body_lines else 0)
    area_top = top_y + 98
    area_bottom = height - pad - 168
    y = area_top + max(0, (area_bottom - area_top - content_h) // 2)

    draw.text((left, y), f"{index:02d}", font=font_num, fill=(142, 91, 45, 58))
    y += 120

    for line in headline_lines:
        draw.text((left, y), line, font=font_headline, fill=ink)
        y += h_line_h

    if body_lines:
        y += 38
        for line in body_lines:
            draw.text((left, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Footer with Licel mini avatar + progress bar
    footer_y = height - pad - 114
    draw.line([(left, footer_y - 26), (right, footer_y - 26)], fill=divider, width=2)
    img = _paste_avatar(img, left, footer_y - 6, size=44, ring_color=(212, 158, 106, 255))
    draw = ImageDraw.Draw(img)
    draw.text((left + 58, footer_y + 4), f"{brand_name}  ·  {handle}", font=font_footer_bold, fill=ink)

    date_label = datetime.now(timezone.utc).strftime("%d %b %Y")
    db = draw.textbbox((0, 0), date_label, font=font_footer)
    draw.text((right - (db[2] - db[0]), footer_y + 4), date_label, font=font_footer, fill=muted)

    _draw_progress_bar(draw, left, right, height - pad - 38, index, total, track, accent)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, format="JPEG", quality=93, optimize=True)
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

    ivory = (255, 253, 249, 255)
    muted = (226, 217, 208, 255)
    gold_rgba = (*_hex_to_rgb(c.get("close_accent", "#D49E6A")), 255)
    track = (255, 255, 255, 48)

    # Rich espresso + amber ambient gradient matching the landing hero
    img = _create_ambient_canvas(width, height, mode="dark")

    pad = 62
    img = _draw_liquid_glass_card(
        img,
        (pad, pad, width - pad, height - pad),
        radius=40,
        mode="dark",
        blur_radius=24,
    )

    left = pad + 72
    right = width - pad - 72
    max_w = right - left
    center_x = width // 2

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 22)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 62)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 34)
    font_cta = _load_font(SANS_BOLD_CANDIDATES, 26)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 34)
    font_handle = _load_font(SANS_REGULAR_CANDIDATES, 25)

    draw = ImageDraw.Draw(img)
    tag_text = slide.tag.upper()
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw = (tb[2] - tb[0]) + 44
    img = _draw_frosted_pill(img, (center_x - tw // 2, pad + 78, center_x + tw // 2, pad + 124), tag_text, font_tag, dark_bg=True)

    draw = ImageDraw.Draw(img)
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w - 30)[:4]

    h_line_h = int(62 * 1.24)
    b_line_h = int(34 * 1.45)
    block_h = len(headline_lines) * h_line_h + (76 + len(body_lines) * b_line_h if body_lines else 0)
    y = max(pad + 185, (height - block_h) // 2 - 75)

    for line in headline_lines:
        lb = draw.textbbox((0, 0), line, font=font_headline)
        draw.text((center_x - (lb[2] - lb[0]) // 2, y), line, font=font_headline, fill=ivory)
        y += h_line_h

    if body_lines:
        y += 32
        draw.line([(center_x - 56, y), (center_x + 56, y)], fill=gold_rgba, width=3)
        y += 34
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=font_body)
            draw.text((center_x - (bb[2] - bb[0]) // 2, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Golden CTA pill (matching landing CTA)
    cta_text = "licel.pages.dev  ·  Guarda y comparte →"
    if "paz" in (slide.body or "").lower():
        cta_text = "Escríbeme PAZ por DM  →"
    elif "licel.pages.dev" in (slide.body or "").lower():
        cta_text = "Entra en licel.pages.dev  →"
    cb = draw.textbbox((0, 0), cta_text, font=font_cta)
    cw = min(max_w, (cb[2] - cb[0]) + 72)
    cta_y = height - pad - 285
    img = _draw_gold_pill(img, (center_x - cw // 2, cta_y, center_x + cw // 2, cta_y + 66), cta_text, font_cta)

    # Avatar + signature at bottom
    sig_y = height - pad - 178
    img = _paste_avatar(img, center_x - 165, sig_y, size=66, ring_color=gold_rgba)
    draw = ImageDraw.Draw(img)
    draw.text((center_x - 82, sig_y + 4), brand_name, font=font_brand, fill=ivory)
    draw.text((center_x - 82, sig_y + 42), handle, font=font_handle, fill=gold_rgba)

    _draw_progress_bar(draw, left, right, height - pad - 42, total, total, track, gold_rgba)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, format="JPEG", quality=93, optimize=True)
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
    cta_label: str = "Lee el carrusel completo en el perfil →",
) -> Path:
    """Render a vertical 9:16 (1080x1920) Liquid Glass Instagram/Facebook Story with safe UI margins."""
    width = 1080
    height = 1920
    c = visual_cfg.get("colors", {})

    ivory = (255, 253, 249, 255)
    muted = (226, 217, 208, 255)
    gold_rgba = (*_hex_to_rgb(c.get("close_accent", "#D49E6A")), 255)

    if bg_image is not None:
        img = _prepare_photo_background(bg_image, width, height)
    else:
        img = _create_ambient_canvas(width, height, mode="dark")

    pad = 66
    max_w = width - (pad + 54) * 2
    center_x = width // 2

    # True Liquid Glass floating panel respecting Story top/bottom safe zones
    img = _draw_liquid_glass_card(
        img,
        (pad, 250, width - pad, height - 260),
        radius=44,
        mode="dark",
        blur_radius=24,
    )

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 24)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 72)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 36)
    font_cta = _load_font(SANS_BOLD_CANDIDATES, 27)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 34)
    font_handle = _load_font(SANS_REGULAR_CANDIDATES, 25)

    # Top brand row inside glass card
    img = _paste_avatar(img, pad + 48, 304, size=62, ring_color=gold_rgba)
    draw = ImageDraw.Draw(img)
    draw.text((pad + 126, 306), brand_name, font=font_brand, fill=ivory)
    draw.text((pad + 126, 344), handle, font=font_handle, fill=gold_rgba)

    # Tag pill
    tag_text = slide.tag.upper()
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw = (tb[2] - tb[0]) + 44
    img = _draw_frosted_pill(img, (center_x - tw // 2, 430, center_x + tw // 2, 480), tag_text, font_tag, dark_bg=True)

    # Centered editorial headline & warm subtitle
    draw = ImageDraw.Draw(img)
    headline_lines = _wrap_text(draw, slide.headline, font_headline, max_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, max_w - 20)[:4]

    h_line_h = int(72 * 1.22)
    b_line_h = int(36 * 1.46)
    block_h = len(headline_lines) * h_line_h + (68 + len(body_lines) * b_line_h if body_lines else 0)
    y = 530 + max(0, (1320 - 530 - block_h) // 2)

    for line in headline_lines:
        lb = draw.textbbox((0, 0), line, font=font_headline)
        draw.text((center_x - (lb[2] - lb[0]) // 2, y), line, font=font_headline, fill=ivory)
        y += h_line_h

    if body_lines:
        y += 32
        draw.line([(center_x - 52, y), (center_x + 52, y)], fill=gold_rgba, width=3)
        y += 34
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=font_body)
            draw.text((center_x - (bb[2] - bb[0]) // 2, y), line, font=font_body, fill=muted)
            y += b_line_h

    # Signature golden gradient CTA pill from Licel's landing page
    cb = draw.textbbox((0, 0), cta_label, font=font_cta)
    cta_w = min(max_w + 20, (cb[2] - cb[0]) + 76)
    cta_h = 74
    cta_y = height - 425
    img = _draw_gold_pill(img, (center_x - cta_w // 2, cta_y, center_x + cta_w // 2, cta_y + cta_h), cta_label, font_cta)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(output_path, format="JPEG", quality=93, optimize=True)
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
    """Render a transparent 1080x1920 RGBA Liquid Glass overlay for cinematic moving-video Reels."""
    width, height = 1080, 1920
    c = visual_cfg.get("colors", {})
    gold_rgba = (*_hex_to_rgb(c.get("close_accent", "#D49E6A")), 255)
    ivory = (255, 253, 249, 255)
    muted_color = (226, 217, 208, 248)

    # Outer canvas stays 100% transparent so moving HD video shines through with zero flicker.
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    card_pad = 72
    inner_w = width - (card_pad + 56) * 2
    center_x = width // 2

    font_tag = _load_font(SANS_BOLD_CANDIDATES, 23)
    font_headline = _load_font(SERIF_BOLD_CANDIDATES, 64 if index == 1 else 58)
    font_body = _load_font(SANS_REGULAR_CANDIDATES, 35)
    font_brand = _load_font(SERIF_BOLD_CANDIDATES, 30)
    font_handle = _load_font(SANS_REGULAR_CANDIDATES, 24)

    headline_lines = _wrap_text(draw, slide.headline, font_headline, inner_w)[:6]
    body_lines = _wrap_text(draw, slide.body, font_body, inner_w - 20)[:4]

    h_line_h = int((64 if index == 1 else 58) * 1.22)
    b_line_h = int(35 * 1.44)
    block_h = 74 + len(headline_lines) * h_line_h + (76 + len(body_lines) * b_line_h if body_lines else 0) + 64

    card_top = max(360, (height - block_h) // 2 - 70)
    card_bottom = card_top + block_h

    # Translucent dark Liquid Glass card floating over the moving cinematic video
    card_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    cdraw = ImageDraw.Draw(card_layer)
    cdraw.rounded_rectangle(
        [card_pad, card_top, width - card_pad, card_bottom],
        radius=40,
        fill=(22, 17, 14, 152),
        outline=(255, 255, 255, 72),
        width=2,
    )
    # Bright specular top glass edge
    cdraw.line([(card_pad + 42, card_top + 2), (width - card_pad - 42, card_top + 2)], fill=(255, 245, 232, 150), width=2)
    img = Image.alpha_composite(img, card_layer)

    # Frosted tag pill at top of card
    draw = ImageDraw.Draw(img)
    tag_text = slide.tag.upper()
    tb = draw.textbbox((0, 0), tag_text, font=font_tag)
    tw = (tb[2] - tb[0]) + 44
    img = _draw_frosted_pill(
        img,
        (center_x - tw // 2, card_top + 36, center_x + tw // 2, card_top + 82),
        tag_text,
        font_tag,
        dark_bg=True,
    )

    draw = ImageDraw.Draw(img)
    y = card_top + 114
    for line in headline_lines:
        lb = draw.textbbox((0, 0), line, font=font_headline)
        lx = center_x - (lb[2] - lb[0]) // 2
        draw.text((lx + 2, y + 3), line, font=font_headline, fill=(10, 8, 6, 130))
        draw.text((lx, y), line, font=font_headline, fill=ivory)
        y += h_line_h

    if body_lines:
        y += 28
        draw.line([(center_x - 52, y), (center_x + 52, y)], fill=gold_rgba, width=4)
        y += 32
        for line in body_lines:
            bb = draw.textbbox((0, 0), line, font=font_body)
            bx = center_x - (bb[2] - bb[0]) // 2
            draw.text((bx, y), line, font=font_body, fill=muted_color)
            y += b_line_h

    # Clean brand pill + progress bar above IG Reels bottom caption zone
    sig_y = height - 420
    img = _paste_avatar(img, center_x - 160, sig_y, size=50, ring_color=gold_rgba)
    draw = ImageDraw.Draw(img)
    draw.text((center_x - 96, sig_y + 10), f"{brand_name}  ·  {handle}", font=font_brand, fill=ivory)

    bar_y = sig_y + 74
    _draw_progress_bar(draw, 250, width - 250, bar_y, index, total, (255, 255, 255, 72), gold_rgba)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")
    return output_path
