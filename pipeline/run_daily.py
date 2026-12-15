"""Daily run: content/queue/<date>/*.json -> voice -> video -> public link -> Buffer.

Usage: python pipeline/run_daily.py [YYYY-MM-DD] [--no-publish]
Writes logs/<date>.json and moves the day's folder to content/done/ on success.
Exits non-zero if anything failed, so GitHub emails the repo owner.
"""
import datetime as dt
import json
import os
import re
import shutil
import sys
import traceback
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).parent))
from render import render  # noqa: E402
from tts import voice_sentences, cast_lines, SR  # noqa: E402
import db  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
CFG = json.loads((REPO / "config.json").read_text())
TZ = ZoneInfo(CFG["timezone"])

LABELS = {"TRUE STORY", "INTERNET STORY", "DRAMATIZED", "FICTION", "FACTS"}


def check_spec(spec):
    """Quality gate. Anything failing here is skipped, never posted."""
    problems = []
    if spec.get("label") not in LABELS:
        problems.append(f"label must be one of {sorted(LABELS)}")
    if spec.get("label") in {"TRUE STORY", "FACTS"} and len(spec.get("sources", [])) < 2:
        problems.append("true stories and facts need at least 2 sources")
    for k in ("title", "caption", "sentences"):
        if not spec.get(k):
            problems.append(f"missing {k}")
    assets = {p.stem for p in (REPO / "assets" / "cast").glob("*.svg")}
    for i, s in enumerate(spec.get("sentences", [])):
        sc = s.get("scene", {})
        names = [c[0] for c in sc.get("chars", [])] + ([sc["swap"]["to"]] if sc.get("swap") else [])
        cast3d = set(CFG.get("cast3d", []))
        bad = [n for n in names if n not in assets and n.split("_")[0] not in cast3d]
        if bad:
            problems.append(f"sentence {i + 1}: unknown character asset {bad}")
    text = " ".join(s["text"] for s in spec.get("sentences", []))
    first = " ".join(spec["sentences"][0]["text"].split()[:20]).lower() if spec.get("sentences") else ""
    if re.search(r"\b(fuck\w*|shit\w*|bitch\w*)", first + " " + spec.get("title", "").lower()):
        problems.append("no strong profanity in the title or the first line (ad suitability)")
    if re.search(r"@\w|https?://|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b", text):
        problems.append("narration contains a handle, link or phone number")
    return problems


def is_daily_limit(err):
    e = (err or "").lower()
    return "maximum number of posts" in e or "daily posting limit" in e


def _parse_utc(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def recent_channel_times(date, service, log):
    """UTC times of our posts on one service that Buffer accepted, from the last 2 days' logs and this run."""
    times = []
    logs = []
    for back in (2, 1):
        f = REPO / "logs" / f"{(date - dt.timedelta(days=back)).isoformat()}.json"
        if f.exists():
            try:
                logs.append(json.loads(f.read_text()))
            except ValueError:
                pass
    logs.append(log)
    for lg in logs:
        for v in lg.get("videos", []):
            for p in v.get("posts", []) or []:
                if p.get("service") == service and p.get("ok") and p.get("dueAt"):
                    times.append(_parse_utc(p["dueAt"]))
    return sorted(set(times))


def spaced_due(due_utc, prior, max_per_24h=2, margin_min=20, max_shift_h=4, min_gap_min=30):
    """YouTube (via Buffer) refuses at SEND time when the channel already sent max_per_24h posts in the
    last rolling 24 hours (seen Dec 10-11: posts scheduled fine, then errored "daily posting limit").
    Return the earliest UTC time >= due_utc (within max_shift_h) at which adding a post keeps every
    rolling 24h (+margin for Buffer's send delay) at or under the cap, or None."""
    want = _parse_utc(due_utc)
    span = dt.timedelta(hours=24, minutes=margin_min)
    gap = dt.timedelta(minutes=min_gap_min)
    limit = want + dt.timedelta(hours=max_shift_h)
    cands = sorted({want} | {p + span for p in prior if want < p + span <= limit} | {p + gap for p in prior if want < p + gap <= limit})
    for t in cands:
        if any(abs(t - p) < gap for p in prior):
            continue
        times = sorted(prior + [t])
        k = times.index(t)  # only windows that include the new post matter (old history may already break the cap)
        if all(times[i + max_per_24h] - times[i] > span - dt.timedelta(seconds=1)
               for i in range(max(0, k - max_per_24h), min(k, len(times) - max_per_24h - 1) + 1)):
            return t.strftime("%Y-%m-%dT%H:%M:%SZ")
    return None


def due_time(date, hhmm, index):
    h, m = map(int, hhmm.split(":"))
    local = dt.datetime.combine(date, dt.time(h, m), TZ)
    now = dt.datetime.now(TZ)
    if local < now + dt.timedelta(minutes=20):
        local = now + dt.timedelta(minutes=30 + 45 * index)
    return local.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), local.isoformat()


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    publish = "--no-publish" not in sys.argv
    draft = "--draft" in sys.argv  # test mode: Buffer drafts, nothing goes live, day stays in queue
    date = dt.date.fromisoformat(args[0]) if args else dt.datetime.now(TZ).date()
    day = REPO / "content" / "queue" / date.isoformat()
    log = {"date": date.isoformat(), "started": dt.datetime.now(TZ).isoformat(), "videos": [], "errors": []}
    if not day.exists() and (REPO / "content" / "done" / date.isoformat()).exists():
        print(f"{date} already built and scheduled; nothing to do")
        return 0
    if not day.exists():
        # Not an error by itself (e.g. a push that added a future day). The morning task reports missed days.
        print(f"nothing queued for {date} in {day.relative_to(REPO)}")
        return 0

    out_dir = REPO / "build" / date.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = sorted(p for p in day.glob("*.json") if p.name != "concepts.json")
    con = db.connect()
    if (day / "concepts.json").exists() and publish:
        c = json.loads((day / "concepts.json").read_text())
        db.add_concepts(con, date.isoformat(), c["concepts"])
    release = None
    if publish:
        from publish import get_or_create_release
        release = get_or_create_release(os.environ["GITHUB_REPOSITORY"], f"day-{date.isoformat()}", f"Videos {date.isoformat()}")

    def _score(p):
        try:
            return float(json.loads(p.read_text()).get("viral_score") or 0)
        except (ValueError, OSError):
            return 0.0

    # Platform caps (YouTube via Buffer: 1-2 a day, seen at 1 on Dec 15) go to whoever schedules first,
    # so build and schedule the highest predicted Viral Score first. idx keeps each file's slot.
    order = sorted(enumerate(specs), key=lambda t: -_score(t[1]))
    for idx, path in order:
        entry = {"file": path.name}
        log["videos"].append(entry)
        try:
            spec = json.loads(path.read_text())
            entry["title"] = spec.get("title")
            problems = check_spec(spec)
            if problems:
                entry["status"] = "skipped"
                entry["problems"] = problems
                continue
            voice = spec.get("voice") or CFG["voices"][(date.toordinal() + idx) % len(CFG["voices"])]
            entry["voice"] = voice
            exp = CFG.get("active_experiment")
            if exp and not spec.get("experiment"):
                arm = voice if exp["variable"] == "voice" else spec.get(exp["variable"], "unspecified")
                spec["experiment"] = {"name": exp["name"], "arm": arm}
            sentences = [s["text"] for s in spec["sentences"]]
            lines = cast_lines(spec, CFG) if CFG.get("voice_acting", False) else None
            if lines:
                entry["voice"] = "cast: " + ", ".join(sorted({ln["voice"] for ln in lines}))
            audio, spans, words = voice_sentences(sentences, voice=voice, speed=spec.get("speed", CFG["speed"]), pause=CFG.get("sentence_pause", 0.18), lines=lines)
            entry["word_timing"] = "kokoro" if voice_sentences.native_timing else "estimated"
            mp4 = out_dir / f"{date.isoformat()}_{path.stem}.mp4"
            dur = None
            if (spec.get("renderer") or CFG.get("renderer", "2d")) == "3d":
                try:
                    from render3d import render as render_3d
                    _, dur = render_3d(spec, audio, SR, spans, words, mp4)
                    entry["renderer"] = "3d"
                except Exception as e:  # never lose a day to the new renderer: fall back to 2D
                    traceback.print_exc()
                    entry["renderer_error"] = f"3d failed, used 2d: {type(e).__name__}: {e}"[:400]
            if dur is None:
                _, dur = render(spec, audio, SR, spans, words, mp4)
                entry.setdefault("renderer", "2d")
            entry["video"] = str(mp4.relative_to(REPO))
            entry["seconds"] = round(dur, 1)
            entry["preview"] = save_preview(mp4, dur, date, path.stem)
            if not publish:
                entry["status"] = "rendered"
                continue
            from publish import upload_asset, schedule_post
            url = upload_asset(release, mp4)
            cover = upload_asset(release, mp4.with_suffix(".jpg"))
            entry["url"] = url
            hhmm = spec.get("post_time") or CFG["default_post_times"][idx % len(CFG["default_post_times"])]
            due_utc, due_local = due_time(date, hhmm, idx)
            entry["scheduled_for"] = due_local
            text = spec["caption"].strip() + "\n\n" + spec.get("hashtags", "").strip()
            if spec.get("sources"):
                text += "\n\nSources: " + " | ".join(spec["sources"])
            entry["posts"] = []
            for ch in CFG["channels"]:
                ch_due = due_utc
                cap = (CFG.get("max_per_24h") or {}).get(ch["service"])
                if cap and not draft:
                    ch_due = spaced_due(due_utc, recent_channel_times(date, ch["service"], log), max_per_24h=cap)
                    if ch_due is None:
                        res = {"ok": False, "skipped": "rolling 24h limit", "channel": ch["name"], "service": ch["service"],
                               "error": f"not scheduled: {ch['service']} allows {cap} posts per rolling 24h and moving it would be more than 4h late"}
                        entry["posts"].append(res)
                        log.setdefault("warnings", []).append(f"{path.name} -> {ch['name']}: rolling 24h limit, not posted there")
                        continue
                    if ch_due != due_utc:
                        entry.setdefault("moved", {})[ch["name"]] = _parse_utc(ch_due).astimezone(TZ).isoformat()
                res = schedule_post(ch, url, cover, text, ch_due, youtube_title=spec["title"], draft=draft)
                res["channel"] = ch["name"]
                res["service"] = ch["service"]
                entry["posts"].append(res)
                if not res["ok"] and is_daily_limit(res.get("error")):
                    # Platform cap (YouTube via Buffer allows 2 a day). Not a build failure: the other
                    # channels are scheduled, and treating it as an error left the day in the queue,
                    # so the 8:15 backup run would schedule everything a second time.
                    res["skipped"] = "daily limit"
                    log.setdefault("warnings", []).append(f"{path.name} -> {ch['name']}: daily post limit, not posted there")
                elif not res["ok"]:
                    log["errors"].append(f"{path.name} -> {ch['name']}: {res['error']}")
            if all(p["ok"] for p in entry["posts"]):
                entry["status"] = "scheduled"
            elif all(p["ok"] or p.get("skipped") for p in entry["posts"]):
                entry["status"] = "scheduled (some channels at daily limit)"
            else:
                entry["status"] = "partly failed"
            if not draft:
                db.record_video(con, date.isoformat(), path.name, spec, entry)
        except Exception as e:  # keep going with the other videos
            entry["status"] = "failed"
            entry["error"] = f"{type(e).__name__}: {e}"
            log["errors"].append(f"{path.name}: {entry['error']}")
            traceback.print_exc()

    log["videos"].sort(key=lambda e: e["file"])
    log["finished"] = dt.datetime.now(TZ).isoformat()
    write_log(log)
    if publish and not draft and not log["errors"]:
        done = REPO / "content" / "done" / date.isoformat()
        done.parent.mkdir(parents=True, exist_ok=True)
        if done.exists():
            shutil.rmtree(done)
        shutil.move(str(day), str(done))
    print(json.dumps(log, indent=2))
    return 1 if log["errors"] else 0


def save_preview(mp4, dur, date, stem):
    """Small contact sheet of 5 frames, committed to logs/previews for quick review."""
    import subprocess
    from PIL import Image
    prev = REPO / "logs" / "previews"
    prev.mkdir(parents=True, exist_ok=True)
    frames = []
    for k, t in enumerate([0.2, dur * 0.2, dur * 0.45, dur * 0.7, max(0, dur - 1.0)]):
        f = REPO / "build" / f"_prev{k}.png"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1", "-vf", "scale=216:-1", str(f)], check=True)
        frames.append(Image.open(f).convert("RGB"))
    sheet = Image.new("RGB", (sum(f.width + 6 for f in frames), frames[0].height), (0, 0, 0))
    x = 0
    for f in frames:
        sheet.paste(f, (x, 0))
        x += f.width + 6
    out = prev / f"{date.isoformat()}_{stem}.jpg"
    sheet.save(out, quality=80)
    return str(out.relative_to(REPO))


def write_log(log):
    p = REPO / "logs" / f"{log['date']}.json"
    p.parent.mkdir(exist_ok=True)
    p.write_text(json.dumps(log, indent=2))


if __name__ == "__main__":
    sys.exit(main())
