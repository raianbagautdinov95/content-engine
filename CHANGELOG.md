# Changelog

## 0.2.0 — 2026-05

Pre-release polish ahead of publishing:

- MIT LICENSE.
- Refreshed `.env.example`.
- Security audit — no hardcoded credentials.
- GitHub Actions CI workflows.

## 0.1.0 — initial feature set

Backend skills, in the order they were built. Each one falls back to
deterministic mock data when its provider key isn't configured.

**Text generation.** OpenAI-backed caption / hook / hashtag / script
generation. Both one-shot and SSE-streaming endpoints.

**Image post.** Pillow text-card renderer (square / portrait / story);
DALL·E 3 engine for AI illustrations, with aspect-aware cover-fit
cropping back to the target canvas.

**Vertical video (slideshow).** Script → TTS → Pillow slides → MoviePy
compose. Three-tier voice fallback: ElevenLabs → OpenAI TTS → silent
WAV so the pipeline never breaks.

**Talking-head avatar.** HeyGen render pipeline with job-based progress
polling. Photo-avatar variant lets the user upload their own selfie;
the talking_photo_id is cached by image hash to stay inside HeyGen's
free-tier slot cap.

**fal.ai text-to-video.** Real moving footage via Wan / Kling / Veo.
Queue API with progress polling. Optional clip step in the one-shot
pipeline.

**Multi-scene B-roll.** Optional pass that splits the script into
scenes via the LLM, fetches stock footage from Pexels, and overlays it
onto the talking-head base via ffmpeg.

**Auto-subtitles.** Whisper API word-level transcription, burned in
via libass with five style presets (tiktok / tiktok_white / mrbeast /
reels / minimal / word_reveal).

**Background music.** Six royalty-free tracks mixed under the voice at
~-15 dB. Mobile picker only sees ids whose mp3 is actually present.

**Watermark.** Optional "Made with Twin" tag burned bottom-right via
ffmpeg drawtext.

**ElevenLabs voice cloning.** Upload an audio sample, get a voice_id
back. Custom-voice TTS endpoint returns mp3 bytes.

**Instagram analytics.** Account info + per-post insights, fetched in
parallel. Best-posting-times aggregation across recent posts. LLM
analysis of comments (sentiment / questions / themes / ideas).
CSV export with Excel BOM. Per-post daily breakdown.

**Instagram publishing.** Image / video / Reels through the Graph API
container + publish flow. Long-lived token exchange endpoint. Local
files get auto-uploaded to a public host (catbox.moe / 0x0.st) so Meta
can fetch them.

**Schedule.** SQLite-backed deferred-publish queue. Scheduler loop
ticks every 30s and pushes due posts through the publisher.

**History.** SQLite log of every generated artifact with kind filter
and per-entry delete. Thumbnail endpoint generates first-frame JPEGs
for video entries on demand.

**One-shot pipeline.** Topic in, text + image + (optional) AI clip +
(optional) avatar out. Each artifact linked by `pipeline_id` for
grouped display.

**Repurposing.** Source text rewritten for Twitter / LinkedIn / TikTok
/ Telegram / Threads with platform-specific prompts.

**Templates.** SQLite-backed registry of reusable slideshow specs
(slot count, transitions, filter, music). Community + system seeds.
`POST /templates/{id}/render` assembles user-supplied photos into a
9:16 mp4 via ffmpeg xfade.

**Captions writer.** Per-platform caption + hashtag pack for a
finished script, returned as structured JSON.

**Hook variants.** Five style-tagged hook scripts for a topic, also
JSON-structured.

**Translation.** One-tap script translation across 16 languages.

**Settings.** GET returns a sanitized view (no raw secrets); PUT writes
to `.env` and invalidates the settings cache.

## Conventions

- Python 3.11+, FastAPI, pydantic v2.
- Secrets in `.env`.
- SQLite under `OUTPUTS_DIR` for history, schedule, templates.
- Long-running operations: async job + poll via `GET /jobs/{id}`.
