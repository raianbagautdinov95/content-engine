from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Literal, Protocol

import httpx


GRAPH_VERSION = "v21.0"
BASE = f"https://graph.facebook.com/{GRAPH_VERSION}"


MediaType = Literal["IMAGE", "VIDEO", "REELS"]


class IgPublisher(Protocol):
    is_mock: bool

    async def publish(
        self,
        media_type: MediaType,
        caption: str,
        image_url: str | None,
        video_url: str | None,
    ) -> dict: ...


class MockIgPublisher:
    is_mock = True

    def __init__(self) -> None:
        self.log: list[dict] = []

    async def publish(
        self,
        media_type: MediaType,
        caption: str,
        image_url: str | None,
        video_url: str | None,
    ) -> dict:
        record = {
            "media_id": f"mock_{uuid.uuid4().hex[:12]}",
            "media_type": media_type,
            "caption": caption,
            "image_url": image_url,
            "video_url": video_url,
            "permalink": "https://instagram.com/p/mock",
            "published_at": datetime.now(timezone.utc).isoformat(),
            "is_mock": True,
        }
        self.log.append(record)
        await asyncio.sleep(0)
        return record


class GraphIgPublisher:
    is_mock = False

    def __init__(
        self,
        user_id: str,
        access_token: str,
        *,
        http_client: httpx.AsyncClient | None = None,
        timeout: float = 60.0,
        video_poll_every: float = 4.0,
        video_max_wait: float = 600.0,
    ) -> None:
        self.user_id = user_id
        self.access_token = access_token
        self._http = http_client
        self._timeout = timeout
        self._video_poll_every = video_poll_every
        self._video_max_wait = video_max_wait

    async def _client(self) -> tuple[httpx.AsyncClient, bool]:
        if self._http is not None:
            return self._http, False
        return httpx.AsyncClient(timeout=self._timeout), True

    async def _post(self, path: str, params: dict) -> dict:
        cli, owned = await self._client()
        try:
            res = await cli.post(f"{BASE}{path}", params={
                "access_token": self.access_token,
                **{k: v for k, v in params.items() if v is not None},
            })
        finally:
            if owned:
                await cli.aclose()
        if res.status_code == 401:
            raise PermissionError("Instagram 401 — invalid or expired access token")
        if res.status_code >= 400:
            raise RuntimeError(f"Instagram {res.status_code}: {res.text[:300]}")
        return res.json() or {}

    async def _get(self, path: str, params: dict) -> dict:
        cli, owned = await self._client()
        try:
            res = await cli.get(f"{BASE}{path}", params={
                "access_token": self.access_token,
                **{k: v for k, v in params.items() if v is not None},
            })
        finally:
            if owned:
                await cli.aclose()
        if res.status_code >= 400:
            raise RuntimeError(f"Instagram {res.status_code}: {res.text[:300]}")
        return res.json() or {}

    async def _wait_container(self, container_id: str) -> None:
        deadline = asyncio.get_event_loop().time() + self._video_max_wait
        while True:
            data = await self._get(
                f"/{container_id}", {"fields": "status_code,status"}
            )
            code = (data.get("status_code") or "").upper()
            if code == "FINISHED":
                return
            if code == "ERROR":
                raise RuntimeError(f"Container error: {data}")
            if asyncio.get_event_loop().time() >= deadline:
                raise RuntimeError("Container processing timed out")
            await asyncio.sleep(self._video_poll_every)

    async def publish(
        self,
        media_type: MediaType,
        caption: str,
        image_url: str | None,
        video_url: str | None,
    ) -> dict:
        container_params: dict = {"caption": caption}
        if media_type == "IMAGE":
            if not image_url:
                raise ValueError("image_url required for IMAGE")
            container_params["image_url"] = image_url
        elif media_type in ("VIDEO", "REELS"):
            if not video_url:
                raise ValueError("video_url required for VIDEO/REELS")
            container_params["video_url"] = video_url
            container_params["media_type"] = media_type
        container = await self._post(f"/{self.user_id}/media", container_params)
        container_id = container.get("id")
        if not container_id:
            raise RuntimeError(f"No container id: {container}")

        if media_type in ("VIDEO", "REELS"):
            await self._wait_container(container_id)

        published = await self._post(
            f"/{self.user_id}/media_publish",
            {"creation_id": container_id},
        )
        media_id = published.get("id")
        if not media_id:
            raise RuntimeError(f"No media id from publish: {published}")

        info = await self._get(
            f"/{media_id}", {"fields": "id,permalink,media_type,timestamp"}
        )
        return {
            "media_id": media_id,
            "media_type": info.get("media_type", media_type),
            "permalink": info.get("permalink", ""),
            "published_at": info.get("timestamp", ""),
            "is_mock": False,
        }


def build_default_publisher() -> IgPublisher:
    from app.config import get_settings
    s = get_settings()
    if s.INSTAGRAM_USER_ID and s.INSTAGRAM_ACCESS_TOKEN:
        return GraphIgPublisher(s.INSTAGRAM_USER_ID, s.INSTAGRAM_ACCESS_TOKEN)
    return MockIgPublisher()
