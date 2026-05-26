# Background music tracks for Twin

This folder holds the royalty-free music tracks the backend mixes
under generated videos. The mobile app's picker exposes one option
per file present here — missing files are silently hidden.

## Required filenames

Drop MP3 files into this folder with these exact names:

| File | Vibe | Suggested use |
|---|---|---|
| `lofi.mp3` | Soft chill beats | Casual storytime, calm tutorials |
| `hype.mp3` | High BPM electronic | Reveal moments, transformations |
| `motivational.mp3` | Inspirational piano/strings | Speeches, life advice |
| `calm.mp3` | Ambient pads | Meditation, soft talks |
| `funny.mp3` | Quirky strings/woodwind | Memes, reactions |
| `epic.mp3` | Cinematic orchestral | Dramatic announcements |

You don't need all six. Drop only what you want — the backend
endpoint `GET /music/tracks` returns just the ids that exist, and
the mobile picker hides the rest.

## Where to get royalty-free music

Pick tracks **explicitly licensed for commercial use** (Creative
Commons CC0 or "free commercial use"). Some battle-tested sources:

- **Pixabay Music** — https://pixabay.com/music/ — large library, no
  attribution required, downloadable mp3. Search by mood + length.
- **YouTube Audio Library** — Studio → Audio Library. Filter by "no
  attribution required", duration ≤ 1 min for tight Shorts pacing.
- **Mixkit** — https://mixkit.co/free-stock-music/ — curated, all
  free for commercial use. Mood categories match ours exactly.
- **Free Music Archive** — https://freemusicarchive.org/ — older
  but rich. Filter by license: CC0 or BY.

## File requirements

- Format: **MP3** (any common variant works — ffmpeg handles them)
- Duration: **30-90 seconds** ideal. Shorter loops, longer truncates.
- Bitrate: **128-192 kbps** is plenty for background music
- Volume: don't worry about it — the backend ducks to -15 dB anyway

## How the mix works

In `app/services/music.py`:

    ffmpeg -i video.mp4 -i music.mp3 \
      -filter_complex "[1:a]volume=0.18[m];[0:a][m]amix=inputs=2:duration=longest" \
      -shortest output.mp4

- Voice stays at original volume (1.0)
- Music drops to 0.18 linear ≈ -15 dB
- If music is shorter than video, ffmpeg pads with silence
- If music is longer, `-shortest` cuts to video length

## Adding a new mood

Two steps:

1. Drop the mp3 into this folder (e.g. `chill_vlog.mp3`)
2. Register the id in `app/services/music.py`:

```python
_TRACKS: dict[str, str] = {
    ...
    "chill_vlog": "chill_vlog.mp3",  # new
}
```

3. Add the mood to the mobile registry too:
   `mobile_app/lib/data/music_tracks.dart` → add `MusicTrack('chill_vlog', ...)`

The backend redeploys via `railway up`; mobile rebuilds via
`flutter build apk`.

## Why not bundle music with the app?

Two reasons:
1. Licensing risk — better to keep music separable
2. File size — a single 60s mp3 is ~1.5 MB. Bundling 6 = 9 MB extra
   in the APK before any user even taps "music". With backend-side
   mixing, the app stays slim and music is fetched/mixed per-render
