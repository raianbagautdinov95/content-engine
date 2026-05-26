from __future__ import annotations

import asyncio
import logging
import uuid as _uuid
from pathlib import Path

log = logging.getLogger(__name__)

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.config import (
    DEFAULT_ENV_FILE,
    Settings,
    get_settings,
    invalidate_settings,
)
from app.models import (
    ImageGenRequest,
    PipelineRequest,
    PublishRequest,
    PublishResult,
    SettingsUpdate,
    SettingsView,
    TalkingHeadRequest,
    TextGenRequest,
    TextGenResponse,
    VideoAiRequest,
    VideoGenRequest,
    _mask,
)
from app.pipeline import run_video_pipeline
from app.services.pipeline_post import run as run_pipeline_post
from app.talking_head_pipeline import run as run_talking_head
from app.services import analytics, image_ai, image_gen, settings_persist, text_gen
from app.services.history import HistoryStore, get_default_store as get_history_store
from app.services.schedule import ScheduleStore, get_default_store as get_schedule_store
from app.services.instagram import InstagramClient, build_default_client as build_ig
from app.services.jobs import JobStore, get_default_store
from app.services.llm import LlmProvider, build_default_llm
from app.services.publisher import IgPublisher, build_default_publisher as build_pub

router = APIRouter()


def get_llm() -> LlmProvider:
    return build_default_llm()


def get_store() -> JobStore:
    return get_default_store()


def get_ig_client() -> InstagramClient:
    return build_ig()


def get_ig_publisher() -> IgPublisher:
    return build_pub()


def get_history() -> HistoryStore:
    return get_history_store()


def get_schedule() -> ScheduleStore:
    return get_schedule_store()


@router.post(
    "/chat/stream",
    tags=["chat"],
    summary="Multi-turn chat with the configured LLM, SSE stream",
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def chat_stream(
    payload: dict,
    llm: LlmProvider = Depends(get_llm),
):
    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(400, "messages must be a non-empty list")

    async def _sse():
        try:
            async for chunk in llm.chat_stream(messages):
                safe = chunk.replace("\n", "\\n")
                yield f"data: {safe}\n\n"
        except PermissionError as e:
            yield f"event: error\ndata: 401 {e}\n\n"
        except Exception as e:
            yield f"event: error\ndata: 502 {e}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(_sse(), media_type="text/event-stream")


@router.get("/health", tags=["system"], summary="Liveness probe")
def health() -> dict[str, str]:
    return {"status": "ok"}


_LANGUAGE_NAMES = {
    "en": "English", "es": "Spanish", "ru": "Russian", "fr": "French",
    "de": "German", "pt": "Portuguese", "it": "Italian", "ja": "Japanese",
    "zh": "Mandarin Chinese", "hi": "Hindi", "ko": "Korean",
    "ar": "Arabic", "tr": "Turkish", "pl": "Polish", "nl": "Dutch",
    "uk": "Ukrainian",
}


_PLATFORM_RULES = {
    "instagram": (
        "Instagram Reels / feed caption. 1–2 short paragraphs, "
        "warm and cinematic. 2–4 emojis tastefully placed (NOT a wall). "
        "End with 8–12 mixed broad+niche hashtags, lowercase, no spam "
        "tags like #fyp."
    ),
    "tiktok": (
        "TikTok caption. ONE punchy line, hook-led, max 12 words. "
        "Drop 5–8 trending hashtags (mix #fyp #foryou + 3 niche tags). "
        "No emojis unless one earns its place."
    ),
    "twitter": (
        "X (Twitter) post. ONE line, max 280 characters total. "
        "Provocative, hooky, no hashtags inline — append 1–2 hashtags at "
        "the very end. No emojis."
    ),
    "linkedin": (
        "LinkedIn post. 2–3 short paragraphs (one sentence each) with line "
        "breaks. Reflective, professional but human. End with a single "
        "open-ended question and 3–5 niche hashtags."
    ),
    "telegram": (
        "Telegram channel post. 1 short paragraph, conversational. "
        "Optional 1 emoji. No hashtags (Telegram channels ignore them)."
    ),
}


@router.post(
    "/generate/captions",
    tags=["skills"],
    summary="Generate per-platform captions + hashtags for a finished script",
)
async def generate_captions(
    payload: dict = Body(
        ...,
        example={
            "script": "Three things nobody told me about getting good at this.",
            "language": "en",
            "platforms": ["instagram", "tiktok", "twitter"],
        },
    ),
    llm: LlmProvider = Depends(get_llm),
) -> dict:
    script = (payload.get("script") or "").strip()
    language = (payload.get("language") or "en").strip().lower()
    platforms = payload.get("platforms")
    if not platforms or not isinstance(platforms, list):
        platforms = ["instagram", "tiktok", "twitter", "linkedin"]
    bad = [p for p in platforms if p not in _PLATFORM_RULES]
    if bad:
        raise HTTPException(
            400,
            f"Unknown platforms: {bad}. "
            f"Use any of: {', '.join(sorted(_PLATFORM_RULES))}.",
        )
    if len(script) < 10:
        raise HTTPException(400, "script must be at least 10 characters.")

    lang_name = _LANGUAGE_NAMES.get(language, language)
    rules_block = "\n".join(
        f"- {p}: {_PLATFORM_RULES[p]}" for p in platforms
    )
    keys = ", ".join(f'"{p}"' for p in platforms)
    system = (
        "You write social-media captions that ship videos. The user just "
        "rendered a short AI talking-head video with the script below. "
        f"Write captions in {lang_name} for these platforms, each with "
        "the platform's own style:\n"
        f"{rules_block}\n\n"
        "Return STRICT JSON: "
        '{"captions": {'
        + ", ".join(
            f'{key_name}: {{"caption": "...", "hashtags": "..."}}'
            for key_name in [f'"{p}"' for p in platforms]
        )
        + "}}. "
        "Where 'caption' is the body to paste into the post (do NOT embed "
        "hashtags inside it for instagram/tiktok/linkedin — put them in "
        "the 'hashtags' field as a single space-separated string starting "
        "with #). For X (twitter) and telegram, put trailing hashtags "
        "(if any) at the end of 'caption' and leave 'hashtags' empty. "
        f"Use ONLY these keys: {keys}. "
        "Output ONLY the JSON object, no preamble."
    )
    try:
        raw = await llm.complete(system=system, user=f"Script:\n{script}")
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"LLM error: {e}") from e

    import json as _json
    import re as _re
    text = raw.strip()
    if text.startswith("```"):
        text = _re.sub(r"^```(?:json)?\s*", "", text)
        text = _re.sub(r"\s*```$", "", text)
    try:
        parsed = _json.loads(text)
    except Exception:
        match = _re.search(r"\{[\s\S]*\}", text)
        if not match:
            raise HTTPException(
                502, f"LLM returned non-JSON: {raw[:200]}"
            )
        try:
            parsed = _json.loads(match.group(0))
        except Exception as e:
            raise HTTPException(
                502, f"Could not parse LLM JSON: {e}; raw={raw[:200]}"
            ) from e

    caps = parsed.get("captions") or {}
    if not isinstance(caps, dict) or not caps:
        raise HTTPException(502, "LLM returned no captions.")
    out: dict = {}
    for p in platforms:
        v = caps.get(p)
        if not isinstance(v, dict):
            continue
        caption = (v.get("caption") or "").strip()
        hashtags = (v.get("hashtags") or "").strip()
        if not caption:
            continue
        out[p] = {"caption": caption, "hashtags": hashtags}
    if not out:
        raise HTTPException(502, "All caption variants were empty.")
    return {
        "captions": out,
        "script": script,
        "language": language,
    }


_HOOK_STYLES = {
    "hooks":       "punchy 1-line TikTok/Reels openers that promise a payoff",
    "business":    "first-person founder pitches that land in 2 sentences",
    "sales":       "direct-response CTAs with a clear next step",
    "tutorial":    "concise 'today I'm showing you how to' how-to openers",
    "polyglot":    "lines that show off multilingual range, mixing 2-3 languages",
    "personal":    "warm, human one-liners (anniversary, apology, future-self note)",
    "marketing":   "branded subscribe/follow CTAs",
    "celebration": "toast / birthday / anniversary speeches",
}


@router.post(
    "/generate/twin_hooks",
    tags=["skills"],
    summary="Generate 5 hook-script variants from a topic",
)
async def generate_twin_hooks(
    payload: dict = Body(
        ...,
        example={
            "topic": "morning routine for founders",
            "language": "en",
            "style": "hooks",
        },
    ),
    llm: LlmProvider = Depends(get_llm),
) -> dict:
    topic = (payload.get("topic") or "").strip()
    language = (payload.get("language") or "en").strip().lower()
    style = (payload.get("style") or "hooks").strip().lower()
    if len(topic) < 3:
        raise HTTPException(400, "topic must be at least 3 characters.")
    if style not in _HOOK_STYLES:
        raise HTTPException(
            400,
            f"Unknown style '{style}'. Use one of: "
            f"{', '.join(sorted(_HOOK_STYLES))}.",
        )

    lang_name = _LANGUAGE_NAMES.get(language, language)
    style_desc = _HOOK_STYLES[style]
    system = (
        "You are a viral short-form video writer who creates scripts for "
        "AI talking-head clips (TikTok, Reels). Style: "
        f"{style_desc}. Each variant MUST be: "
        f"language={lang_name}; under 25 words; spoken-natural (no stage "
        "directions); end on a hook that holds the next-second attention; "
        "no emojis inside the body, no hashtags, no quotation marks. "
        "Return STRICT JSON: "
        '{"variants":[{"title":"...","body":"..."},'
        '{"title":"...","body":"..."},'
        '{"title":"...","body":"..."},'
        '{"title":"...","body":"..."},'
        '{"title":"...","body":"..."}]}. '
        "Exactly 5 variants. Title is a 2-3-word label (e.g. 'Curiosity gap'). "
        "Output ONLY the JSON object, nothing else."
    )
    try:
        raw = await llm.complete(system=system, user=f"Topic: {topic}")
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"LLM error: {e}") from e

    import json as _json
    import re as _re
    text = raw.strip()
    if text.startswith("```"):
        text = _re.sub(r"^```(?:json)?\s*", "", text)
        text = _re.sub(r"\s*```$", "", text)
    try:
        parsed = _json.loads(text)
    except Exception:
        match = _re.search(r"\{[\s\S]*\}", text)
        if not match:
            raise HTTPException(
                502, f"LLM returned non-JSON: {raw[:200]}"
            )
        try:
            parsed = _json.loads(match.group(0))
        except Exception as e:
            raise HTTPException(
                502, f"Could not parse LLM JSON: {e}; raw={raw[:200]}"
            ) from e

    variants = parsed.get("variants") or []
    if not isinstance(variants, list) or not variants:
        raise HTTPException(502, "LLM returned no variants.")
    out: list[dict] = []
    for v in variants[:5]:
        if not isinstance(v, dict):
            continue
        title = (v.get("title") or "").strip()
        body = (v.get("body") or "").strip().strip('"').strip("'")
        if not body:
            continue
        out.append({
            "id": f"ai-{style}-{len(out) + 1}",
            "title": title or f"Variant {len(out) + 1}",
            "body": body,
        })
    if not out:
        raise HTTPException(502, "LLM variants were all empty.")
    return {
        "variants": out,
        "topic": topic,
        "language": language,
        "style": style,
    }


@router.post(
    "/translate",
    tags=["skills"],
    summary="Translate a script into the target language",
)
async def translate(
    payload: dict = Body(
        ...,
        example={"text": "Hi! I'm Raian's twin.", "target_language": "es"},
    ),
    llm: LlmProvider = Depends(get_llm),
) -> dict:
    text = (payload.get("text") or "").strip()
    target = (payload.get("target_language") or "").strip().lower()
    if len(text) < 4:
        raise HTTPException(400, "text must be at least 4 characters.")
    if target not in _LANGUAGE_NAMES:
        raise HTTPException(
            400,
            f"Unsupported target_language '{target}'. "
            f"Use one of: {', '.join(sorted(_LANGUAGE_NAMES))}.",
        )

    target_name = _LANGUAGE_NAMES[target]
    system = (
        "You are a professional translator for short social-media video "
        "scripts. Translate the user's text into "
        f"{target_name}. Preserve tone, cadence, punctuation and any "
        "personal names exactly as written. Keep emojis and hashtags. "
        "Return ONLY the translation — no prefix, no quotes, no notes."
    )
    try:
        translated = await llm.complete(system=system, user=text)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"LLM error: {e}") from e

    translated = translated.strip().strip('"').strip("'").strip()
    return {
        "text": translated,
        "target_language": target,
        "target_name": target_name,
    }


@router.post(
    "/scenes/split",
    tags=["skills"],
    summary="Break a script into 3-5 visual scenes",
)
async def split_scenes_endpoint(
    payload: dict = Body(
        ...,
        example={
            "script": "Hi! Today I'll show 3 productivity tips.",
            "target_duration": 12.0,
        },
    ),
    llm: LlmProvider = Depends(get_llm),
) -> dict:
    from app.services.scene_splitter import split_scenes

    script = (payload.get("script") or "").strip()
    if len(script) < 4:
        raise HTTPException(400, "script must be at least 4 characters.")

    raw_dur = payload.get("target_duration")
    target_duration: float | None = None
    if raw_dur is not None:
        try:
            target_duration = float(raw_dur)
            if target_duration <= 0:
                target_duration = None
        except (TypeError, ValueError):
            target_duration = None

    scenes = await split_scenes(
        script, llm=llm, target_duration=target_duration,
    )
    return {"scenes": scenes, "count": len(scenes)}


@router.get(
    "/stock/search",
    tags=["skills"],
    summary="Search Pexels for short stock videos",
)
async def stock_search_endpoint(
    q: str = Query(..., min_length=1, description="Search keywords"),
    n: int = Query(5, ge=1, le=15, description="Max results"),
    min_seconds: float = Query(2.0, ge=0, description="Skip clips shorter than this"),
) -> dict:
    from app.services.stock_footage import search_stock_video

    results = await search_stock_video(
        q, per_page=n, min_seconds=min_seconds,
    )
    return {"results": results, "count": len(results), "query": q}


@router.get(
    "/templates/trending",
    tags=["templates"],
    summary="List trending templates",
)
async def list_templates_endpoint(
    category: str = Query("", description="Filter by category, empty=all"),
    community_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    from app.services.templates_store import (
        get_default_store, ensure_seeded,
    )
    store = get_default_store()
    await ensure_seeded(store)
    rows = await store.list_trending(
        category=category or None,
        community_only=community_only,
        limit=limit,
    )
    return {"results": rows, "count": len(rows)}


@router.get(
    "/templates/{template_id}",
    tags=["templates"],
    summary="Get one template by id.",
)
async def get_template_endpoint(template_id: str) -> dict:
    from app.services.templates_store import get_default_store
    store = get_default_store()
    row = await store.get_by_id(template_id)
    if not row:
        raise HTTPException(404, f"Template not found: {template_id}")
    try:
        await store.increment(template_id, "view_count")
    except Exception:
        pass
    return row


@router.post(
    "/templates",
    tags=["templates"],
    summary="Submit a new community template.",
)
async def submit_template_endpoint(
    payload: dict = Body(
        ...,
        example={
            "title": "My sunset edit",
            "emoji": "🌅",
            "category": "photo",
            "slot_count": 6,
            "per_slot_seconds": 1.5,
            "transitions": ["zoom_in", "fade"],
            "music_id": "lofi",
            "caption_style": "minimal",
            "preview_url": "https://...",
            "thumbnail_url": "https://...",
            "author_handle": "raian",
        },
    ),
) -> dict:
    from app.services.templates_store import get_default_store
    title = (payload.get("title") or "").strip()
    if len(title) < 3:
        raise HTTPException(400, "title must be ≥ 3 chars.")
    tid = (payload.get("id") or "").strip()
    if not tid:
        import re as _re, uuid as _u
        slug = _re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")[:32]
        tid = f"u_{slug}_{_u.uuid4().hex[:6]}"

    template = {**payload, "id": tid, "is_community": True}
    store = get_default_store()
    saved = await store.insert(template)
    return saved


@router.post(
    "/templates/{template_id}/like",
    tags=["templates"],
    summary="Like a template (+1 like_count).",
)
async def like_template_endpoint(template_id: str) -> dict:
    from app.services.templates_store import get_default_store
    store = get_default_store()
    await store.increment(template_id, "like_count")
    row = await store.get_by_id(template_id)
    return row or {"id": template_id, "like_count": 1}


@router.post(
    "/templates/{template_id}/use",
    tags=["templates"],
    summary="Increment use_count (called when user renders with this template).",
)
async def use_template_endpoint(template_id: str) -> dict:
    from app.services.templates_store import get_default_store
    store = get_default_store()
    await store.increment(template_id, "use_count")
    return {"ok": True, "id": template_id}


@router.post(
    "/templates/{template_id}/render",
    tags=["templates"],
    summary="Render a template with user-supplied photos",
)
async def render_template_endpoint(
    template_id: str,
    photos: list[UploadFile] = File(
        ..., description="N photos to fill the template's slots."
    ),
    store: JobStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> dict:
    from app.services.templates_store import get_default_store

    if not photos:
        raise HTTPException(400, "Send at least one photo.")
    if len(photos) > 30:
        raise HTTPException(400, "Max 30 photos per template.")

    tstore = get_default_store()
    template = await tstore.get_by_id(template_id)
    if not template:
        raise HTTPException(404, f"Template not found: {template_id}")

    # UploadFile streams die when the request ends, so read into memory now.
    photo_bytes: list[tuple[str, bytes]] = []
    for i, up in enumerate(photos):
        data = await up.read()
        if len(data) < 256:
            raise HTTPException(400, f"Photo #{i} too small (<256 bytes).")
        if len(data) > 15 * 1024 * 1024:
            raise HTTPException(400, f"Photo #{i} too large (>15 MB).")
        photo_bytes.append((up.filename or f"photo_{i}.jpg", data))

    job = await store.create()
    asyncio.create_task(_run_template_render(
        store, job.id, template, photo_bytes, settings, history,
    ))
    return {"job_id": job.id, "template_id": template_id}


async def _run_template_render(
    store: JobStore,
    job_id: str,
    template: dict,
    photo_bytes: list[tuple[str, bytes]],
    settings: Settings,
    history: HistoryStore,
) -> None:
    from app.services import music as _music
    from app.services.template_assembler import (
        assemble_template_slideshow,
        TemplateAssemblyError,
    )
    from app.services.templates_store import get_default_store

    work_dir = Path(settings.OUTPUTS_DIR) / f"job_{job_id}"
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        await store.update(
            job_id, status="running", progress=0.05,
            message="Saving photos",
        )
        # Write all photos to disk
        photo_paths: list[Path] = []
        for fname, data in photo_bytes:
            # Sanitise filename; keep extension for ffmpeg autodetect.
            safe = "".join(c for c in fname if c.isalnum() or c in "._-")[-40:]
            if "." not in safe:
                safe += ".jpg"
            p = work_dir / safe
            p.write_bytes(data)
            photo_paths.append(p)

        await store.update(
            job_id, status="running", progress=0.20,
            message="Building slideshow",
        )
        out_path = work_dir / "result.mp4"
        await assemble_template_slideshow(template, photo_paths, out_path)

        # Music mix (best-effort)
        await store.update(
            job_id, status="running", progress=0.80,
            message="Mixing music",
        )
        music_id = (template.get("music_id") or "").strip()
        if music_id:
            try:
                mixed = await _music.add_music(out_path, music_id)
                if mixed != out_path and mixed.exists():
                    import shutil as _sh
                    _sh.move(str(mixed), str(out_path))
            except Exception as e:
                # Soft-fail — slideshow without music is still usable
                await store.update(
                    job_id, status="running", progress=0.85,
                    message=f"Music skipped: {e}",
                )

        # Record in history + bump template use count
        await history.insert(
            kind="video",
            params={
                "template_id": template["id"],
                "title": template.get("title", ""),
                "slot_count": template.get("slot_count"),
                "music_id": music_id,
                "filter": template.get("filter"),
            },
            result_file=str(out_path),
            model="template_assembler",
            extra={"job_id": job_id, "template_id": template["id"]},
        )
        await get_default_store().increment(template["id"], "use_count")

        await store.update(
            job_id, status="done", progress=1.0,
            result=str(out_path),
            message="Template rendered",
        )
    except TemplateAssemblyError as e:
        log.warning("template assembly failed: %s", e)
        await store.update(
            job_id, status="failed", error=str(e), message=str(e),
        )
    except Exception as e:
        log.exception("template render unexpected error: %s", e)
        await store.update(
            job_id, status="failed", error=str(e), message=str(e),
        )


@router.post(
    "/generate/text",
    tags=["skills"],
    response_model=TextGenResponse,
    summary="Skill #1 — generate social-media text",
)
async def generate_text(
    req: TextGenRequest,
    llm: LlmProvider = Depends(get_llm),
    history: HistoryStore = Depends(get_history),
) -> TextGenResponse:
    try:
        result = await text_gen.generate(req, llm)
    except PermissionError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM error: {e}") from e

    await history.save(
        kind="text",
        params=req.model_dump(),
        result_text=result.text,
        model=result.model or None,
    )
    return result


@router.post(
    "/generate/text/stream",
    tags=["skills"],
    summary="Skill #1 streamed — text/event-stream chunks",
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def generate_text_stream(
    req: TextGenRequest,
    llm: LlmProvider = Depends(get_llm),
    history: HistoryStore = Depends(get_history),
):
    buffer: list[str] = []

    async def _sse():
        try:
            async for chunk in text_gen.generate_stream(req, llm):
                buffer.append(chunk)
                safe = chunk.replace("\n", "\\n")
                yield f"data: {safe}\n\n"
        except PermissionError as e:
            yield f"event: error\ndata: 401 {e}\n\n"
        except Exception as e:
            yield f"event: error\ndata: 502 {e}\n\n"
        yield "data: [DONE]\n\n"
        if buffer:
            await history.save(
                kind="text",
                params=req.model_dump(),
                result_text="".join(buffer),
                model=llm.name or None,
                extra={"stream": True},
            )

    return StreamingResponse(_sse(), media_type="text/event-stream")


@router.post(
    "/generate/image",
    tags=["skills"],
    summary="Skill #2 — render a static post as PNG (pillow text card or DALL·E AI)",
    responses={200: {"content": {"image/png": {}}}},
)
async def generate_image(
    req: ImageGenRequest,
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> Response:
    try:
        if req.engine == "dalle":
            if not settings.LLM_API_KEY:
                raise HTTPException(
                    400,
                    "engine=dalle requires LLM_API_KEY (OpenAI). "
                    "Set it in Settings or switch engine to pillow.",
                )
            png = await image_ai.generate(req, settings.LLM_API_KEY)
            model = "dall-e-3"
        else:
            png = image_gen.render(req)
            model = "pillow"
    except HTTPException:
        raise
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(500, f"render error: {e}") from e

    out_dir = settings.OUTPUTS_DIR / "history_images"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"image_{_uuid.uuid4().hex[:8]}.png"
    path.write_bytes(png)
    await history.save(
        kind="image",
        params=req.model_dump(),
        result_file=str(path),
        model=model,
    )
    return Response(content=png, media_type="image/png")


@router.post("/generate/video", tags=["skills"])
async def generate_video(
    req: VideoGenRequest,
    store: JobStore = Depends(get_store),
    llm: LlmProvider = Depends(get_llm),
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> dict:
    job = await store.create()
    asyncio.create_task(
        _run_video_with_history(store, job.id, req, llm, settings, history),
    )
    return {"job_id": job.id}


async def _run_video_with_history(store, job_id, req, llm, settings, history):
    await run_video_pipeline(store, job_id, req, llm, settings)
    job = await store.get(job_id)
    if job and job.status == "done" and job.result:
        await history.save(
            kind="video",
            params=req.model_dump(),
            result_file=job.result.get("video_path"),
            result_text=job.result.get("script"),
            model=llm.name or None,
            extra={"job_id": job_id, "language": req.language},
        )


@router.post("/generate/video_ai", tags=["skills"], summary="Generate real moving video via fal.ai")
async def generate_video_ai(
    req: VideoAiRequest,
    store: JobStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> dict:
    if not settings.FAL_API_KEY:
        raise HTTPException(400, "FAL_API_KEY not configured. Add it in Settings.")
    job = await store.create()
    asyncio.create_task(_run_video_ai(store, job.id, req, settings, history))
    return {"job_id": job.id}


async def _run_video_ai(store, job_id, req, settings, history):
    from app.services import video_ai
    work_dir = settings.OUTPUTS_DIR / f"job_{job_id}"
    out_path = work_dir / f"video_ai_{job_id}.mp4"
    try:
        await store.update(job_id, status="running", progress=0.05,
                            message=f"Submitting to fal.ai ({req.model})")

        def progress(status: str, _data):
            mapping = {
                "submitting": 0.10,
                "in_queue": 0.20,
                "in_progress": 0.55,
                "completed": 0.92,
                "downloaded": 0.98,
            }
            import asyncio as _a
            _a.create_task(store.update(
                job_id, status="running",
                progress=mapping.get(status, 0.30),
                message=f"fal.ai: {status}",
            ))

        path = await video_ai.generate(
            req.prompt,
            model=req.model,
            api_key=settings.FAL_API_KEY,
            aspect_ratio=req.aspect_ratio,
            duration_seconds=req.duration_seconds,
            out_path=out_path,
            on_progress=progress,
        )
        await store.update(
            job_id, status="done", progress=1.0, message="Done",
            result={"video_path": str(path), "skill": "video_ai",
                    "prompt": req.prompt, "model": req.model},
        )
        await history.save(
            kind="video",
            params=req.model_dump(),
            result_file=str(path),
            model=f"fal.ai/{req.model}",
            extra={"job_id": job_id, "ai": True},
        )
    except Exception as e:
        await store.update(job_id, status="failed", error=str(e), message=str(e))


@router.post("/generate/talking_head", tags=["skills"])
async def generate_talking_head(
    req: TalkingHeadRequest,
    store: JobStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> dict:
    if not settings.HEYGEN_API_KEY:
        raise HTTPException(
            status_code=400,
            detail="HEYGEN_API_KEY not configured. Add it in Settings.",
        )
    job = await store.create()
    asyncio.create_task(_run_th_with_history(store, job.id, req, settings, history))
    return {"job_id": job.id}


async def _run_th_with_history(store, job_id, req, settings, history):
    await run_talking_head(store, job_id, req, settings)
    job = await store.get(job_id)
    if job and job.status == "done" and job.result:
        await history.save(
            kind="talking_head",
            params=req.model_dump(),
            result_file=job.result.get("video_path"),
            model="heygen",
            extra={"job_id": job_id},
        )


async def _synth_and_host_voice(
    settings: "Settings", elevenlabs_voice_id: str, script: str, work_dir,
    *, stability: float = 0.45, style: float = 0.0,
    job_id: str = "",
) -> str:
    # Self-host the mp3 via our own /jobs/{id}/voice when Railway gives us
    # a public domain — catbox / 0x0.st fallbacks turned out flaky.
    if not settings.ELEVENLABS_API_KEY:
        raise RuntimeError(
            "ELEVENLABS_API_KEY not configured — cannot use cloned voice.",
        )
    from app.services import elevenlabs_voices as _el
    mp3 = await _el.tts(
        settings.ELEVENLABS_API_KEY, elevenlabs_voice_id, script,
        stability=stability, style=style,
    )
    audio_path = work_dir / "voice.mp3"
    audio_path.write_bytes(mp3)

    import os
    public_domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if public_domain and job_id:
        return f"https://{public_domain}/jobs/{job_id}/voice"

    # Local dev (no Railway domain) — fall back to a public file host so a
    # NAT'd backend still gets a URL HeyGen can pull.
    from app.services.file_host import upload_to_public_host
    from pathlib import Path as _P
    return await upload_to_public_host(_P(audio_path))


@router.post(
    "/generate/photo_avatar",
    tags=["skills"],
    summary="Upload your own photo → HeyGen talking-head video",
)
async def generate_photo_avatar(
    image: UploadFile = File(..., description="Photo to animate (jpg/png)"),
    script: str = Form(..., min_length=10, max_length=4000),
    voice_id: str = Form(default=""),
    elevenlabs_voice_id: str = Form(default=""),
    width: int = Form(default=720, ge=480, le=1920),
    height: int = Form(default=1280, ge=480, le=1920),
    with_subtitles: bool = Form(
        default=False,
        description="Burn-in TikTok-style subtitles via Whisper API.",
    ),
    voice_stability: float = Form(
        default=0.45, ge=0.0, le=1.0,
        description="ElevenLabs stability. Lower=more variable.",
    ),
    voice_style: float = Form(
        default=0.0, ge=0.0, le=1.0,
        description="ElevenLabs style exaggeration. 0=neutral.",
    ),
    with_watermark: bool = Form(
        default=True,
        description="Burn 'Made with Twin' watermark in bottom-right corner.",
    ),
    watermark_text: str = Form(
        default="Made with Twin",
        max_length=80,
        description="Customise the watermark text (max 80 chars).",
    ),
    music_id: str = Form(
        default="",
        max_length=32,
        description="Background music id. Empty=no music. "
                    "Available ids: lofi, hype, motivational, calm, "
                    "funny, epic. Unknown id is a soft no-op.",
    ),
    subtitle_style: str = Form(
        default="tiktok",
        max_length=32,
        description="Subtitle style. One of: tiktok (default, yellow), "
                    "tiktok_white, mrbeast, reels, minimal, word_reveal.",
    ),
    multi_scene: bool = Form(
        default=False,
        description="Split script into scenes and overlay Pexels B-roll on "
                    "the talking-head base. Falls back to plain talking-head "
                    "on any error.",
    ),
    store: JobStore = Depends(get_store),
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> dict:
    if not voice_id and not elevenlabs_voice_id:
        raise HTTPException(
            400, "Provide either voice_id (HeyGen) or elevenlabs_voice_id.",
        )
    if not settings.HEYGEN_API_KEY:
        raise HTTPException(
            400, "HEYGEN_API_KEY not configured. Add it in Settings.",
        )
    if with_subtitles and not settings.LLM_API_KEY:
        raise HTTPException(
            400,
            "with_subtitles=true requires LLM_API_KEY (OpenAI) for Whisper.",
        )
    # Validate + read image bytes immediately so we don't pin the request
    content_type = (image.content_type or "image/jpeg").lower()
    if content_type not in ("image/jpeg", "image/jpg", "image/png"):
        raise HTTPException(
            400, f"Unsupported image type: {content_type}. Use JPEG or PNG.",
        )
    image_bytes = await image.read()
    if len(image_bytes) < 1024:
        raise HTTPException(400, "Image is too small (<1KB).")
    if len(image_bytes) > 10 * 1024 * 1024:
        raise HTTPException(400, "Image too large (>10 MB).")

    job = await store.create()
    asyncio.create_task(_run_photo_avatar(
        store, job.id, image_bytes, content_type,
        script, voice_id, elevenlabs_voice_id,
        width, height, with_subtitles,
        voice_stability, voice_style,
        with_watermark, watermark_text,
        music_id, subtitle_style, multi_scene,
        settings, history,
    ))
    return {"job_id": job.id}


async def _run_photo_avatar(
    store, job_id, image_bytes, content_type, script, voice_id,
    elevenlabs_voice_id, width, height, with_subtitles,
    voice_stability, voice_style,
    with_watermark, watermark_text,
    music_id, subtitle_style, multi_scene,
    settings, history,
):
    from app.services import heygen
    work_dir = settings.OUTPUTS_DIR / f"job_{job_id}"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_path = work_dir / f"photo_avatar_{job_id}.mp4"

    try:
        # ---- optional: synth voice with ElevenLabs first ----
        audio_url = None
        if elevenlabs_voice_id:
            await store.update(
                job_id, status="running", progress=0.05,
                message="Synthesising voice (ElevenLabs)",
            )
            audio_url = await _synth_and_host_voice(
                settings, elevenlabs_voice_id, script, work_dir,
                stability=voice_stability, style=voice_style,
                job_id=job_id,
            )

        # HeyGen free tier caps photo avatars at 3, so we reuse the id by
        # md5 of the image bytes — same selfie = same id, no new slot.
        import hashlib
        image_hash = hashlib.md5(image_bytes).hexdigest()
        cached_id = await history.get_cached_photo_avatar(image_hash)
        if cached_id:
            log.info(
                "photo_avatar: cache hit for hash %s → reusing %s",
                image_hash[:8], cached_id,
            )
            await store.update(
                job_id, status="running", progress=0.20,
                message="Reusing HeyGen avatar (cached)",
            )
            talking_photo_id = cached_id
        else:
            await store.update(
                job_id, status="running", progress=0.1,
                message="Uploading photo to HeyGen",
            )
            talking_photo_id = await heygen.upload_talking_photo(
                settings.HEYGEN_API_KEY, image_bytes,
                content_type=(
                    "image/png" if content_type == "image/png"
                    else "image/jpeg"
                ),
            )
            await history.cache_photo_avatar(image_hash, talking_photo_id)
            log.info(
                "photo_avatar: cached new upload — hash %s → %s",
                image_hash[:8], talking_photo_id,
            )

        await store.update(
            job_id, status="running", progress=0.25,
            message="Submitting render to HeyGen",
        )
        video_id = await heygen.create_video_from_talking_photo(
            settings.HEYGEN_API_KEY, script, talking_photo_id, voice_id,
            width=width, height=height, audio_url=audio_url,
        )

        await store.update(
            job_id, status="running", progress=0.40,
            message="HeyGen rendering…",
        )
        import asyncio as _a
        deadline = _a.get_event_loop().time() + 600
        while True:
            data = await heygen.get_status(settings.HEYGEN_API_KEY, video_id)
            status = (data.get("status") or "").lower()
            if status == "completed":
                url = data.get("video_url")
                if not url:
                    raise heygen.HeygenError("completed but no video_url")
                await store.update(
                    job_id, status="running", progress=0.85,
                    message="Downloading video",
                )
                await heygen.download_video(url, out_path)
                break
            if status == "failed":
                raise heygen.HeygenError(
                    f"HeyGen failed: {data.get('error') or data}",
                )
            if _a.get_event_loop().time() >= deadline:
                raise heygen.HeygenError("HeyGen render exceeded 10 min")
            await store.update(
                job_id, status="running",
                progress=min(0.80, 0.40 + 0.05),
                message=f"HeyGen: {status or 'rendering'}",
            )
            await _a.sleep(4)

        # Multi-scene must run BEFORE subtitles so subs land on top of the
        # final composite. Any failure here just keeps the original clip.
        if multi_scene:
            try:
                await store.update(
                    job_id, status="running", progress=0.86,
                    message="Planning scenes",
                )
                from app.services.scene_splitter import split_scenes as _split
                from app.services.multi_scene_assembler import (
                    assemble_multi_scene as _assemble,
                )
                from app.services import subtitles as _subs_ms

                scenes = await _split(script, llm=build_default_llm())
                if not scenes or len(scenes) < 2:
                    raise RuntimeError("scene splitter returned <2 scenes")

                _audio = out_path.parent / f"{out_path.stem}_msaudio.mp3"
                await _subs_ms.extract_audio(out_path, _audio)
                words = []
                try:
                    if settings.LLM_API_KEY:
                        words = await _subs_ms.transcribe_audio(
                            _audio, settings.LLM_API_KEY,
                        )
                finally:
                    try:
                        _audio.unlink()
                    except OSError:
                        pass

                await store.update(
                    job_id, status="running", progress=0.88,
                    message="Fetching B-roll",
                )
                await _assemble(out_path, scenes, words)
                await store.update(
                    job_id, status="running", progress=0.89,
                    message="Multi-scene composite ready",
                )
            except Exception as e:
                log.warning("multi_scene assembly skipped: %s", e)
                await store.update(
                    job_id, status="running", progress=0.89,
                    message=f"Multi-scene skipped: {e}",
                )

        if with_subtitles:
            from app.services import subtitles as _subs
            try:
                await store.update(
                    job_id, status="running", progress=0.90,
                    message="Transcribing audio (Whisper)",
                )
                await _subs.add_subtitles_to_video(
                    out_path, settings.LLM_API_KEY,
                    style_id=subtitle_style,
                )
                await store.update(
                    job_id, status="running", progress=0.97,
                    message="Subtitles burned",
                )
            except _subs.SubtitleError as e:
                await store.update(
                    job_id, status="running", progress=0.95,
                    message=f"Subtitles skipped: {e}",
                )

        if with_watermark and watermark_text.strip():
            from app.services import branding as _brand
            try:
                await store.update(
                    job_id, status="running", progress=0.98,
                    message="Adding watermark",
                )
                await _brand.add_watermark(out_path, watermark_text.strip())
            except _brand.BrandingError as e:
                await store.update(
                    job_id, status="running", progress=0.99,
                    message=f"Watermark skipped: {e}",
                )

        # Music goes last so it sits under everything else.
        music_applied = False
        if music_id.strip():
            from app.services import music as _music
            try:
                await store.update(
                    job_id, status="running", progress=0.99,
                    message=f"Mixing music ({music_id})",
                )
                mixed_path = await _music.add_music(out_path, music_id.strip())
                if mixed_path != out_path and mixed_path.exists():
                    import shutil as _shutil
                    _shutil.move(str(mixed_path), str(out_path))
                    music_applied = True
            except Exception as e:
                await store.update(
                    job_id, status="running", progress=0.995,
                    message=f"Music skipped: {e}",
                )

        await store.update(
            job_id, status="done", progress=1.0, message="Done",
            result={
                "video_path": str(out_path),
                "skill": "photo_avatar",
                "talking_photo_id": talking_photo_id,
                "subtitles": with_subtitles,
                "watermark": with_watermark,
                "music": music_id if music_applied else "",
            },
        )
        await history.save(
            kind="talking_head",
            params={
                "script": script, "voice_id": voice_id,
                "width": width, "height": height,
                "photo_avatar": True,
                "music_id": music_id if music_applied else "",
            },
            result_file=str(out_path),
            model="heygen/talking_photo",
            extra={"job_id": job_id, "talking_photo_id": talking_photo_id},
        )
    except Exception as e:
        await store.update(
            job_id, status="failed", error=str(e), message=str(e),
        )


@router.get(
    "/music/tracks",
    tags=["music"],
    summary="List background music ids that are actually present on disk.",
)
async def music_tracks() -> dict:
    from app.services import music as _music
    return {"items": _music.available_tracks()}


@router.get(
    "/music/{music_id}/preview",
    tags=["music"],
    summary="Stream the music track so the mobile picker can preview it.",
)
async def music_preview(music_id: str):
    from fastapi.responses import FileResponse
    from app.services import music as _music
    path = _music.track_path(music_id)
    if path is None:
        raise HTTPException(404, f"Unknown music id: {music_id}")
    return FileResponse(
        path,
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400, immutable"},
    )


@router.get(
    "/voices/elevenlabs",
    tags=["voices"],
    summary="List ElevenLabs voices (system + cloned).",
)
async def voices_elevenlabs_list(
    settings: Settings = Depends(get_settings),
) -> dict:
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(
            400, "ELEVENLABS_API_KEY not configured. Add it in .env.",
        )
    from app.services import elevenlabs_voices as _el
    try:
        items = await _el.list_voices(settings.ELEVENLABS_API_KEY)
    except _el.ElevenLabsError as e:
        raise HTTPException(502, str(e)) from e
    return {"items": items, "count": len(items)}


@router.post(
    "/voices/elevenlabs/clone",
    tags=["voices"],
    summary="Clone a voice from an uploaded audio sample.",
)
async def voices_elevenlabs_clone(
    audio: UploadFile = File(..., description="Voice sample (30s–5min)"),
    name: str = Form(..., min_length=1, max_length=80),
    description: str = Form(default=""),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(
            400, "ELEVENLABS_API_KEY not configured. Add it in .env.",
        )
    ctype = (audio.content_type or "audio/mpeg").lower()
    allowed = {
        "audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav",
        "audio/m4a", "audio/mp4", "audio/x-m4a", "audio/aac",
        "audio/ogg", "audio/webm",
    }
    if ctype not in allowed:
        raise HTTPException(
            400, f"Unsupported audio type: {ctype}. Use mp3/wav/m4a.",
        )
    blob = await audio.read()
    if len(blob) < 50_000:
        raise HTTPException(
            400, "Audio too short (<50KB). Need 30s–5min.",
        )
    if len(blob) > 25 * 1024 * 1024:
        raise HTTPException(400, "Audio too large (>25 MB).")

    from app.services import elevenlabs_voices as _el
    try:
        result = await _el.add_voice(
            settings.ELEVENLABS_API_KEY, name,
            [(audio.filename or "sample", blob, ctype)],
            description=description,
        )
    except _el.ElevenLabsError as e:
        raise HTTPException(502, str(e)) from e
    return result


@router.delete(
    "/voices/elevenlabs/{voice_id}",
    tags=["voices"],
    summary="Delete a cloned voice from ElevenLabs.",
)
async def voices_elevenlabs_delete(
    voice_id: str,
    settings: Settings = Depends(get_settings),
) -> dict:
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(
            400, "ELEVENLABS_API_KEY not configured.",
        )
    from app.services import elevenlabs_voices as _el
    try:
        await _el.delete_voice(settings.ELEVENLABS_API_KEY, voice_id)
    except _el.ElevenLabsError as e:
        code = 404 if "not found" in str(e).lower() else 502
        raise HTTPException(code, str(e)) from e
    return {"ok": True}


@router.post(
    "/voices/elevenlabs/tts",
    tags=["voices"],
    summary="Synthesise speech with an ElevenLabs voice. Returns mp3.",
    responses={200: {"content": {"audio/mpeg": {}}}},
)
async def voices_elevenlabs_tts(
    payload: dict,
    settings: Settings = Depends(get_settings),
) -> Response:
    voice_id = payload.get("voice_id")
    text = payload.get("text")
    if not isinstance(voice_id, str) or not voice_id:
        raise HTTPException(400, "voice_id required")
    if not isinstance(text, str) or len(text.strip()) < 1:
        raise HTTPException(400, "text required")
    if len(text) > 5000:
        raise HTTPException(400, "text too long (max 5000 chars)")
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(
            400, "ELEVENLABS_API_KEY not configured.",
        )
    from app.services import elevenlabs_voices as _el
    try:
        mp3 = await _el.tts(
            settings.ELEVENLABS_API_KEY, voice_id, text,
        )
    except _el.ElevenLabsError as e:
        raise HTTPException(502, str(e)) from e
    return Response(content=mp3, media_type="audio/mpeg")


@router.post(
    "/repurpose",
    tags=["skills"],
    summary="Rewrite a source text for multiple social platforms",
)
async def repurpose_post(
    payload: dict,
    llm: LlmProvider = Depends(get_llm),
    history: HistoryStore = Depends(get_history),
) -> dict:
    text = payload.get("text")
    platforms = payload.get("platforms")
    language = payload.get("language", "ru")
    if not isinstance(text, str) or len(text.strip()) < 4:
        raise HTTPException(400, "text must be at least 4 chars")
    if not isinstance(platforms, list) or not platforms:
        raise HTTPException(400, "platforms must be a non-empty list")
    allowed = {"twitter", "linkedin", "tiktok", "telegram", "threads"}
    targets = [p for p in platforms if p in allowed]
    if not targets:
        raise HTTPException(400, f"platforms must be subset of {sorted(allowed)}")

    from app.services import repurpose as _rp
    try:
        variants = await _rp.repurpose(text, targets, llm, language=language)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Repurpose error: {e}") from e

    await history.save(
        kind="text",
        params={"repurpose": True, "platforms": targets,
                "language": language, "source_preview": text[:200]},
        result_text=str({k: v[:200] + ('…' if len(v) > 200 else '') for k, v in variants.items()}),
        model=llm.name,
        extra={"repurpose_variants": variants},
    )
    return {"variants": variants, "model": llm.name}


@router.post(
    "/pipeline/post",
    tags=["pipeline"],
    summary="One topic → caption + image + optional avatar video",
)
async def pipeline_post(
    req: PipelineRequest,
    store: JobStore = Depends(get_store),
    llm: LlmProvider = Depends(get_llm),
    settings: Settings = Depends(get_settings),
    history: HistoryStore = Depends(get_history),
) -> dict:
    if req.with_avatar and not settings.HEYGEN_API_KEY:
        raise HTTPException(400, "with_avatar=true requires HEYGEN_API_KEY.")
    if req.image_engine == "dalle" and not settings.LLM_API_KEY:
        raise HTTPException(400, "image_engine=dalle requires LLM_API_KEY.")
    job = await store.create()
    asyncio.create_task(
        run_pipeline_post(store, job.id, req, llm, settings, history),
    )
    return {"job_id": job.id}


@router.get("/talking_head/avatars", tags=["skills"], summary="List available HeyGen avatars")
async def list_heygen_avatars(
    settings: Settings = Depends(get_settings),
) -> dict:
    if not settings.HEYGEN_API_KEY:
        raise HTTPException(400, "HEYGEN_API_KEY not configured. Add it in Settings.")
    try:
        from app.services import heygen as _hg
        items = await _hg.list_avatars(settings.HEYGEN_API_KEY)
        return {"items": items, "count": len(items)}
    except Exception as e:
        raise HTTPException(502, f"HeyGen avatars: {e}") from e


@router.get("/talking_head/voices", tags=["skills"], summary="List available HeyGen voices")
async def list_heygen_voices(
    settings: Settings = Depends(get_settings),
) -> dict:
    if not settings.HEYGEN_API_KEY:
        raise HTTPException(400, "HEYGEN_API_KEY not configured. Add it in Settings.")
    try:
        from app.services import heygen as _hg
        items = await _hg.list_voices(settings.HEYGEN_API_KEY)
        return {"items": items, "count": len(items)}
    except Exception as e:
        raise HTTPException(502, f"HeyGen voices: {e}") from e


@router.post("/schedule", tags=["schedule"], summary="Schedule a post for later")
async def schedule_create(
    payload: dict,
    store: ScheduleStore = Depends(get_schedule),
) -> dict:
    from datetime import datetime as _dt
    raw_at = payload.get("scheduled_at")
    media_type = payload.get("media_type")
    caption = payload.get("caption", "")
    image_path = payload.get("image_path")
    video_path = payload.get("video_path")
    if not raw_at:
        raise HTTPException(400, "scheduled_at (ISO 8601) is required.")
    if media_type not in ("IMAGE", "VIDEO", "REELS"):
        raise HTTPException(400, "media_type must be IMAGE / VIDEO / REELS.")
    if media_type == "IMAGE" and not image_path:
        raise HTTPException(400, "image_path required for IMAGE.")
    if media_type in ("VIDEO", "REELS") and not video_path:
        raise HTTPException(400, f"video_path required for {media_type}.")
    try:
        scheduled_at = _dt.fromisoformat(raw_at.replace("Z", "+00:00"))
    except ValueError as e:
        raise HTTPException(400, f"bad scheduled_at: {e}") from e
    sid = await store.create(
        scheduled_at=scheduled_at,
        media_type=media_type,
        caption=caption,
        image_path=image_path,
        video_path=video_path,
    )
    return {"id": sid}


@router.get("/schedule", tags=["schedule"], summary="List scheduled posts")
async def schedule_list(
    status: str | None = None,
    store: ScheduleStore = Depends(get_schedule),
) -> dict:
    items = await store.list(status=status)
    return {"items": items, "count": len(items)}


@router.delete("/schedule/{post_id}", tags=["schedule"], summary="Cancel a pending post")
async def schedule_cancel(
    post_id: int, store: ScheduleStore = Depends(get_schedule),
) -> dict:
    existing = await store.get(post_id)
    if existing is None:
        raise HTTPException(404, "scheduled post not found")
    if existing["status"] != "pending":
        raise HTTPException(409, f"cannot cancel status={existing['status']}")
    await store.cancel(post_id)
    return {"ok": True}


@router.post(
    "/upload/public",
    tags=["upload"],
    summary="Upload a local file to a free public host, return HTTPS URL.",
)
async def upload_public(payload: dict) -> dict:
    from pathlib import Path as _P
    from app.services.file_host import upload_to_public_host, FileHostError
    raw = payload.get("path")
    if not isinstance(raw, str) or not raw:
        raise HTTPException(400, "Body must include a non-empty `path` string.")
    p = _P(raw)
    if not p.exists():
        raise HTTPException(404, f"file not found: {raw}")
    try:
        url = await upload_to_public_host(p)
    except FileHostError as e:
        raise HTTPException(502, str(e)) from e
    provider = "catbox.moe" if "catbox.moe" in url else (
        "0x0.st" if "0x0.st" in url else "unknown")
    return {"url": url, "provider": provider, "size_bytes": p.stat().st_size}


@router.post(
    "/social/instagram/exchange_token",
    tags=["social"],
    summary="Exchange a short-lived IG/Page token for a long-lived (~60 days) one.",
)
async def exchange_ig_token(payload: dict) -> dict:
    short = payload.get("short_token")
    app_id = payload.get("app_id")
    app_secret = payload.get("app_secret")
    if not (short and app_id and app_secret):
        raise HTTPException(
            400, "short_token, app_id and app_secret are required.",
        )
    import httpx
    url = "https://graph.facebook.com/v21.0/oauth/access_token"
    params = {
        "grant_type": "fb_exchange_token",
        "client_id": app_id,
        "client_secret": app_secret,
        "fb_exchange_token": short,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as cli:
            res = await cli.get(url, params=params)
        if res.status_code != 200:
            raise HTTPException(502, f"FB exchange {res.status_code}: {res.text[:300]}")
        data = res.json() or {}
        token = data.get("access_token")
        if not token:
            raise HTTPException(502, f"No access_token in response: {data}")
        return {"long_lived_token": token, "expires_in": data.get("expires_in", 0)}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"Exchange failed: {e}") from e


@router.get(
    "/social/instagram",
    tags=["social"],
    summary="Skill #5 — Instagram account analytics + recent post insights",
)
async def social_instagram(
    limit: int = 12,
    client: InstagramClient = Depends(get_ig_client),
) -> dict:
    if limit < 1 or limit > 50:
        raise HTTPException(400, "limit must be between 1 and 50")
    try:
        return await analytics.fetch_instagram(client, limit=limit)
    except PermissionError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Instagram error: {e}") from e


@router.get(
    "/social/instagram/export",
    tags=["social"],
    summary="Export recent posts + insights as CSV",
    responses={200: {"content": {"text/csv": {}}}},
)
async def social_instagram_export(
    limit: int = 100,
    client: InstagramClient = Depends(get_ig_client),
) -> Response:
    if limit < 1 or limit > 500:
        raise HTTPException(400, "limit must be between 1 and 500")
    try:
        data = await analytics.fetch_instagram(client, limit=limit)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Export error: {e}") from e

    import csv
    import io
    from datetime import datetime as _dt
    buf = io.StringIO()
    w = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)

    acc = data.get("account") or {}
    w.writerow(["# Instagram analytics export"])
    w.writerow(["account", acc.get("username", "")])
    w.writerow(["followers", acc.get("followers_count", 0)])
    w.writerow(["following", acc.get("follows_count", 0)])
    w.writerow(["posts_total", acc.get("media_count", 0)])
    w.writerow(["mock", str(data.get("is_mock", False))])
    w.writerow(["exported_at", _dt.utcnow().isoformat() + "Z"])
    w.writerow([])
    w.writerow([
        "id", "timestamp", "weekday", "hour", "media_type", "permalink",
        "impressions", "reach", "engagement", "likes", "comments", "caption",
    ])
    for p in data.get("posts", []):
        ins = p.get("insights", {})
        ts = p.get("timestamp", "")
        wd = ""
        hr = ""
        try:
            dt = _dt.fromisoformat(ts.replace("Z", "+00:00")).astimezone()
            wd = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][dt.weekday()]
            hr = f"{dt.hour:02d}"
        except Exception:
            pass
        w.writerow([
            p.get("id", ""), ts, wd, hr,
            p.get("media_type", ""), p.get("permalink", ""),
            ins.get("impressions", 0), ins.get("reach", 0),
            ins.get("engagement", 0), ins.get("likes", 0),
            ins.get("comments", 0),
            (p.get("caption") or "").replace("\n", " "),
        ])

    # BOM so Excel autodetects UTF-8 on import.
    out = buf.getvalue().encode("utf-8-sig")
    fname = f"ig_analytics_{_dt.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        content=out,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@router.get(
    "/social/instagram/best_times",
    tags=["social"],
    summary="Best posting times — engagement aggregated by weekday & hour",
)
async def social_instagram_best_times(
    sample: int = 50,
    client: InstagramClient = Depends(get_ig_client),
) -> dict:
    if sample < 1 or sample > 200:
        raise HTTPException(400, "sample must be between 1 and 200")
    try:
        return await analytics.fetch_best_times(client, sample_size=sample)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Best-times error: {e}") from e


@router.get(
    "/social/instagram/post/{media_id}/comments_insights",
    tags=["social"],
    summary="LLM analysis of post comments (sentiment / questions / themes / ideas)",
)
async def social_instagram_comments_insights(
    media_id: str,
    limit: int = 50,
    client: InstagramClient = Depends(get_ig_client),
    llm: LlmProvider = Depends(get_llm),
) -> dict:
    if limit < 1 or limit > 200:
        raise HTTPException(400, "limit must be between 1 and 200")
    try:
        comments = await client.get_media_comments(media_id, limit=limit)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Comments fetch error: {e}") from e

    from app.services import comment_insights
    try:
        result = await comment_insights.analyse(comments, llm)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"LLM analysis error: {e}") from e

    return {
        "media_id": media_id,
        "comments_count": len(comments),
        "is_mock_comments": getattr(client, "is_mock", False),
        "insights": result,
        "model": llm.name,
    }


@router.get(
    "/social/instagram/post/{media_id}",
    tags=["social"],
    summary="Detailed per-post insights (daily breakdown + totals + peak day)",
)
async def social_instagram_post(
    media_id: str,
    client: InstagramClient = Depends(get_ig_client),
) -> dict:
    try:
        return await client.get_media_detail(media_id)
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Instagram post detail error: {e}") from e


@router.post(
    "/social/publish",
    tags=["social"],
    response_model=PublishResult,
    summary="Skill #6 — publish IMAGE / VIDEO / REELS to Instagram",
)
async def social_publish(
    req: PublishRequest,
    publisher: IgPublisher = Depends(get_ig_publisher),
    history: HistoryStore = Depends(get_history),
) -> PublishResult:
    if req.media_type == "IMAGE" and not req.image_url:
        raise HTTPException(400, "image_url required for IMAGE")
    if req.media_type in ("VIDEO", "REELS") and not req.video_url:
        raise HTTPException(400, f"video_url required for {req.media_type}")

    # Local filesystem paths need uploading to a public host before Meta can
    # fetch them. Mock publisher doesn't care but still useful to verify.
    from app.services.file_host import looks_like_local_path, upload_to_public_host
    image_url = req.image_url
    video_url = req.video_url
    upload_warnings: list[str] = []
    try:
        if image_url and looks_like_local_path(image_url):
            from pathlib import Path as _P
            image_url = await upload_to_public_host(_P(image_url))
        if video_url and looks_like_local_path(video_url):
            from pathlib import Path as _P
            video_url = await upload_to_public_host(_P(video_url))
    except Exception as e:
        upload_warnings.append(str(e))
        # If real (non-mock) publisher, abort — Meta can't fetch local files.
        if not getattr(publisher, "is_mock", False):
            raise HTTPException(
                502, f"Upload to public host failed: {e}",
            ) from e

    try:
        result = await publisher.publish(
            req.media_type, req.caption, image_url, video_url
        )
    except PermissionError as e:
        raise HTTPException(401, str(e)) from e
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(502, f"Publish failed: {e}") from e

    if upload_warnings:
        result["upload_warnings"] = upload_warnings
    if image_url and image_url != req.image_url:
        result["image_url"] = image_url
    if video_url and video_url != req.video_url:
        result["video_url"] = video_url

    await history.save(
        kind="publish",
        params={**req.model_dump(),
                "resolved_image_url": image_url,
                "resolved_video_url": video_url},
        result_text=result.get("permalink") or "",
        model="instagram" if not result.get("is_mock") else "mock",
        extra=result,
    )
    return PublishResult(
        media_id=result.get("media_id", ""),
        media_type=result.get("media_type", req.media_type),
        permalink=result.get("permalink", ""),
        published_at=result.get("published_at", ""),
        is_mock=bool(result.get("is_mock", False)),
    )


@router.get("/jobs/{job_id}", tags=["jobs"])
async def get_job(job_id: str, store: JobStore = Depends(get_store)) -> dict:
    job = await store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job.public()


@router.get(
    "/jobs/{job_id}/video",
    tags=["jobs"],
    responses={200: {"content": {"video/mp4": {}}}},
)
async def get_job_video(
    job_id: str, store: JobStore = Depends(get_store)
) -> FileResponse:
    job = await store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if job.status != "done" or not job.result or "video_path" not in job.result:
        raise HTTPException(status_code=409, detail=f"job not ready (status={job.status})")
    path = Path(job.result["video_path"])
    if not path.exists():
        raise HTTPException(status_code=410, detail="artifact removed")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@router.get(
    "/jobs/{job_id}/voice",
    tags=["jobs"],
    summary="Stream the ElevenLabs voice mp3 for HeyGen to pull",
    responses={200: {"content": {"audio/mpeg": {}}}},
)
async def get_job_voice(
    job_id: str,
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    audio_path = settings.OUTPUTS_DIR / f"job_{job_id}" / "voice.mp3"
    if not audio_path.exists():
        raise HTTPException(404, "voice.mp3 not found for this job")
    return FileResponse(
        audio_path, media_type="audio/mpeg", filename="voice.mp3",
    )


@router.get(
    "/jobs/{job_id}/ai_clip",
    tags=["jobs"],
    responses={200: {"content": {"video/mp4": {}}}},
)
async def get_job_ai_clip(
    job_id: str, store: JobStore = Depends(get_store)
) -> FileResponse:
    job = await store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if not job.result or "ai_clip_path" not in job.result:
        raise HTTPException(status_code=409, detail=f"ai_clip not ready (status={job.status})")
    path = Path(job.result["ai_clip_path"])
    if not path.exists():
        raise HTTPException(status_code=410, detail="artifact removed")
    return FileResponse(path, media_type="video/mp4", filename=path.name)


@router.get(
    "/jobs/{job_id}/image",
    tags=["jobs"],
    responses={200: {"content": {"image/png": {}}}},
)
async def get_job_image(
    job_id: str, store: JobStore = Depends(get_store)
) -> FileResponse:
    job = await store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    if not job.result or "image_path" not in job.result:
        raise HTTPException(status_code=409, detail=f"image not ready (status={job.status})")
    path = Path(job.result["image_path"])
    if not path.exists():
        raise HTTPException(status_code=410, detail="artifact removed")
    return FileResponse(path, media_type="image/png", filename=path.name)


@router.get("/history", tags=["history"], summary="List generation history")
async def list_history(
    limit: int = 50,
    kind: str | None = None,
    history: HistoryStore = Depends(get_history),
) -> dict:
    if limit < 1 or limit > 500:
        raise HTTPException(400, "limit must be between 1 and 500")
    entries = await history.list(limit=limit, kind=kind)
    return {"entries": entries, "count": len(entries)}


@router.get("/history/{entry_id}", tags=["history"])
async def get_history_entry(
    entry_id: int,
    history: HistoryStore = Depends(get_history),
) -> dict:
    entry = await history.get(entry_id)
    if entry is None:
        raise HTTPException(404, "entry not found")
    return entry


@router.get(
    "/history/{entry_id}/file",
    tags=["history"],
    summary="Download the artifact (png/mp4) attached to a history entry",
)
async def get_history_file(
    entry_id: int,
    history: HistoryStore = Depends(get_history),
) -> FileResponse:
    entry = await history.get(entry_id)
    if entry is None:
        raise HTTPException(404, "entry not found")
    rf = entry.get("result_file")
    if not rf:
        raise HTTPException(404, "no file attached to this entry")
    path = Path(rf)
    if not path.exists():
        raise HTTPException(410, "file removed from disk")
    media_type = "image/png" if path.suffix.lower() == ".png" else "video/mp4"
    return FileResponse(path, media_type=media_type, filename=path.name)


@router.get(
    "/history/{entry_id}/thumb",
    tags=["history"],
    summary="Visual thumbnail — first frame for mp4, original for images.",
)
async def get_history_thumb(
    entry_id: int,
    history: HistoryStore = Depends(get_history),
) -> FileResponse:
    entry = await history.get(entry_id)
    if entry is None:
        raise HTTPException(404, "entry not found")
    rf = entry.get("result_file")
    if not rf:
        raise HTTPException(404, "no file attached to this entry")
    path = Path(rf)
    if not path.exists():
        raise HTTPException(410, "file removed from disk")

    suffix = path.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        media = "image/png" if suffix == ".png" else "image/jpeg"
        return FileResponse(path, media_type=media, filename=path.name)

    if suffix in {".mp4", ".mov", ".m4v", ".webm"}:
        cache = path.with_suffix(".thumb.jpg")
        if not cache.exists():
            try:
                import shutil as _shutil
                exe = _shutil.which("ffmpeg")
                if not exe:
                    try:
                        from imageio_ffmpeg import get_ffmpeg_exe
                        exe = get_ffmpeg_exe()
                    except Exception:
                        exe = "ffmpeg"
                import asyncio as _a
                proc = await _a.create_subprocess_exec(
                    exe, "-y",
                    "-ss", "1.0",
                    "-i", str(path),
                    "-vframes", "1",
                    "-vf", "scale='min(720,iw)':-2",
                    "-q:v", "4",
                    str(cache),
                    stdout=_a.subprocess.DEVNULL,
                    stderr=_a.subprocess.PIPE,
                )
                _, stderr = await proc.communicate()
                if proc.returncode != 0 or not cache.exists():
                    raise RuntimeError(
                        stderr[-200:].decode("utf-8", errors="replace"),
                    )
            except Exception as e:
                raise HTTPException(500, f"thumb failed: {e}") from e
        return FileResponse(cache, media_type="image/jpeg", filename=cache.name)

    raise HTTPException(415, f"unsupported file type for thumb: {suffix}")


@router.delete("/history/{entry_id}", tags=["history"])
async def delete_history_entry(
    entry_id: int,
    history: HistoryStore = Depends(get_history),
) -> dict:
    ok = await history.delete(entry_id)
    if not ok:
        raise HTTPException(404, "entry not found")
    return {"deleted": entry_id}


def _to_view(s: Settings) -> SettingsView:
    return SettingsView(
        llm_model=s.LLM_MODEL,
        has_llm_key=bool(s.LLM_API_KEY),
        llm_key_preview=_mask(s.LLM_API_KEY),
        has_elevenlabs_key=bool(s.ELEVENLABS_API_KEY),
        elevenlabs_key_preview=_mask(s.ELEVENLABS_API_KEY),
        elevenlabs_voice_id_ru=s.ELEVENLABS_VOICE_ID_RU,
        elevenlabs_voice_id_en=s.ELEVENLABS_VOICE_ID_EN,
        has_heygen_key=bool(s.HEYGEN_API_KEY),
        heygen_key_preview=_mask(s.HEYGEN_API_KEY),
        has_fal_key=bool(s.FAL_API_KEY),
        fal_key_preview=_mask(s.FAL_API_KEY),
        has_instagram_token=bool(s.INSTAGRAM_ACCESS_TOKEN),
        instagram_token_preview=_mask(s.INSTAGRAM_ACCESS_TOKEN),
        instagram_user_id=s.INSTAGRAM_USER_ID,
    )


@router.get(
    "/settings",
    tags=["system"],
    response_model=SettingsView,
)
def settings_view(s: Settings = Depends(get_settings)) -> SettingsView:
    return _to_view(s)


@router.put(
    "/settings",
    tags=["system"],
    response_model=SettingsView,
)
def settings_put(update: SettingsUpdate) -> SettingsView:
    mapping = {
        "llm_api_key": "LLM_API_KEY",
        "llm_model": "LLM_MODEL",
        "elevenlabs_api_key": "ELEVENLABS_API_KEY",
        "elevenlabs_voice_id_ru": "ELEVENLABS_VOICE_ID_RU",
        "elevenlabs_voice_id_en": "ELEVENLABS_VOICE_ID_EN",
        "heygen_api_key": "HEYGEN_API_KEY",
        "fal_api_key": "FAL_API_KEY",
        "instagram_user_id": "INSTAGRAM_USER_ID",
        "instagram_access_token": "INSTAGRAM_ACCESS_TOKEN",
    }
    updates: dict[str, str] = {}
    for src, dst in mapping.items():
        val = getattr(update, src, None)
        if val is not None:
            updates[dst] = val
    settings_persist.update_env(DEFAULT_ENV_FILE, updates)
    invalidate_settings()
    return _to_view(get_settings())
