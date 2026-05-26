from __future__ import annotations

import asyncio
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_llm, get_store
from app.config import Settings
from app.main import app
from app.models import VideoGenRequest
from app.pipeline import run_video_pipeline
from app.services import voice as voice_service
from app.services.jobs import JobStore
from app.services.slides import split_sentences


class _FakeLlm:
    name = "fake"
    async def complete(self, system: str, user: str) -> str:
        return (
            "Hook sentence here. "
            "Body sentence two. "
            "Closing call to action!"
        )


@pytest.fixture
def store_and_llm():
    store = JobStore()
    llm = _FakeLlm()
    app.dependency_overrides[get_store] = lambda: store
    app.dependency_overrides[get_llm] = lambda: llm
    yield store, llm
    app.dependency_overrides.clear()


client = TestClient(app)


def test_post_generate_video_returns_job_id(store_and_llm, monkeypatch):
    async def _fake_compose(vp, sp, od):
        out = Path(od) / "fake.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\x00\x00")
        return out

    monkeypatch.setattr("app.services.video.compose", _fake_compose)

    res = client.post("/generate/video", json={"topic": "async python", "language": "en"})
    assert res.status_code == 200
    body = res.json()
    assert "job_id" in body
    assert isinstance(body["job_id"], str)


def test_jobs_get_unknown_returns_404(store_and_llm):
    res = client.get("/jobs/does-not-exist")
    assert res.status_code == 404


def test_jobs_get_video_when_not_ready_returns_409(store_and_llm):
    store, _ = store_and_llm
    job = asyncio.get_event_loop().run_until_complete(store.create())
    res = client.get(f"/jobs/{job.id}/video")
    assert res.status_code == 409


def test_invalid_request_returns_422(store_and_llm):
    res = client.post("/generate/video", json={"topic": "x"})
    assert res.status_code == 422


@pytest.mark.asyncio
async def test_pipeline_happy_path_with_mocked_heavy_parts(tmp_path, monkeypatch):
    settings = Settings(OUTPUTS_DIR=tmp_path)

    async def _fake_compose(vp, sp, od):
        out = Path(od) / "video.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"\x00\x00MP4")
        return out

    monkeypatch.setattr("app.services.video.compose", _fake_compose)

    store = JobStore()
    job = await store.create()

    await run_video_pipeline(
        store, job.id, VideoGenRequest(topic="hello world", language="en"),
        _FakeLlm(), settings,
    )

    refreshed = await store.get(job.id)
    assert refreshed is not None
    assert refreshed.status == "done", refreshed.error
    assert refreshed.progress == 1.0
    assert refreshed.result is not None
    assert "video_path" in refreshed.result
    assert "script" in refreshed.result
    assert "Hook sentence" in refreshed.result["script"]


@pytest.mark.asyncio
async def test_pipeline_failure_flips_status_to_failed(tmp_path, monkeypatch):
    settings = Settings(OUTPUTS_DIR=tmp_path)

    async def _bad_compose(*a, **kw):
        raise RuntimeError("ffmpeg exploded")

    monkeypatch.setattr("app.services.video.compose", _bad_compose)

    store = JobStore()
    job = await store.create()
    await run_video_pipeline(
        store, job.id, VideoGenRequest(topic="anything goes", language="en"),
        _FakeLlm(), settings,
    )

    refreshed = await store.get(job.id)
    assert refreshed.status == "failed"
    assert "ffmpeg" in (refreshed.error or "")


@pytest.mark.asyncio
async def test_voice_silent_wav_when_no_key(tmp_path):
    settings = Settings(OUTPUTS_DIR=tmp_path)
    path = await voice_service.synthesize(
        "one two three four five six seven eight nine ten",
        "en", settings, tmp_path,
    )
    assert path.exists()
    assert path.suffix == ".wav"
    with wave.open(str(path), "rb") as w:
        assert w.getnchannels() == 1
        assert w.getsampwidth() == 2
        assert w.getnframes() / w.getframerate() >= 5.0


def test_split_sentences_keeps_order():
    s = "Foo bar. Baz! Quux? Final"
    assert split_sentences(s) == ["Foo bar.", "Baz!", "Quux?", "Final"]


def test_split_sentences_handles_empty():
    assert split_sentences("") == []
