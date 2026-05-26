from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.models import ImageFormat, ImageGenRequest


_DIMENSIONS: dict[ImageFormat, tuple[int, int]] = {
    "square": (1080, 1080),
    "portrait": (1080, 1350),
    "story": (1080, 1920),
}

_FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/seguibd.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/Library/Fonts/Arial.ttf",
]


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in _FONT_CANDIDATES:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap(text: str, font: ImageFont.ImageFont, max_w: int, draw: ImageDraw.ImageDraw) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for w in words[1:]:
        candidate = f"{current} {w}"
        if draw.textlength(candidate, font=font) <= max_w:
            current = candidate
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def render(req: ImageGenRequest) -> bytes:
    width, height = _DIMENSIONS[req.format]
    img = Image.new("RGB", (width, height), req.background_color)
    draw = ImageDraw.Draw(img)

    padding = int(width * 0.08)
    inner_w = width - 2 * padding

    title_size = int(width * 0.10)
    while title_size > 24:
        font = _load_font(title_size)
        lines = _wrap(req.title, font, inner_w, draw)
        if len(lines) <= 4:
            break
        title_size -= 6
    title_font = _load_font(title_size)
    title_lines = _wrap(req.title, title_font, inner_w, draw)

    subtitle_lines: list[str] = []
    subtitle_font = _load_font(int(title_size * 0.4))
    if req.subtitle:
        subtitle_lines = _wrap(req.subtitle, subtitle_font, inner_w, draw)

    title_line_h = title_font.getbbox("Ay")[3] + 8
    subtitle_line_h = subtitle_font.getbbox("Ay")[3] + 6

    block_h = (
        len(title_lines) * title_line_h
        + (len(subtitle_lines) * subtitle_line_h + 30 if subtitle_lines else 0)
    )
    y = (height - block_h) // 2

    for line in title_lines:
        w = draw.textlength(line, font=title_font)
        draw.text(((width - w) // 2, y), line, font=title_font, fill=req.text_color)
        y += title_line_h

    if subtitle_lines:
        y += 30
        for line in subtitle_lines:
            w = draw.textlength(line, font=subtitle_font)
            draw.text(
                ((width - w) // 2, y),
                line,
                font=subtitle_font,
                fill=req.text_color,
            )
            y += subtitle_line_h

    buf = BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
