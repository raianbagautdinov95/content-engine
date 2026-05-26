from __future__ import annotations

import os
import time
from typing import Any

import httpx


PEXELS_VIDEOS_ENDPOINT = "https://api.pexels.com/videos/search"
_CACHE_TTL_SECONDS = 3600
_DEFAULT_TIMEOUT = 12.0

_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def _cache_key(query: str, per_page: int, min_seconds: float) -> str:
    return f"{query.strip().lower()}|{per_page}|{min_seconds}"


def _cache_get(key: str) -> list[dict[str, Any]] | None:
    hit = _cache.get(key)
    if not hit:
        return None
    expires_at, payload = hit
    if time.time() > expires_at:
        _cache.pop(key, None)
        return None
    return payload


def _cache_put(key: str, payload: list[dict[str, Any]]) -> None:
    _cache[key] = (time.time() + _CACHE_TTL_SECONDS, payload)


# Pick the smallest video_file with width >= 720 — good enough for 9:16
# rescale and saves bandwidth. Fall back to first if none qualify.
def _best_video_file(item: dict[str, Any]) -> str:
    files = item.get("video_files") or []
    if not files:
        return ""
    candidates: list[tuple[int, str]] = []
    for f in files:
        link = (f.get("link") or "").strip()
        if not link.endswith(".mp4") and "video/mp4" not in (f.get("file_type") or ""):
            continue
        width = int(f.get("width") or 0)
        if width <= 0:
            continue
        candidates.append((width, link))
    if not candidates:
        return (files[0].get("link") or "").strip()
    candidates.sort(key=lambda t: t[0])
    for w, link in candidates:
        if w >= 720:
            return link
    return candidates[-1][1]


def _normalise(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id"),
        "url": _best_video_file(item),
        "duration": int(item.get("duration") or 0),
        "width": int(item.get("width") or 0),
        "height": int(item.get("height") or 0),
        "thumbnail": (item.get("image") or "").strip(),
    }


async def search_stock_video(
    query: str,
    *,
    per_page: int = 5,
    min_seconds: float = 2.0,
    api_key: str | None = None,
    timeout: float = _DEFAULT_TIMEOUT,
) -> list[dict[str, Any]]:
    q = (query or "").strip()
    if not q:
        return []

    key = _cache_key(q, per_page, min_seconds)
    cached = _cache_get(key)
    if cached is not None:
        return cached

    pexels_key = (api_key or os.getenv("PEXELS_API_KEY") or "").strip()
    if not pexels_key:
        _cache_put(key, [])
        return []

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.get(
                PEXELS_VIDEOS_ENDPOINT,
                params={
                    "query": q,
                    "per_page": max(1, min(per_page, 15)),
                    "orientation": "portrait",
                },
                headers={"Authorization": pexels_key},
            )
    except httpx.HTTPError:
        _cache_put(key, [])
        return []

    if res.status_code != 200:
        # Cache empty result on 401/429 so retries don't burn the rate limit.
        _cache_put(key, [])
        return []

    j = res.json()
    videos = j.get("videos") or []
    out: list[dict[str, Any]] = []
    for v in videos:
        norm = _normalise(v)
        if not norm["url"]:
            continue
        if norm["duration"] < min_seconds:
            continue
        out.append(norm)
        if len(out) >= per_page:
            break

    _cache_put(key, out)
    return out


def cache_size() -> int:
    return len(_cache)


def clear_cache() -> None:
    _cache.clear()
