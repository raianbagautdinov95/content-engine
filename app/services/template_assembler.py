from __future__ import annotations

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any


class TemplateAssemblyError(RuntimeError):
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


_FILTER_PRESETS: dict[str, str] = {
    "warm_film": "curves=preset=lighter,eq=saturation=1.1:gamma_b=0.92:gamma_r=1.08",
    "cool": "eq=saturation=0.9:gamma_b=1.12:gamma_r=0.92",
    "mono": "hue=s=0,eq=contrast=1.15",
    "vivid": "eq=saturation=1.35:contrast=1.08",
    "vintage": "curves=preset=color_negative,eq=saturation=0.85",
}


def _filter_chain(filter_id: str) -> str:
    if not filter_id:
        return ""
    return _FILTER_PRESETS.get(filter_id, "")


_TARGET_W = 1080
_TARGET_H = 1920


def _scale_crop_filter(label_in: str, label_out: str) -> str:
    return (
        f"{label_in}scale=w='iw*max({_TARGET_W}/iw,{_TARGET_H}/ih)'"
        f":h='ih*max({_TARGET_W}/iw,{_TARGET_H}/ih)',"
        f"crop={_TARGET_W}:{_TARGET_H},"
        f"setsar=1,fps=30{label_out}"
    )


def _pad_photos(photos: list[Path], slot_count: int) -> list[Path]:
    if not photos:
        return []
    if len(photos) >= slot_count:
        return photos[:slot_count]
    pad = [photos[-1]] * (slot_count - len(photos))
    return photos + pad


def _build_concat_graph(
    n_slots: int, per_slot: float, filter_chain: str,
) -> tuple[str, str]:
    parts: list[str] = []
    for i in range(n_slots):
        parts.append(_scale_crop_filter(f"[{i}:v]", f"[v{i}]"))
    concat_inputs = "".join(f"[v{i}]" for i in range(n_slots))
    parts.append(f"{concat_inputs}concat=n={n_slots}:v=1:a=0[concat]")
    if filter_chain:
        parts.append(f"[concat]{filter_chain}[out]")
        return ";".join(parts), "[out]"
    return ";".join(parts), "[concat]"


def _build_xfade_graph(
    n_slots: int,
    per_slot: float,
    filter_chain: str,
    transitions: list[str],
) -> tuple[str, str]:
    if n_slots < 2:
        return _build_concat_graph(n_slots, per_slot, filter_chain)

    xfade_dur = min(0.4, per_slot * 0.5)
    _VALID = {
        "fade", "wipeleft", "wiperight", "wipeup", "wipedown",
        "slideleft", "slideright", "slideup", "slidedown",
        "circlecrop", "rectcrop", "distance", "fadeblack", "fadewhite",
        "radial", "smoothleft", "smoothright", "smoothup", "smoothdown",
        "circleopen", "circleclose", "vertopen", "vertclose",
        "horzopen", "horzclose", "dissolve", "pixelize",
        "zoomin",
    }

    def _resolve(t: str) -> str:
        t = t.lower()
        if t in ("zoom_in", "zoom-in"):
            return "zoomin"
        return t if t in _VALID else "fade"

    parts: list[str] = []
    for i in range(n_slots):
        parts.append(_scale_crop_filter(f"[{i}:v]", f"[s{i}]"))

    cur = "[s0]"
    for i in range(1, n_slots):
        t_idx = (i - 1) % len(transitions) if transitions else 0
        t_name = _resolve(transitions[t_idx]) if transitions else "fade"
        offset = i * per_slot - i * xfade_dur
        if offset < 0:
            offset = max(0.1, per_slot - xfade_dur)
        out_lbl = f"[m{i}]" if i < n_slots - 1 else "[concat]"
        parts.append(
            f"{cur}[s{i}]xfade=transition={t_name}:"
            f"duration={xfade_dur:.2f}:offset={offset:.2f}{out_lbl}"
        )
        cur = out_lbl

    if filter_chain:
        parts.append(f"[concat]{filter_chain}[out]")
        return ";".join(parts), "[out]"
    return ";".join(parts), "[concat]"


async def assemble_template_slideshow(
    template: dict[str, Any],
    photo_paths: list[Path],
    output: Path,
    *,
    music_path: Path | None = None,
) -> Path:
    if not photo_paths:
        raise TemplateAssemblyError("Need at least one photo.")

    slot_count = max(1, int(template.get("slot_count", 5)))
    per_slot = float(template.get("per_slot_seconds", 1.5))
    if per_slot <= 0:
        per_slot = 1.5
    transitions = template.get("transitions") or []
    filter_id = template.get("filter") or ""
    photos = _pad_photos(photo_paths, slot_count)

    inputs: list[str] = []
    for p in photos:
        inputs += ["-loop", "1", "-t", str(per_slot), "-i", str(p)]

    f_chain = _filter_chain(filter_id)
    if transitions:
        graph, out_label = _build_xfade_graph(
            len(photos), per_slot, f_chain, list(transitions),
        )
    else:
        graph, out_label = _build_concat_graph(
            len(photos), per_slot, f_chain,
        )

    exe = _get_ffmpeg_exe()
    cmd = [
        exe, "-y",
        *inputs,
        "-filter_complex", graph,
        "-map", out_label,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        str(output),
    ]

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        snippet = stderr[-500:].decode("utf-8", errors="replace")
        raise TemplateAssemblyError(
            f"ffmpeg template assembly failed (rc={proc.returncode}): {snippet}"
        )

    if not output.exists() or output.stat().st_size == 0:
        raise TemplateAssemblyError("ffmpeg produced empty output.")

    return output


async def estimate_duration(template: dict[str, Any]) -> float:
    slot_count = max(1, int(template.get("slot_count", 5)))
    per_slot = float(template.get("per_slot_seconds", 1.5))
    return round(slot_count * per_slot, 1)
