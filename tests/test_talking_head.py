from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_store
from app.config import Settings, invalidate_settings
from app.main import app
from app.models import TalkingHeadRequest
from app.services import heygen
from app.services.jobs import JobStore
from app.talking_head_pipeline import run as run_talking_head


client = TestClient(app)


def test_endpoint_rejects_when_no_heygen_key(monkeypatch):
    monkeypatch.setenv("HEYGEN_API_KEY", "")
    invalidate_settings()
    res = client.post(
        "/generate/talking_head",
        json={
            "script": "Hello there, this is a test of length over ten chars.",
            "avatar_id": "avatar_test",
            "voice_id": "voice_test",
        },
    )
    assert res.status_code == 400
    assert "HEYGEN_API_KEY" in res.json()["detail"]


def test_endpoint_validates_input():
    res = client.post(
        "/generate/talking_head",
        json={"script": "short", "avatar_id": "x", "voice_id": "y"},
    )
    assert res.status_code == 422


class _MockTransport(httpx.MockTransport):
    pass


@pytest.mark.asyncio
async def test_create_video_parses_video_id():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["X-Api-Key"] == "sk-h"
        assert req.url.path == "/v2/video/generate"
        return httpx.Response(200, json={"data": {"video_id": "vid_42"}})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as cli:
        vid = await heygen.create_video(
            "sk-h", "hello there world this is talking",
            "avatar_x", "voice_y", http_client=cli,
        )
        assert vid == "vid_42"


@pytest.mark.asyncio
async def test_create_video_401():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="bad key")
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as cli:
        with pytest.raises(heygen.HeygenError, match="401"):
            await heygen.create_video("bad", "hello there world", "a", "v", http_client=cli)


@pytest.mark.asyncio
async def test_get_status_extracts_data_section():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/v1/video_status.get"
        return httpx.Response(200, json={
            "data": {"status": "completed", "video_url": "https://x/y.mp4"}
        })
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as cli:
        data = await heygen.get_status("k", "v", http_client=cli)
        assert data["status"] == "completed"
        assert data["video_url"].endswith(".mp4")


@pytest.mark.asyncio
async def test_render_and_wait_happy_path(tmp_path, monkeypatch):
    seq = ["processing", "completed"]

    async def fake_create(*a, **kw):
        return "vid_1"

    async def fake_status(*a, **kw):
        s = seq.pop(0) if seq else "completed"
        return {"status": s, "video_url": "https://x/v.mp4"}

    async def fake_download(url, out_path, **kw):
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_bytes(b"\x00\x00MP4")
        return out_path

    monkeypatch.setattr(heygen, "create_video", fake_create)
    monkeypatch.setattr(heygen, "get_status", fake_status)
    monkeypatch.setattr(heygen, "download_video", fake_download)

    out = tmp_path / "out.mp4"
    path = await heygen.render_and_wait(
        "k", "Hello world this is talking", "a", "v", out, poll_every=0.0, max_wait=5.0,
    )
    assert path == out
    assert out.exists()


@pytest.fixture
def isolated_store():
    store = JobStore()
    app.dependency_overrides[get_store] = lambda: store
    yield store
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_pipeline_completes_when_heygen_succeeds(tmp_path, monkeypatch):
    settings = Settings(OUTPUTS_DIR=tmp_path, HEYGEN_API_KEY="sk-h")

    async def fake_render(*a, **kw):
        out = kw.get("out_path")
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_bytes(b"\x00MP4")
        return out

    monkeypatch.setattr(heygen, "render_and_wait", fake_render)

    store = JobStore()
    job = await store.create()
    req = TalkingHeadRequest(
        script="Hello this is a talking head test script.",
        avatar_id="avatar1", voice_id="voice1",
    )
    await run_talking_head(store, job.id, req, settings)

    j = await store.get(job.id)
    assert j.status == "done"
    assert j.progress == 1.0
    assert "video_path" in (j.result or {})


@pytest.mark.asyncio
async def test_pipeline_fails_without_heygen_key(tmp_path):
    settings = Settings(OUTPUTS_DIR=tmp_path, HEYGEN_API_KEY="")
    store = JobStore()
    job = await store.create()
    req = TalkingHeadRequest(
        script="Hello this is a talking head test script.",
        avatar_id="avatar1", voice_id="voice1",
    )
    await run_talking_head(store, job.id, req, settings)
    j = await store.get(job.id)
    assert j.status == "failed"
    assert "HEYGEN_API_KEY" in (j.error or "")
