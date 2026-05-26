from __future__ import annotations

import uuid
from pathlib import Path


def _compose_sync(voice_path: Path, slide_paths: list[Path], out_dir: Path) -> Path:
    # Local import keeps module-load cheap and avoids needing ffmpeg in tests
    # that don't actually compose.
    from moviepy.editor import (
        AudioFileClip,
        ImageClip,
        concatenate_videoclips,
    )

    if not slide_paths:
        raise ValueError("compose: no slides provided")

    audio = AudioFileClip(str(voice_path))
    duration = max(1.0, float(audio.duration))
    per_slide = duration / len(slide_paths)

    clips = [
        ImageClip(str(p)).set_duration(per_slide) for p in slide_paths
    ]

    video = concatenate_videoclips(clips, method="compose")
    video = video.set_audio(audio)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"video_{uuid.uuid4().hex[:8]}.mp4"

    video.write_videofile(
        str(out_path),
        fps=30,
        codec="libx264",
        audio_codec="aac",
        verbose=False,
        logger=None,
        threads=2,
        preset="ultrafast",
    )
    audio.close()
    video.close()
    for c in clips:
        c.close()
    return out_path


async def compose(voice_path: Path, slide_paths: list[Path], out_dir: Path) -> Path:
    import asyncio
    return await asyncio.to_thread(_compose_sync, voice_path, slide_paths, out_dir)
