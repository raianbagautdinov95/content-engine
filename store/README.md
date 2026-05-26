# Twin — Play Store launch pack

Everything you need to publish Twin to Google Play. This folder is your
launch HQ. All visual assets are already exported to PNG at the exact
sizes Play Console expects — no further conversion needed.

---

## What's in this folder

### Ready-to-upload PNGs (in `png/`)

| File | Play Console field | Size | Status |
|------|---------------------|------|--------|
| `png/icon_512.png` | App icon | 512 × 512 | ready ✓ |
| `png/feature_graphic_1024x500.png` | Feature graphic (top banner) | 1024 × 500 | ready ✓ |
| `png/01_home.png` | Phone screenshot 1 | 1080 × 1920 | ready ✓ |
| `png/02_create.png` | Phone screenshot 2 | 1080 × 1920 | ready ✓ |
| `png/03_twin.png` | Phone screenshot 3 | 1080 × 1920 | ready ✓ |
| `png/04_library.png` | Phone screenshot 4 | 1080 × 1920 | ready ✓ |
| `png/05_magic.png` | Phone screenshot 5 | 1080 × 1920 | ready ✓ |

### Copy and policy docs

| File | Purpose |
|------|---------|
| `listing.md` | Title + short + full description + categories + ASO + Data Safety form |
| `privacy_policy.md` | Privacy policy — host as HTML on a public URL |
| `terms_of_service.md` | Terms of Service — host as HTML on a public URL |
| `screenshots_guide.md` | (Legacy) Guide for capturing real device screenshots if you want to replace the pre-built mockups |
| `README.md` | This file |

### Legacy SVG sources (optional, regeneration only)

The `*.svg` files in this folder predate the iridescent blob redesign.
The current PNGs in `png/` are rendered from `gen_icon.py` and
`gen_screenshots.py` (in the project root's outputs folder), not from
the SVGs. Keep the SVGs only if you want to edit the older design.

---

## Step-by-step Play Console submission

### 1. Privacy policy + Terms (do this first — Play Console blocks
   submission without them)

Pick one hosting option:

**Option A — GitHub Gist (5 minutes, free)**
1. Go to https://gist.github.com
2. New gist → paste `privacy_policy.md` → save as public
3. Copy the raw URL (click "Raw" — it ends in `/raw`)
4. Repeat for `terms_of_service.md`
5. Both URLs are now ready to paste into Play Console

**Option B — landing site** (if you deploy `content-engine/landing/`):
- Add `/privacy.html` and `/terms.html` pages and link them in the footer

Before you submit, replace the three placeholders in both docs:
- effective date (already May 25, 2026)
- contact email (`hello@twinapp.dev` → your real address)
- jurisdiction (replace `_replace with your jurisdiction_`)

### 2. Build the signed AAB

Play Console requires an Android App Bundle (.aab), not an APK.

```powershell
cd C:\Users\r1881\Downloads\mobile_app
flutter pub get
flutter build appbundle --release
```

Output: `build/app/outputs/bundle/release/app-release.aab`

The release keystore lives at `android/app/upload-keystore.jks` and is
wired up via `android/key.properties` (passwords noted in the project
notes — do NOT commit them).

### 3. Create the Play Console listing

1. Go to https://play.google.com/console → All apps → Create app
2. App name: `Twin`
3. Default language: English (United States)
4. App or game: App
5. Free or paid: Free (with optional Pro tier via in-app billing later)
6. Click Create

### 4. Fill the Main store listing

In left sidebar: **Grow → Main store listing**

Paste from `listing.md`:
- App name (30 chars)
- Short description (80 chars)
- Full description (4000 chars)

Upload from `png/`:
- App icon → `png/icon_512.png`
- Feature graphic → `png/feature_graphic_1024x500.png`
- Phone screenshots → upload all 5 `png/0*_*.png` files in numeric order

Optional:
- Promo video URL (if you have one)
- Tablet screenshots (Twin works on tablets but is phone-first; skip
  for v1.0)

### 5. App content (left sidebar → Policy → App content)

For each section:

- **Privacy Policy** → paste the public URL of `privacy_policy.md`
- **App access** → All functionality available without special access
- **Ads** → Does not contain ads
- **Content rating** → start the questionnaire, paste answers from the
  "Content rating" section of `listing.md`. Expected: PEGI 12 / Teen 13+
- **Target audience** → 13 and over. Designed for kids/families: No.
- **Data safety** → fill the form using the table in `listing.md`.
- **Government apps** → No
- **Financial features** → No
- **Health** → No
- **News app** → No

### 6. Set up Pricing & distribution

- **Countries** → start with your home country + a handful of strong
  English-speaking markets (US, UK, CA, AU, IN) to keep early support
  load manageable.
- **Free**: Yes
- **Contains ads**: No

### 7. Create a release

In left sidebar: **Release → Testing → Internal testing** (start
there — fastest review)

1. Create a new release
2. Upload `app-release.aab`
3. Release name: `1.0.0 (build 1)`
4. Release notes: paste from `listing.md` → "What's new"
5. Add internal testers (you + 3-5 friends)
6. Save → Review release → Start rollout to internal testing

Internal testing review usually completes within an hour. Once approved
you'll get an opt-in link to share with testers.

### 8. After internal testing is solid (1-2 days of usage)

Promote the same build through:
- **Closed testing** (up to 200 testers, easy invite)
- → **Open testing** (anyone with the link can install)
- → **Production** (full Play Store launch — review can take 1-7 days)

---

## Pre-launch smoke test (do this BEFORE Internal testing)

Install the signed AAB on a clean Android 8.0+ device via `bundletool`
(or just install the matching APK directly). Run through:

- [ ] Magic First Run → see your own twin clip play back in < 2 minutes
- [ ] Home → Daily prompt visible → tap CTA → Create flow opens
- [ ] Create Step 3 → music chip → preview button plays audio
- [ ] Create Step 3 → caption picker → 5 styles render previews
- [ ] Render → result screen shows video with captions burned in
- [ ] Music plays under voice (check the audio level isn't too loud)
- [ ] Tap Share → native sheet → pick TikTok / WhatsApp → share works
- [ ] Library → past clips appear with thumbnails
- [ ] Settings → toggle haptics off → confirm no vibration on tap
- [ ] Re-run onboarding → still works after a reset

If all of these pass — you're ship-ready.

---

## Regenerating the visual assets

If you change brand colors or the iridescent blob image, rerun the
generators:

```bash
# In WSL or any Linux/Mac with Python 3 and Pillow installed
cd <outputs folder where the .py files live>
python3 extract_blob.py     # rebuilds transparent blob from source PNG
python3 gen_icon.py          # rebuilds icon + feature graphic
python3 gen_screenshots.py   # rebuilds all 5 marketing screenshots
```

All three scripts write to `content-engine/store/png/`.

---

## Files NOT meant for Play Console

These exist for the landing site or for source-of-truth reference and
are NOT uploaded to Play Console:

- `feature_graphic.svg` / `icon_512.svg` — legacy SVG sources, kept for
  edit-and-re-render workflows
- `../landing/og.svg` — OpenGraph/Twitter card for the landing page
- `showcase.html` — internal design mockup, not user-facing

🚀 Good luck.
