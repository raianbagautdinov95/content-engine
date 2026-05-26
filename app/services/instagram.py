from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Protocol

import httpx


GRAPH_VERSION = "v21.0"
BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"


class InstagramClient(Protocol):
    is_mock: bool

    async def get_account_info(self) -> dict: ...
    async def get_recent_media(self, limit: int = 12) -> list[dict]: ...
    async def get_media_insights(self, media_id: str) -> dict: ...
    async def get_media_detail(self, media_id: str) -> dict: ...
    async def get_media_comments(
        self, media_id: str, limit: int = 50,
    ) -> list[dict]: ...


class MockInstagramClient:
    is_mock = True

    def __init__(self, seed: int = 42) -> None:
        self._rng = random.Random(seed)

    async def get_account_info(self) -> dict:
        return {
            "id": "mock_ig_user",
            "username": "demo.creator",
            "followers_count": 4287,
            "follows_count": 312,
            "media_count": 87,
            "biography": "Backend dev / AI builder (demo data)",
            "profile_picture_url": "",
        }

    async def get_recent_media(self, limit: int = 12) -> list[dict]:
        kinds = ["IMAGE", "VIDEO", "CAROUSEL_ALBUM"]
        topics = [
            "Async Python wins for I/O",
            "How I scaled FastAPI to 10k rps",
            "Pydantic v2 patterns",
            "Why MoviePy is good enough",
            "ElevenLabs voice quality test",
            "Building a Flutter desktop app",
            "OpenAI streaming in Dart",
            "Pillow rendering tricks",
            "ffmpeg flags for 9:16",
            "HeyGen avatars review",
            "Backend portfolio tips",
            "From repo to viral short",
        ]
        out: list[dict] = []
        now = datetime.now(timezone.utc)
        for i in range(limit):
            kind = self._rng.choice(kinds)
            out.append({
                "id": f"mock_media_{i}",
                "caption": topics[i % len(topics)],
                "media_type": kind,
                "permalink": f"https://instagram.com/p/mock_{i}",
                "thumbnail_url": "",
                "media_url": "",
                "timestamp": (now - timedelta(days=i * 2)).isoformat(),
            })
        return out

    async def get_media_insights(self, media_id: str) -> dict:
        rng = random.Random(hash(media_id) & 0xFFFFFFFF)
        return {
            "impressions": rng.randint(500, 12_000),
            "reach": rng.randint(400, 9_000),
            "engagement": rng.randint(10, 800),
            "likes": rng.randint(10, 700),
            "comments": rng.randint(0, 60),
        }

    async def get_media_comments(
        self, media_id: str, limit: int = 50,
    ) -> list[dict]:
        rng = random.Random(hash(media_id) & 0xFFFFFFFF)
        pool = [
            ("dev_marina", "Love this take, would you do a follow-up on debugging?"),
            ("backend_pro", "How does this compare to FastAPI? worth migrating?"),
            ("indie_dev_yana", "Tried it yesterday, saved me 3 hours 🙌"),
            ("ml_rob", "Wait but what about cold-start latency?"),
            ("cs_student_42", "Could you do a tutorial for beginners?"),
            ("async_evangelist", "Finally someone says it 💯"),
            ("hot_take_anna", "Disagree — gevent is still fine."),
            ("react_native_kat", "Have you tested this with uvloop?"),
            ("startup_cto", "We just rewrote our stack with this approach"),
            ("crash_test_dev", "Got a TypeError on line 14, any ideas?"),
            ("py_3.13_fan", "This breaks on 3.13, fyi"),
            ("api_designer_kim", "What about gRPC?"),
            ("just_a_lurker", "Subscribed!"),
            ("debug_guru", "Worked perfectly, thanks for the deep dive"),
            ("ravi_devops", "Could you make a video about this?"),
            ("typed_python_fan", "Pydantic v2 changes everything tbh"),
            ("notebook_user_lisa", "Will this work in Jupyter?"),
            ("perf_tracker", "Got 2x throughput in my benchmark, wild"),
            ("design_systems_an", "Off-topic but where did you get the slide template?"),
            ("frustrated_dev", "I keep getting an SSL error 😭"),
            ("happy_camper_99", "❤️❤️❤️"),
            ("question_master", "When are you publishing the source code?"),
            ("data_eng_juno", "Does this work with Polars?"),
            ("portfolio_builder", "Going to add this to my next project"),
            ("rusty_old_dev", "Reminds me of Twisted in 2010 lol"),
        ]
        n = min(limit, len(pool))
        chosen = rng.sample(pool, n)
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        return [
            {
                "id": f"mock_comment_{i}",
                "username": u,
                "text": t,
                "timestamp": (now - timedelta(hours=rng.randint(1, 720))).isoformat(),
                "like_count": rng.randint(0, 40),
            }
            for i, (u, t) in enumerate(chosen)
        ]

    async def get_media_detail(self, media_id: str) -> dict:
        from datetime import datetime, timedelta, timezone
        rng = random.Random(hash(media_id) & 0xFFFFFFFF)
        base_impressions = rng.randint(800, 6000)
        base_reach = int(base_impressions * rng.uniform(0.60, 0.85))
        base_engagement = int(base_impressions * rng.uniform(0.03, 0.12))
        now = datetime.now(timezone.utc)
        days: list[dict] = []
        for i in range(30):
            if i == 0:
                factor = 0.7
            elif i == 1:
                factor = 1.0
            elif i == 2:
                factor = 0.55
            else:
                factor = max(0.02, 0.45 * (0.78 ** (i - 2)))
            jitter = rng.uniform(0.85, 1.15)
            day_dt = now - timedelta(days=29 - i)
            days.append({
                "date": day_dt.date().isoformat(),
                "impressions": int(base_impressions * factor * jitter),
                "reach": int(base_reach * factor * jitter),
                "engagement": int(base_engagement * factor * jitter),
            })
        total = {
            "impressions": sum(d["impressions"] for d in days),
            "reach": sum(d["reach"] for d in days),
            "engagement": sum(d["engagement"] for d in days),
            "likes": rng.randint(10, 800),
            "comments": rng.randint(0, 80),
            "saves": rng.randint(0, 60),
            "shares": rng.randint(0, 40),
        }
        peak = max(days, key=lambda d: d["impressions"])
        best_hour = rng.randint(7, 22)
        return {
            "media_id": media_id,
            "daily": days,
            "totals": total,
            "peak_day": peak,
            "best_hour": best_hour,
            "is_mock": True,
        }


class GraphInstagramClient:
    is_mock = False

    def __init__(
        self,
        user_id: str,
        access_token: str,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.user_id = user_id
        self.access_token = access_token
        self._http = http_client
        self._timeout = timeout

    async def _get(self, path: str, params: dict | None = None) -> dict:
        full = {"access_token": self.access_token, **(params or {})}
        url = f"{BASE}{path}"
        if self._http is not None:
            res = await self._http.get(url, params=full, timeout=self._timeout)
        else:
            async with httpx.AsyncClient(timeout=self._timeout) as cli:
                res = await cli.get(url, params=full)
        if res.status_code == 401:
            raise PermissionError("Instagram 401 — invalid or expired access token")
        if res.status_code >= 400:
            raise RuntimeError(f"Instagram {res.status_code}: {res.text[:200]}")
        return res.json() or {}

    async def get_account_info(self) -> dict:
        data = await self._get(
            f"/{self.user_id}",
            {"fields": "id,username,biography,followers_count,follows_count,"
                       "media_count,profile_picture_url"},
        )
        return data

    async def get_recent_media(self, limit: int = 12) -> list[dict]:
        data = await self._get(
            f"/{self.user_id}/media",
            {
                "fields": "id,caption,media_type,permalink,thumbnail_url,"
                          "media_url,timestamp",
                "limit": str(limit),
            },
        )
        return list(data.get("data") or [])

    async def get_media_insights(self, media_id: str) -> dict:
        data = await self._get(
            f"/{media_id}/insights",
            {"metric": "impressions,reach,engagement,likes,comments"},
        )
        out: dict = {}
        for entry in (data.get("data") or []):
            name = entry.get("name")
            values = entry.get("values") or []
            if values and name:
                out[name] = (values[0] or {}).get("value", 0)
        return out

    async def get_media_comments(
        self, media_id: str, limit: int = 50,
    ) -> list[dict]:
        # Requires instagram_manage_comments scope on the token.
        data = await self._get(
            f"/{media_id}/comments",
            {
                "fields": "id,text,username,timestamp,like_count",
                "limit": str(limit),
            },
        )
        return list(data.get("data") or [])

    async def get_media_detail(self, media_id: str) -> dict:
        # Per-post insights from Graph API are usually lifetime totals.
        # We still try daily reach where supported — many post types only
        # support lifetime, so it's best-effort.
        totals = await self.get_media_insights(media_id)

        daily: list[dict] = []
        try:
            since_iso, until_iso = _last_30_days_range()
            data = await self._get(
                f"/{media_id}/insights",
                {
                    "metric": "reach",
                    "period": "day",
                    "since": since_iso,
                    "until": until_iso,
                },
            )
            entries = data.get("data") or []
            for e in entries:
                for v in (e.get("values") or []):
                    end_time = v.get("end_time", "")
                    daily.append({
                        "date": end_time[:10],
                        "impressions": 0,
                        "reach": int(v.get("value", 0) or 0),
                        "engagement": 0,
                    })
        except Exception:
            pass

        peak_day = max(daily, key=lambda d: d["reach"]) if daily else None
        return {
            "media_id": media_id,
            "daily": daily,
            "totals": totals,
            "peak_day": peak_day,
            "best_hour": None,
            "is_mock": False,
        }


def _last_30_days_range() -> tuple[str, str]:
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=30)
    return since.date().isoformat(), now.date().isoformat()


def build_default_client() -> InstagramClient:
    from app.config import get_settings
    s = get_settings()
    if s.INSTAGRAM_USER_ID and s.INSTAGRAM_ACCESS_TOKEN:
        return GraphInstagramClient(s.INSTAGRAM_USER_ID, s.INSTAGRAM_ACCESS_TOKEN)
    return MockInstagramClient()
