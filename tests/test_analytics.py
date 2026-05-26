from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_ig_client
from app.main import app
from app.services import analytics
from app.services.instagram import MockInstagramClient


client = TestClient(app)


def test_social_instagram_returns_mock_when_no_key():
    res = client.get("/social/instagram?limit=4")
    assert res.status_code == 200
    body = res.json()
    assert body["is_mock"] is True
    assert "account" in body
    assert "posts" in body
    assert len(body["posts"]) == 4
    assert body["account"]["username"] == "demo.creator"


def test_social_instagram_rejects_bad_limit():
    res = client.get("/social/instagram?limit=0")
    assert res.status_code == 400
    res = client.get("/social/instagram?limit=999")
    assert res.status_code == 400


def test_social_instagram_includes_per_post_insights():
    res = client.get("/social/instagram?limit=3")
    body = res.json()
    for post in body["posts"]:
        assert "insights" in post
        assert "impressions" in post["insights"]
        assert "likes" in post["insights"]


@pytest.mark.asyncio
async def test_fetch_instagram_combines_account_media_insights():
    cli = MockInstagramClient(seed=7)
    out = await analytics.fetch_instagram(cli, limit=2)
    assert out["is_mock"] is True
    assert out["account"]["followers_count"] > 0
    assert len(out["posts"]) == 2
    for p in out["posts"]:
        assert "insights" in p
        assert isinstance(p["insights"]["impressions"], int)


@pytest.mark.asyncio
async def test_fetch_instagram_swallows_insights_errors():
    class _BrokenInsights(MockInstagramClient):
        async def get_media_insights(self, media_id):
            raise RuntimeError("boom")

    out = await analytics.fetch_instagram(_BrokenInsights(), limit=2)
    assert len(out["posts"]) == 2
    for p in out["posts"]:
        assert p["insights"] == {}


def test_endpoint_uses_injected_client():
    class _Stub(MockInstagramClient):
        async def get_account_info(self):
            return {"username": "stubbed", "followers_count": 1, "media_count": 0}

    app.dependency_overrides[get_ig_client] = lambda: _Stub()
    try:
        res = client.get("/social/instagram?limit=1")
        assert res.status_code == 200
        assert res.json()["account"]["username"] == "stubbed"
    finally:
        app.dependency_overrides.clear()
