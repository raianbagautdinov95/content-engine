# content-engine

Local FastAPI backend that does the actual work for the `assistant_app`
Flutter desktop: generates text, images, vertical videos, talking-head
avatars, and pushes posts to Instagram. Everything runs against
third-party APIs using your own keys — nothing goes through a central
server.

## Running it

```bash
python3.11 -m venv .venv
.\.venv\Scripts\activate            # Windows
# source .venv/bin/activate         # macOS / Linux

pip install -r requirements.txt
cp .env.example .env                # fill in the keys you have

uvicorn app.main:app --reload
```

Swagger UI lives at <http://127.0.0.1:8000/docs>. The scheduler loop
ticks every 30 seconds in the background and publishes anything queued
via `/schedule`.

## Environment

Most keys are optional — without them, the matching skills fall back to
deterministic mocks, which is fine for UI work.

| Var | Purpose |
|---|---|
| `LLM_API_KEY` | OpenAI key (text + DALL·E + TTS + Whisper) |
| `LLM_MODEL` | Chat model, defaults to `gpt-4o-mini` |
| `ELEVENLABS_API_KEY` | Voice synthesis + cloning |
| `ELEVENLABS_VOICE_ID_RU` / `_EN` | Specific voice ids |
| `HEYGEN_API_KEY` | Talking-head avatar renders |
| `FAL_API_KEY` | fal.ai text-to-video (Wan / Kling / Veo) |
| `INSTAGRAM_ACCESS_TOKEN` | Long-lived IG Graph token |
| `INSTAGRAM_USER_ID` | IG Business user id |
| `OUTPUTS_DIR` | Where artifacts land (default: `./outputs`) |

Editing `.env` requires a uvicorn restart; the Settings tab in the
Flutter app uses `PUT /settings`, which hot-reloads the cache.

## Sanity checks

```bash
curl -X POST http://127.0.0.1:8000/generate/text \
  -H "Content-Type: application/json" \
  -d '{"kind":"caption","topic":"async python wins","language":"en"}'

curl -X POST http://127.0.0.1:8000/generate/image \
  -H "Content-Type: application/json" \
  -d '{"title":"Hello","subtitle":"world","format":"square","engine":"pillow"}' \
  -o test.png

curl -X POST http://127.0.0.1:8000/pipeline/post \
  -H "Content-Type: application/json" \
  -d '{"topic":"async python wins","with_ai_clip":true,"ai_clip_model":"wan"}'
```

Tests:

```bash
pytest tests/ -v
```

## Layout

```
content-engine/
├── app/
│   ├── main.py                FastAPI entrypoint + scheduler lifespan
│   ├── config.py              pydantic-settings (.env)
│   ├── models.py              request/response schemas
│   ├── pipeline.py            video pipeline (slideshow)
│   ├── talking_head_pipeline.py
│   ├── api/routes.py          HTTP layer
│   └── services/              one file per skill
├── tests/                     pytest
├── outputs/                   generated artifacts + SQLite stores
├── .env.example
└── requirements.txt
```

## Notes

Single-process by design: jobs, history and schedule live in SQLite +
in-memory state. Fine for desktop-bundled use; would need Redis +
Celery for multi-user. No auth — assumes the only client is the
desktop UI on localhost.

Long-running operations (video, talking-head, fal.ai clip, full
pipeline) run as asyncio tasks; clients poll `GET /jobs/{id}`.
