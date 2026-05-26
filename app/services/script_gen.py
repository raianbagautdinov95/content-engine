from __future__ import annotations

from app.models import Language
from app.services.llm import LlmProvider


def _system_prompt(language: Language) -> str:
    lang = "Russian" if language == "ru" else "English"
    return (
        f"You are a viral short-form video scriptwriter. Produce a 30 to 60 "
        f"second {lang} narration script about the user's topic. Plain text. "
        f"No stage directions, no shot lists, no markdown. Hook in the first "
        f"sentence. Single coherent paragraph or short bullet-less sentences. "
        f"Aim for 80 to 150 words."
    )


async def generate_for_video(topic: str, language: Language, llm: LlmProvider) -> str:
    system = _system_prompt(language)
    user = f"Topic: {topic}"
    text = (await llm.complete(system, user)).strip()
    return text
