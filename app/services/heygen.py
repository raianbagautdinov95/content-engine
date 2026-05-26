from __future__ import annotations

import asyncio
from pathlib import Path

import httpx

from app.services.http_retry import with_retries


BASE_V2 = "https://api.heygen.com/v2"
BASE_V1 = "https://api.heygen.com/v1"
UPLOAD_BASE = "https://upload.heygen.com/v1"


class HeygenError(RuntimeError):
    pass


async def create_video(
    api_key: str,
    script: str,
    avatar_id: str,
    voice_id: str,
    width: int = 720,
    height: int = 1280,
    *,
    audio_url: str | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> str:
    voice: dict
    if audio_url:
        voice = {"type": "audio", "audio_url": audio_url}
    else:
        voice = {
            "type": "text",
            "input_text": script,
            "voice_id": voice_id,
        }
    payload = {
        "video_inputs": [
            {
                "character": {
                    "type": "avatar",
                    "avatar_id": avatar_id,
                    "avatar_style": "normal",
                },
                "voice": voice,
            }
        ],
        "dimension": {"width": width, "height": height},
    }
    headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}

    async def _do(cli: httpx.AsyncClient) -> str:
        async def _call():
            r = await cli.post(
                f"{BASE_V2}/video/generate", json=payload, headers=headers,
            )
            if r.status_code >= 500:
                r.raise_for_status()
            return r
        res = await with_retries(_call, attempts=3, label="HeyGen create")
        if res.status_code == 401:
            raise HeygenError("HeyGen 401 — invalid HEYGEN_API_KEY")
        if res.status_code >= 400:
            raise HeygenError(f"HeyGen {res.status_code}: {res.text[:300]}")
        data = res.json()
        body = data.get("data") or {}
        vid = body.get("video_id")
        if not vid:
            raise HeygenError(f"No video_id in response: {data}")
        return str(vid)

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=60.0) as cli:
        return await _do(cli)


async def get_status(
    api_key: str, video_id: str, *, http_client: httpx.AsyncClient | None = None,
) -> dict:
    headers = {"X-Api-Key": api_key}
    params = {"video_id": video_id}

    async def _do(cli: httpx.AsyncClient) -> dict:
        res = await cli.get(
            f"{BASE_V1}/video_status.get", params=params, headers=headers
        )
        if res.status_code >= 400:
            raise HeygenError(f"HeyGen status {res.status_code}: {res.text[:300]}")
        return (res.json() or {}).get("data") or {}

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=30.0) as cli:
        return await _do(cli)


async def download_video(
    url: str, out_path: Path, *, http_client: httpx.AsyncClient | None = None
) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)

    async def _do(cli: httpx.AsyncClient) -> Path:
        async with cli.stream("GET", url) as res:
            if res.status_code >= 400:
                raise HeygenError(f"download {res.status_code}: {url}")
            with out_path.open("wb") as f:
                async for chunk in res.aiter_bytes():
                    f.write(chunk)
        return out_path

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=600.0, follow_redirects=True) as cli:
        return await _do(cli)


async def list_avatars(
    api_key: str, *, http_client: httpx.AsyncClient | None = None,
) -> list[dict]:
    headers = {"X-Api-Key": api_key}

    async def _do(cli: httpx.AsyncClient) -> list[dict]:
        res = await cli.get(f"{BASE_V2}/avatars", headers=headers)
        if res.status_code == 401:
            raise HeygenError("HeyGen 401 — invalid HEYGEN_API_KEY")
        if res.status_code >= 400:
            raise HeygenError(f"HeyGen avatars {res.status_code}: {res.text[:300]}")
        body = res.json() or {}
        data = body.get("data") or {}
        avatars = data.get("avatars") or []
        out: list[dict] = []
        for a in avatars:
            out.append({
                "avatar_id": a.get("avatar_id") or "",
                "avatar_name": a.get("avatar_name") or "",
                "gender": a.get("gender") or "",
                "preview_image_url": a.get("preview_image_url") or "",
                "preview_video_url": a.get("preview_video_url") or "",
            })
        return out

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=30.0) as cli:
        return await _do(cli)


async def list_voices(
    api_key: str, *, http_client: httpx.AsyncClient | None = None,
) -> list[dict]:
    headers = {"X-Api-Key": api_key}

    async def _do(cli: httpx.AsyncClient) -> list[dict]:
        res = await cli.get(f"{BASE_V2}/voices", headers=headers)
        if res.status_code == 401:
            raise HeygenError("HeyGen 401 — invalid HEYGEN_API_KEY")
        if res.status_code >= 400:
            raise HeygenError(f"HeyGen voices {res.status_code}: {res.text[:300]}")
        body = res.json() or {}
        data = body.get("data") or {}
        voices = data.get("voices") or []
        out: list[dict] = []
        for v in voices:
            out.append({
                "voice_id": v.get("voice_id") or "",
                "name": v.get("name") or "",
                "language": v.get("language") or "",
                "gender": v.get("gender") or "",
                "preview_audio": v.get("preview_audio") or "",
            })
        return out

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=30.0) as cli:
        return await _do(cli)


async def render_and_wait(
    api_key: str,
    script: str,
    avatar_id: str,
    voice_id: str,
    out_path: Path,
    *,
    poll_every: float = 5.0,
    max_wait: float = 600.0,
    on_progress=None,
) -> Path:
    video_id = await create_video(api_key, script, avatar_id, voice_id)
    if on_progress:
        on_progress("pending", {"video_id": video_id})

    deadline = asyncio.get_event_loop().time() + max_wait
    while True:
        data = await get_status(api_key, video_id)
        status = (data.get("status") or "").lower()
        if on_progress:
            on_progress(status, data)
        if status == "completed":
            url = data.get("video_url")
            if not url:
                raise HeygenError("completed but no video_url")
            return await download_video(url, out_path)
        if status == "failed":
            raise HeygenError(f"HeyGen failed: {data.get('error') or data}")
        if asyncio.get_event_loop().time() >= deadline:
            raise HeygenError("HeyGen render exceeded max_wait")
        await asyncio.sleep(poll_every)


async def upload_talking_photo(
    api_key: str,
    image_bytes: bytes,
    *,
    content_type: str = "image/jpeg",
    http_client: httpx.AsyncClient | None = None,
) -> str:
    # POST https://upload.heygen.com/v1/talking_photo — raw bytes, NOT multipart.
    headers = {
        "X-Api-Key": api_key,
        "Content-Type": content_type,
    }

    async def _do(cli: httpx.AsyncClient) -> str:
        res = await cli.post(
            f"{UPLOAD_BASE}/talking_photo",
            content=image_bytes,
            headers=headers,
        )
        if res.status_code == 401:
            raise HeygenError("HeyGen 401 — invalid HEYGEN_API_KEY")
        if res.status_code >= 400:
            raise HeygenError(
                f"HeyGen talking_photo upload {res.status_code}: "
                f"{res.text[:300]}"
            )
        body = res.json() or {}
        data = body.get("data") or {}
        tpid = data.get("talking_photo_id") or data.get("id")
        if not tpid:
            raise HeygenError(f"No talking_photo_id in response: {body}")
        return str(tpid)

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=120.0) as cli:
        return await _do(cli)


async def create_video_from_talking_photo(
    api_key: str,
    script: str,
    talking_photo_id: str,
    voice_id: str,
    width: int = 720,
    height: int = 1280,
    *,
    audio_url: str | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> str:
    voice: dict
    if audio_url:
        voice = {"type": "audio", "audio_url": audio_url}
    else:
        voice = {
            "type": "text",
            "input_text": script,
            "voice_id": voice_id,
        }
    payload = {
        "video_inputs": [
            {
                "character": {
                    "type": "talking_photo",
                    "talking_photo_id": talking_photo_id,
                },
                "voice": voice,
            }
        ],
        "dimension": {"width": width, "height": height},
    }
    headers = {"X-Api-Key": api_key, "Content-Type": "application/json"}

    async def _do(cli: httpx.AsyncClient) -> str:
        res = await cli.post(
            f"{BASE_V2}/video/generate", json=payload, headers=headers
        )
        if res.status_code == 401:
            raise HeygenError("HeyGen 401 — invalid HEYGEN_API_KEY")
        if res.status_code >= 400:
            raise HeygenError(
                f"HeyGen photo-render {res.status_code}: {res.text[:300]}"
            )
        data = res.json() or {}
        body = data.get("data") or {}
        vid = body.get("video_id")
        if not vid:
            raise HeygenError(f"No video_id in response: {data}")
        return str(vid)

    if http_client is not None:
        return await _do(http_client)
    async with httpx.AsyncClient(timeout=60.0) as cli:
        return await _do(cli)
