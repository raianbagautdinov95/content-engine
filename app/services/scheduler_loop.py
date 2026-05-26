from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from app.services.file_host import (
    FileHostError,
    looks_like_local_path,
    upload_to_public_host,
)
from app.services.history import HistoryStore, get_default_store as get_history_store
from app.services.publisher import IgPublisher, build_default_publisher
from app.services.schedule import ScheduleStore, get_default_store as get_schedule_store


log = logging.getLogger(__name__)


class SchedulerLoop:
    def __init__(
        self,
        *,
        store: ScheduleStore,
        history: HistoryStore,
        publisher_factory=build_default_publisher,
        interval_seconds: float = 30.0,
    ) -> None:
        self._store = store
        self._history = history
        self._publisher_factory = publisher_factory
        self._interval = interval_seconds
        self._task: asyncio.Task | None = None
        self._stop_event = asyncio.Event()

    def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run(), name="scheduler-loop")
        log.info("scheduler loop started, interval=%ss", self._interval)

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None
            log.info("scheduler loop stopped")

    async def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                await self._tick()
            except Exception as e:  # pragma: no cover
                log.exception("scheduler tick failed: %s", e)
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(), timeout=self._interval,
                )
            except asyncio.TimeoutError:
                pass

    async def _tick(self) -> None:
        due = await self._store.due()
        if not due:
            return
        log.info("scheduler: %s post(s) due", len(due))
        for post in due:
            await self._publish_one(post)

    async def _publish_one(self, post: dict) -> None:
        post_id = post["id"]
        await self._store.update(
            post_id, status="publishing",
            attempted_at=datetime.now(timezone.utc),
        )
        try:
            image_url = post.get("image_path")
            video_url = post.get("video_path")
            if image_url and looks_like_local_path(image_url):
                image_url = await upload_to_public_host(Path(image_url))
            if video_url and looks_like_local_path(video_url):
                video_url = await upload_to_public_host(Path(video_url))

            publisher: IgPublisher = self._publisher_factory()
            result = await publisher.publish(
                post["media_type"], post["caption"], image_url, video_url,
            )
            await self._store.update(post_id, status="done", result=result)
            await self._history.save(
                kind="publish",
                params={
                    "media_type": post["media_type"],
                    "caption": post["caption"],
                    "image_url": image_url,
                    "video_url": video_url,
                    "scheduled_post_id": post_id,
                },
                result_text=result.get("permalink") or "",
                model=("instagram" if not result.get("is_mock") else "mock"),
                extra={**result, "via": "schedule"},
            )
        except FileHostError as e:
            await self._store.update(post_id, status="failed", error=f"upload: {e}")
        except Exception as e:
            log.exception("scheduled publish %s failed", post_id)
            await self._store.update(post_id, status="failed", error=str(e))


_default_loop: SchedulerLoop | None = None


def get_default_loop() -> SchedulerLoop:
    global _default_loop
    if _default_loop is None:
        _default_loop = SchedulerLoop(
            store=get_schedule_store(),
            history=get_history_store(),
        )
    return _default_loop
