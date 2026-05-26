import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as api_router
from app.services.scheduler_loop import get_default_loop

log = logging.getLogger("content-engine")


@asynccontextmanager
async def _lifespan(app: FastAPI):
    loop = get_default_loop()
    loop.start()
    try:
        yield
    finally:
        await loop.stop()


app = FastAPI(
    title="content-engine",
    version="0.2.0",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.exception_handler(Exception)
async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "detail": f"{type(exc).__name__}: {exc}",
            "type": "unhandled",
            "path": request.url.path,
        },
    )
