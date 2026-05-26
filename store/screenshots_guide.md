# Twin — Screenshot Guide

Play Store accepts 2–8 phone screenshots (recommended size **1080 × 1920**,
9:16). The first 3 are what most users actually see in the store carousel,
so put your strongest assets there.

## How to capture clean shots

1. Plug Android device into PC, run `adb devices` to confirm connection.
2. Set device to dark mode (looks better in store).
3. Disable status bar clutter:
   ```
   adb shell settings put system show_battery_percent 1
   adb shell cmd statusbar disable-for-setup
   ```
4. After each capture, pull files:
   ```
   adb pull /sdcard/Pictures/Screenshots/ ./screenshots/
   ```
5. Crop status bar (top 24dp) and nav bar (bottom 48dp) if you want a
   cleaner mockup. Optional — Play Store does NOT require this.

If your device's resolution differs from 1080×1920, **scale + letterbox**
in any image editor before upload. Stretching distorts the UI.

---

## The 6 shots to capture (in this exact order)

### 1. Hero — Your Twin Ready state with subtitles toggle ON

**Why first:** This is the killer feature. First impression must be
"oh, this is the AI-twin app I keep seeing on TikTok."

- Pipeline tab → Your Twin
- Twin is configured (selfie + voice clone done)
- Script field filled with: `"Hi! I'm Raian's twin. Pretty cool, right?
  I can say absolutely anything in any language."`
- Language: 🇬🇧 English
- Subtitles toggle: **ON**
- Aspect: 9:16
- DO NOT generate — capture the form, not the result

Caption overlay (add in any image editor or Canva):
> **One selfie + 30 sec of voice = unlimited videos of you.**

---

### 2. The REVEAL — finished twin video playing

**Why second:** Social proof that it actually works. Real face, real
voice, real subtitles.

- Generate the same script, wait until status = done
- Capture the result card showing the video player + subtitles burned
  in + Share button below
- The video should show your face mid-word

Caption:
> **Your face. Your voice. Any language. Auto-subtitled.**

---

### 3. Templates bar open

**Why third:** Addresses the #1 user objection ("what do I say?"). Shows
the app is opinionated and beginner-friendly.

- Your Twin → tap any category chip (e.g. **🚀 Sales**)
- Bottom sheet expanded showing 3 templates
- The preview text on each card has `{name}` already substituted with
  the user's name

Caption:
> **24 ready scripts. Tap a chip — go shoot.**

---

### 4. Magic First Run REVEAL page

**Why fourth:** Onboarding is so polished it sells itself.

- Settings → Help → Reset twin + onboarding
- Re-run the magic flow until you hit the REVEAL page
- Capture the video player + "Meet Raian's twin" header + "Share my
  first twin" button + tip card

Caption:
> **Your first video — before onboarding ends.**

---

### 5. Voice Studio recording in progress

**Why fifth:** Shows the polished voice-cloning UX (the big pulsing
mic + timer + "Clone voice" CTA).

- Library → Voices → tap "Clone voice"
- Hit the mic, record for 5-10 seconds (long enough for the pulse to
  be visible)
- Capture while recording: red gradient circle, timer reading like
  `● 00:07`

Caption:
> **30 seconds is enough. Real voice clone via ElevenLabs.**

---

### 6. Generate hub featured card

**Why sixth:** Establishes the rest of the app — Twin isn't the only
generator, but it IS the headline.

- Generate tab
- The Twin Featured card is at the top (gradient, "READY" badge)
- The 2×3 grid below shows Text / Image / Video AI / Avatar / Photo
  Avatar / Repurpose

Caption:
> **Twin is the headline. Six more generators come free.**

---

## Optional 7th & 8th shots (use if Play Store allows >6)

### 7. Pipeline tab with Your Twin banner + a finished job

A composite view: gradient banner up top, generated post (image + caption +
optional AI clip) below. Demonstrates the full content engine.

Caption:
> **Pipeline: one topic → caption + image + AI video.**

---

### 8. Settings — bring your own backend

- Settings tab scrolled to Backend connection
- Backend URL filled with a placeholder like `https://your-pc.ngrok.app`
- "Test connection" pressed showing the green "Connected!" pill

Caption:
> **Bring your own backend. Your keys. Your prices.**

---

## Captions / overlay text — design tips

If you add captions on top of screenshots:

- Use **Inter** font, weight 800-900, with thick black outline (`text-shadow:
  0 0 6px #000`) — same vibe as the in-app subtitles.
- Place at the **top 18%** of the image (Play Store crops bottom slightly
  on small previews).
- Use the violet→pink gradient (`#7C3AED → #EC4899`) for accent words.
- Max 8 words per line, max 2 lines.

Canva template idea: 1080×1920 frame, screenshot occupies bottom 70%,
caption pulled into top 30% with a soft gradient backdrop. Replicate this
for all 6+ shots — consistency reads as polish.

---

## After you've captured all six

1. Drop all PNGs into `content-engine/store/screenshots/` (create dir).
2. Run them through [tinypng.com](https://tinypng.com) (free, no signup)
   to halve file size without quality loss.
3. Upload to Play Console → Main store listing → Phone screenshots.
4. Order them 1–6 as listed above. Play Console lets you reorder by drag.
