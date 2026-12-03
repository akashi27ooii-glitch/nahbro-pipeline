"""Daily viral research: collects MEASURED signals from sources we're allowed to use.

Sources
  youtube   YouTube Data API v3 (free key, secret YT_API_KEY). Recent Shorts in our niches,
            with views, likes, comments, channel size and the channel's own typical views,
            so we can spot small creators beating their normal ("outliers").
  reddit    Public JSON of story/trend subreddits (no key). Top posts of the day with
            score and comment counts: which premises people are reacting to.
  tiktok / instagram / facebook / x
            No free official discovery API, and scraping would break their terms, so
            these are logged as unavailable. The daily writer covers them with web
            search (articles, trend round-ups), clearly marked as secondhand.

Nothing here watches videos. Items carry evidence_level so later steps never claim more
than was actually seen. One source failing never stops the run.

Usage: python pipeline/research.py [YYYY-MM-DD]
Writes data/research/<date>.json and adds the items to the database.
"""
import datetime as dt
import json
import os
import statistics
import sys
import time
from pathlib import Path

import re
import requests


def safe_err(e):
    """Error text without secrets: drop query strings, keep the API's own reason."""
    msg = str(e)
    resp = getattr(e, "response", None)
    if resp is not None:
        try:
            msg = f"HTTP {resp.status_code}: " + resp.json()["error"]["message"]
        except Exception:
            msg = f"HTTP {resp.status_code}"
    msg = re.sub(r"\?[^\s'\"]*", "", msg)            # strip URL query strings
    return re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "[key]", msg)[:300]

sys.path.insert(0, str(Path(__file__).parent))
import db  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
UA = "nahbro-research/1.0 (personal research script; contact via GitHub repo)"

YT_QUERIES = {
    "relationship drama": ["cheating story shorts", "red flag boyfriend story", "girlfriend texted wrong person story"],
    "reddit story": ["AITA story shorts", "reddit stories animated", "entitled story revenge shorts"],
    "true story": ["crazy true story shorts", "unbelievable true story animated"],
    "facts": ["crazy facts you didn't know shorts", "mind blowing history facts shorts"],
    "funny situation": ["funny storytime animated shorts", "confession storytime animated"],
}
REDDIT_SUBS = {
    "relationship drama": ["relationship_advice", "BestofRedditorUpdates", "TrueOffMyChest"],
    "reddit story": ["AmItheAsshole", "AITAH", "pettyrevenge", "MaliciousCompliance", "tifu"],
    "true story": ["nottheonion", "UpliftingNews"],
    "facts": ["todayilearned"],
}


def youtube(key, since_hours=72):
    base = "https://www.googleapis.com/youtube/v3"
    after = (dt.datetime.utcnow() - dt.timedelta(hours=since_hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    found = {}
    for cat, qs in YT_QUERIES.items():
        for q in qs:
            r = requests.get(f"{base}/search", timeout=30, params={
                "key": key, "part": "id", "type": "video", "q": q, "videoDuration": "short",
                "publishedAfter": after, "order": "viewCount", "maxResults": 15, "relevanceLanguage": "en"})
            r.raise_for_status()
            for it in r.json().get("items", []):
                found.setdefault(it["id"]["videoId"], cat)
    if not found:
        return []
    ids = list(found)
    vids = []
    for i in range(0, len(ids), 50):
        r = requests.get(f"{base}/videos", timeout=30, params={"key": key, "part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50])})
        r.raise_for_status()
        vids += r.json().get("items", [])
    ch_ids = sorted({v["snippet"]["channelId"] for v in vids})
    channels = {}
    for i in range(0, len(ch_ids), 50):
        r = requests.get(f"{base}/channels", timeout=30, params={"key": key, "part": "statistics,contentDetails", "id": ",".join(ch_ids[i:i + 50])})
        r.raise_for_status()
        for c in r.json().get("items", []):
            channels[c["id"]] = c
    # each channel's typical recent views (median of its last 15 uploads)
    medians = {}
    for cid, c in channels.items():
        try:
            pl = c["contentDetails"]["relatedPlaylists"]["uploads"]
            r = requests.get(f"{base}/playlistItems", timeout=30, params={"key": key, "part": "contentDetails", "playlistId": pl, "maxResults": 15})
            r.raise_for_status()
            vid_ids = [x["contentDetails"]["videoId"] for x in r.json().get("items", [])]
            if vid_ids:
                r = requests.get(f"{base}/videos", timeout=30, params={"key": key, "part": "statistics", "id": ",".join(vid_ids)})
                r.raise_for_status()
                vs = [int(x["statistics"].get("viewCount", 0)) for x in r.json().get("items", [])]
                if vs:
                    medians[cid] = statistics.median(vs)
        except requests.RequestException:
            continue
    now = dt.datetime.now(dt.timezone.utc)
    items = []
    for v in vids:
        s, st = v["snippet"], v.get("statistics", {})
        views = int(st.get("viewCount", 0))
        likes = int(st.get("likeCount", 0)) if "likeCount" in st else None
        comments = int(st.get("commentCount", 0)) if "commentCount" in st else None
        pub = dt.datetime.fromisoformat(s["publishedAt"].replace("Z", "+00:00"))
        hours = max(1.0, (now - pub).total_seconds() / 3600)
        cid = s["channelId"]
        subs = channels.get(cid, {}).get("statistics", {}).get("subscriberCount")
        med = medians.get(cid)
        items.append({
            "platform": "youtube", "url": f"https://www.youtube.com/shorts/{v['id']}", "creator": s["channelTitle"],
            "title": s["title"], "published_at": s["publishedAt"], "views": views, "likes": likes, "comments": comments,
            "creator_followers": int(subs) if subs else None, "creator_median_views": med,
            "outlier_ratio": round(views / med, 2) if med else None, "views_per_hour": round(views / hours, 1),
            "engagement_rate": round(((likes or 0) + (comments or 0)) / views, 4) if views else None,
            "category": found[v["id"]], "evidence_level": "metadata only",
            "raw": {"description": s.get("description", "")[:600], "tags": s.get("tags", [])[:15], "duration": v["contentDetails"].get("duration")},
        })
    return items


def reddit_token():
    """Official Reddit API (free 'script' app). Needed because Reddit blocks anonymous requests from cloud servers."""
    cid, sec = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and sec):
        return None
    r = requests.post("https://www.reddit.com/api/v1/access_token", auth=(cid, sec), data={"grant_type": "client_credentials"},
                      headers={"User-Agent": UA}, timeout=20)
    r.raise_for_status()
    return r.json()["access_token"]


def reddit():
    items, errors = [], []
    now = time.time()
    token = reddit_token()
    hosts = [("https://oauth.reddit.com", {"Authorization": f"bearer {token}"})] if token else []
    hosts += [("https://www.reddit.com", {}), ("https://old.reddit.com", {})]
    for cat, subs in REDDIT_SUBS.items():
        for sub in subs:
            data = None
            for host, extra in hosts:
                try:
                    r = requests.get(f"{host}/r/{sub}/top.json" if "oauth" not in host else f"{host}/r/{sub}/top", params={"t": "day", "limit": 10},
                                     headers={"User-Agent": UA, **extra}, timeout=20)
                    if r.status_code == 200:
                        data = r.json()
                        break
                    last = f"HTTP {r.status_code}"
                except requests.RequestException as e:
                    last = type(e).__name__
            if not data:
                errors.append(f"r/{sub}: {last}")
                continue
            for c in data.get("data", {}).get("children", []):
                p = c["data"]
                if p.get("over_18") or p.get("stickied"):
                    continue
                hours = max(1.0, (now - p.get("created_utc", now)) / 3600)
                items.append({
                    "platform": "reddit", "url": "https://www.reddit.com" + p["permalink"], "creator": f"r/{sub}",
                    "title": p.get("title"), "published_at": dt.datetime.utcfromtimestamp(p.get("created_utc", now)).isoformat() + "Z",
                    "views": None, "likes": p.get("score"), "comments": p.get("num_comments"),
                    "views_per_hour": None, "engagement_rate": None, "category": cat,
                    "evidence_level": "text read" if p.get("selftext") else "metadata only",
                    "raw": {"score_per_hour": round(p.get("score", 0) / hours, 1), "upvote_ratio": p.get("upvote_ratio"),
                            "comments_per_score": round(p.get("num_comments", 0) / max(1, p.get("score", 1)), 3),
                            "selftext_excerpt": (p.get("selftext") or "")[:1200]},
                })
            time.sleep(1.2)  # be polite
    return items, errors


def main():
    tz = dt.timezone(dt.timedelta(hours=-5))
    date = sys.argv[1] if len(sys.argv) > 1 else dt.datetime.now(tz).date().isoformat()
    out = {"date": date, "collected_at": dt.datetime.utcnow().isoformat() + "Z", "sources": {}, "items": []}

    key = os.environ.get("YT_API_KEY")
    if key:
        try:
            yt = youtube(key)
            out["items"] += yt
            out["sources"]["youtube"] = f"ok: {len(yt)} recent Shorts with stats"
        except Exception as e:
            out["sources"]["youtube"] = f"failed: {type(e).__name__}: {safe_err(e)}"
    else:
        out["sources"]["youtube"] = "skipped: no YT_API_KEY secret (free key, see docs/ENGINE.md)"

    try:
        rd, errs = reddit()
        out["items"] += rd
        out["sources"]["reddit"] = f"ok: {len(rd)} posts" + (f"; unreachable: {', '.join(errs)}" if errs else "")
        if not rd:
            hint = "" if os.environ.get("REDDIT_CLIENT_ID") else " (Reddit blocks anonymous cloud requests; add REDDIT_CLIENT_ID/SECRET, see docs/ENGINE.md)"
            out["sources"]["reddit"] = "failed: " + "; ".join(errs[:3]) + hint
    except Exception as e:
        out["sources"]["reddit"] = f"failed: {type(e).__name__}"

    for p in ("tiktok", "instagram", "facebook", "x"):
        out["sources"][p] = "unavailable: no free official discovery API; covered by the writer's web search (secondhand)"

    # rank: measured signals only. An outlier counts more when it also has real reach:
    # log(outlier ratio) x log(views), so 300x on 700 views doesn't beat 25x on 69,000.
    import math

    def rank(it):
        if it["platform"] == "youtube":
            views = it.get("views") or 0
            if views < 2000:
                return 0.0
            ratio = min(it.get("outlier_ratio") or 1, 200)
            return math.log10(ratio + 1) * math.log10(views) + math.log10((it.get("views_per_hour") or 0) + 1) * 0.5
        return math.log10(it["raw"]["score_per_hour"] + 1) + math.log10((it.get("comments") or 0) + 1) * 0.5
    out["items"].sort(key=rank, reverse=True)
    for i, it in enumerate(out["items"]):
        it["rank"] = i + 1

    path = REPO / "data" / "research" / f"{date}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    con = db.connect()
    db.add_research(con, date, out["items"])
    print(json.dumps(out["sources"], indent=1))
    print(len(out["items"]), "items ->", path.relative_to(REPO))
    return 0


if __name__ == "__main__":
    sys.exit(main())
