from __future__ import annotations

import asyncio
import re
import shutil
from pathlib import Path
from typing import Any

import httpx

from app.services.stock_footage import search_stock_video


def _get_ffmpeg_exe() -> str:
    sys_exe = shutil.which("ffmpeg")
    if sys_exe:
        return sys_exe
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        return get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9]+")


def _tokenise(text: str) -> list[str]:
    return [m.group(0).lower() for m in _WORD_RE.finditer(text)]


def match_scenes_to_words(
    scenes: list[dict[str, Any]],
    words: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not words:
        return _evenly_distribute(scenes, total=0.0)

    audio_len = float(words[-1].get("end") or 0.0)

    out: list[dict[str, Any]] = []
    word_idx = 0
    n_words = len(words)

    for scene in scenes:
        scene_tokens = _tokenise(scene.get("text") or "")
        if not scene_tokens:
            start = float(words[word_idx].get("start") or 0.0) if word_idx < n_words else 0.0
            end = min(start + max(1.0, float(scene.get("est_seconds") or 1.0)),
                      audio_len if audio_len > 0 else start + 2.0)
            out.append({**scene, "start": round(start, 2), "end": round(end, 2)})
            continue

        take = min(len(scene_tokens), n_words - word_idx)
        if take <= 0:
            last_end = audio_len
            out.append({
                **scene,
                "start": round(last_end, 2),
                "end": round(last_end, 2),
            })
            continue

        start = float(words[word_idx].get("start") or 0.0)
        end_idx = word_idx + take - 1
        end = float(words[end_idx].get("end") or start + 1.0)
        out.append({**scene, "start": round(start, 2), "end": round(end, 2)})
        word_idx += take

    return out


def _evenly_distribute(
    scenes: list[dict[str, Any]],
    *,
    total: float,
) -> list[dict[str, Any]]:
    if not scenes:
        return []
    weights = [max(0.1, float(s.get("est_seconds") or 1.0)) for s in scenes]
    wsum = sum(weights)
    if wsum <= 0 or total <= 0:
        total = 12.0
    cursor = 0.0
    out: list[dict[str, Any]] = []
    for s, w in zip(scenes, weights):
        dur = (w / wsum) * total
        out.append({**s, "start": round(cursor, 2), "end": round(cursor + dur, 2)})
        cursor += dur
    return out


async def download_url_to(
    url: str,
    dst: Path,
    *,
    timeout: float = 30.0,
) -> bool:
    if not url:
        return False
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as c:
            async with c.stream("GET", url) as res:
                if res.status_code != 200:
                    return False
                with dst.open("wb") as f:
                    async for chunk in res.aiter_bytes(64 * 1024):
                        f.write(chunk)
        return dst.exists() and dst.stat().st_size > 0
    except Exception:
        try:
            dst.unlink(missing_ok=True)
        except OSError:
            pass
        return False


async def fetch_visual_for_scene(
    scene: dict[str, Any],
    *,
    work_dir: Path,
) -> Path | None:
    visual = (scene.get("visual") or "").lower()
    query = (scene.get("query") or "").strip()
    if visual not in {"stock", "ai_image"} or not query:
        return None

    if visual == "stock":
        clips = await search_stock_video(query, per_page=1, min_seconds=1.5)
        if not clips:
            return None
        url = clips[0].get("url") or ""
        if not url:
            return None
        dst = work_dir / f"scene_{scene.get('idx', 0)}_stock.mp4"
        ok = await download_url_to(url, dst)
        return dst if ok else None

    # ai_image visuals are not implemented yet — fall back to talking-head.
    return None


async def fetch_visuals(
    scenes: list[dict[str, Any]],
    *,
    work_dir: Path,
) -> dict[int, Path]:
    tasks: list[asyncio.Task] = []
    indices: list[int] = []
    for s in scenes:
        if (s.get("visual") or "").lower() == "talking_head":
            continue
        idx = int(s.get("idx", 0))
        tasks.append(asyncio.create_task(
            fetch_visual_for_scene(s, work_dir=work_dir)
        ))
        indices.append(idx)
    if not tasks:
        return {}
    results = await asyncio.gather(*tasks, return_exceptions=True)
    out: dict[int, Path] = {}
    for idx, r in zip(indices, results):
        if isinstance(r, Path) and r.exists():
            out[idx] = r
    return out


async def overlay_scenes_on_video(
    base_video: Path,
    scenes_with_visuals: list[tuple[dict[str, Any], Path]],
    output: Path,
) -> bool:
    if not scenes_with_visuals:
        return False

    exe = _get_ffmpeg_exe()

    inputs: list[str] = ["-i", str(base_video)]
    for _, vpath in scenes_with_visuals:
        inputs += ["-i", str(vpath)]

    chain_parts: list[str] = []
    last_label = "[0:v]"
    for i, (scene, _) in enumerate(scenes_with_visuals, start=1):
        start = float(scene.get("start") or 0.0)
        end = float(scene.get("end") or start + 1.0)
        if end <= start:
            continue
        scaled_label = f"[ov{i}]"
        chain_parts.append(
            f"[{i}:v]scale=w='iw*max(1080/iw,1920/ih)':h='ih*max(1080/iw,1920/ih)',"
            f"crop=1080:1920{scaled_label}"
        )
        out_label = f"[v{i}]"
        chain_parts.append(
            f"{last_label}{scaled_label}"
            f"overlay=enable='between(t,{start:.2f},{end:.2f})':x=0:y=0"
            f"{out_label}"
        )
        last_label = out_label

    if not chain_parts:
        return False

    filtergraph = ";".join(chain_parts)

    proc = await asyncio.create_subprocess_exec(
        exe, "-y",
        *inputs,
        "-filter_complex", filtergraph,
        "-map", last_label,
        "-map", "0:a?",
        "-c:a", "copy",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-movflags", "+faststart",
        str(output),
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        import sys
        print(
            f"[multi_scene_assembler] ffmpeg overlay failed (rc={proc.returncode}):"
            f" {stderr[-300:].decode('utf-8', errors='replace')}",
            file=sys.stderr,
        )
        return False
    return output.exists() and output.stat().st_size > 0


async def assemble_multi_scene(
    base_video: Path,
    scenes: list[dict[str, Any]],
    words: list[dict[str, Any]],
    *,
    work_dir: Path | None = None,
) -> Path:
    if not scenes or not words:
        return base_video
    non_th = [s for s in scenes if (s.get("visual") or "").lower() != "talking_head"]
    if not non_th:
        return base_video

    wdir = work_dir or base_video.parent
    timed_scenes = match_scenes_to_words(scenes, words)

    visuals = await fetch_visuals(timed_scenes, work_dir=wdir)
    if not visuals:
        return base_video

    pairs: list[tuple[dict[str, Any], Path]] = []
    for s in timed_scenes:
        if s.get("visual", "").lower() == "talking_head":
            continue
        path = visuals.get(int(s.get("idx", -1)))
        if path is None:
            continue
        pairs.append((s, path))

    if not pairs:
        return base_video

    out = wdir / f"{base_video.stem}.multi.mp4"
    ok = await overlay_scenes_on_video(base_video, pairs, out)
    if not ok:
        return base_video

    try:
        base_video.unlink()
        out.rename(base_video)
    except OSError:
        return out
    return base_video
