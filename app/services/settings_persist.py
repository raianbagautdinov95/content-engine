from __future__ import annotations

import re
from pathlib import Path

KNOWN_KEYS = (
    "LLM_API_KEY",
    "LLM_MODEL",
    "ELEVENLABS_API_KEY",
    "ELEVENLABS_VOICE_ID_RU",
    "ELEVENLABS_VOICE_ID_EN",
    "HEYGEN_API_KEY",
    "GITHUB_TOKEN",
    "FAL_API_KEY",
    "INSTAGRAM_ACCESS_TOKEN",
    "INSTAGRAM_USER_ID",
)


def _parse_env(text: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            out.append((line, ""))
            continue
        m = re.match(r"^([A-Z0-9_]+)\s*=", stripped)
        out.append((line, m.group(1) if m else ""))
    return out


def update_env(env_path: Path, updates: dict[str, str]) -> None:
    filtered = {k: v for k, v in updates.items() if k in KNOWN_KEYS}
    if not filtered:
        return

    existing = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    parsed = _parse_env(existing)

    seen: set[str] = set()
    new_lines: list[str] = []
    for raw, key in parsed:
        if key and key in filtered:
            new_lines.append(f"{key}={filtered[key]}")
            seen.add(key)
        else:
            new_lines.append(raw)

    for key, value in filtered.items():
        if key not in seen:
            new_lines.append(f"{key}={value}")

    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
