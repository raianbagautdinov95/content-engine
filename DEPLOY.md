# Deploying Twin content-engine to Railway

This guide walks you from "code on your laptop" to "live HTTPS API in the
cloud" in ~30 minutes. We use **Railway** because:

- $5/month free credit (covers ~500 hours of small instance — plenty for beta)
- Native Docker support (we need `ffmpeg`, which excludes most "Python-only" PaaSes)
- Issues a permanent `*.up.railway.app` URL out of the box
- Live log streaming + restart-on-crash baked in
- Env vars editable from the web dashboard (no redeploy needed for key rotation)

---

## 0. Prerequisites

- Railway account (sign up at https://railway.app — free, GitHub login works)
- The Docker image we built is in this folder (`Dockerfile`, `.dockerignore`, `railway.json`)
- Your API keys handy: `LLM_API_KEY` (OpenAI), `HEYGEN_API_KEY`, `ELEVENLABS_API_KEY` + voice IDs
- Node.js installed (the Railway CLI is an npm package — `node -v` to check)

If you don't have Node.js, install it once:

```powershell
winget install OpenJS.NodeJS.LTS
```

---

## 1. Install the Railway CLI

In PowerShell:

```powershell
npm install -g @railway/cli
railway --version
```

Should print something like `4.x.x`. If you see permission errors, run PowerShell as administrator.

---

## 2. Log in

```powershell
railway login
```

Opens a browser tab. Confirm the device code, sign in with GitHub. Window will say "Logged in as your-email" — close it and return to PowerShell.

---

## 3. Initialize the project

```powershell
cd C:\Users\r1881\Downloads\content-engine
railway init
```

Asks for a project name. Use `twin-engine` (or whatever you like — this is just the Railway-side label, public URL is generated separately).

When asked to link to an existing service, say **No** — it will create a fresh service.

---

## 4. Set environment variables

These are your API keys. Set them **before** deploying so the app boots correctly first try:

```powershell
# OpenAI — script generation, TTS, captions, translation
railway variables --set LLM_API_KEY=sk-YOUR_OPENAI_KEY
railway variables --set LLM_MODEL=gpt-4o-mini

# HeyGen — talking-head avatar render
railway variables --set HEYGEN_API_KEY=YOUR_HEYGEN_KEY

# ElevenLabs — voice cloning + TTS
railway variables --set ELEVENLABS_API_KEY=sk_YOUR_ELEVENLABS_KEY
railway variables --set ELEVENLABS_VOICE_ID_RU=YOUR_RU_VOICE_ID
railway variables --set ELEVENLABS_VOICE_ID_EN=YOUR_EN_VOICE_ID

# Optional: fal.ai for text-to-video (leave empty if you don't use it)
# railway variables --set FAL_API_KEY=YOUR_FAL_KEY
```

Copy the values straight from your local `.env` file. Don't quote them — Railway CLI handles escaping.

Verify they landed:

```powershell
railway variables
```

Should show all of them with values masked.

---

## 5. Deploy

```powershell
railway up
```

What happens:

1. CLI tars up the folder (respecting `.dockerignore` — so no `.venv`, no `outputs/`, no `.env`)
2. Uploads to Railway's build farm
3. Railway runs `docker build .` — installs ffmpeg + Python deps (~3-5 min first time, cached on subsequent deploys)
4. Pushes the image to their registry, spins up the container, starts streaming logs

You'll see something like:

```
Indexed
Compressed [====================] 100%
Build Logs: https://railway.app/project/xxx/service/xxx
...
Starting Container
INFO: Started server process [1]
INFO: Waiting for application startup.
INFO: Application startup complete.
INFO: Uvicorn running on http://0.0.0.0:8080 (Press CTRL+C to quit)
```

If you see errors — most common are missing env vars or build failures. Scroll up in the log, fix, re-run `railway up`.

---

## 6. Get the public URL

By default Railway doesn't expose a domain. Generate one:

```powershell
railway domain
```

Output:

```
Service Domain: twin-engine-production-xxxx.up.railway.app
```

This URL is **permanent** for this service. It uses HTTPS, has a valid TLS cert (Let's Encrypt), and is reachable from anywhere on the internet.

Test it works:

```powershell
curl https://twin-engine-production-xxxx.up.railway.app/docs
```

Should return Swagger UI HTML. Or just open the URL in a browser — you'll see the FastAPI auto-docs at `/docs`.

---

## 7. Update the mobile app to use this URL

Open the Twin app on your phone → Settings → Backend URL → paste the new HTTPS URL (without `/docs`, just `https://twin-engine-production-xxxx.up.railway.app`).

Or, to make this the **default** for friends installing fresh, update the hard-coded fallback in mobile code. That's a separate step — Claude will do it next.

---

## 8. Day-to-day operations

```powershell
# Stream live logs
railway logs

# Open Railway web dashboard for this service
railway open

# Redeploy after code changes
railway up

# Inspect / change env vars (no redeploy needed for changes — instance restarts auto)
railway variables
railway variables --set KEY=newvalue

# Restart the service (rare, e.g. after manually editing env vars in dashboard)
railway redeploy
```

---

## Cost & limits

Railway free tier:
- $5 credit per month (auto-applied)
- Small instance (512 MB RAM, shared CPU) = ~$0.000231/GB-second
- 500 hours/month at 512 MB ≈ $4.62 → covered

For the beta with <50 active users, you'll stay well under $5/mo. If a friend goes viral and you start hitting OOM or quotas:
- Upgrade Railway plan ($5/mo Hobby, $20/mo Pro)
- Or migrate to Fly.io (similar pricing, ~3x more RAM at free tier)

Per-request cost is dominated by **external API calls** (OpenAI, HeyGen, ElevenLabs), not Railway compute. Watch those dashboards for spikes.

---

## Known issues / future work

- **Ephemeral storage**: `outputs/` and `history.db` reset on every container restart (Railway redeploys on push, after crashes, after env var changes). For MVP this is OK because generated videos are only relevant for ~15 minutes. For persistence: attach a Railway **Volume** (extra $5/mo per 5GB) or move to S3/R2.
- **Single worker**: We set `--workers 1` because SQLite breaks with multiple writer processes. Throughput is bounded by what one Python event loop can handle (~50 concurrent requests realistically, since heavy work is awaited external API calls). If we move history.db to Postgres, can bump to `--workers 2-4`.
- **No CDN**: Generated mp4s are served directly from the Railway instance. For real scale, put Cloudflare in front or upload to R2/S3 and serve from there.
- **CORS is `*`**: Fine for the mobile app, but if you ever build a web client, lock this down to your domain.
