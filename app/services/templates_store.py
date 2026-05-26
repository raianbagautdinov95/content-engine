from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional


_SCHEMA = """
CREATE TABLE IF NOT EXISTS templates (
    id              TEXT PRIMARY KEY,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    emoji           TEXT NOT NULL DEFAULT '✨',
    category        TEXT NOT NULL DEFAULT 'general',
    slot_count      INTEGER NOT NULL DEFAULT 5,
    per_slot_seconds REAL NOT NULL DEFAULT 1.5,
    aspect          TEXT NOT NULL DEFAULT '9:16',
    transitions     TEXT NOT NULL DEFAULT '[]',
    filter          TEXT NOT NULL DEFAULT '',
    music_id        TEXT NOT NULL DEFAULT '',
    caption_style   TEXT NOT NULL DEFAULT 'tiktok',
    preview_url     TEXT NOT NULL DEFAULT '',
    thumbnail_url   TEXT NOT NULL DEFAULT '',
    author_handle   TEXT NOT NULL DEFAULT 'twin',
    is_community    INTEGER NOT NULL DEFAULT 0,
    is_approved     INTEGER NOT NULL DEFAULT 1,
    view_count      INTEGER NOT NULL DEFAULT 0,
    like_count      INTEGER NOT NULL DEFAULT 0,
    use_count       INTEGER NOT NULL DEFAULT 0,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_templates_category ON templates(category);
CREATE INDEX IF NOT EXISTS idx_templates_views ON templates(view_count DESC);
CREATE INDEX IF NOT EXISTS idx_templates_community ON templates(is_community, is_approved);
"""


class TemplatesStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._lock = asyncio.Lock()
        with self._conn() as c:
            c.executescript(_SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    async def list_trending(
        self,
        *,
        category: Optional[str] = None,
        community_only: bool = False,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        def _q():
            sql = "SELECT * FROM templates WHERE is_approved = 1"
            params: list[Any] = []
            if category:
                sql += " AND category = ?"
                params.append(category)
            if community_only:
                sql += " AND is_community = 1"
            sql += " ORDER BY view_count DESC, created_at DESC LIMIT ?"
            params.append(limit)
            with self._conn() as c:
                cur = c.execute(sql, params)
                return [_row_to_dict(r) for r in cur.fetchall()]
        return await asyncio.to_thread(_q)

    async def get_by_id(self, template_id: str) -> Optional[dict[str, Any]]:
        def _q():
            with self._conn() as c:
                cur = c.execute(
                    "SELECT * FROM templates WHERE id = ?",
                    (template_id,),
                )
                row = cur.fetchone()
                return _row_to_dict(row) if row else None
        return await asyncio.to_thread(_q)

    async def insert(self, template: dict[str, Any]) -> dict[str, Any]:
        async with self._lock:
            def _q():
                with self._conn() as c:
                    c.execute(
                        """
                        INSERT OR REPLACE INTO templates (
                            id, title, description, emoji, category,
                            slot_count, per_slot_seconds, aspect,
                            transitions, filter, music_id, caption_style,
                            preview_url, thumbnail_url,
                            author_handle, is_community, is_approved,
                            view_count, like_count, use_count
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            template["id"],
                            template.get("title", ""),
                            template.get("description", ""),
                            template.get("emoji", "✨"),
                            template.get("category", "general"),
                            int(template.get("slot_count", 5)),
                            float(template.get("per_slot_seconds", 1.5)),
                            template.get("aspect", "9:16"),
                            json.dumps(template.get("transitions", [])),
                            template.get("filter", ""),
                            template.get("music_id", ""),
                            template.get("caption_style", "tiktok"),
                            template.get("preview_url", ""),
                            template.get("thumbnail_url", ""),
                            template.get("author_handle", "twin"),
                            1 if template.get("is_community") else 0,
                            1 if template.get("is_approved", True) else 0,
                            int(template.get("view_count", 0)),
                            int(template.get("like_count", 0)),
                            int(template.get("use_count", 0)),
                        ),
                    )
                    cur = c.execute(
                        "SELECT * FROM templates WHERE id = ?",
                        (template["id"],),
                    )
                    return _row_to_dict(cur.fetchone())
            return await asyncio.to_thread(_q)

    async def increment(
        self, template_id: str, field: str, by: int = 1,
    ) -> None:
        # Whitelist columns so the endpoint can't write to arbitrary ones.
        if field not in ("view_count", "like_count", "use_count"):
            return
        async with self._lock:
            def _q():
                with self._conn() as c:
                    c.execute(
                        f"UPDATE templates SET {field} = {field} + ?, "
                        f"updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                        (by, template_id),
                    )
            await asyncio.to_thread(_q)

    async def delete(self, template_id: str) -> None:
        async with self._lock:
            def _q():
                with self._conn() as c:
                    c.execute(
                        "DELETE FROM templates WHERE id = ?",
                        (template_id,),
                    )
            await asyncio.to_thread(_q)


def _row_to_dict(row) -> dict[str, Any]:
    if row is None:
        return {}
    d = {k: row[k] for k in row.keys()}
    try:
        d["transitions"] = json.loads(d.get("transitions") or "[]")
    except (ValueError, TypeError):
        d["transitions"] = []
    d["is_community"] = bool(d.get("is_community"))
    d["is_approved"] = bool(d.get("is_approved", 1))
    return d


_default: Optional[TemplatesStore] = None


def get_default_store() -> TemplatesStore:
    global _default
    if _default is None:
        from app.config import get_settings
        outputs = Path(get_settings().OUTPUTS_DIR)
        outputs.mkdir(parents=True, exist_ok=True)
        _default = TemplatesStore(outputs / "templates.db")
        try:
            asyncio.get_event_loop()
        except RuntimeError:
            pass
    return _default


SYSTEM_SEEDS: list[dict[str, Any]] = [
    {
        "id": "sys_sunset_aesthetic",
        "title": "Sunset aesthetic",
        "description": "Warm-toned slideshow with slow zoom-in transitions.",
        "emoji": "🌅",
        "category": "photo",
        "slot_count": 6, "per_slot_seconds": 1.5,
        "transitions": ["zoom_in", "fade"],
        "filter": "warm_film",
        "music_id": "lofi",
        "caption_style": "minimal",
        "author_handle": "twin",
        "is_community": False,
        "view_count": 1287,
    },
    {
        "id": "sys_hype_reel",
        "title": "Hype reel",
        "description": "Fast cuts, punchy captions, hype music.",
        "emoji": "🔥",
        "category": "reels",
        "slot_count": 9, "per_slot_seconds": 0.6,
        "transitions": ["zoom_in"],
        "filter": "",
        "music_id": "hype",
        "caption_style": "mrbeast",
        "author_handle": "twin",
        "is_community": False,
        "view_count": 2156,
    },
    {
        "id": "sys_product_ad",
        "title": "Product ad",
        "description": "Clean product showcase with calm music.",
        "emoji": "🛍️",
        "category": "product",
        "slot_count": 5, "per_slot_seconds": 2.0,
        "transitions": ["fade"],
        "filter": "",
        "music_id": "calm",
        "caption_style": "reels",
        "author_handle": "twin",
        "is_community": False,
        "view_count": 894,
    },
    {
        "id": "sys_story_grid",
        "title": "Story collage",
        "description": "Mosaic of photos that animates in piece by piece.",
        "emoji": "✨",
        "category": "stories",
        "slot_count": 4, "per_slot_seconds": 2.0,
        "transitions": ["fade"],
        "filter": "",
        "music_id": "lofi",
        "caption_style": "minimal",
        "author_handle": "twin",
        "is_community": False,
        "view_count": 612,
    },
    {
        "id": "sys_pov_drop",
        "title": "POV drop",
        "description": "First-person walking shots with epic music.",
        "emoji": "🚶",
        "category": "reels",
        "slot_count": 8, "per_slot_seconds": 1.0,
        "transitions": ["zoom_in", "fade"],
        "filter": "",
        "music_id": "epic",
        "caption_style": "tiktok",
        "author_handle": "twin",
        "is_community": False,
        "view_count": 1431,
    },
]


async def ensure_seeded(store: TemplatesStore) -> None:
    existing = await store.list_trending(limit=1)
    if existing:
        return
    for seed in SYSTEM_SEEDS:
        await store.insert(seed)
