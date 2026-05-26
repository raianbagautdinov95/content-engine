from __future__ import annotations

import base64
from io import BytesIO

import httpx
from PIL import Image

from app.models import ImageFormat, ImageGenRequest


_OPENAI_IMAGE_URL = "https://api.openai.com/v1/images/generations"


_DALLE_SIZE: dict[ImageFormat, str] = {
    "square": "1024x1024",
    "portrait": "1024x1792",
    "story": "1024x1792",
}

_TARGET_SIZE: dict[ImageFormat, tuple[int, int]] = {
    "square": (1080, 1080),
    "portrait": (1080, 1350),
    "story": (1080, 1920),
}


def _build_prompt(req: ImageGenRequest) -> str:
    bits = [req.title.strip()]
    if req.subtitle:
        bits.append(req.subtitle.strip())
    base = ". ".join(b for b in bits if b)
    style = (
        " — modern minimalist poster illustration, "
        "vivid colors, clean composition, no text overlay, "
        "high contrast, suitable for Instagram"
    )
    return base + style


async def generate(
    req: ImageGenRequest,
    api_key: str,
    *,
    model: str = "dall-e-3",
    http_client: httpx.AsyncClient | None = None,
) -> bytes:
    payload = {
        "model": model,
        "prompt": _build_prompt(req),
        "size": _DALLE_SIZE[req.format],
        "n": 1,
        "response_format": "b64_json",
        "quality": "standard",
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    async def _do(cli: httpx.AsyncClient) -> bytes:
        res = await cli.post(
            _OPENAI_IMAGE_URL, json=payload, headers=headers, timeout=120.0,
        )
        if res.status_code == 401:
            raise PermissionError("OpenAI 401 — invalid LLM_API_KEY")
        if res.status_code != 200:
            raise RuntimeError(f"OpenAI Images {res.status_code}: {res.text[:300]}")
        data = res.json()
        b64 = data["data"][0]["b64_json"]
        return base64.b64decode(b64)

    if http_client is not None:
        raw = await _do(http_client)
    else:
        async with httpx.AsyncClient(timeout=120.0) as cli:
            raw = await _do(cli)

    src = Image.open(BytesIO(raw)).convert("RGB")
    target_w, target_h = _TARGET_SIZE[req.format]
    src_ratio = src.width / src.height
    tgt_ratio = target_w / target_h
    if src_ratio > tgt_ratio:
        new_h = target_h
        new_w = int(src.width * new_h / src.height)
    else:
        new_w = target_w
        new_h = int(src.height * new_w / src.width)
    resized = src.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    cropped = resized.crop((left, top, left + target_w, top + target_h))

    out = BytesIO()
    cropped.save(out, format="PNG", optimize=True)
    return out.getvalue()
