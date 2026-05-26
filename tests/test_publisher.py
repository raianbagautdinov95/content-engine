from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_ig_publisher
from app.main import app
from app.services.publisher import GraphIgPublisher, MockIgPublisher


client = TestClient(app)


def test_publish_image_with_mock_returns_synthetic_id():
    res = client.post(
        "/social/publish",
        json={
            "media_type": "IMAGE",
            "caption": "test caption",
            "image_url": "https://example.com/cat.png",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["is_mock"] is True
    assert body["media_id"].startswith("mock_")
    assert body["media_type"] == "IMAGE"


def test_publish_video_requires_video_url():
    res = client.post(
        "/social/publish",
        json={"media_type": "VIDEO", "caption": "x"},
    )
    assert res.status_code == 400
    assert "video_url" in res.json()["detail"]


def test_publish_image_requires_image_url():
    res = client.post(
        "/social/publish",
        json={"media_type": "IMAGE", "caption": "x"},
    )
    assert res.status_code == 400


def test_publish_reels_with_mock_works():
    res = client.post(
        "/social/publish",
        json={
            "media_type": "REELS",
            "caption": "reels caption",
            "video_url": "https://example.com/short.mp4",
        },
    )
    assert res.status_code == 200
    assert res.json()["media_type"] == "REELS"


def test_publisher_DI_override():
    custom = MockIgPublisher()
    app.dependency_overrides[get_ig_publisher] = lambda: custom
    try:
        res = client.post(
            "/social/publish",
            json={
                "media_type": "IMAGE",
                "caption": "first",
                "image_url": "https://example.com/a.png",
            },
        )
        assert res.status_code == 200
        assert len(custom.log) == 1
        assert custom.log[0]["caption"] == "first"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_graph_publisher_image_happy_path():
    calls: list[tuple[str, dict]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        params = dict(req.url.params)
        calls.append((path, params))
        if path.endswith("/me_id/media"):
            return httpx.Response(200, json={"id": "container_42"})
        if path.endswith("/me_id/media_publish"):
            return httpx.Response(200, json={"id": "media_99"})
        if path == "/v21.0/media_99":
            return httpx.Response(200, json={
                "id": "media_99",
                "media_type": "IMAGE",
                "permalink": "https://instagram.com/p/abc",
                "timestamp": "2026-05-16T12:00:00+0000",
            })
        return httpx.Response(404, text=f"unexpected {path}")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as cli:
        pub = GraphIgPublisher("me_id", "tok", http_client=cli)
        out = await pub.publish(
            "IMAGE", "hi", image_url="https://x/y.png", video_url=None,
        )
    assert out["media_id"] == "media_99"
    assert out["permalink"].startswith("https://instagram.com/")
    container_call = [c for c in calls if c[0].endswith("/me_id/media")][0]
    assert container_call[1]["image_url"] == "https://x/y.png"
    assert container_call[1]["caption"] == "hi"


@pytest.mark.asyncio
async def test_graph_publisher_video_polls_until_finished():
    statuses = ["IN_PROGRESS", "IN_PROGRESS", "FINISHED"]

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path.endswith("/u/media"):
            return httpx.Response(200, json={"id": "c_v"})
        if path == "/v21.0/c_v":
            return httpx.Response(200, json={"status_code": statuses.pop(0)})
        if path.endswith("/u/media_publish"):
            return httpx.Response(200, json={"id": "m_v"})
        if path == "/v21.0/m_v":
            return httpx.Response(200, json={
                "id": "m_v", "media_type": "VIDEO",
                "permalink": "https://instagram.com/p/v",
                "timestamp": "2026-05-16T12:00:00+0000",
            })
        return httpx.Response(404, text=f"unexpected {path}")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as cli:
        pub = GraphIgPublisher(
            "u", "tok", http_client=cli,
            video_poll_every=0.0, video_max_wait=5.0,
        )
        out = await pub.publish(
            "VIDEO", "v caption", image_url=None, video_url="https://x/m.mp4",
        )
    assert out["media_id"] == "m_v"
    assert statuses == []


@pytest.mark.asyncio
async def test_graph_publisher_401_raises_permission():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="bad token")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as cli:
        pub = GraphIgPublisher("u", "bad", http_client=cli)
        with pytest.raises(PermissionError):
            await pub.publish("IMAGE", "x", "https://x/a.png", None)
