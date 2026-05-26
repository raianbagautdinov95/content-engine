from __future__ import annotations

import asyncio
import os
import shutil
from pathlib import Path


class BrandingError(RuntimeError):
    pass


def _get_ffmpeg_exe() -> str:
    sys_exe = shutil.which("ffmpeg")
    if sys_exe:
        return sys_exe
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def _find_font() -> str | None:
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return None


def _escape_drawtext(text: str) -> str:
    # drawtext needs single quotes, backslashes, and colons escaped.
    return (
        text.replace("\\", r"\\\\")
            .replace("'", r"\'")
            .replace(":", r"\:")
    )


async def add_watermark(
    video_path: Path,
    text: str = "Made with Twin",
) -> Path:
    if not video_path.exists():
        raise BrandingError(f"Video not found: {video_path}")

    work = video_path.parent
    tmp_out = work / f"{video_path.stem}.wm.mp4"
    exe = _get_ffmpeg_exe()
    font = _find_font()

    escaped = _escape_drawtext(text)
    parts = [
        f"text='{escaped}'",
        "fontcolor=white@0.9",
        "fontsize=18",
        "borderw=2",
        "bordercolor=black@0.7",
        "box=1",
        "boxcolor=black@0.35",
        "boxborderw=8",
        "x=w-tw-24",
        "y=h-th-24",
    ]
    if font:
        parts.insert(1, f"fontfile='{font.replace(chr(92), '/')}'")
    vf = "drawtext=" + ":".join(parts)

    proc = await asyncio.create_subprocess_exec(
        exe, "-y",
        "-i", str(video_path),
        "-vf", vf,
        "-c:a", "copy",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-movflags", "+faststart",
        str(tmp_out),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0 or not tmp_out.exists():
        snippet = stderr[-400:].decode("utf-8", errors="replace") if stderr else ""
        raise BrandingError(
            f"ffmpeg watermark failed (rc={proc.returncode}): {snippet}"
        )

    video_path.unlink()
    tmp_out.rename(video_path)
    return video_path
