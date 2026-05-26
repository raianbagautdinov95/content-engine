from __future__ import annotations

from app.models import Language, TextKind, TextGenRequest, TextGenResponse
from app.services.llm import LlmProvider


def _build_system_prompt(kind: TextKind, language: Language) -> str:
    lang_name = "Russian" if language == "ru" else "English"
    bases = {
        "caption": (
            f"You are a social-media copywriter. Produce ONE concise "
            f"{lang_name} caption (1–3 short sentences) for an Instagram or "
            f"TikTok post about the user's topic. End with 3–6 relevant "
            f"hashtags on the same line, lowercase, no punctuation."
        ),
        "hook": (
            f"You are a viral-video copywriter. Produce ONE punchy "
            f"{lang_name} opening line (≤ 12 words) designed to stop the "
            f"scroll for a vertical short video about the user's topic. "
            f"No hashtags, no emojis, no quotes."
        ),
        "hashtags": (
            f"You are a hashtag researcher. Output ONLY 8–12 {lang_name}-"
            f"relevant hashtags about the user's topic, lowercase, one per "
            f"line, no punctuation or explanation."
        ),
        "script": (
            f"You are a short-form video scriptwriter. Produce a 30–60 "
            f"second {lang_name} narration script about the user's topic, "
            f"plain text, no stage directions, no shot lists. Hook in the "
            f"first sentence, payoff in the last."
        ),
    }
    return bases[kind]


def _build_user_prompt(req: TextGenRequest) -> str:
    extras = ""
    if req.extra:
        extras = "\n\nExtra context:\n" + "\n".join(
            f"- {k}: {v}" for k, v in req.extra.items()
        )
    return f"Topic: {req.topic}{extras}"


async def generate(
    req: TextGenRequest,
    llm: LlmProvider,
) -> TextGenResponse:
    system = _build_system_prompt(req.kind, req.language)
    user = _build_user_prompt(req)
    text = (await llm.complete(system, user)).strip()
    return TextGenResponse(
        kind=req.kind,
        language=req.language,
        text=text,
        model=llm.name,
    )


async def generate_stream(req: TextGenRequest, llm: LlmProvider):
    system = _build_system_prompt(req.kind, req.language)
    user = _build_user_prompt(req)
    async for chunk in llm.complete_stream(system, user):
        yield chunk
