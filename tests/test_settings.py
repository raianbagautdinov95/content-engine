from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import DEFAULT_ENV_FILE, invalidate_settings
from app.main import app
from app.services import settings_persist


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("")
    monkeypatch.setattr("app.api.routes.DEFAULT_ENV_FILE", env_file)
    monkeypatch.setattr("app.config.DEFAULT_ENV_FILE", env_file)
    from pydantic_settings import SettingsConfigDict
    from app.config import Settings
    Settings.model_config = SettingsConfigDict(
        env_file=env_file,
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
    invalidate_settings()
    yield env_file
    invalidate_settings()


client = TestClient(app)


def test_get_settings_returns_sanitized_view(isolated_env):
    res = client.get("/settings")
    assert res.status_code == 200
    body = res.json()
    assert body["has_llm_key"] is False
    assert body["llm_key_preview"] == ""
    assert "LLM_API_KEY" not in body


def test_put_settings_writes_env_and_reflects_in_get(isolated_env):
    res = client.put(
        "/settings",
        json={
            "llm_api_key": "sk-abcdef0123456789",
            "llm_model": "gpt-4o",
            "elevenlabs_voice_id_ru": "voice_ru_001",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["has_llm_key"] is True
    assert body["llm_model"] == "gpt-4o"
    assert body["elevenlabs_voice_id_ru"] == "voice_ru_001"
    assert "sk-abcdef0123456789" not in str(body)
    assert "sk-" in body["llm_key_preview"]
    assert body["llm_key_preview"].endswith("6789")

    content = isolated_env.read_text()
    assert "LLM_API_KEY=sk-abcdef0123456789" in content
    assert "LLM_MODEL=gpt-4o" in content


def test_put_settings_preserves_existing_keys_and_comments(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# top comment\n"
        "LLM_API_KEY=old_key\n"
        "UNRELATED=stays\n"
        "# bottom comment\n"
    )
    settings_persist.update_env(env_file, {"LLM_API_KEY": "new_key"})
    text = env_file.read_text()
    assert "# top comment" in text
    assert "# bottom comment" in text
    assert "UNRELATED=stays" in text
    assert "LLM_API_KEY=new_key" in text
    assert "old_key" not in text


def test_put_settings_appends_new_keys(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=gpt-4o-mini\n")
    settings_persist.update_env(env_file, {"ELEVENLABS_VOICE_ID_RU": "ru1"})
    text = env_file.read_text()
    assert "LLM_MODEL=gpt-4o-mini" in text
    assert "ELEVENLABS_VOICE_ID_RU=ru1" in text


def test_unknown_keys_are_ignored(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("")
    settings_persist.update_env(env_file, {"EVIL_KEY": "haha"})
    assert "EVIL_KEY" not in env_file.read_text()
