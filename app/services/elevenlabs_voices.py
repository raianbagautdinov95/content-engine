from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

import httpx

from app.services.http_retry import with_retries


log = logging.getLogger(__name__)

BASE = "https://api.elevenlabs.io/v1"


class ElevenLabsError(RuntimeError):
    pass


async def add_voice(
    api_key: str,
    name: str,
    samples: list[tuple[str, bytes, str]],
    description: str = "",
    *,
    http_client: httpx.AsyncClient | None = None,
) -> dict:
    if not api_key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not configured.")
    if not name.strip():
        raise ElevenLabsError("Voice name is required.")
    if not samples:
        raise ElevenLabsError("At least one audio sample is required.")

    headers = {"xi-api-key": api_key, "accept": "application/json"}
    files = [
        ("files", (filename, blob, ctype))
        for filename, blob, ctype in samples
    ]
    data = {"name": name.strip()}
    if description:
        data["description"] = description

    async def _do(cli: httpx.AsyncClient) -> dict:
        async def _call():
            r = await cli.post(
                f"{BASE}/voices/add",
                headers=headers, data=data, files=files,
            )
            if r.status_code >= 500:
                r.raise_for_status()
            return r
        res = await with_retries(_call, attempts=2, label="ElevenLabs clone")
        if res.status_code == 401:
            raise ElevenLabsError(
                "ElevenLabs 401 — invalid ELEVENLABS_API_KEY",
            )
        if res.status_code == 422:
            raise ElevenLabsError(
                f"ElevenLabs rejected sample: {res.text[:300]}",
            )
        if res.status_code >= 400:
            raise ElevenLabsError(
                f"ElevenLabs clone {res.status_code}: {res.text[:300]}",
            )
        body = res.json() or {}
        if "voice_id" not in body:
            raise ElevenLabsError(f"No voice_id in response: {body}")
        return body

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=180.0) as cli:
        return await _do(cli)


async def list_voices(
    api_key: str, *, http_client: httpx.AsyncClient | None = None,
) -> list[dict]:
    if not api_key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not configured.")
    headers = {"xi-api-key": api_key, "accept": "application/json"}

    async def _do(cli: httpx.AsyncClient) -> list[dict]:
        res = await cli.get(f"{BASE}/voices", headers=headers)
        if res.status_code == 401:
            raise ElevenLabsError(
                "ElevenLabs 401 — invalid ELEVENLABS_API_KEY",
            )
        if res.status_code >= 400:
            raise ElevenLabsError(
                f"ElevenLabs voices {res.status_code}: {res.text[:300]}",
            )
        body = res.json() or {}
        out = []
        for v in body.get("voices") or []:
            out.append({
                "voice_id": v.get("voice_id") or "",
                "name": v.get("name") or "",
                "category": v.get("category") or "",
                "description": v.get("description") or "",
                "preview_url": v.get("preview_url") or "",
                "labels": v.get("labels") or {},
            })
        return out

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=30.0) as cli:
        return await _do(cli)


async def delete_voice(
    api_key: str, voice_id: str,
    *, http_client: httpx.AsyncClient | None = None,
) -> None:
    if not api_key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not configured.")
    headers = {"xi-api-key": api_key}

    async def _do(cli: httpx.AsyncClient) -> None:
        res = await cli.delete(f"{BASE}/voices/{voice_id}", headers=headers)
        if res.status_code == 401:
            raise ElevenLabsError(
                "ElevenLabs 401 — invalid ELEVENLABS_API_KEY",
            )
        if res.status_code == 404:
            raise ElevenLabsError(f"Voice not found: {voice_id}")
        if res.status_code >= 400:
            raise ElevenLabsError(
                f"ElevenLabs delete {res.status_code}: {res.text[:300]}",
            )

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=30.0) as cli:
        return await _do(cli)


async def tts(
    api_key: str,
    voice_id: str,
    text: str,
    *,
    model_id: str = "eleven_multilingual_v2",
    stability: float = 0.45,
    similarity_boost: float = 0.75,
    style: float = 0.0,
    use_speaker_boost: bool = True,
    http_client: httpx.AsyncClient | None = None,
) -> bytes:
    if not api_key:
        raise ElevenLabsError("ELEVENLABS_API_KEY is not configured.")
    headers = {
        "xi-api-key": api_key,
        "accept": "audio/mpeg",
        "content-type": "application/json",
    }
    def _clamp(x: float) -> float:
        return max(0.0, min(1.0, float(x)))
    payload = {
        "text": text,
        "model_id": model_id,
        "voice_settings": {
            "stability": _clamp(stability),
            "similarity_boost": _clamp(similarity_boost),
            "style": _clamp(style),
            "use_speaker_boost": bool(use_speaker_boost),
        },
    }

    async def _do(cli: httpx.AsyncClient) -> bytes:
        async def _call():
            r = await cli.post(
                f"{BASE}/text-to-speech/{voice_id}",
                headers=headers, json=payload,
            )
            if r.status_code >= 500:
                r.raise_for_status()
            return r
        res = await with_retries(_call, attempts=2, label="ElevenLabs tts")
        if res.status_code == 401:
            raise ElevenLabsError(
                "ElevenLabs 401 — invalid ELEVENLABS_API_KEY",
            )
        if res.status_code >= 400:
            raise ElevenLabsError(
                f"ElevenLabs TTS {res.status_code}: {res.text[:300]}",
            )
        return res.content

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=120.0) as cli:
        return await _do(cli)
