from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Any

import httpx


class SubtitleError(RuntimeError):
    pass


def _get_ffmpeg_exe() -> str:
    # System ffmpeg almost always has libass; imageio_ffmpeg's bundle may not.
    sys_exe = shutil.which("ffmpeg")
    if sys_exe:
        return sys_exe
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


async def transcribe_audio(
    audio_path: Path, api_key: str, *, timeout: float = 90.0,
) -> list[dict[str, Any]]:
    if not api_key:
        raise SubtitleError(
            "LLM_API_KEY not set — cannot transcribe for subtitles."
        )
    if not audio_path.exists():
        raise SubtitleError(f"Audio file missing: {audio_path}")
    data = audio_path.read_bytes()
    if len(data) > 25 * 1024 * 1024:
        raise SubtitleError(
            "Audio file >25MB — Whisper API rejects larger uploads."
        )

    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            res = await client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                files={"file": (audio_path.name, data, "audio/mpeg")},
                data={
                    "model": "whisper-1",
                    "response_format": "verbose_json",
                    "timestamp_granularities[]": "word",
                },
            )
        except httpx.HTTPError as e:
            raise SubtitleError(f"Whisper HTTP error: {e}") from e

    if res.status_code != 200:
        raise SubtitleError(
            f"Whisper API HTTP {res.status_code}: {res.text[:200]}"
        )

    j = res.json()
    words = j.get("words") or []
    if not words:
        for s in j.get("segments") or []:
            text = (s.get("text") or "").strip()
            if text:
                words.append({
                    "word": text,
                    "start": float(s.get("start", 0.0)),
                    "end": float(s.get("end", 0.0)),
                })
    return words


def _format_srt_time(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    if ms == 1000:
        s += 1
        ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def words_to_srt(
    words: list[dict[str, Any]], *, words_per_cue: int = 3,
) -> str:
    cues: list[str] = []
    i = 0
    n = 1
    while i < len(words):
        chunk = words[i:i + words_per_cue]
        if not chunk:
            break
        start = float(chunk[0].get("start", 0.0))
        end = float(chunk[-1].get("end", start + 0.5))
        if end <= start:
            end = start + 0.5
        text = " ".join(
            (w.get("word") or "").strip() for w in chunk
        ).strip()
        if text:
            cues.append(
                f"{n}\n"
                f"{_format_srt_time(start)} --> {_format_srt_time(end)}\n"
                f"{text}\n"
            )
            n += 1
        i += words_per_cue
    return "\n".join(cues)


async def extract_audio(video_path: Path, audio_out: Path) -> None:
    exe = _get_ffmpeg_exe()
    proc = await asyncio.create_subprocess_exec(
        exe, "-y",
        "-i", str(video_path),
        "-vn",
        "-acodec", "libmp3lame",
        "-b:a", "128k",
        str(audio_out),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        snippet = stderr[-300:].decode("utf-8", errors="replace")
        raise SubtitleError(f"ffmpeg extract_audio failed: {snippet}")


# libass color format: &HAABBGGRR — alpha + BGR, NOT RGB.
SUBTITLE_STYLES: dict[str, str] = {
    "tiktok_white": (
        "FontName=Arial,FontSize=22,Bold=1,"
        "PrimaryColour=&H00FFFFFF&,"
        "OutlineColour=&H00000000&,"
        "BorderStyle=1,Outline=3,Shadow=0,"
        "Alignment=2,MarginV=80"
    ),
    "tiktok": (
        "FontName=Arial,FontSize=22,Bold=1,"
        "PrimaryColour=&H0000E6FF&,"
        "OutlineColour=&H00000000&,"
        "BorderStyle=1,Outline=3,Shadow=1,"
        "Alignment=2,MarginV=80"
    ),
    "mrbeast": (
        "FontName=Impact,FontSize=28,Bold=1,"
        "PrimaryColour=&H00008CFF&,"
        "OutlineColour=&H00000000&,"
        "BorderStyle=1,Outline=4,Shadow=2,"
        "Alignment=2,MarginV=90"
    ),
    "reels": (
        "FontName=Arial,FontSize=20,Bold=0,"
        "PrimaryColour=&H00FFFFFF&,"
        "BackColour=&H80000000&,"
        "OutlineColour=&H00000000&,"
        "BorderStyle=4,Outline=8,Shadow=0,"
        "Alignment=2,MarginV=80"
    ),
    "minimal": (
        "FontName=Arial,FontSize=18,Bold=0,"
        "PrimaryColour=&H00FFFFFF&,"
        "OutlineColour=&H00000000&,"
        "BorderStyle=1,Outline=1,Shadow=0,"
        "Alignment=2,MarginV=70"
    ),
    # word_reveal entry exists so style_for() resolves it, but the burn
    # path uses build_word_reveal_ass() to render the per-word pop-in.
    "word_reveal": (
        "FontName=Arial,FontSize=26,Bold=1,"
        "PrimaryColour=&H0000E6FF&,"
        "OutlineColour=&H00000000&,"
        "BorderStyle=1,Outline=4,Shadow=1,"
        "Alignment=2,MarginV=90"
    ),
}


def _format_ass_time(t: float) -> str:
    if t < 0:
        t = 0.0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    cs = int(round((t - int(t)) * 100))
    if cs == 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def build_word_reveal_ass(
    words: list[dict[str, Any]],
    *,
    font: str = "Arial",
    size: int = 56,
    primary_bgr: str = "&H0000E6FF",
    outline_bgr: str = "&H00000000",
    margin_v: int = 220,
) -> str:
    header = (
        "[Script Info]\n"
        "Title: Twin Word Reveal\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1080\n"
        "PlayResY: 1920\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font},{size},{primary_bgr},&H000000FF,"
        f"{outline_bgr},&H00000000,1,0,0,0,100,100,0,0,1,6,2,"
        f"2,40,40,{margin_v},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
        "MarginV, Effect, Text\n"
    )

    if not words:
        return header

    lines: list[str] = []
    n = len(words)
    for i, w in enumerate(words):
        raw = (w.get("word") or "").strip()
        if not raw:
            continue
        # ASS treats {} as override tags — sanitize so raw text doesn't break.
        text = raw.replace("{", "(").replace("}", ")")
        start = float(w.get("start", 0.0))
        if i + 1 < n:
            next_start = float(words[i + 1].get("start", start + 0.5))
            end = max(next_start, start + 0.1)
        else:
            end = float(w.get("end", start + 0.5)) + 0.3
        anim = (
            r"{\fad(80,0)\fscx130\fscy130"
            r"\t(0,120,\fscx100\fscy100)}"
        )
        lines.append(
            f"Dialogue: 0,{_format_ass_time(start)},"
            f"{_format_ass_time(end)},Default,,0,0,0,,{anim}{text}"
        )

    return header + "\n".join(lines) + "\n"


def style_for(style_id: str | None) -> str:
    if not style_id:
        return SUBTITLE_STYLES["tiktok"]
    return SUBTITLE_STYLES.get(style_id, SUBTITLE_STYLES["tiktok"])


async def burn_subtitles(
    video_in: Path, srt_path: Path, video_out: Path,
    *,
    style_id: str | None = None,
) -> None:
    # ffmpeg's `subtitles=` is fussy with Windows drive letters, so we cd
    # into the cue file's parent and pass only the filename.
    exe = _get_ffmpeg_exe()
    if srt_path.suffix.lower() == ".ass":
        vf = f"subtitles={srt_path.name}"
    else:
        style = style_for(style_id)
        vf = f"subtitles={srt_path.name}:force_style='{style}'"
    proc = await asyncio.create_subprocess_exec(
        exe, "-y",
        "-i", str(video_in),
        "-vf", vf,
        "-c:a", "copy",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-movflags", "+faststart",
        str(video_out),
        cwd=str(srt_path.parent),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        snippet = stderr[-500:].decode("utf-8", errors="replace")
        hint = ""
        if "No such filter" in snippet or "subtitles" in snippet.lower():
            hint = (
                "\nHint: your ffmpeg may lack libass. Install a full build "
                "from https://www.gyan.dev/ffmpeg/builds/ (Windows) or "
                "`brew install ffmpeg` / `apt install ffmpeg`."
            )
        raise SubtitleError(
            f"ffmpeg burn_subtitles failed (rc={proc.returncode}): "
            f"{snippet}{hint}"
        )


async def add_subtitles_to_video(
    video_path: Path,
    api_key: str,
    *,
    words_per_cue: int = 3,
    style_id: str | None = None,
) -> Path:
    work = video_path.parent
    stem = video_path.stem
    audio_path = work / f"{stem}_audio.mp3"
    srt_path = work / f"{stem}.srt"
    tmp_out = work / f"{stem}.subs.mp4"

    await extract_audio(video_path, audio_path)
    try:
        words = await transcribe_audio(audio_path, api_key)
    finally:
        try:
            audio_path.unlink()
        except OSError:
            pass

    if not words:
        return video_path

    if (style_id or "").lower() == "word_reveal":
        ass_path = work / f"{stem}.ass"
        ass_path.write_text(build_word_reveal_ass(words), encoding="utf-8")
        cue_path = ass_path
    else:
        srt = words_to_srt(words, words_per_cue=words_per_cue)
        srt_path.write_text(srt, encoding="utf-8")
        cue_path = srt_path

    await burn_subtitles(video_path, cue_path, tmp_out, style_id=style_id)
    video_path.unlink()
    tmp_out.rename(video_path)

    return video_path
