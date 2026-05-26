# syntax=docker/dockerfile:1.6
#
# Twin content-engine — production image for Railway / Render / Fly / any Docker host.
#
# Base: python:3.11-slim (small, fast pip, modern enough for moviepy/Pillow).
# Adds: ffmpeg + libass (subtitle burning, watermark, thumbnail extraction),
#       fonts-dejavu-core (text rendering fallback when system fonts missing).
#
# Runtime:
#   • Listens on $PORT (Railway/Render override this dynamically).
#   • Writes generated media into /app/outputs (ephemeral by default).
#   • All API keys read from env vars at runtime — never bake them in.
#
# Build locally (sanity check):
#   docker build -t twin-engine .
#   docker run -p 8000:8000 --env-file .env twin-engine

FROM python:3.11-slim AS runtime

# ---- System deps ---------------------------------------------------------
# ffmpeg + libass    → subtitle burn-in (libass is the SSA/ASS renderer)
# fonts-dejavu-core  → fallback font for ffmpeg drawtext watermark
# curl               → healthcheck + diagnostics
# Everything else is purged after install to keep the image small.
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ffmpeg \
        libass9 \
        fonts-dejavu-core \
        curl \
        ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# ---- Python deps ---------------------------------------------------------
# Copy requirements first so Docker can cache this layer across code changes.
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ---- App source ----------------------------------------------------------
# .dockerignore strips .venv, outputs/, __pycache__, tests, etc.
COPY app ./app

# Music assets (Round 111) — backend mixes royalty-free music into videos.
# Empty folder is OK; files are added by the operator separately (see
# assets/music/README.md for sourcing).
COPY assets ./assets

# Outputs directory — host stores generated mp4/png here. On Railway this is
# ephemeral unless a Volume is attached; that's intentional for MVP.
RUN mkdir -p /app/outputs

# ---- Runtime config -----------------------------------------------------
# Python: unbuffered stdout (so Railway logs stream live, not in chunks).
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    OUTPUTS_DIR=/app/outputs

# Railway / Render set $PORT to a random number. Default to 8000 for local.
ENV PORT=8000
EXPOSE 8000

# ---- Healthcheck ---------------------------------------------------------
# FastAPI auto-mounts /docs (Swagger UI) — that's a cheap liveness probe.
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD curl --fail --silent http://localhost:${PORT}/docs > /dev/null || exit 1

# ---- Boot ---------------------------------------------------------------
# Use sh -c so $PORT expands at runtime (not at build time).
# --workers 1 because we share SQLite in-process; bumping workers would race.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
