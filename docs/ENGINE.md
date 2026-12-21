# Viral Intelligence Engine

How Nah Bro picks, makes and learns from its videos. Everything runs in the cloud; your computer can be off.

## Daily timeline (Toronto time)

| time | what | where |
|---|---|---|
| 5:00 | **Research**: collect measured signals (YouTube Shorts stats, Reddit top posts) | GitHub Actions `research.yml` → `data/research/<date>.json` + database |
| 5:33 | **Write**: read research + our own results, web-search TikTok/IG/X trends, write 6-8 scored concepts, pick 3, write scripts, fact-check, push | Claude scheduled task |
| on push | **Build**: Kokoro voice → bleeps → animation → quality gate → GitHub Release link → Buffer schedule → database | GitHub Actions `daily.yml` |
| 8:15 | Backup build run in case a push didn't trigger one | `daily.yml` cron |
| 12:00 / 17:00 / 20:30 | Buffer posts to YouTube Shorts + Instagram Reels | Buffer |
| Monday 5:33 | **Weekly review**: collect metrics from Buffer, compare, update score weights and strategy | Claude task + `pipeline/weekly.py` |

## What was added

| file | job |
|---|---|
| `pipeline/research.py` | Collects measured data from allowed sources and ranks it |
| `pipeline/score.py` | Viral Score rubric, weighting, top-3 selection |
| `pipeline/db.py` | SQLite database `data/nahbro.db` + command line |
| `pipeline/weekly.py` | Performance index, comparisons, score calibration, experiments, report |
| `pipeline/render.py` | New: locations, speech bubbles, phone messages, camera moves, character motion, expression swaps, bleeps |
| `assets/cast/` | New shocked/angry/smug faces for Kayla, Marcus and Tash |
| `.github/workflows/research.yml` | Daily research job |
| `SPEC.md` | Script + concept format and writing rules |

## Research: what it can and can't see

| source | how | status |
|---|---|---|
| YouTube Shorts | Official YouTube Data API: recent Shorts in our niches, views/likes/comments, channel size, and the channel's **own typical views**, so small creators beating their normal show up | needs free key `YT_API_KEY` (below) |
| Reddit | Official Reddit API: top posts of the day in story subreddits, score, comments, text | Reddit blocks anonymous requests from GitHub's servers (tested: HTTP 403), so this needs a free app key `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` |
| TikTok, Instagram, Facebook, X | No free official discovery API. Scraping would break their terms, so we don't | covered by the writer's web search (articles, trend round-ups), marked secondhand |

**Nothing watches videos.** Each item has `evidence_level`: `metadata only` (title, description, numbers), `text read` (post text), or `transcript read`. Hook, emotion and structure notes are our **hypotheses** from that evidence, never "proof" that an editing trick caused views.

Key measured signals:
- `outlier_ratio` = views ÷ the creator's median views over their last 15 uploads. A 10k-subscriber channel at 20× its normal beats a celebrity at 1×.
- `views_per_hour` since publishing (velocity).
- `engagement_rate` = (likes + comments) ÷ views.

If a source fails, the run continues and `sources` in the research file says what failed.

## Viral Score (prediction, 0-100)

The writer rates each concept 0-10 on: hook, emotion, curiosity, relatability, originality, retention, shareability, comments, visual, audience (definitions in `pipeline/score.py`). `score.py` weights them (hook, curiosity and retention count most at the start), flags anything ≤5 as a weakness, and picks the best concept per slot:
- 12:00 → TRUE STORY or FACTS
- 17:00 → FICTION / INTERNET STORY / DRAMATIZED
- 20:30 → anything, but a different category from the other two

It's always labelled a **prediction**. The weekly review checks it against real results (rank correlation). Once 15+ videos have 72h+ of data, the weights shift toward dimensions that actually predicted performance, at most ±50% from the defaults, with the history saved in `data/score_weights.json`.

## Weekly learning loop

1. The Monday task pulls per-post numbers from Buffer into `data/metrics/<date>.json`: only measured values; missing stays null.
2. `python pipeline/weekly.py data/metrics/<date>.json`:
   - **Performance index** per post: log(views ÷ hours live), compared *within each platform*, plus engagement per view. Posts under 12h old are ignored. 0 = our average.
   - Compares category, label, voice, length, hook style, structure and animation features. Groups under 3 videos are marked "not enough data".
   - Checks Viral Score vs reality, updates weights when allowed, reviews experiments, saves lessons.
   - Writes `logs/weekly/<date>.md`.
3. The task updates next week's mix (more of what wins, one slot kept experimental).

Retention curves: Buffer doesn't provide them. YouTube Analytics needs the channel owner's sign-in (OAuth), which isn't set up, so the report says so instead of guessing.

## Experiments

One variable at a time; videos carry `{"name", "arm"}`. Current experiment: **length-short-vs-standard** (since Dec 21; `length_arm` in each script). Done: hook style statement vs question (Dec 7-21, no meaningful difference). Paused: voice-3way (replaced by per-character voice acting). A winner is declared only when every arm has 6+ videos and the best beats the runner-up by ≥0.3 SD. Then the next test starts (planned after length: dialogue share → ending style).
Start one: `python pipeline/db.py start-experiment <name> <variable> <control> <variant>` and set `active_experiment` in `config.json`.

## Database (`data/nahbro.db`)

Tables: `research_items`, `concepts`, `videos`, `posts`, `metrics`, `experiments`, `lessons` (schema in `pipeline/db.py`).
Quick look: `python pipeline/db.py summary`. It's a normal SQLite file; open it with any SQLite viewer.

## Credentials

| secret | needed for | how |
|---|---|---|
| `BUFFER_API_KEY` | scheduling posts | set ✓ |
| `YT_API_KEY` | YouTube research (optional but recommended) | console.cloud.google.com → new project → enable "YouTube Data API v3" → Credentials → Create API key. Save it as a repo secret named `YT_API_KEY`. Free: 10,000 units/day; research uses ~1,500. |

| `REDDIT_CLIENT_ID` + `REDDIT_CLIENT_SECRET` | Reddit research | reddit.com/prefs/apps → "create another app" → type **script**, any name, redirect uri `http://localhost` → the code under the app name is the ID, "secret" is the secret. Free for personal use. |

Secrets live only in GitHub → Settings → Secrets and variables → Actions. Never in code or chat.

## Troubleshooting

| symptom | where to look | fix |
|---|---|---|
| No videos today | `logs/<date>.json`, Actions tab | if the folder is missing, the writer task failed (check its notification); rerun with Actions → Daily videos → Run workflow |
| A video "skipped" | `problems` in the log | the quality gate blocked it (missing sources, unknown asset, swear in title...). Fix the JSON and push |
| Buffer "Channel not found" | log `posts` | a channel was reconnected and got a new ID: update `config.json` (`list_channels`) |
| Buffer can't fetch video | Buffer post error | repo must be **public** |
| Research "skipped/failed" | `data/research/<date>.json` → `sources` | add `YT_API_KEY`; Reddit blocks are temporary |
| Voice/captions out of sync | log `word_timing` | `estimated` means Kokoro gave no timestamps; check the Kokoro version in requirements |
| Run log/database missing after a successful build | `Save log` step output | both jobs now push through `pipeline/save_push.sh`, which resolves `data/nahbro.db` conflicts (daily build keeps its rows, research JSON is re-imported). Before Dec 4 a conflict silently dropped the log |
| Test without posting | Actions → Daily videos → Run workflow → untick *publish* (render only) or tick *draft* (Buffer drafts) | |
| YouTube post "error: daily posting limit" in Buffer after it was scheduled fine | Buffer post list | YouTube (via Buffer) allows 2 posts per **rolling** 24h, checked at send time. Since Dec 12 `run_daily.py` spaces YouTube posts (`config.json` `max_per_24h`): it moves a post up to 4h later or skips YouTube for it (Instagram still gets every video). The YouTube times drift ~20 min later per day until one is skipped, which resets them. On Dec 15 Buffer started saying YouTube allows **1** a day; since then the build schedules the highest Viral Score video first, so the best one gets the YouTube slot |
