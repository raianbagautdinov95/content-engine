from __future__ import annotations

import uuid as _uuid

from app.config import Settings
from app.models import (
    ImageGenRequest,
    PipelineRequest,
    TextGenRequest,
)
from app.services import heygen as _hg
from app.services import image_ai, image_gen, text_gen
from app.services import video_ai as _vai
from app.services.history import HistoryStore
from app.services.jobs import JobStore
from app.services.llm import LlmProvider


async def run(
    store: JobStore,
    job_id: str,
    req: PipelineRequest,
    llm: LlmProvider,
    settings: Settings,
    history: HistoryStore,
) -> None:
    pipeline_id = _uuid.uuid4().hex
    artifacts: dict = {
        "pipeline_id": pipeline_id,
        "topic": req.topic,
        "history_ids": [],
    }

    try:
        await store.update(
            job_id, status="running", progress=0.05,
            message="Generating caption…",
        )
        text_req = TextGenRequest(
            kind="caption",
            topic=req.topic,
            language=req.language,
            extra={"tone_of_voice": req.tone} if req.tone.strip() else {},
        )
        text_res = await text_gen.generate(text_req, llm)
        caption = text_res.text
        artifacts["text"] = caption
        artifacts["text_model"] = text_res.model

        hist_id = await history.save(
            kind="text",
            params=text_req.model_dump(),
            result_text=caption,
            model=text_res.model or None,
            extra={"pipeline_id": pipeline_id, "step": "text"},
        )
        artifacts["history_ids"].append(hist_id)
        await store.update(
            job_id, progress=0.15, message="Text ready, rendering image…",
            result=dict(artifacts),
        )

        subtitle = _first_sentence(caption)
        img_req = ImageGenRequest(
            title=req.topic,
            subtitle=subtitle,
            format=req.image_format,
            background_color=req.background_color,
            text_color=req.text_color,
            language=req.language,
            engine=req.image_engine,
        )
        if req.image_engine == "dalle":
            if not settings.LLM_API_KEY:
                raise RuntimeError(
                    "image_engine=dalle requires LLM_API_KEY (OpenAI)."
                )
            png = await image_ai.generate(img_req, settings.LLM_API_KEY)
            img_model = "dall-e-3"
        else:
            png = image_gen.render(img_req)
            img_model = "pillow"

        img_dir = settings.OUTPUTS_DIR / "history_images"
        img_dir.mkdir(parents=True, exist_ok=True)
        img_path = img_dir / f"pipeline_{pipeline_id[:8]}.png"
        img_path.write_bytes(png)
        artifacts["image_path"] = str(img_path)
        artifacts["image_model"] = img_model

        hist_id = await history.save(
            kind="image",
            params=img_req.model_dump(),
            result_file=str(img_path),
            model=img_model,
            extra={"pipeline_id": pipeline_id, "step": "image"},
        )
        artifacts["history_ids"].append(hist_id)
        has_extra_steps = req.with_avatar or req.with_ai_clip
        await store.update(
            job_id,
            progress=0.40 if has_extra_steps else 0.95,
            message="Image ready" + (", starting video…" if has_extra_steps else "."),
            result=dict(artifacts),
        )

        if req.with_ai_clip:
            if not settings.FAL_API_KEY:
                raise RuntimeError(
                    "with_ai_clip=true requires FAL_API_KEY in Settings."
                )
            work_dir = settings.OUTPUTS_DIR / f"pipeline_{pipeline_id[:8]}"
            mp4_ai = work_dir / f"ai_clip_{pipeline_id[:8]}.mp4"
            await store.update(
                job_id, progress=0.42, message="Crafting visual prompt…",
            )
            try:
                ai_prompt = await _build_visual_prompt(req.topic, llm)
            except Exception:
                ai_prompt = (
                    f"{req.topic.strip()} — cinematic, professional "
                    f"cinematography, high quality, vibrant"
                )
            artifacts["ai_clip_prompt"] = ai_prompt
            import asyncio
            def ai_progress(status: str, _data):
                mapping = {
                    "submitting": 0.45,
                    "in_queue": 0.50,
                    "in_progress": 0.65,
                    "completed": 0.80,
                    "downloaded": 0.82,
                }
                asyncio.create_task(store.update(
                    job_id,
                    progress=mapping.get(status, 0.55),
                    message=f"AI clip: {status}",
                ))

            await _vai.generate(
                ai_prompt,
                model=req.ai_clip_model,
                api_key=settings.FAL_API_KEY,
                aspect_ratio=req.ai_clip_aspect,
                duration_seconds=req.ai_clip_duration,
                out_path=mp4_ai,
                on_progress=ai_progress,
            )
            artifacts["ai_clip_path"] = str(mp4_ai)
            hist_id = await history.save(
                kind="video",
                params={
                    "prompt": ai_prompt,
                    "model": req.ai_clip_model,
                    "aspect_ratio": req.ai_clip_aspect,
                    "duration_seconds": req.ai_clip_duration,
                },
                result_file=str(mp4_ai),
                model=f"fal.ai/{req.ai_clip_model}",
                extra={"pipeline_id": pipeline_id, "step": "ai_clip", "ai": True},
            )
            artifacts["history_ids"].append(hist_id)

        if req.with_avatar:
            if not settings.HEYGEN_API_KEY:
                raise RuntimeError(
                    "with_avatar=true requires HEYGEN_API_KEY in Settings."
                )
            if len(req.avatar_id) < 4 or len(req.voice_id) < 4:
                raise ValueError("avatar_id and voice_id are required when with_avatar=true.")

            work_dir = settings.OUTPUTS_DIR / f"pipeline_{pipeline_id[:8]}"
            mp4 = work_dir / f"avatar_{pipeline_id[:8]}.mp4"

            import asyncio
            poll_state = {"status": "pending"}

            def progress_cb(status: str, _data):
                poll_state["status"] = status
                p = {
                    "pending": 0.50,
                    "processing": 0.75,
                    "completed": 0.95,
                }.get(status, 0.55)
                asyncio.create_task(store.update(
                    job_id,
                    progress=p,
                    message=f"Avatar render: {status}",
                ))

            await _hg.render_and_wait(
                api_key=settings.HEYGEN_API_KEY,
                script=caption,
                avatar_id=req.avatar_id,
                voice_id=req.voice_id,
                out_path=mp4,
                poll_every=5.0,
                max_wait=600.0,
                on_progress=progress_cb,
            )
            artifacts["video_path"] = str(mp4)
            hist_id = await history.save(
                kind="talking_head",
                params={
                    "script": caption,
                    "avatar_id": req.avatar_id,
                    "voice_id": req.voice_id,
                },
                result_file=str(mp4),
                model="heygen",
                extra={"pipeline_id": pipeline_id, "step": "avatar"},
            )
            artifacts["history_ids"].append(hist_id)

        await store.update(
            job_id,
            status="done",
            progress=1.0,
            message="Pipeline complete",
            result=dict(artifacts),
        )
    except Exception as e:
        await store.update(
            job_id,
            status="failed",
            error=str(e),
            message=str(e),
            result=dict(artifacts),
        )


_VISUAL_SYSTEM = (
    "You are a video-prompt engineer for a generative text-to-video model "
    "(Wan / Kling / Veo). Given a TOPIC, produce ONE compact English prompt "
    "(60-110 words) describing a vivid 5-second shot.\n\n"
    "The prompt must contain:\n"
    "  • subject + action (one concrete moment, not a story)\n"
    "  • camera (e.g. close-up tracking shot, slow dolly-in, aerial pan, "
    "static medium shot)\n"
    "  • lighting (e.g. golden hour, soft window light, neon, overcast)\n"
    "  • mood / style (e.g. cinematic, hand-held documentary, anime, "
    "pixar 3D, photoreal)\n"
    "  • micro-detail (one texture, one colour accent)\n\n"
    "Avoid hashtags, brand names, real public figures, text overlays. "
    "Output ONLY the prompt itself, no quotes, no preamble."
)


async def _build_visual_prompt(topic: str, llm: LlmProvider) -> str:
    text = await llm.complete(_VISUAL_SYSTEM, f"TOPIC: {topic.strip()}")
    cleaned = text.strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        cleaned = cleaned[1:-1].strip()
    return cleaned or topic


def _first_sentence(text: str, max_len: int = 140) -> str:
    text = text.strip()
    if not text:
        return ""
    for sep in [". ", "! ", "? ", "\n"]:
        if sep in text:
            piece = text.split(sep, 1)[0].strip()
            if 10 < len(piece) <= max_len:
                return piece
    return text[:max_len].rstrip()
