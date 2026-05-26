from __future__ import annotations

import asyncio
import logging
import struct
import uuid
import wave
from pathlib import Path

import httpx

from app.config import Settings
from app.models import Language

log = logging.getLogger(__name__)


_SPEAKING_WPS = 3.0


def _estimate_duration_seconds(script: str) -> float:
    words = max(1, len(script.split()))
    return max(5.0, words / _SPEAKING_WPS)


def _write_silent_wav(path: Path, seconds: float, sample_rate: int = 22_050) -> None:
    n_frames = int(seconds * sample_rate)
    silence = struct.pack("<h", 0) * n_frames
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(silence)


async def _synthesize_elevenlabs(
    script: str, voice_id: str, api_key: str, out_path: Path
) -> None:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "accept": "audio/mpeg",
        "content-type": "application/json",
    }
    payload = {
        "text": script,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": 0.45, "similarity_boost": 0.75},
    }
    async with httpx.AsyncClient(timeout=120.0) as cli:
        res = await cli.post(url, headers=headers, json=payload)
        if res.status_code != 200:
            raise RuntimeError(f"ElevenLabs {res.status_code}: {res.text[:200]}")
        out_path.write_bytes(res.content)


async def _synthesize_openai(
    script: str, api_key: str, out_path: Path, voice: str = "alloy"
) -> None:
    url = "https://api.openai.com/v1/audio/speech"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "tts-1",
        "voice": voice,
        "input": script,
        "response_format": "mp3",
    }
    async with httpx.AsyncClient(timeout=120.0) as cli:
        res = await cli.post(url, headers=headers, json=payload)
        if res.status_code != 200:
            raise RuntimeError(f"OpenAI TTS {res.status_code}: {res.text[:200]}")
        out_path.write_bytes(res.content)


async def synthesize(
    script: str, language: Language, settings: Settings, out_dir: Path
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)

    voice_id = (
        settings.ELEVENLABS_VOICE_ID_RU
        if language == "ru"
        else settings.ELEVENLABS_VOICE_ID_EN
    )
    if settings.ELEVENLABS_API_KEY and voice_id:
        out = out_dir / f"voice_el_{uuid.uuid4().hex[:8]}.mp3"
        try:
            await _synthesize_elevenlabs(
                script, voice_id, settings.ELEVENLABS_API_KEY, out,
            )
            return out
        except Exception as e:
            log.warning("ElevenLabs failed (%s), trying OpenAI TTS", e)
            try:
                out.unlink(missing_ok=True)
            except Exception:
                pass

    if settings.LLM_API_KEY:
        # nova лучше звучит по-русски на коротких роликах
        voice_name = "nova" if language == "ru" else "alloy"
        out = out_dir / f"voice_oai_{uuid.uuid4().hex[:8]}.mp3"
        try:
            await _synthesize_openai(
                script, settings.LLM_API_KEY, out, voice=voice_name,
            )
            return out
        except Exception as e:
            log.warning("OpenAI TTS failed (%s), falling back to silent WAV", e)
            try:
                out.unlink(missing_ok=True)
            except Exception:
                pass

    out = out_dir / f"silent_{uuid.uuid4().hex[:8]}.wav"
    seconds = _estimate_duration_seconds(script)
    await asyncio.to_thread(_write_silent_wav, out, seconds)
    return out
