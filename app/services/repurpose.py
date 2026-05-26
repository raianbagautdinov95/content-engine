from __future__ import annotations

from typing import Literal

from app.services.llm import LlmProvider


Platform = Literal["twitter", "linkedin", "tiktok", "telegram", "threads"]


_PROMPTS: dict[Platform, str] = {
    "twitter": (
        "You are a Twitter/X copywriter. Rewrite the supplied text as ONE "
        "tweet for Twitter/X. Hard limit: 280 characters. Punchy, "
        "conversational, no corporate fluff. Include 1–2 highly relevant "
        "hashtags at the end (lowercase, no spaces in tags). Keep emoji to "
        "max 1 if it adds clarity."
    ),
    "linkedin": (
        "You are a LinkedIn copywriter. Rewrite the supplied text as a "
        "LinkedIn post. Length: 600–1200 characters across 3–5 short "
        "paragraphs (single empty line between them). First sentence is a "
        "hook. Tone: professional, first-person, slightly insightful, no "
        "buzzwords. End with one open question to drive comments. No "
        "hashtags inline; add 3–5 hashtags on a new line at the very end."
    ),
    "tiktok": (
        "You are a TikTok script writer. Rewrite the supplied text as a "
        "spoken-word script for a 30–45 second vertical short. Structure: "
        "HOOK (1 sentence, ≤10 words) — VALUE (3–4 sentences) — PAYOFF (1 "
        "sentence with implicit CTA). No stage directions, no '[scene]' "
        "markers — just the spoken text, written exactly as the creator "
        "would say it. Conversational, fast pacing."
    ),
    "telegram": (
        "You are a Telegram channel editor. Rewrite the supplied text as a "
        "Telegram post for a tech/creator channel. Length: 500–900 chars. "
        "Use Telegram markdown sparingly: **bold** for the key idea, "
        "`monospace` for code identifiers if any. 2–4 paragraphs. End with "
        "1 short closing line. No hashtags."
    ),
    "threads": (
        "You are a Meta Threads writer. Rewrite the supplied text as a "
        "Threads post — slightly longer than a tweet (up to 500 chars), "
        "more conversational, warm. Tone like a personal observation. No "
        "hashtags, max 1 emoji."
    ),
}


async def repurpose(
    source_text: str,
    platforms: list[Platform],
    llm: LlmProvider,
    *,
    language: str = "ru",
) -> dict[str, str]:
    lang_name = "Russian" if language == "ru" else "English"
    out: dict[str, str] = {}
    for p in platforms:
        if p not in _PROMPTS:
            continue
        system = (
            _PROMPTS[p]
            + f"\n\nOutput language: {lang_name}. Respond ONLY with the rewritten "
              "post, no preamble, no quotes."
        )
        user = f"Source text:\n\n{source_text.strip()}"
        try:
            text = (await llm.complete(system, user)).strip()
        except Exception as e:
            text = f"[error: {e}]"
        out[p] = text
    return out
