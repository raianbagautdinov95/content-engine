from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


_SCHEMA = """
CREATE TABLE IF NOT EXISTS scheduled_posts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    scheduled_at  TIMESTAMP NOT NULL,
    media_type    TEXT NOT NULL,
    caption       TEXT NOT NULL,
    image_path    TEXT,
    video_path    TEXT,
    status        TEXT NOT NULL DEFAULT 'pending',
    result        TEXT,
    error         TEXT,
    attempted_at  TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_scheduled_status_time
ON scheduled_posts(status, scheduled_at);
"""


class ScheduleStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript(_SCHEMA)

    def _create_sync(
        self,
        scheduled_at: str,
        media_type: str,
        caption: str,
        image_path: str | None,
        video_path: str | None,
    ) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO scheduled_posts
                    (scheduled_at, media_type, caption, image_path, video_path)
                VALUES (?, ?, ?, ?, ?)
                """,
                (scheduled_at, media_type, caption, image_path, video_path),
            )
            return cur.lastrowid

    def _list_sync(
        self, status: str | None = None, limit: int = 200,
    ) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM scheduled_posts WHERE status = ? "
                    "ORDER BY scheduled_at ASC LIMIT ?",
                    (status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM scheduled_posts "
                    "ORDER BY scheduled_at ASC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def _due_sync(self, now_iso: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM scheduled_posts "
                "WHERE status='pending' AND scheduled_at <= ? "
                "ORDER BY scheduled_at ASC",
                (now_iso,),
            ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def _update_sync(
        self,
        post_id: int,
        *,
        status: str | None = None,
        result: dict | None = None,
        error: str | None = None,
        attempted_at: str | None = None,
    ) -> bool:
        sets = []
        vals: list[Any] = []
        if status is not None:
            sets.append("status = ?")
            vals.append(status)
        if result is not None:
            sets.append("result = ?")
            vals.append(json.dumps(result, ensure_ascii=False))
        if error is not None:
            sets.append("error = ?")
            vals.append(error)
        if attempted_at is not None:
            sets.append("attempted_at = ?")
            vals.append(attempted_at)
        if not sets:
            return False
        vals.append(post_id)
        with self._conn() as conn:
            cur = conn.execute(
                f"UPDATE scheduled_posts SET {', '.join(sets)} WHERE id = ?",
                vals,
            )
            return cur.rowcount > 0

    def _get_sync(self, post_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM scheduled_posts WHERE id = ?", (post_id,),
            ).fetchone()
            return _row_to_dict(row) if row else None

    async def create(
        self,
        scheduled_at: datetime,
        media_type: str,
        caption: str,
        *,
        image_path: str | None = None,
        video_path: str | None = None,
    ) -> int:
        iso = _to_iso(scheduled_at)
        return await asyncio.to_thread(
            self._create_sync, iso, media_type, caption, image_path, video_path,
        )

    async def list(
        self, status: str | None = None, limit: int = 200,
    ) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._list_sync, status, limit)

    async def due(self, now: datetime | None = None) -> list[dict[str, Any]]:
        when = now or datetime.now(timezone.utc)
        return await asyncio.to_thread(self._due_sync, _to_iso(when))

    async def update(
        self,
        post_id: int,
        *,
        status: str | None = None,
        result: dict | None = None,
        error: str | None = None,
        attempted_at: datetime | None = None,
    ) -> bool:
        att = _to_iso(attempted_at) if attempted_at else None
        return await asyncio.to_thread(
            self._update_sync, post_id,
            status=status, result=result, error=error, attempted_at=att,
        )

    async def get(self, post_id: int) -> dict[str, Any] | None:
        return await asyncio.to_thread(self._get_sync, post_id)

    async def cancel(self, post_id: int) -> bool:
        return await self.update(post_id, status="cancelled")


def _to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    if d.get("result"):
        try:
            d["result"] = json.loads(d["result"])
        except Exception:
            pass
    return d


_default_store: ScheduleStore | None = None


def get_default_store() -> ScheduleStore:
    global _default_store
    if _default_store is None:
        from app.config import get_settings
        cfg = get_settings()
        _default_store = ScheduleStore(cfg.OUTPUTS_DIR / "schedule.db")
    return _default_store
