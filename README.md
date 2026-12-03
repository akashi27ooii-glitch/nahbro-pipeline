# Nah Bro Files — daily video pipeline

Every day: 3 scripts → Kokoro voice → animated 1080x1920 video → public link → scheduled in Buffer (YouTube Shorts + Instagram Reels). Everything here is free.

```
content/queue/DATE/*.json  --push-->  GitHub Actions (.github/workflows/daily.yml)
   voice (pipeline/tts.py, Kokoro)  ->  render (pipeline/render.py)
   -> GitHub Release asset (public URL)  ->  Buffer createPost (pipeline/publish.py)
   -> logs/DATE.json, folder moved to content/done/DATE
```

## One-time setup
1. Repo must be **public** (Buffer downloads videos from release links).
2. Buffer: Settings → API → create a key. GitHub repo → Settings → Secrets and variables → Actions → New repository secret: `BUFFER_API_KEY`.
3. Instagram: switch to a Creator account, reconnect in Buffer, then set `"scheduling": "automatic"` for it in `config.json`.

## Run by hand
Actions tab → **Daily videos** → Run workflow (pick a date, untick *publish* to render only).
Rendered videos are kept 7 days as a download on each run.

## Viral Intelligence Engine
Research, Viral Score, database, weekly learning loop and experiments: see **docs/ENGINE.md**.

## Files
- `SPEC.md` — script format and writing rules.
- `config.json` — Buffer channel IDs, post times, voice rotation.
- `assets/` — cast SVGs (original), fonts (OFL / Apache-2.0, licences included).
- `logs/` — one JSON per day: what was made, where it was scheduled, any errors.

If a run fails, GitHub emails the repo owner and the log says which step broke.
