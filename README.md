# AI Content Engine

A local-first FastAPI backend for automated social media content production.

It generates captions, images, voiceovers, vertical videos, and talking-head avatars; schedules content; and publishes posts to Instagram. Integrations include OpenAI, ElevenLabs, HeyGen, fal.ai, and the Instagram Graph API. API keys and generated files remain on the user's machine.

## Features

- AI text and caption generation
- Image generation
- Text-to-speech and voice cloning
- Speech transcription
- Vertical video generation
- Talking-head avatar generation
- Automated content pipelines
- Instagram publishing
- Background job processing
- Content scheduling
- Swagger API documentation
- Deterministic mocks for local development
- Automated tests

## Workflow

```text
Topic
  -> Text generation
  -> Image or video generation
  -> Voice or talking-head generation
  -> Content assembly
  -> Schedule
  -> Instagram publishing
```

## Quick Start

```bash
python3.11 -m venv .venv
```

Activate the environment on Windows:

```powershell
.\.venv\Scripts\activate
```

On macOS or Linux:

```bash
source .venv/bin/activate
```

Install dependencies and create the environment file:

```bash
pip install -r requirements.txt
cp .env.example .env
```

Start the API:

```bash
uvicorn app.main:app --reload
```

Swagger UI is available at `http://127.0.0.1:8000/docs`.

The scheduler checks queued posts every 30 seconds through the `/schedule` workflow.

## Environment

Most API keys are optional. Without a configured provider, the matching service can use deterministic mocks for UI and integration development.

| Variable | Purpose |
|---|---|
| `LLM_API_KEY` | OpenAI text, image, TTS, and transcription |
| `LLM_MODEL` | Text model configuration |
| `ELEVENLABS_API_KEY` | Voice synthesis and cloning |
| `ELEVENLABS_VOICE_ID_RU` / `_EN` | Voice identifiers |
| `HEYGEN_API_KEY` | Talking-head avatar rendering |
| `FAL_API_KEY` | Text-to-video generation |
| `INSTAGRAM_ACCESS_TOKEN` | Instagram Graph API token |
| `INSTAGRAM_USER_ID` | Instagram Business account ID |
| `OUTPUTS_DIR` | Generated artifact directory |

Editing `.env` requires an API restart. The Flutter Settings screen can update cached settings through `PUT /settings`.

## API Examples

Generate text:

```bash
curl -X POST http://127.0.0.1:8000/generate/text \
  -H "Content-Type: application/json" \
  -d '{"kind":"caption","topic":"async python wins","language":"en"}'
```

Generate an image:

```bash
curl -X POST http://127.0.0.1:8000/generate/image \
  -H "Content-Type: application/json" \
  -d '{"title":"Hello","subtitle":"world","format":"square","engine":"pillow"}' \
  -o test.png
```

Run a full content pipeline:

```bash
curl -X POST http://127.0.0.1:8000/pipeline/post \
  -H "Content-Type: application/json" \
  -d '{"topic":"async python wins","with_ai_clip":true,"ai_clip_model":"wan"}'
```

## Tests

```bash
pytest tests/ -v
```

## Project Structure

```text
content-engine/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── models.py
│   ├── pipeline.py
│   ├── talking_head_pipeline.py
│   ├── api/routes.py
│   └── services/
├── tests/
├── outputs/
├── .env.example
└── requirements.txt
```

## Architecture Notes

The application is single-process by design. Jobs, history, and schedules use SQLite plus in-memory state because the intended client is a local desktop application.

Long-running operations run as asynchronous tasks. Clients poll `GET /jobs/{id}` for status and results.

## Production Considerations

For a public multi-user deployment, the next architectural steps would include:

- PostgreSQL
- Redis
- Celery or another distributed task queue
- authentication and authorization
- object storage
- rate limiting
- centralized logging and monitoring

## Portfolio Purpose

This project demonstrates FastAPI backend development, third-party AI API integration, background job orchestration, media-generation pipelines, scheduling, and backend integration with a Flutter desktop client.
