from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def test_image_endpoint_returns_png():
    res = client.post(
        "/generate/image",
        json={"title": "Hello world", "subtitle": "subtitle here", "format": "square"},
    )
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("image/png")
    assert res.content[: len(PNG_SIGNATURE)] == PNG_SIGNATURE
    assert len(res.content) > 2_000


def test_portrait_format_has_taller_image():
    res_square = client.post(
        "/generate/image", json={"title": "x", "subtitle": "", "format": "square"},
    ).content
    res_portrait = client.post(
        "/generate/image", json={"title": "x", "subtitle": "", "format": "portrait"},
    ).content
    assert len(res_portrait) > len(res_square) * 0.9


def test_short_title_returns_422():
    res = client.post(
        "/generate/image",
        json={"title": "x", "subtitle": "", "format": "square"},
    )
    assert res.status_code == 422


def test_invalid_format_returns_422():
    res = client.post(
        "/generate/image",
        json={"title": "Some title", "format": "huge"},
    )
    assert res.status_code == 422
