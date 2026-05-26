from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Literal

import httpx

from app.services.http_retry import with_retries


log = logging.getLogger(__name__)

VideoAiModel = Literal["wan", "kling", "veo"]

_MODEL_ENDPOINTS: dict[str, str] = {
    "wan": "fal-ai/wan-25-preview/text-to-video",
    "kling": "fal-ai/kling-video/v2/standard/text-to-video",
    "veo": "fal-ai/veo3/fast",
}

_BASE = "https://queue.fal.run"


class FalError(RuntimeError):
    pass


async def generate(
    prompt: str,
    *,
    model: VideoAiModel = "wan",
    api_key: str,
    aspect_ratio: str = "9:16",
    duration_seconds: int = 5,
    out_path: Path,
    poll_every: float = 4.0,
    max_wait: float = 600.0,
    on_progress=None,
) -> Path:
    if not api_key:
        raise FalError("FAL_API_KEY is not set.")
    endpoint = _MODEL_ENDPOINTS.get(model)
    if endpoint is None:
        raise FalError(f"Unknown model: {model}")

    headers = {
        "Authorization": f"Key {api_key}",
        "Content-Type": "application/json",
    }
    # fal.ai duration accepts only "5" or "10" — snap to nearest bucket.
    duration_str = "5" if duration_seconds <= 7 else "10"

    payload: dict = {
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "duration": duration_str,
        "num_frames": duration_seconds * 16,
        "negative_prompt": "",
    }

    async with httpx.AsyncClient(timeout=60.0) as cli:
        if on_progress:
            on_progress("submitting", {})
        async def _submit():
            r = await cli.post(
                f"{_BASE}/{endpoint}", json=payload, headers=headers,
            )
            if r.status_code >= 500:
                r.raise_for_status()
            return r
        sub = await with_retries(_submit, attempts=3, label="fal.ai submit")
        if sub.status_code == 401:
            raise FalError("fal.ai 401 — invalid FAL_API_KEY")
        if sub.status_code >= 400:
            raise FalError(f"fal.ai submit {sub.status_code}: {sub.text[:300]}")
        sub_data = sub.json() or {}
        request_id = sub_data.get("request_id")
        status_url = sub_data.get("status_url")
        response_url = sub_data.get("response_url")
        if not (request_id and status_url and response_url):
            raise FalError(f"fal.ai unexpected submit response: {sub_data}")

        deadline = asyncio.get_event_loop().time() + max_wait
        last_status = ""
        while True:
            await asyncio.sleep(poll_every)
            st = await cli.get(status_url, headers=headers)
            if st.status_code >= 400:
                raise FalError(f"fal.ai status {st.status_code}: {st.text[:300]}")
            sdata = st.json() or {}
            status = (sdata.get("status") or "").upper()
            if status != last_status:
                if on_progress:
                    on_progress(status.lower(), sdata)
                last_status = status
            if status == "COMPLETED":
                break
            if status in ("FAILED", "ERROR"):
                raise FalError(f"fal.ai render failed: {sdata}")
            if asyncio.get_event_loop().time() >= deadline:
                raise FalError("fal.ai exceeded max_wait")

        res = await cli.get(response_url, headers=headers)
        if res.status_code >= 400:
            raise FalError(f"fal.ai result {res.status_code}: {res.text[:300]}")
        rdata = res.json() or {}
        video_url = (
            (rdata.get("video") or {}).get("url")
            or rdata.get("video_url")
            or rdata.get("url")
        )
        if not video_url:
            raise FalError(f"fal.ai no video url in result: {rdata}")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        async with cli.stream("GET", video_url) as dr:
            if dr.status_code >= 400:
                raise FalError(f"fal.ai download {dr.status_code}: {video_url}")
            with out_path.open("wb") as f:
                async for chunk in dr.aiter_bytes():
                    f.write(chunk)
        if on_progress:
            on_progress("downloaded", {"path": str(out_path)})
        return out_path
