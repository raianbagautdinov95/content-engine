from __future__ import annotations

import re
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pygments import highlight
from pygments.formatters import ImageFormatter
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.util import ClassNotFound

from app.models import Language


_FRAME = (1080, 1920)

_FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/seguibd.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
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


_FENCE_RE = re.compile(
    r"```([a-zA-Z0-9_+\-]*)\s*\n(.*?)\n```",
    re.DOTALL,
)
_SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")


def split_sentences(script: str) -> list[str]:
    parts = [p.strip() for p in _SENTENCE_RE.split(script.strip())]
    return [p for p in parts if p]


class Block:
    __slots__ = ("kind", "language", "text")

    def __init__(self, kind: str, language: str, text: str) -> None:
        self.kind = kind
        self.language = language
        self.text = text


def parse_script(script: str) -> list[Block]:
    blocks: list[Block] = []
    pos = 0
    for m in _FENCE_RE.finditer(script):
        before = script[pos:m.start()].strip()
        if before:
            for s in split_sentences(before):
                blocks.append(Block("text", "", s))
        code_lang = (m.group(1) or "").strip() or "text"
        code = m.group(2).rstrip("\n")
        blocks.append(Block("code", code_lang, code))
        pos = m.end()
    rest = script[pos:].strip()
    if rest:
        for s in split_sentences(rest):
            blocks.append(Block("text", "", s))
    return blocks


def render_text_slide(
    text: str,
    index: int,
    total: int,
    bg: str = "#0F172A",
    fg: str = "#F8FAFC",
) -> bytes:
    width, height = _FRAME
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    padding = int(width * 0.08)
    inner_w = width - 2 * padding

    pill_font = _load_font(36)
    pill = f"{index} / {total}"
    pw = draw.textlength(pill, font=pill_font)
    draw.text(((width - pw) // 2, padding), pill, font=pill_font, fill="#94A3B8")

    size = int(width * 0.085)
    while size > 32:
        font = _load_font(size)
        lines = _wrap(text, font, inner_w, draw)
        if len(lines) <= 5:
            break
        size -= 6
    font = _load_font(size)
    lines = _wrap(text, font, inner_w, draw)

    line_h = font.getbbox("Ay")[3] + 12
    block_h = len(lines) * line_h
    y = (height - block_h) // 2

    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((width - w) // 2, y), line, font=font, fill=fg)
        y += line_h

    buf = BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_code_slide(
    code: str,
    language_hint: str,
    index: int,
    total: int,
    bg: str = "#0F172A",
) -> bytes:
    try:
        lexer = get_lexer_by_name(language_hint) if language_hint != "text" else guess_lexer(code)
    except ClassNotFound:
        try:
            lexer = guess_lexer(code)
        except Exception:
            lexer = get_lexer_by_name("text")

    formatter = ImageFormatter(
        font_size=30,
        line_numbers=True,
        line_number_bg="#0F172A",
        line_number_fg="#475569",
        line_number_chars=3,
        style="monokai",
        image_pad=24,
    )
    code_png = highlight(code, lexer, formatter)
    code_img = Image.open(BytesIO(code_png)).convert("RGB")

    width, height = _FRAME
    canvas = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(canvas)

    pill_font = _load_font(36)
    pill = f"{index} / {total}  •  {language_hint}"
    pw = draw.textlength(pill, font=pill_font)
    draw.text(((width - pw) // 2, int(width * 0.06)), pill, font=pill_font, fill="#94A3B8")

    padding = int(width * 0.05)
    max_w = width - 2 * padding
    max_h = int(height * 0.72)
    scale = min(max_w / code_img.width, max_h / code_img.height, 1.5)
    new_w = max(1, int(code_img.width * scale))
    new_h = max(1, int(code_img.height * scale))
    code_resized = code_img.resize((new_w, new_h), Image.LANCZOS)

    x = (width - new_w) // 2
    y = (height - new_h) // 2 + 40
    canvas.paste(code_resized, (x, y))

    buf = BytesIO()
    canvas.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def render_slide(
    text: str, index: int, total: int,
    bg: str = "#0F172A", fg: str = "#F8FAFC",
) -> bytes:
    return render_text_slide(text, index, total, bg, fg)


def render_all(script: str, out_dir: Path, language: Language = "ru") -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    blocks = parse_script(script) or [Block("text", "", script)]
    total = len(blocks)
    paths: list[Path] = []
    suffix = uuid.uuid4().hex[:6]
    for i, block in enumerate(blocks, start=1):
        if block.kind == "code":
            png = render_code_slide(block.text, block.language, i, total)
        else:
            png = render_text_slide(block.text, i, total)
        path = out_dir / f"slide_{suffix}_{i:03d}.png"
        path.write_bytes(png)
        paths.append(path)
    return paths
