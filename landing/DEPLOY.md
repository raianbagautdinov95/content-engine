# Twin landing — deploy guide

This folder is a fully self-contained static site. Drop it onto any
host that serves static files. Recommended: **Netlify** (free tier,
custom domains, automatic HTTPS, the `netlify.toml` here just works).

---

## What's in this folder

```
landing/
├── index.html          ← main landing page
├── privacy.html        ← Privacy Policy (Play Console-ready URL)
├── terms.html          ← Terms of Service
├── 404.html            ← custom not-found page
├── netlify.toml        ← Netlify config (redirects, headers)
├── assets/
│   ├── iridescent_3d.png      ← brand hero
│   ├── icon_512.png           ← favicon + apple-touch
│   └── png/                   ← 5 phone screenshots
│       ├── 01_home.png
│       ├── 02_create.png
│       ├── 03_twin.png
│       ├── 04_library.png
│       └── 05_magic.png
└── DEPLOY.md (this file)
```

No build step. Open `index.html` in any browser to preview.

---

## Option A — Netlify drag-and-drop (5 minutes, zero CLI)

1. Go to https://app.netlify.com/drop
2. Drag the `landing/` folder onto the page.
3. Wait ~30 seconds. You'll get a URL like
   `https://stunning-blob-a1b2c3.netlify.app`.
4. Done. Your URLs:
   - Home: `https://your-site.netlify.app/`
   - Privacy: `https://your-site.netlify.app/privacy`
   - Terms: `https://your-site.netlify.app/terms`

Paste those Privacy and Terms URLs into the Play Console.

To change the random subdomain to something like `twinapp.netlify.app`:
Site settings → Change site name.

---

## Option B — Netlify CLI (preferred for re-deploys)

```bash
# One-time
npm install -g netlify-cli
netlify login

# From the landing/ directory
cd content-engine/landing
netlify init        # connect to a new site
netlify deploy --prod
```

Subsequent deploys: just `netlify deploy --prod` from this folder.

---

## Option C — GitHub Pages

1. Push `landing/` to a GitHub repo (e.g. `twin-landing`).
2. Settings → Pages → Source: `main` branch, `/` (root).
3. Wait 1-2 minutes. URL: `https://<user>.github.io/twin-landing/`.

Note: GitHub Pages does NOT support Netlify's pretty-URL redirects.
Either link to `privacy.html` / `terms.html` directly, or use a
service worker / custom 404 trick.

---

## Option D — Any other static host

Vercel, Cloudflare Pages, Firebase Hosting, Render, your own VPS with
nginx — anything that serves static files works. Adapt the redirects
from `netlify.toml` to your host's syntax if you want
`/privacy` instead of `/privacy.html`.

---

## Custom domain

Once you own a domain (Namecheap, Cloudflare Registrar, etc.):

**Netlify:**
1. Site settings → Domain management → Add custom domain
2. Add the DNS records Netlify shows you at your registrar
3. Netlify automatically issues a Let's Encrypt certificate (~10 min)

Recommended domains: `twinapp.dev`, `gettwin.app`, `tryclonemyself.com` —
something short and memorable.

---

## Before you go live

Search for and replace:

| Placeholder | What to put |
|------------|-------------|
| `REPLACE_WITH_APK_URL` | Direct link to the signed APK (e.g. GitHub Release asset URL) |
| `REPLACE_WITH_PLAY_URL` | Your Play Store listing URL (only after the app is live in Play) |
| `hello@twinapp.dev` | Your real contact email |
| `_replace with your jurisdiction_` (in `terms.html`) | Country/state for governing law |

Quick search across all three HTML files:

```bash
grep -rn "REPLACE_WITH\|hello@twinapp.dev\|_replace" *.html
```

---

## Pre-launch smoke check

After deploy, visit each URL and confirm:

- [ ] `/` — hero loads, iridescent blob animates, all 5 phone screenshots scroll
- [ ] `/privacy` — readable, links to terms work
- [ ] `/terms` — readable, links to privacy work
- [ ] Random 404 — `/banana` should show the custom 404 page
- [ ] Mobile view — looks good on a real phone (Netlify Lighthouse
      score should be ≥ 90)

🚀
