"""Viral Intelligence Database (SQLite, committed to the repo as data/nahbro.db).

Tables
  research_items  outside videos/posts found by research, with measured stats + our notes
  concepts        candidate story ideas, predicted viral score (0-100) + weaknesses
  videos          every script we produced: spec, score, voice, animation config, experiment
  posts           one row per platform post (Buffer id, due time)
  metrics         measured performance snapshots per post (never invented)
  experiments     one-variable tests and their outcome
  lessons         dated learnings from weekly reviews

CLI
  python pipeline/db.py init
  python pipeline/db.py add-research data/research/2026-12-04.json
  python pipeline/db.py add-concepts content/queue/2026-12-04/concepts.json
  python pipeline/db.py add-metrics data/metrics/2026-12-08.json
  python pipeline/db.py start-experiment hook-question-vs-statement hook_style statement question
  python pipeline/db.py experiments
  python pipeline/db.py summary
"""
import json
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DB_PATH = REPO / "data" / "nahbro.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS research_items (
  id INTEGER PRIMARY KEY,
  research_date TEXT NOT NULL,
  platform TEXT NOT NULL,
  url TEXT,
  creator TEXT,
  title TEXT,
  published_at TEXT,
  views INTEGER, likes INTEGER, comments INTEGER, shares INTEGER,
  creator_followers INTEGER,
  creator_median_views REAL,
  outlier_ratio REAL,          -- views / creator's typical views (measured)
  views_per_hour REAL,         -- measured velocity
  engagement_rate REAL,        -- (likes+comments)/views (measured)
  category TEXT,
  hook_structure TEXT,
  emotional_triggers TEXT,
  retention_techniques TEXT,   -- our estimate from metadata/text, not a measurement
  why_it_works TEXT,           -- our hypothesis
  adaptation_idea TEXT,
  evidence_level TEXT,         -- 'metadata only' | 'text read' | 'transcript read'
  raw_json TEXT,
  UNIQUE(platform, url, research_date)
);
CREATE TABLE IF NOT EXISTS concepts (
  id INTEGER PRIMARY KEY,
  date TEXT NOT NULL,
  slug TEXT NOT NULL,
  category TEXT, label TEXT,
  logline TEXT,
  hook TEXT,
  inspired_by TEXT,            -- research_items urls / pattern names (never copied)
  scores_json TEXT,            -- 10 dimension predictions 0-10
  viral_score REAL,            -- weighted 0-100 PREDICTION
  weaknesses TEXT,
  selected INTEGER DEFAULT 0,
  UNIQUE(date, slug)
);
CREATE TABLE IF NOT EXISTS videos (
  id INTEGER PRIMARY KEY,
  date TEXT NOT NULL,
  file TEXT NOT NULL,
  concept_slug TEXT,
  title TEXT, label TEXT, category TEXT,
  hook TEXT,
  structure TEXT,
  voice TEXT,
  seconds REAL,
  word_count INTEGER,
  viral_score REAL,
  animation_json TEXT,
  experiment TEXT,
  spec_json TEXT,
  release_url TEXT,
  status TEXT,
  UNIQUE(date, file)
);
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY,
  video_id INTEGER REFERENCES videos(id),
  platform TEXT, channel TEXT,
  buffer_post_id TEXT UNIQUE,
  due_at TEXT,
  status TEXT
);
CREATE TABLE IF NOT EXISTS metrics (
  id INTEGER PRIMARY KEY,
  buffer_post_id TEXT,
  platform TEXT,
  collected_at TEXT,
  hours_live REAL,
  views INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, saves INTEGER, follows INTEGER,
  avg_watch_seconds REAL, retention_pct REAL, completion_pct REAL,
  source TEXT,                 -- where the numbers came from (buffer, youtube analytics, manual)
  raw_json TEXT,
  UNIQUE(buffer_post_id, collected_at)
);
CREATE TABLE IF NOT EXISTS experiments (
  id INTEGER PRIMARY KEY,
  name TEXT UNIQUE,
  variable TEXT,               -- the ONE thing being changed
  control TEXT, variant TEXT,
  started TEXT, ended TEXT,
  status TEXT DEFAULT 'running',
  result TEXT
);
CREATE TABLE IF NOT EXISTS lessons (
  id INTEGER PRIMARY KEY,
  date TEXT, lesson TEXT, evidence TEXT, confidence TEXT
);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def upsert(con, table, row, conflict):
    cols = list(row)
    sql = (f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
           f"ON CONFLICT({conflict}) DO UPDATE SET " + ",".join(f"{c}=excluded.{c}" for c in cols if c not in conflict.split(",")))
    cur = con.execute(sql, [row[c] for c in cols])
    return cur.lastrowid


def j(x):
    return None if x is None else (x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))


# ------------------------------------------------------------------ writers
RESEARCH_COLS = ["platform", "url", "creator", "title", "published_at", "views", "likes", "comments", "shares",
                 "creator_followers", "creator_median_views", "outlier_ratio", "views_per_hour", "engagement_rate",
                 "category", "hook_structure", "emotional_triggers", "retention_techniques", "why_it_works",
                 "adaptation_idea", "evidence_level"]


def add_research(con, date, items):
    n = 0
    for it in items:
        row = {"research_date": date, **{k: j(it.get(k)) if k in ("emotional_triggers", "retention_techniques") else it.get(k) for k in RESEARCH_COLS}}
        row["raw_json"] = j(it.get("raw"))
        upsert(con, "research_items", row, "platform,url,research_date")
        n += 1
    con.commit()
    return n


def add_concepts(con, date, concepts):
    for c in concepts:
        upsert(con, "concepts", {
            "date": date, "slug": c["slug"], "category": c.get("category"), "label": c.get("label"),
            "logline": c.get("logline"), "hook": c.get("hook"), "inspired_by": j(c.get("inspired_by")),
            "scores_json": j(c.get("scores")), "viral_score": c.get("viral_score"),
            "weaknesses": j(c.get("weaknesses")), "selected": int(bool(c.get("selected"))),
        }, "date,slug")
    con.commit()


def record_video(con, date, file, spec, entry):
    scenes = [s["scene"] for s in spec.get("sentences", [])]
    anim = {
        "scenes": len(scenes),
        "bubbles": sum(1 for s in scenes if s.get("bubble")),
        "camera": sorted({s.get("camera") for s in scenes if s.get("camera")}),
        "bgs": sorted({s.get("bg") for s in scenes if s.get("bg")}),
        "reaction_cuts": sum(1 for s in scenes if any(c[0].startswith("dez_") for c in s.get("chars", []))),
    }
    text = " ".join(s["text"] for s in spec.get("sentences", []))
    vid = upsert(con, "videos", {
        "date": date, "file": file, "concept_slug": spec.get("concept"), "title": spec.get("title"),
        "label": spec.get("label"), "category": spec.get("category"),
        "hook": spec["sentences"][0]["text"] if spec.get("sentences") else None,
        "structure": spec.get("structure"), "voice": entry.get("voice"), "seconds": entry.get("seconds"),
        "word_count": len(text.split()), "viral_score": spec.get("viral_score"),
        "animation_json": j(anim), "experiment": j(spec.get("experiment")), "spec_json": j(spec),
        "release_url": entry.get("url"), "status": entry.get("status"),
    }, "date,file")
    vid = con.execute("SELECT id FROM videos WHERE date=? AND file=?", (date, file)).fetchone()["id"]
    for p in entry.get("posts", []):
        if p.get("ok") and p.get("post_id"):
            upsert(con, "posts", {"video_id": vid, "platform": p.get("service") or p.get("channel"), "channel": p.get("channel"),
                                  "buffer_post_id": p["post_id"], "due_at": p.get("dueAt") or entry.get("scheduled_for"),
                                  "status": p.get("status")}, "buffer_post_id")
    con.commit()
    return vid


METRIC_COLS = ["platform", "hours_live", "views", "likes", "comments", "shares", "saves", "follows",
               "avg_watch_seconds", "retention_pct", "completion_pct", "source"]


def add_metrics(con, collected_at, rows):
    for r in rows:
        row = {"buffer_post_id": r["buffer_post_id"], "collected_at": collected_at, **{k: r.get(k) for k in METRIC_COLS}}
        row["raw_json"] = j(r.get("raw"))
        upsert(con, "metrics", row, "buffer_post_id,collected_at")
    con.commit()


def summary(con):
    out = {}
    for t in ["research_items", "concepts", "videos", "posts", "metrics", "experiments", "lessons"]:
        out[t] = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "summary"
    con = connect()
    if cmd == "add-research":
        d = json.loads(Path(sys.argv[2]).read_text())
        print(add_research(con, d["date"], d["items"]), "research items")
    elif cmd == "add-concepts":
        d = json.loads(Path(sys.argv[2]).read_text())
        add_concepts(con, d["date"], d["concepts"])
        print(len(d["concepts"]), "concepts")
    elif cmd == "start-experiment":
        # python pipeline/db.py start-experiment <name> <variable> <control> <variant>
        name, var, ctl, vnt = sys.argv[2:6]
        upsert(con, "experiments", {"name": name, "variable": var, "control": ctl, "variant": vnt,
                                    "started": __import__("datetime").date.today().isoformat(), "status": "running"}, "name")
        con.commit()
        print("experiment", name, "started")
    elif cmd == "experiments":
        for r in con.execute("SELECT * FROM experiments ORDER BY id"):
            print(dict(r))
    elif cmd == "add-metrics":
        d = json.loads(Path(sys.argv[2]).read_text())
        add_metrics(con, d["collected_at"], d["rows"])
        print(len(d["rows"]), "metric rows")
    print(json.dumps(summary(con)))
