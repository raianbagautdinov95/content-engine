# Twin — Play Store Listing

Drop-in copy for the Play Console listing form. Character counts checked
against Google's limits.

---

## App title  (max 30)

```
Twin — AI Clone for Shorts
```
**26 / 30** ✓

---

## Short description  (max 80)

```
One selfie + 30s of voice. Unlimited videos of you, in any language.
```
**66 / 80** ✓

---

## Full description  (max 4000)

```
Make videos of you. Saying anything. In any language.

One selfie and about 30 seconds of your voice — that's the entire
setup. After that, Twin renders short videos of you speaking whatever
text you type, in 30+ languages, with burned-in captions, ready to
post to TikTok, Reels or Stories.

Setup, end-to-end, takes around two minutes:
1. Take a selfie (front camera, neutral expression).
2. Read 30 seconds of any text into the mic.
3. Type what your twin should say. Tap Render.

By the time onboarding ends, your first clip is already playing.

What's inside:

• Voice cloning via ElevenLabs. 30 seconds of audio is enough to
  capture timbre, prosody, accent. It actually sounds like you.

• 30+ languages: English, Spanish, Russian, French, German, Mandarin,
  Hindi, Japanese, Portuguese, Arabic, and more. Render the same line
  across languages in parallel.

• Burned-in captions via OpenAI Whisper. Pick from five presets —
  TikTok yellow, Mr.Beast orange, Reels box, white classic, minimal.

• Background music — six mood tracks (lofi, hype, calm, epic,
  motivational, funny) mixed under your voice. Preview before render.

• Multi-takes — render three voice variations in parallel, keep the
  one that lands.

• Daily prompts and saved templates so the script field is never empty.

• Native Android share sheet straight from the result screen.

Privacy:

Your selfie and voice id live on your phone in the secure Keystore.
At the moment you tap Generate, the Twin cloud backend forwards your
content to HeyGen, ElevenLabs and OpenAI (only the providers you've
enabled). Nothing is logged, sold or used to train any model. No ads,
no analytics SDKs.

You can also self-host the open-source content-engine on your own
machine and point the app at it.

Pro tier (optional):

The free tier ships daily credits for real renders. Pro removes the
small "Twin" watermark, adds monthly credits, and unlocks multi-take
plus multi-language batches.

—

Beta · Android 8.0+ · Cloud backend on Railway
Web: https://twinapp.dev   ·   Contact: hello@twinapp.dev
```
**~2300 / 4000** ✓

---

## Category

**Primary:** Video Players & Editors
**Secondary tags:** Photography, AI, Creators

---

## Search keywords (ASO — use these in title/short/full where natural)

- AI twin
- AI clone
- voice clone
- talking avatar
- text to video AI
- AI face video
- multilingual video
- TikTok subtitles
- TikTok captions
- AI video creator
- ElevenLabs voice
- HeyGen avatar
- AI shorts
- selfie to video

---

## What's new (release notes, ≤500 chars)

```
v1.0.0 — first public beta.
• Onboarding ends with your first rendered clip
• 5 caption presets (TikTok / Mr.Beast / Reels / white / minimal)
• 6 mood music tracks mixed under your voice
• Multi-takes — three voice variations in parallel
• 30+ language voice translations
• Daily prompts + saved templates on Home
• Native share to TikTok / Reels / WhatsApp / Telegram
```

---

## Contact info

- **Developer email:** `hello@twinapp.dev` *(REPLACE with real address)*
- **Website:** `https://twinapp.dev` *(REPLACE — point to landing
  deployment, e.g. Netlify or GitHub Pages)*
- **Privacy policy URL:** `https://twinapp.dev/privacy` *(REPLACE — host
  `privacy_policy.md` as HTML, or paste into a public GitHub Gist and
  use the raw URL)*
- **Terms of Service URL:** `https://twinapp.dev/terms` *(REPLACE,
  same approach as privacy policy)*

---

## Content rating (questionnaire answers)

- Violence: None
- Sexual content: None
- Profanity: None (any profanity is user-generated)
- Drugs / alcohol: None
- Gambling: None
- User-generated content: **Yes** — users record their own voice and
  upload a selfie. Both stay on the device until the user taps
  Generate, at which point they're sent to HeyGen / ElevenLabs /
  OpenAI (covered in privacy policy).
- Data sharing with third parties: Yes (named providers — HeyGen,
  ElevenLabs, OpenAI Whisper).

Expected rating: **PEGI 12 / Teen 13+**.

---

## Data safety form (Play Console)

Declare in the Data Safety section:

| Data | Collected | Shared | Reason | Required? | Encrypted? |
|------|-----------|--------|--------|-----------|------------|
| Photos (selfie) | Yes | Yes (HeyGen, via Twin backend) | App functionality | User-triggered (Generate) | In transit (HTTPS) |
| Voice recordings | Yes | Yes (ElevenLabs, via Twin backend) | Voice cloning | User-triggered (Clone Voice) | In transit (HTTPS) |
| Audio derived from generated video | Yes (transient) | Yes (OpenAI Whisper) when subtitles ON | Auto-captioning | User-triggered | In transit (HTTPS) |
| App activity / interactions | No | No | n/a | n/a | n/a |
| Crash logs | No | No | n/a | n/a | n/a |
| Diagnostics | No | No | n/a | n/a | n/a |
| Advertising id | No | No | n/a | n/a | n/a |

Deletion mechanism: "Reset twin + onboarding" in Settings clears the
local pointers to the user's selfie + voice id; ElevenLabs voice
deletion can be requested via support email.

---

## Target audience and content

- Target age: **13+**
- Designed for kids/families: No
- Appeals to children: No
- Reason: tooling for creators, requires personal selfie + voice
  consent.

---

## Promotional video (optional)

If you have a YouTube URL to a 30-second promo (e.g. the Magic First
Run reveal sequence), drop it in the Promo video field of the Play
Console listing. Twin's iridescent blob + voice synthesis demo is the
strongest 10-second hook.
