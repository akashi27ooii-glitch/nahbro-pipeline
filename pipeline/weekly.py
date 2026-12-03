"""Weekly learning loop (Mondays).

Input: data/metrics/<date>.json, measured numbers collected from Buffer (the scheduled
task pulls them with the Buffer connector) and any platform analytics we have access to.
Format: {"collected_at": "...", "rows": [{"buffer_post_id", "platform", "hours_live", "views",
"likes", "comments", "shares", "saves", "follows", "avg_watch_seconds", "retention_pct",
"completion_pct", "source"}]}. Missing numbers stay null. Nothing is estimated.

What it does
  1. Stores the snapshot in the database.
  2. Builds a performance index per post that is fair across platforms and post age:
     log views per hour live, z-scored within each platform, plus engagement per view.
  3. Compares groups (category, label, voice, length, hook style, structure, animation
     features, experiment arms) and marks anything with fewer than 3 videos as not enough data.
  4. Checks how well the Viral Score predicted real performance. Only once 15+ videos have
     72h+ of data does it nudge the score weights (max +/-50% from defaults per dimension).
  5. Closes experiments that have a clear answer; keeps the rest running.
  6. Writes logs/weekly/<date>.md and adds lessons to the database.

Usage: python pipeline/weekly.py data/metrics/<date>.json
"""
import datetime as dt
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import db  # noqa: E402
import score  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
MIN_GROUP = 3
MIN_FOR_WEIGHTS = 15


def zscores(vals):
    if len(vals) < 2:
        return [0.0] * len(vals)
    m, sd = statistics.mean(vals), statistics.pstdev(vals) or 1.0
    return [(v - m) / sd for v in vals]


def spearman(xs, ys):
    if len(xs) < 4:
        return None
    rank = lambda v: {i: r for r, i in enumerate(sorted(range(len(v)), key=lambda k: v[k]))}
    rx, ry = rank(xs), rank(ys)
    n = len(xs)
    d2 = sum((rx[i] - ry[i]) ** 2 for i in range(n))
    return round(1 - 6 * d2 / (n * (n * n - 1)), 3)


def latest_metrics(con):
    rows = con.execute("""
        SELECT m.*, p.video_id, p.channel FROM metrics m
        JOIN posts p ON p.buffer_post_id = m.buffer_post_id
        WHERE m.id IN (SELECT MAX(id) FROM metrics GROUP BY buffer_post_id)""").fetchall()
    return [dict(r) for r in rows]


def video_index(con):
    rows = [r for r in latest_metrics(con) if r["views"] is not None and (r["hours_live"] or 0) >= 12]
    by_platform = defaultdict(list)
    for r in rows:
        r["vph"] = math.log1p(r["views"] / max(1.0, r["hours_live"]))
        r["eng"] = ((r["likes"] or 0) + 2 * (r["comments"] or 0) + 3 * (r["shares"] or 0) + 2 * (r["saves"] or 0)) / max(1, r["views"])
        by_platform[r["platform"]].append(r)
    for plat, rs in by_platform.items():
        for r, zv, ze in zip(rs, zscores([x["vph"] for x in rs]), zscores([x["eng"] for x in rs])):
            r["index"] = 0.75 * zv + 0.25 * ze
    per_video = defaultdict(list)
    for r in rows:
        per_video[r["video_id"]].append(r)
    out = {}
    for vid, rs in per_video.items():
        v = dict(con.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone())
        v["index"] = statistics.mean(r["index"] for r in rs)
        v["platform_rows"] = rs
        v["min_hours"] = min(r["hours_live"] for r in rs)
        out[vid] = v
    return out


def length_bucket(sec):
    if sec is None:
        return "unknown"
    return "<35s" if sec < 35 else "35-50s" if sec < 50 else "50s+"


def group_compare(videos, key):
    groups = defaultdict(list)
    for v in videos.values():
        groups[key(v)].append(v["index"])
    res = []
    for g, vals in sorted(groups.items(), key=lambda kv: -statistics.mean(kv[1])):
        res.append({"group": g, "n": len(vals), "mean_index": round(statistics.mean(vals), 2),
                    "enough_data": len(vals) >= MIN_GROUP})
    return res


def update_weights(con, videos):
    eligible = [v for v in videos.values() if v["min_hours"] >= 72 and v.get("concept_slug")]
    pred = [(v["viral_score"], v["index"]) for v in videos.values() if v.get("viral_score") is not None]
    overall = spearman([p for p, _ in pred], [m for _, m in pred]) if pred else None
    note = {"overall_spearman_pred_vs_measured": overall, "n_scored": len(pred), "changed": False}
    if len(eligible) < MIN_FOR_WEIGHTS:
        note["reason"] = f"only {len(eligible)} videos with 72h+ data and a concept score (need {MIN_FOR_WEIGHTS})"
        return note
    dims = defaultdict(lambda: ([], []))
    for v in eligible:
        c = con.execute("SELECT scores_json FROM concepts WHERE date=? AND slug=?", (v["date"], v["concept_slug"])).fetchone()
        if not c or not c["scores_json"]:
            continue
        sc = json.loads(c["scores_json"])
        for k in score.RUBRIC:
            if k in sc:
                dims[k][0].append(float(sc[k]))
                dims[k][1].append(v["index"])
    new = {}
    corrs = {}
    for k, d0 in score.DEFAULT_WEIGHTS.items():
        r = spearman(*dims[k]) if k in dims else None
        corrs[k] = r
        new[k] = round(min(d0 * 1.5, max(d0 * 0.5, d0 * (1 + 0.5 * (r or 0)))), 3)
    hist = json.loads(score.WEIGHTS.read_text()).get("history", []) if score.WEIGHTS.exists() else []
    hist.append({"date": dt.date.today().isoformat(), "correlations": corrs, "n": len(eligible)})
    score.WEIGHTS.parent.mkdir(parents=True, exist_ok=True)
    score.WEIGHTS.write_text(json.dumps({"weights": new, "history": hist[-26:],
                                         "note": "Weights derived from measured performance vs predicted dimension scores."}, indent=1))
    note.update(changed=True, correlations=corrs, weights=new)
    return note


def review_experiments(con, videos):
    """Each experiment changes ONE variable; videos carry {"name", "arm"}. An arm wins once every
    arm has 6+ videos and the best beats the runner-up by 0.3 standard deviations or more."""
    out = []
    for e in con.execute("SELECT * FROM experiments WHERE status='running'").fetchall():
        arms = defaultdict(list)
        for v in videos.values():
            ex = json.loads(v["experiment"]) if v.get("experiment") else None
            if ex and ex.get("name") == e["name"]:
                arms[str(ex.get("arm"))].append(v["index"])
        res = {"name": e["name"], "variable": e["variable"], "arms": {k: len(x) for k, x in arms.items()}}
        if len(arms) >= 2 and all(len(x) >= 6 for x in arms.values()):
            ranked = sorted(arms.items(), key=lambda kv: -statistics.mean(kv[1]))
            diff = statistics.mean(ranked[0][1]) - statistics.mean(ranked[1][1])
            pooled = statistics.pstdev([v for x in arms.values() for v in x]) or 1
            if diff / pooled >= 0.3:
                res["result"] = f"{ranked[0][0]} wins (+{diff:.2f} index over {ranked[1][0]})"
                con.execute("UPDATE experiments SET status='done', ended=?, result=? WHERE id=?",
                            (dt.date.today().isoformat(), res["result"], e["id"]))
            else:
                res["result"] = "no clear difference yet"
        else:
            res["result"] = "running: needs 6+ videos per arm"
        out.append(res)
    con.commit()
    return out


def main(metrics_path):
    con = db.connect()
    d = json.loads(Path(metrics_path).read_text())
    db.add_metrics(con, d["collected_at"], d["rows"])
    videos = video_index(con)
    today = dt.date.today().isoformat()
    lines = [f"# Weekly review {today}", ""]
    if not videos:
        lines.append("No posts with at least 12 hours of measured views yet. Nothing to compare; strategy unchanged.")
    else:
        top = sorted(videos.values(), key=lambda v: -v["index"])
        lines += ["Performance index: views per hour live (log, compared within each platform) plus engagement per view. "
                  "0 = our average, +1 = clearly above.", "", "## Best and worst", ""]
        for v in top[:3]:
            lines.append(f"- **{v['index']:+.2f}** {v['date']} {v['title']} ({v['label']}, {v['voice']}, {v['seconds']}s)")
        lines.append("")
        for v in (top[-3:] if len(top) > 6 else top[3:]):
            lines.append(f"- {v['index']:+.2f} {v['date']} {v['title']} ({v['label']}, {v['voice']}, {v['seconds']}s)")
        comps = {
            "Category": lambda v: v.get("category") or v.get("label"),
            "Label": lambda v: v.get("label"),
            "Voice": lambda v: v.get("voice"),
            "Length": lambda v: length_bucket(v.get("seconds")),
            "Hook style": lambda v: (json.loads(v["spec_json"]).get("hook_style") if v.get("spec_json") else None) or "unspecified",
            "Structure": lambda v: v.get("structure") or "unspecified",
            "Speech bubbles": lambda v: "with bubbles" if json.loads(v.get("animation_json") or "{}").get("bubbles") else "no bubbles",
        }
        for name, fn in comps.items():
            lines += ["", f"## {name}", "", "| group | videos | mean index | enough data |", "|---|---|---|---|"]
            for g in group_compare(videos, fn):
                lines.append(f"| {g['group']} | {g['n']} | {g['mean_index']:+.2f} | {'yes' if g['enough_data'] else 'no'} |")
                if g["enough_data"] and abs(g["mean_index"]) >= 0.4:
                    con.execute("INSERT INTO lessons (date, lesson, evidence, confidence) VALUES (?,?,?,?)",
                                (today, f"{name}: '{g['group']}' {'above' if g['mean_index'] > 0 else 'below'} average",
                                 f"mean index {g['mean_index']:+.2f} over {g['n']} videos", "medium" if g["n"] >= 6 else "low"))
        has_ret = any(r.get("retention_pct") is not None for v in videos.values() for r in v["platform_rows"])
        lines += ["", "## Retention", "", "Retention/drop-off data available." if has_ret else
                  "No retention data: Buffer doesn't provide it and YouTube Analytics needs owner sign-in (see docs/ENGINE.md). Judged on views/hour and engagement only."]
    w = update_weights(con, videos) if videos else {"changed": False, "reason": "no data"}
    lines += ["", "## Viral Score check", "", f"Prediction vs measured (Spearman): {w.get('overall_spearman_pred_vs_measured')} "
              f"over {w.get('n_scored', 0)} scored videos. Weights changed: {w['changed']}." + (f" Reason: {w['reason']}" if w.get("reason") else "")]
    ex = review_experiments(con, videos)
    lines += ["", "## Experiments", ""] + ([f"- {e['name']} ({e['variable']}): {e['result']} {e['arms']}" for e in ex] or ["- none running"])
    con.commit()
    out = REPO / "logs" / "weekly" / f"{today}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")
    print(out.read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
