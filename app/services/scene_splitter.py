from __future__ import annotations

import json
import re
from typing import Any, Literal

from app.services.llm import LlmProvider

VisualType = Literal["talking_head", "stock", "ai_image"]
_ALLOWED_VISUALS: set[str] = {"talking_head", "stock", "ai_image"}

_SYSTEM_PROMPT = """\
You are a short-form video editor. You break a spoken script into a
sequence of visual scenes — like the b-roll plan a TikTok / Reels editor
would draft before cutting.

Output STRICT JSON of the form:
{
  "scenes": [
    {
      "idx": 0,
      "text": "<verbatim slice of the input script>",
      "visual": "talking_head" | "stock" | "ai_image",
      "query": "<empty for talking_head, else 2-5 keywords>",
      "est_seconds": <float, ~1 second per 3 spoken words>
    },
    ...
  ]
}

Rules — follow these exactly:
1. 3 to 5 scenes total. Never more, never fewer.
2. First scene MUST be "talking_head". Last scene MUST be "talking_head".
3. Middle scenes ARE "stock" or "ai_image" — pick whichever fits the line.
   • "stock" = something real-world that Pexels would have (people, places,
     activities, abstract office/tech footage).
   • "ai_image" = something stylized or abstract that stock libraries
     wouldn't have (custom illustration, surreal scene, brand mockup).
4. Each scene's text MUST be a contiguous verbatim slice of the input
   script. Concatenating all scene texts (with spaces) MUST reconstruct
   the original script.
5. query field MUST be empty string "" when visual is "talking_head".
6. est_seconds total should roughly equal the script length / 3.
7. Output JSON only. No markdown fences, no commentary.
"""


class SceneSplitterError(RuntimeError):
    pass


def _fallback_single_scene(script: str) -> list[dict[str, Any]]:
    text = script.strip()
    word_count = max(1, len(text.split()))
    return [{
        "idx": 0,
        "text": text,
        "visual": "talking_head",
        "query": "",
        "est_seconds": round(word_count / 3.0, 1),
    }]


def _strip_json_fences(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        m = re.match(r"```(?:json)?\s*(.*?)\s*```", s, re.DOTALL)
        if m:
            return m.group(1).strip()
    return s


def _coerce_scene(raw: dict, idx: int, *, fallback_text: str) -> dict[str, Any]:
    text = (raw.get("text") or fallback_text or "").strip()
    visual = (raw.get("visual") or "talking_head").strip()
    if visual not in _ALLOWED_VISUALS:
        visual = "talking_head"
    query = (raw.get("query") or "").strip()
    if visual == "talking_head":
        query = ""
    est = raw.get("est_seconds", 0)
    try:
        est_seconds = float(est)
    except (TypeError, ValueError):
        est_seconds = max(1.0, len(text.split()) / 3.0)
    if est_seconds <= 0:
        est_seconds = 1.5
    return {
        "idx": idx,
        "text": text,
        "visual": visual,
        "query": query,
        "est_seconds": round(est_seconds, 1),
    }


async def split_scenes(
    script: str,
    *,
    llm: LlmProvider,
    target_duration: float | None = None,
) -> list[dict[str, Any]]:
    text = (script or "").strip()
    if not text:
        return _fallback_single_scene("")

    user = (
        f"Script:\n{text}\n\n"
        f"Target duration: "
        f"{f'{target_duration:.1f} seconds' if target_duration else 'auto'}.\n"
        f"Return the JSON now."
    )

    try:
        raw_reply = await llm.complete(_SYSTEM_PROMPT, user)
    except Exception:
        return _fallback_single_scene(text)

    body = _strip_json_fences(raw_reply or "")
    if not body:
        return _fallback_single_scene(text)

    try:
        parsed = json.loads(body)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", body)
        if not m:
            return _fallback_single_scene(text)
        try:
            parsed = json.loads(m.group(0))
        except json.JSONDecodeError:
            return _fallback_single_scene(text)

    scenes_raw = parsed.get("scenes")
    if not isinstance(scenes_raw, list) or not scenes_raw:
        return _fallback_single_scene(text)

    coerced: list[dict[str, Any]] = []
    for i, s in enumerate(scenes_raw):
        if not isinstance(s, dict):
            continue
        coerced.append(_coerce_scene(s, idx=len(coerced), fallback_text=""))

    if not coerced:
        return _fallback_single_scene(text)

    if coerced[0]["visual"] != "talking_head":
        coerced[0]["visual"] = "talking_head"
        coerced[0]["query"] = ""
    if coerced[-1]["visual"] != "talking_head":
        coerced[-1]["visual"] = "talking_head"
        coerced[-1]["query"] = ""

    return coerced
