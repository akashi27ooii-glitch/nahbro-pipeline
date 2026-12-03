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
from tts import voice_sentences, SR  # noqa: E402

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
    text = " ".join(s["text"] for s in spec.get("sentences", []))
    if re.search(r"@\w|https?://|\b\d{3}[-.\s]\d{3}[-.\s]\d{4}\b", text):
        problems.append("narration contains a handle, link or phone number")
    return problems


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
    date = dt.date.fromisoformat(args[0]) if args else dt.datetime.now(TZ).date()
    day = REPO / "content" / "queue" / date.isoformat()
    log = {"date": date.isoformat(), "started": dt.datetime.now(TZ).isoformat(), "videos": [], "errors": []}
    if not day.exists() and (REPO / "content" / "done" / date.isoformat()).exists():
        print(f"{date} already built and scheduled; nothing to do")
        return 0
    if not day.exists():
        log["errors"].append(f"no scripts in {day.relative_to(REPO)}")
        write_log(log)
        print(log["errors"][-1])
        return 1

    out_dir = REPO / "build" / date.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = sorted(day.glob("*.json"))
    release = None
    if publish:
        from publish import get_or_create_release
        release = get_or_create_release(os.environ["GITHUB_REPOSITORY"], f"day-{date.isoformat()}", f"Videos {date.isoformat()}")

    for idx, path in enumerate(specs):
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
            sentences = [s["text"] for s in spec["sentences"]]
            audio, spans, words = voice_sentences(sentences, voice=voice, speed=spec.get("speed", CFG["speed"]), pause=CFG.get("sentence_pause", 0.18))
            entry["word_timing"] = "kokoro" if voice_sentences.native_timing else "estimated"
            mp4 = out_dir / f"{date.isoformat()}_{path.stem}.mp4"
            _, dur = render(spec, audio, SR, spans, words, mp4)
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
                res = schedule_post(ch, url, cover, text, due_utc, youtube_title=spec["title"])
                res["channel"] = ch["name"]
                entry["posts"].append(res)
                if not res["ok"]:
                    log["errors"].append(f"{path.name} -> {ch['name']}: {res['error']}")
            entry["status"] = "scheduled" if all(p["ok"] for p in entry["posts"]) else "partly failed"
        except Exception as e:  # keep going with the other videos
            entry["status"] = "failed"
            entry["error"] = f"{type(e).__name__}: {e}"
            log["errors"].append(f"{path.name}: {entry['error']}")
            traceback.print_exc()

    log["finished"] = dt.datetime.now(TZ).isoformat()
    write_log(log)
    if publish and not log["errors"]:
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
