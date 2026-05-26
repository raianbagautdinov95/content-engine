from __future__ import annotations

from app.config import Settings
from app.models import TalkingHeadRequest
from app.services import heygen
from app.services.jobs import JobStore


async def run(
    store: JobStore,
    job_id: str,
    req: TalkingHeadRequest,
    settings: Settings,
) -> None:
    if not settings.HEYGEN_API_KEY:
        await store.update(
            job_id,
            status="failed",
            error="HEYGEN_API_KEY not configured. Add it in Settings.",
        )
        return

    work_dir = settings.OUTPUTS_DIR / f"job_{job_id}"
    out_path = work_dir / f"talking_head_{job_id}.mp4"

    async def progress(status: str, _data):
        await store.update(
            job_id,
            status="running",
            message=f"HeyGen: {status}",
            progress={
                "pending": 0.20,
                "processing": 0.60,
                "completed": 0.95,
                "failed": 0.0,
            }.get(status, 0.30),
        )

    def progress_sync(status: str, data):
        import asyncio
        asyncio.create_task(progress(status, data))

    try:
        await store.update(job_id, status="running", progress=0.05, message="Starting HeyGen render")
        path = await heygen.render_and_wait(
            api_key=settings.HEYGEN_API_KEY,
            script=req.script,
            avatar_id=req.avatar_id,
            voice_id=req.voice_id,
            out_path=out_path,
            poll_every=5.0,
            max_wait=600.0,
            on_progress=progress_sync,
        )
        await store.update(
            job_id,
            status="done",
            progress=1.0,
            message="Done",
            result={"video_path": str(path), "skill": "talking_head"},
        )
    except Exception as e:
        await store.update(job_id, status="failed", error=str(e), message=str(e))
