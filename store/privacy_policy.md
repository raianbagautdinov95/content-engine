# Twin — Privacy Policy

**Effective date:** May 25, 2026
**Contact:** _replace with real email, e.g._ `hello@twinapp.dev`

This is the privacy policy for the **Twin** mobile app ("the App") and
its companion `content-engine` backend service. It explains what we
collect, what we don't, where data lives, and what your rights are.

Twin is designed to be transparent and minimal-collection. Most of your
data stays on your phone; what leaves the phone only goes to clearly
named third-party AI providers, and only at moments you trigger.

---

## TL;DR — in one paragraph

When you tap **Generate**, your selfie and a synthesized speech file are
sent from the Twin backend to **HeyGen** (to animate the face) and
**ElevenLabs** (for voice synthesis or cloning). If you enable
auto-subtitles, the audio is also sent to **OpenAI Whisper** for
transcription. If you enable background music, your video is mixed with
royalty-free music tracks hosted by Twin (no extra data leaves the
device). Your selfie path and voice id are stored on your phone in
Android's secure storage. We do not run analytics, do not show ads, and
do not use your content to train any model.

---

## What the App stores on YOUR device

Stored locally in Android Keystore (encrypted, not readable by other
apps) via `flutter_secure_storage`:

- Path to your selfie photo (a pointer; the image lives in app cache)
- ElevenLabs voice id (an opaque string, not the audio sample itself)
- Display name of your cloned voice
- Your first name (for personalized scripts)
- Backend URL (defaults to the Twin cloud backend on Railway, can be
  changed to a self-hosted instance)
- Theme preference, haptics toggle, sound effects toggle
- Tier (free / pro) and credits used this cycle
- Saved templates and daily-prompt state
- Onboarding completion flag

You can wipe all of the above at any time:
**Settings → Help → Reset twin + onboarding**. Uninstalling the app
also removes everything stored on-device.

---

## What the BACKEND stores

The `content-engine` backend (hosted by Twin on Railway, or self-hosted
by you) keeps:

- Rendered MP4s in `outputs/` (eventually purged on rolling cleanup)
- Job history (timestamps + parameters) in a local SQLite file
- A small cache mapping image hashes to HeyGen photo-avatar ids, so we
  don't have to re-upload your selfie on every render (this is a
  performance/cost optimization, not analytics)
- Synthesized voice MP3s (transient — generated for each render and
  not exposed publicly except via the single-use `/jobs/{id}/voice`
  endpoint that HeyGen briefly fetches)

Twin does **not** store your raw selfie photos, only ephemeral copies
during the render and the HeyGen-side avatar id we get back.

---

## What leaves your device — and when

Nothing leaves the phone until you tap **Generate** (or **Clone voice**
during onboarding). At that moment:

| Action | What is sent | To whom | Why |
|--------|--------------|---------|-----|
| Tap Generate | Selfie (JPG/PNG), script text | Twin backend → HeyGen | Render the talking-photo video |
| Tap Generate with cloned voice | The same selfie + a synthesized MP3 of your script | Twin backend → HeyGen + ElevenLabs | Make the twin speak in your voice |
| Tap Clone voice | A 30-second audio file | Twin backend → ElevenLabs | One-time clone to create the voice id |
| Tap Generate with subtitles | Audio extracted from the rendered video | Twin backend → OpenAI (Whisper) | Word-level transcription for burned-in captions |
| Tap Generate with background music | Music id only (track played back from Twin's bundled assets) | Twin backend | Local FFmpeg mix — no extra outbound call |
| Tap Translate | Script text + target language | Twin backend → OpenAI | Localize the script for a parallel render |

All requests use HTTPS. We pass selfie / audio to third parties only on
your explicit Generate tap.

---

## Third-party services and their policies

By using Generate / Clone Voice / Translate you agree to the policies of:

- **HeyGen** — talking-photo rendering. https://www.heygen.com/privacy-policy
- **ElevenLabs** — voice cloning + TTS. https://elevenlabs.io/privacy
- **OpenAI** — Whisper transcription and translation (only when those
  features are enabled). https://openai.com/policies/privacy-policy

These vendors process your content under their own terms. We forward
your selfie / audio to them on your behalf with your explicit Generate
tap.

---

## What we DO NOT do

- We do **not** run analytics, crash reporting, or telemetry SDKs.
- We do **not** show ads.
- We do **not** sell, rent, or share your data with anyone outside the
  three providers listed above.
- We do **not** train any model on your content.
- We do **not** track you across apps or websites.

---

## Permissions explained

- **Camera** — to take the selfie used as your twin's face. The photo
  never leaves your device until you tap Generate.
- **Microphone** — to record your voice sample for cloning. The audio
  never leaves your device until you tap Clone Voice.
- **Storage / Photos** — optional, only if you pick the selfie from
  your gallery instead of taking a new one.
- **Internet** — to talk to the Twin backend (https://twin-engine-production.up.railway.app)
  or your self-hosted instance.

You can revoke any permission in Android Settings; the app will
gracefully degrade.

---

## Your rights

- **Access** — your data is on your device. Open the app to see it.
- **Deletion** — Settings → Help → Reset twin + onboarding wipes the
  twin link. Settings → Help → Reset everything clears all on-device
  state. Uninstalling the app removes everything stored on-device.
- **Portability** — every generated MP4 is downloadable from the
  result card via the Share button.
- **Voice deletion** — your ElevenLabs voice id can be deleted by
  contacting support; we will issue the delete request to ElevenLabs
  on your behalf.

For requests we cannot fulfill through the app (e.g. asking HeyGen to
delete an avatar id), contact each vendor directly using the links
above.

---

## Children

Twin is intended for users **13 and older** (PEGI 12 / Teen rating). We
do not knowingly collect any data from children under 13. If a parent
or guardian believes a minor has used the app and would like data
removed, contact us using the email at the top of this policy.

---

## Changes to this policy

We'll bump the **Effective date** at the top whenever this policy
changes, and surface a what's-changed note in the app's release notes.

---

## Contact

Questions or requests:
- **Email:** _replace with real address_ `hello@twinapp.dev`
- **GitHub Issues:** _replace with repo link_

This policy is governed by the laws of _replace with your jurisdiction_.
