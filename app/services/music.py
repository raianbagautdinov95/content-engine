from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
from pathlib import Path

from app.config import get_settings


log = logging.getLogger(__name__)

_MUSIC_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "music"

# -15 dB ≈ 0.18 linear — audible but doesn't fight the voice.
_MUSIC_VOLUME = 0.18

_TRACKS: dict[str, str] = {
    "lofi": "lofi.mp3",
    "hype": "hype.mp3",
    "motivational": "motivational.mp3",
    "calm": "calm.mp3",
    "funny": "funny.mp3",
    "epic": "epic.mp3",
}


def _ffmpeg_bin() -> str:
    # System ffmpeg ships libass + libmp3lame; the imageio fallback may not.
    sys_bin = shutil.which("ffmpeg")
    if sys_bin:
        return sys_bin
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def track_path(music_id: str) -> Path | None:
    fname = _TRACKS.get(music_id)
    if fname is None:
        return None
    p = _MUSIC_DIR / fname
    return p if p.exists() else None


async def add_music(
    video_path: Path,
    music_id: str,
    *,
    output_path: Path | None = None,
) -> Path:
    settings = get_settings()
    track = track_path(music_id)
    if track is None:
        log.info("music.add_music: id '%s' not found, skipping", music_id)
        return video_path

    out = output_path or (settings.OUTPUTS_DIR / f"{video_path.stem}_music.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        _ffmpeg_bin(), "-y",
        "-i", str(video_path),
        "-i", str(track),
        "-filter_complex",
        f"[1:a]volume={_MUSIC_VOLUME}[m];"
        "[0:a][m]amix=inputs=2:duration=longest:dropout_transition=0",
        "-map", "0:v",
        "-map", "0:a?",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        str(out),
    ]

    log.info("music.add_music: mixing '%s' under %s", music_id, video_path.name)
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        log.warning("music.add_music: ffmpeg failed (rc=%d): %s",
                    proc.returncode, stderr.decode("utf-8", errors="ignore")[:500])
        return video_path
    return out


def available_tracks() -> list[str]:
    return [tid for tid in _TRACKS if track_path(tid) is not None]
