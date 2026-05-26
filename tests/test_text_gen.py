from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes import get_llm
from app.services.llm import LlmProvider


class _RecordingLlm:
    name: str = "test-fake"

    def __init__(self, reply: str = "ok") -> None:
        self.reply = reply
        self.last_system: str | None = None
        self.last_user: str | None = None

    async def complete(self, system: str, user: str) -> str:
        self.last_system = system
        self.last_user = user
        return self.reply


@pytest.fixture
def llm_recorder():
    rec = _RecordingLlm(reply="GENERATED")
    app.dependency_overrides[get_llm] = lambda: rec
    yield rec
    app.dependency_overrides.clear()


client = TestClient(app)


def test_caption_endpoint(llm_recorder):
    res = client.post(
        "/generate/text",
        json={"kind": "caption", "topic": "Python async", "language": "en"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["kind"] == "caption"
    assert body["language"] == "en"
    assert body["text"] == "GENERATED"
    assert body["model"] == "test-fake"
    assert "caption" in llm_recorder.last_system.lower()
    assert "Python async" in llm_recorder.last_user


def test_each_kind_builds_distinct_system_prompt(llm_recorder):
    seen: set[str] = set()
    for kind in ("caption", "hook", "hashtags", "script"):
        client.post(
            "/generate/text",
            json={"kind": kind, "topic": "topic", "language": "ru"},
        )
        seen.add(llm_recorder.last_system)
    assert len(seen) == 4


def test_extra_context_lands_in_user_prompt(llm_recorder):
    client.post(
        "/generate/text",
        json={
            "kind": "hook",
            "topic": "FastAPI",
            "language": "ru",
            "extra": {"audience": "backend devs", "tone": "playful"},
        },
    )
    assert "audience: backend devs" in llm_recorder.last_user
    assert "tone: playful" in llm_recorder.last_user


def test_invalid_kind_returns_422(llm_recorder):
    res = client.post(
        "/generate/text",
        json={"kind": "nope", "topic": "x", "language": "en"},
    )
    assert res.status_code == 422


def test_topic_too_short_returns_422(llm_recorder):
    res = client.post(
        "/generate/text",
        json={"kind": "caption", "topic": "x", "language": "en"},
    )
    assert res.status_code == 422


def test_llm_permission_error_maps_to_401(llm_recorder):
    class _BadKey:
        name = "x"
        async def complete(self, s, u):
            raise PermissionError("bad key")
    app.dependency_overrides[get_llm] = lambda: _BadKey()
    res = client.post(
        "/generate/text",
        json={"kind": "caption", "topic": "anything", "language": "en"},
    )
    assert res.status_code == 401
