# AI Content Engine

> Turn a topic into publishable social content through one local-first API pipeline.

AI Content Engine is a FastAPI backend for creating, assembling, scheduling, and publishing social media content. It connects text, image, voice, video, avatar, and Instagram integrations behind a single API while keeping configuration and generated files on the user's machine.

This repository demonstrates the backend of a practical creator product: provider APIs are isolated behind services, long-running media jobs are tracked asynchronously, deterministic mocks keep local development possible without paid credentials, and a scheduler moves prepared posts into publishing workflows.

## Product workflow

```text
Topic / brief
     |
     v
Script and caption generation
     |
     +--> image / slides / code shot
     +--> voiceover / cloned voice
     +--> AI clip / stock footage / talking head
     |
     v
Media assembly + subtitles + music + branding
     |
     v
History / schedule / Instagram publishing
```

## What is implemented

| Capability | Implementation |
| --- | --- |
| Text and scripts | OpenAI-compatible LLM service with structured request models |
| Visuals | Pillow-based images, AI image generation, slides, templates, and code shots |
| Audio | Text-to-speech, ElevenLabs voice support, transcription, and music tracks |
| Video | Vertical video assembly, subtitles, multi-scene composition, AI clips, and stock footage |
| Avatars | HeyGen talking-head pipeline |
| Automation | Background jobs, reusable post pipelines, history, and a scheduling loop |
| Publishing | Instagram Graph API integration |
| Local development | Deterministic provider mocks and generated artifacts stored under `outputs/` |
| Delivery | Docker, Docker Compose, Railway configuration, and a static product landing page |

## Product screenshots

| Create | AI twin | Content library |
| --- | --- | --- |
| ![Create workflow](store/png/02_create.png) | ![AI twin workflow](store/png/03_twin.png) | ![Content library](store/png/04_library.png) |

Additional screens and store assets live in [`store/`](store/).

## Architecture

```text
FastAPI routes
      |
      v
Pipeline orchestration  --->  background job registry
      |
      +--> text / image / voice / video provider services
      +--> template, subtitle, music, branding, and assembly services
      +--> history and schedule persistence
      +--> Instagram publisher
      |
      v
SQLite + local output files
```

The application is intentionally single-process and local-first. SQLite, in-memory job state, and local files are a good fit for the intended desktop client. A public multi-user deployment would require external job workers, shared persistence, object storage, authentication, rate limiting, and centralized observability.

## Quick start

Requirements: Python 3.11 and `ffmpeg` for media workflows.

```bash
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .\.venv\Scripts\Activate.ps1   # Windows PowerShell

pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open Swagger UI at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

Most provider credentials are optional. When a provider is not configured, supported services can fall back to deterministic mocks for UI and integration development.

### Provider configuration

| Variable | Purpose |
| --- | --- |
| `LLM_API_KEY` | OpenAI text, image, TTS, and transcription |
| `LLM_MODEL` | Text model selection |
| `ELEVENLABS_API_KEY` | ElevenLabs speech and voice cloning |
| `ELEVENLABS_VOICE_ID_RU`, `ELEVENLABS_VOICE_ID_EN` | Configured voice IDs |
| `HEYGEN_API_KEY` | Talking-head rendering |
| `FAL_API_KEY` | AI video generation |
| `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_USER_ID` | Instagram Business publishing |
| `OUTPUTS_DIR` | Generated artifact directory |

See [`.env.example`](.env.example) for the complete configuration surface and [`DEPLOY.md`](DEPLOY.md) for deployment notes.

## API examples

Generate a caption:

```bash
curl -X POST http://127.0.0.1:8000/generate/text \
  -H "Content-Type: application/json" \
  -d '{"kind":"caption","topic":"async python wins","language":"en"}'
```

Start an automated post pipeline:

```bash
curl -X POST http://127.0.0.1:8000/pipeline/post \
  -H "Content-Type: application/json" \
  -d '{"topic":"async python wins","with_ai_clip":true,"ai_clip_model":"wan"}'
```

Long-running operations return a job identifier. Clients can poll `GET /jobs/{id}` for status and results. The scheduler checks queued posts through the `/schedule` workflow.

## Tests

```bash
pytest tests/ -v
```

The test suite covers health and validation paths plus text, image, video, talking-head, publishing, settings, and analytics services.

## Repository map

```text
app/
├── api/routes.py             # HTTP surface
├── models.py                 # request and response contracts
├── pipeline.py               # media orchestration
├── talking_head_pipeline.py
└── services/                 # provider adapters and product services

tests/                        # automated service and API tests
landing/                      # product landing page
store/                        # listing copy and screenshots
outputs/                      # generated artifacts (gitignored)
```

## Engineering highlights

- One orchestration layer across multiple external AI and publishing APIs
- Provider-specific code isolated behind service modules
- Async job polling for long-running media generation
- Deterministic local mocks for faster, cheaper integration work
- Explicit local-first boundaries and documented production evolution path

## License

[MIT](LICENSE)

