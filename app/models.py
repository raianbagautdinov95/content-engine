from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


Language = Literal["ru", "en"]
TextKind = Literal["caption", "hook", "hashtags", "script"]
ImageFormat = Literal["square", "portrait", "story"]
ImageEngine = Literal["pillow", "dalle"]


class TextGenRequest(BaseModel):
    kind: TextKind
    topic: str = Field(..., min_length=2)
    language: Language = Field(default="ru")
    extra: dict[str, str] = Field(default_factory=dict)


class TextGenResponse(BaseModel):
    kind: TextKind
    language: Language
    text: str
    model: str = Field(default="")


class ImageGenRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    subtitle: str = Field(default="", max_length=300)
    format: ImageFormat = Field(default="portrait")
    background_color: str = Field(default="#0F172A")
    text_color: str = Field(default="#F8FAFC")
    language: Language = Field(default="ru")
    engine: ImageEngine = Field(default="pillow")


class VideoGenRequest(BaseModel):
    topic: str = Field(..., min_length=4, max_length=400)
    language: Language = Field(default="ru")


VideoAiModel = Literal["wan", "kling", "veo"]


class VideoAiRequest(BaseModel):
    prompt: str = Field(..., min_length=4, max_length=600)
    model: VideoAiModel = Field(default="wan")
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = Field(default="9:16")
    duration_seconds: int = Field(default=5, ge=3, le=10)


class ContentPackage(BaseModel):
    repo: str
    language: Language
    script: str | None = None
    voice_path: Path | None = None
    shots_dir: Path | None = None
    video_path: Path | None = None


class PipelineRequest(BaseModel):
    topic: str = Field(..., min_length=4, max_length=400)
    language: Language = Field(default="ru")
    image_format: ImageFormat = Field(default="portrait")
    image_engine: ImageEngine = Field(default="dalle")
    background_color: str = Field(default="#0F172A")
    text_color: str = Field(default="#F8FAFC")
    with_avatar: bool = Field(default=False)
    avatar_id: str = Field(default="")
    voice_id: str = Field(default="")
    tone: str = Field(default="", max_length=400)
    with_ai_clip: bool = Field(default=False)
    ai_clip_model: VideoAiModel = Field(default="wan")
    ai_clip_aspect: Literal["9:16", "16:9", "1:1"] = Field(default="9:16")
    ai_clip_duration: int = Field(default=5, ge=3, le=10)


class TalkingHeadRequest(BaseModel):
    script: str = Field(..., min_length=10, max_length=4000)
    avatar_id: str = Field(..., min_length=4)
    voice_id: str = Field(..., min_length=4)
    width: int = Field(default=720, ge=480, le=1920)
    height: int = Field(default=1280, ge=480, le=1920)


PublishMediaType = Literal["IMAGE", "VIDEO", "REELS"]


class PublishRequest(BaseModel):
    media_type: PublishMediaType
    caption: str = Field(default="", max_length=2200)
    image_url: str | None = None
    video_url: str | None = None


class PublishResult(BaseModel):
    media_id: str
    media_type: str
    permalink: str = ""
    published_at: str = ""
    is_mock: bool = False


def _mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:3]}…{value[-4:]}"


class SettingsView(BaseModel):
    llm_model: str
    has_llm_key: bool
    llm_key_preview: str

    has_elevenlabs_key: bool
    elevenlabs_key_preview: str
    elevenlabs_voice_id_ru: str
    elevenlabs_voice_id_en: str

    has_heygen_key: bool
    heygen_key_preview: str

    has_fal_key: bool = False
    fal_key_preview: str = ""

    has_instagram_token: bool
    instagram_token_preview: str
    instagram_user_id: str


class SettingsUpdate(BaseModel):
    llm_api_key: str | None = None
    llm_model: str | None = None
    elevenlabs_api_key: str | None = None
    elevenlabs_voice_id_ru: str | None = None
    elevenlabs_voice_id_en: str | None = None
    heygen_api_key: str | None = None
    fal_api_key: str | None = None
    instagram_user_id: str | None = None
    instagram_access_token: str | None = None
