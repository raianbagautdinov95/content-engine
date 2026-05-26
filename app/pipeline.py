from __future__ import annotations

from app.config import Settings
from app.models import VideoGenRequest
from app.services import script_gen, slides, video as video_service, voice
from app.services.jobs import Job, JobStore
from app.services.llm import LlmProvider


async def run_video_pipeline(
    store: JobStore,
    job_id: str,
    req: VideoGenRequest,
    llm: LlmProvider,
    settings: Settings,
) -> None:
    work_dir = settings.OUTPUTS_DIR / f"job_{job_id}"
    try:
        await store.update(
            job_id, status="running", progress=0.05, message="Generating script"
        )
        script = await script_gen.generate_for_video(req.topic, req.language, llm)

        await store.update(job_id, progress=0.30, message="Synthesizing voice")
        voice_path = await voice.synthesize(script, req.language, settings, work_dir)

        await store.update(job_id, progress=0.55, message="Rendering slides")
        slide_paths = slides.render_all(script, work_dir, req.language)

        await store.update(job_id, progress=0.75, message="Composing video")
        video_path = await video_service.compose(voice_path, slide_paths, work_dir)

        await store.update(
            job_id,
            status="done",
            progress=1.0,
            message="Done",
            result={
                "video_path": str(video_path),
                "voice_path": str(voice_path),
                "slides": [str(p) for p in slide_paths],
                "script": script,
                "language": req.language,
            },
        )
    except Exception as e:
        await store.update(job_id, status="failed", error=str(e), message=str(e))
