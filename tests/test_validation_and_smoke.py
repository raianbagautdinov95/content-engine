import io

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_text_gen_rejects_short_topic(client):
    r = client.post(
        "/generate/text",
        json={"kind": "caption", "topic": "x", "language": "ru"},
    )
    assert r.status_code == 422


def test_image_gen_rejects_short_title(client):
    r = client.post(
        "/generate/image",
        json={"title": "x", "format": "portrait"},
    )
    assert r.status_code == 422


def test_pipeline_post_rejects_short_topic(client):
    r = client.post(
        "/pipeline/post",
        json={"topic": "ab", "language": "ru"},
    )
    assert r.status_code == 422


def test_video_ai_rejects_short_prompt(client):
    r = client.post(
        "/generate/video_ai",
        json={"prompt": "x", "model": "wan"},
    )
    assert r.status_code in (400, 422)


def test_repurpose_rejects_empty_platforms(client):
    r = client.post("/repurpose", json={
        "text": "Long enough sample text for repurpose.",
        "platforms": [],
        "language": "ru",
    })
    assert r.status_code == 400


def test_repurpose_rejects_unknown_platform(client):
    r = client.post("/repurpose", json={
        "text": "Long enough sample text for repurpose.",
        "platforms": ["myspace"],
        "language": "ru",
    })
    assert r.status_code == 400


def test_repurpose_rejects_short_text(client):
    r = client.post("/repurpose", json={
        "text": "x",
        "platforms": ["twitter"],
        "language": "ru",
    })
    assert r.status_code == 400


def test_schedule_create_rejects_missing_when(client):
    r = client.post("/schedule", json={
        "media_type": "IMAGE",
        "image_path": "/tmp/x.png",
        "caption": "test",
    })
    assert r.status_code == 400


def test_schedule_create_rejects_unknown_media_type(client):
    r = client.post("/schedule", json={
        "scheduled_at": "2030-01-01T00:00:00",
        "media_type": "STORIES",
        "image_path": "/tmp/x.png",
    })
    assert r.status_code == 400


def test_schedule_create_rejects_bad_datetime(client):
    r = client.post("/schedule", json={
        "scheduled_at": "tomorrow at noon",
        "media_type": "IMAGE",
        "image_path": "/tmp/x.png",
    })
    assert r.status_code == 400


def test_photo_avatar_rejects_missing_image(client):
    r = client.post(
        "/generate/photo_avatar",
        data={"script": "Hello world from test", "voice_id": "v1234"},
    )
    assert r.status_code == 422


def test_photo_avatar_rejects_tiny_image(client):
    tiny = io.BytesIO(b"\x89PNG\r\n\x1a\n")
    r = client.post(
        "/generate/photo_avatar",
        files={"image": ("tiny.png", tiny, "image/png")},
        data={
            "script": "Hello world from test",
            "voice_id": "v1234",
        },
    )
    assert r.status_code == 400


def test_history_list_returns_200(client):
    r = client.get("/history?limit=5")
    assert r.status_code == 200
    body = r.json()
    assert "entries" in body or "items" in body


def test_schedule_list_returns_200(client):
    r = client.get("/schedule")
    assert r.status_code == 200
    assert "items" in r.json()


def test_unknown_route_returns_404(client):
    r = client.get("/does-not-exist")
    assert r.status_code == 404
