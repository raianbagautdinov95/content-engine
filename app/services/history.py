from __future__ import annotations

import asyncio
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable


# HeyGen free tier caps photo avatars at 3, so we cache talking_photo_id by
# md5 of the image bytes — same selfie = same id, no new slot consumed.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    kind        TEXT NOT NULL,
    params      TEXT NOT NULL,
    result_text TEXT,
    result_file TEXT,
    model       TEXT,
    extra       TEXT
);

CREATE INDEX IF NOT EXISTS idx_history_created ON history(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_kind ON history(kind);

CREATE TABLE IF NOT EXISTS heygen_photo_avatar_cache (
    image_hash       TEXT PRIMARY KEY,
    talking_photo_id TEXT NOT NULL,
    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


class HistoryStore:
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

    def _save_sync(
        self,
        kind: str,
        params: dict,
        *,
        result_text: str | None = None,
        result_file: str | None = None,
        model: str | None = None,
        extra: dict | None = None,
    ) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO history (kind, params, result_text, result_file, model, extra)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    kind,
                    json.dumps(params, ensure_ascii=False),
                    result_text,
                    result_file,
                    model,
                    json.dumps(extra, ensure_ascii=False) if extra else None,
                ),
            )
            return cur.lastrowid

    def _list_sync(
        self, limit: int = 50, kind: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if kind:
                rows = conn.execute(
                    "SELECT * FROM history WHERE kind = ? "
                    "ORDER BY created_at DESC LIMIT ?",
                    (kind, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM history ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [_row_to_dict(r) for r in rows]

    def _get_sync(self, entry_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM history WHERE id = ?", (entry_id,),
            ).fetchone()
            return _row_to_dict(row) if row else None

    def _delete_sync(self, entry_id: int) -> bool:
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
            return cur.rowcount > 0

    async def save(
        self,
        kind: str,
        params: dict,
        *,
        result_text: str | None = None,
        result_file: str | None = None,
        model: str | None = None,
        extra: dict | None = None,
    ) -> int:
        return await asyncio.to_thread(
            self._save_sync, kind, params,
            result_text=result_text, result_file=result_file,
            model=model, extra=extra,
        )

    async def list(self, limit: int = 50, kind: str | None = None) -> list[dict[str, Any]]:
        return await asyncio.to_thread(self._list_sync, limit, kind)

    async def get(self, entry_id: int) -> dict[str, Any] | None:
        return await asyncio.to_thread(self._get_sync, entry_id)

    async def delete(self, entry_id: int) -> bool:
        return await asyncio.to_thread(self._delete_sync, entry_id)

    def _get_cached_photo_avatar_sync(self, image_hash: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT talking_photo_id FROM heygen_photo_avatar_cache "
                "WHERE image_hash = ?",
                (image_hash,),
            ).fetchone()
        return row["talking_photo_id"] if row else None

    def _cache_photo_avatar_sync(
        self, image_hash: str, talking_photo_id: str,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO heygen_photo_avatar_cache "
                "(image_hash, talking_photo_id) VALUES (?, ?)",
                (image_hash, talking_photo_id),
            )

    async def get_cached_photo_avatar(self, image_hash: str) -> str | None:
        return await asyncio.to_thread(
            self._get_cached_photo_avatar_sync, image_hash,
        )

    async def cache_photo_avatar(
        self, image_hash: str, talking_photo_id: str,
    ) -> None:
        await asyncio.to_thread(
            self._cache_photo_avatar_sync, image_hash, talking_photo_id,
        )


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    if d.get("params"):
        try:
            d["params"] = json.loads(d["params"])
        except Exception:
            pass
    if d.get("extra"):
        try:
            d["extra"] = json.loads(d["extra"])
        except Exception:
            pass
    return d


_default_store: HistoryStore | None = None


def get_default_store() -> HistoryStore:
    global _default_store
    if _default_store is None:
        from app.config import get_settings
        cfg = get_settings()
        _default_store = HistoryStore(cfg.OUTPUTS_DIR / "history.db")
    return _default_store
