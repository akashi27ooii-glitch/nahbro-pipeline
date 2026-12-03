"""Hosting + scheduling.

1. Upload finished MP4s as assets of a GitHub Release in this (public) repo,
   which gives Buffer a permanent public link to download them from.
2. Create one Buffer post per video per channel through Buffer's GraphQL API.
"""
import json
import os
import time
from pathlib import Path

import requests

GH_API = "https://api.github.com"
BUFFER_API = "https://api.buffer.com"


# ---------------------------------------------------------------- GitHub release
def _gh_headers():
    return {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"}


def get_or_create_release(repo, tag, name):
    r = requests.get(f"{GH_API}/repos/{repo}/releases/tags/{tag}", headers=_gh_headers(), timeout=30)
    if r.status_code == 200:
        return r.json()
    r = requests.post(f"{GH_API}/repos/{repo}/releases", headers=_gh_headers(), timeout=30,
                      json={"tag_name": tag, "name": name, "body": "Rendered videos for this day.", "make_latest": "false"})
    r.raise_for_status()
    return r.json()


def upload_asset(release, path):
    path = Path(path)
    for a in release.get("assets", []):
        if a["name"] == path.name:
            return a["browser_download_url"]
    url = release["upload_url"].split("{")[0] + f"?name={path.name}"
    ctype = "video/mp4" if path.suffix == ".mp4" else "image/jpeg"
    with open(path, "rb") as f:
        r = requests.post(url, headers={**_gh_headers(), "Content-Type": ctype}, data=f, timeout=600)
    r.raise_for_status()
    return r.json()["browser_download_url"]


# ---------------------------------------------------------------- Buffer
CREATE_POST = """
mutation CreatePost($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { id status dueAt } }
    ... on MutationError { message }
  }
}
"""


def _buffer(query, variables):
    r = requests.post(BUFFER_API, timeout=60,
                      headers={"Authorization": f"Bearer {os.environ['BUFFER_API_KEY']}", "Content-Type": "application/json"},
                      json={"query": query, "variables": variables})
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(f"Buffer HTTP {r.status_code}: {r.text[:300]}")
    return data


def schedule_post(channel, video_url, cover_url, text, due_utc_iso, youtube_title=None, draft=False):
    """channel: dict from config.json (id, service, scheduling)."""
    meta = {}
    if channel["service"] == "youtube":
        meta["youtube"] = {"type": "short", "title": youtube_title[:100], "categoryId": "24",
                           "privacy": "public", "madeForKids": False, "isAiGenerated": True}
    elif channel["service"] == "instagram":
        meta["instagram"] = {"type": "reel", "shouldShareToFeed": True}
    elif channel["service"] == "facebook":
        meta["facebook"] = {"type": "reel"}
    base = {
        "channelId": channel["id"],
        "text": text,
        "schedulingType": channel.get("scheduling", "automatic"),
        "mode": "customScheduled",
        "dueAt": due_utc_iso,
        "metadata": meta,
    }
    if draft:
        base["saveToDraft"] = True
    # Buffer's docs show two shapes for video assets; try the current one first.
    shapes = [
        [{"video": {"url": video_url}}],
        {"videos": [{"url": video_url, "thumbnailUrl": cover_url}]},
    ]
    last_err = None
    for assets in shapes:
        data = _buffer(CREATE_POST, {"input": {**base, "assets": assets}})
        if data.get("errors"):
            last_err = json.dumps(data["errors"])[:500]
            continue
        res = data["data"]["createPost"]
        if res["__typename"] == "PostActionSuccess":
            return {"ok": True, "post_id": res["post"]["id"], "status": res["post"]["status"], "dueAt": res["post"].get("dueAt")}
        return {"ok": False, "error": res.get("message") or res["__typename"]}
    return {"ok": False, "error": last_err}
