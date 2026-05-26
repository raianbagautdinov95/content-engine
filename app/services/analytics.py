from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.services.instagram import InstagramClient


async def fetch_instagram(client: InstagramClient, limit: int = 12) -> dict:
    account = await client.get_account_info()
    media = await client.get_recent_media(limit=limit)

    async def _enrich(post: dict) -> dict:
        try:
            insights = await client.get_media_insights(post["id"])
        except Exception:
            insights = {}
        return {**post, "insights": insights}

    enriched = await asyncio.gather(*(_enrich(p) for p in media))

    return {
        "is_mock": getattr(client, "is_mock", False),
        "account": account,
        "posts": enriched,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


_WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


async def fetch_best_times(
    client: InstagramClient, sample_size: int = 50,
) -> dict:
    media = await client.get_recent_media(limit=sample_size)

    async def _engagement(post: dict) -> tuple[datetime, int]:
        try:
            ins = await client.get_media_insights(post["id"])
        except Exception:
            ins = {}
        eng = int(ins.get("engagement") or 0)
        if eng == 0:
            eng = int(ins.get("likes") or 0) + int(ins.get("comments") or 0)
        ts = post.get("timestamp", "")
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            dt = datetime.now(timezone.utc)
        return dt, eng

    results = await asyncio.gather(*(_engagement(p) for p in media))

    by_wd: list[list[int]] = [[] for _ in range(7)]
    by_hr: list[list[int]] = [[] for _ in range(24)]
    for dt, eng in results:
        local = dt.astimezone()
        by_wd[local.weekday()].append(eng)
        by_hr[local.hour].append(eng)

    def _bucket(buckets: list[list[int]]) -> list[tuple[float, int]]:
        return [
            (sum(b) / len(b) if b else 0.0, len(b))
            for b in buckets
        ]

    wd_stats = _bucket(by_wd)
    hr_stats = _bucket(by_hr)

    weekdays = [
        {"label": _WEEKDAY_LABELS[i], "avg": round(s[0], 1), "count": s[1]}
        for i, s in enumerate(wd_stats)
    ]
    hours = [
        {"hour": i, "avg": round(s[0], 1), "count": s[1]}
        for i, s in enumerate(hr_stats)
    ]

    def _best(items: list[dict]) -> dict | None:
        candidates = [x for x in items if x["count"] > 0]
        return max(candidates, key=lambda x: x["avg"]) if candidates else None

    return {
        "is_mock": getattr(client, "is_mock", False),
        "sample_size": len(results),
        "weekdays": weekdays,
        "hours": hours,
        "best_weekday": _best(weekdays),
        "best_hour": _best(hours),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
