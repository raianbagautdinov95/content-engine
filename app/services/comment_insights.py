from __future__ import annotations

import json

from app.services.llm import LlmProvider


_SYSTEM = (
    "You are an Instagram strategist analysing comments under a single post. "
    "Read the supplied comments and produce a single JSON object with these "
    "exact keys:\n"
    '  "sentiment": {"positive": int, "neutral": int, "negative": int} '
    '— the COUNT of comments in each bucket (must sum to total).\n'
    '  "themes": [string, ...] — 3-5 short topic tags.\n'
    '  "questions": [string, ...] — up to 5 representative questions actually '
    "asked (rephrased succinctly, not direct quotes).\n"
    '  "ideas": [string, ...] — 3-5 concrete content ideas for the NEXT post '
    "based on what people are reacting to or asking for.\n"
    '  "summary": string — one-sentence overall takeaway.\n'
    "Respond ONLY with the JSON object, no preamble."
)


async def analyse(
    comments: list[dict], llm: LlmProvider,
) -> dict:
    if not comments:
        return _empty()

    bullets = []
    for c in comments[:60]:
        u = (c.get("username") or "?").strip()
        t = (c.get("text") or "").strip().replace("\n", " ")
        if not t:
            continue
        bullets.append(f"- @{u}: {t}")
    user = (
        f"Total comments: {len(bullets)}.\n\n"
        + "Comments:\n"
        + "\n".join(bullets)
    )

    raw = await llm.complete(_SYSTEM, user)
    parsed = _safe_parse(raw)
    if parsed is None:
        return _empty(error="LLM returned non-JSON output", raw=raw[:400])
    return _normalise(parsed, total=len(bullets))


def _safe_parse(raw: str) -> dict | None:
    if not raw:
        return None
    s = raw.strip()
    if s.startswith("```"):
        nl = s.find("\n")
        if nl != -1:
            s = s[nl + 1:]
        if s.endswith("```"):
            s = s[: -3]
    s = s.strip()
    try:
        v = json.loads(s)
        if isinstance(v, dict):
            return v
    except Exception:
        pass
    a = s.find("{")
    b = s.rfind("}")
    if a != -1 and b > a:
        try:
            v = json.loads(s[a:b + 1])
            if isinstance(v, dict):
                return v
        except Exception:
            return None
    return None


def _normalise(d: dict, *, total: int) -> dict:
    sent = d.get("sentiment") or {}
    if not isinstance(sent, dict):
        sent = {}
    pos = int(sent.get("positive", 0) or 0)
    neu = int(sent.get("neutral", 0) or 0)
    neg = int(sent.get("negative", 0) or 0)
    if pos + neu + neg != total and total > 0:
        diff = total - (pos + neu + neg)
        neu += diff
    def _strs(v) -> list[str]:
        if not isinstance(v, list):
            return []
        return [str(x).strip() for x in v if str(x).strip()][:5]

    return {
        "sentiment": {"positive": pos, "neutral": neu, "negative": neg},
        "themes": _strs(d.get("themes")),
        "questions": _strs(d.get("questions")),
        "ideas": _strs(d.get("ideas")),
        "summary": str(d.get("summary") or "").strip(),
        "raw": None,
        "error": None,
    }


def _empty(error: str | None = None, raw: str | None = None) -> dict:
    return {
        "sentiment": {"positive": 0, "neutral": 0, "negative": 0},
        "themes": [],
        "questions": [],
        "ideas": [],
        "summary": "" if not error else "(no analysis)",
        "raw": raw,
        "error": error,
    }
