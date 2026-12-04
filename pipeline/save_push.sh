#!/usr/bin/env bash
# Commit and push workflow output without losing it to a data/nahbro.db merge conflict.
# The database is binary, so when the research job and the daily build both change it,
# a plain `git pull --rebase` stops and nothing gets pushed (happened 2026-12-04).
#
# usage: pipeline/save_push.sh <keep> "<commit message>" <paths...>
#   keep = mine     on a conflict keep this job's version of the db (daily build: videos/posts rows)
#   keep = upstream on a conflict keep the version already on main (research job)
# Either way, the recent research JSON files are re-imported afterwards (idempotent upsert),
# so research rows are never lost; video/post rows live in the db the daily build keeps.
set -u
keep="$1"; msg="$2"; shift 2
git config user.name "nahbro-bot"
git config user.email "nahbro-bot@users.noreply.github.com"
git add "$@" || true
git commit -q -m "$msg" || echo "nothing to commit"
# In a rebase, "theirs" is the commit being replayed (this job), "ours" is main.
strategy=$([ "$keep" = mine ] && echo theirs || echo ours)
for attempt in 1 2 3 4; do
  if ! git pull --rebase -q -X "$strategy"; then
    git rebase --abort 2>/dev/null || true
    echo "rebase failed (attempt $attempt)"; sleep 5; continue
  fi
  for f in $(ls data/research/*.json 2>/dev/null | tail -2); do
    python pipeline/db.py add-research "$f" >/dev/null || true
  done
  git add data/nahbro.db && git commit -q -m "Re-import research into db [skip ci]" || true
  if git push -q; then echo "pushed"; exit 0; fi
  echo "push rejected (attempt $attempt)"; sleep 5
done
echo "::error::could not push results after 4 attempts"
exit 1
