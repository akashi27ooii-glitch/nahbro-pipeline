"""Viral Score: a PREDICTION (0-100) for a story concept before we make it.

The writer rates each concept 0-10 on ten dimensions (rubric below). This module checks
the ratings, combines them with weights from data/score_weights.json, and picks the
best three, one per slot. The weights start equal-ish and are only changed by the weekly
review once there is enough measured performance to justify it (see weekly.py).
A score is never a measurement, and the files say so.

Usage:
  python pipeline/score.py content/queue/<date>/concepts.json   # scores, ranks, marks 'selected'
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WEIGHTS = REPO / "data" / "score_weights.json"

RUBRIC = {
    "hook": "Would the first line alone stop a scroll? 10 = outrageous/curious statement that starts mid-action.",
    "emotion": "Strength of the feeling it triggers (outrage, cringe, awe, laughter, sympathy).",
    "curiosity": "Is there an open question the viewer needs answered, held until late?",
    "relatability": "Has the viewer lived, feared or seen this situation?",
    "originality": "Fresh angle vs the last 30 days of ours and what's saturated in research.",
    "retention": "New information/turn every few seconds; no dead middle.",
    "shareability": "Would someone send it to a friend or partner ('this is you')?",
    "comments": "Does it make people pick a side, confess, or correct it?",
    "visual": "Can our cast/props show it with movement, reactions, punchlines?",
    "audience": "Fit with our audience and what our own data says is working.",
}
DEFAULT_WEIGHTS = {"hook": 1.4, "emotion": 1.1, "curiosity": 1.2, "relatability": 1.0, "originality": 0.8,
                   "retention": 1.2, "shareability": 1.0, "comments": 1.0, "visual": 0.7, "audience": 0.6}
SLOTS = {"v1_morning": {"TRUE STORY", "FACTS"},
         "v2_afternoon": {"FICTION", "INTERNET STORY", "DRAMATIZED"},
         "v3_evening": {"FACTS", "TRUE STORY", "FICTION", "INTERNET STORY", "DRAMATIZED"}}


def weights():
    if WEIGHTS.exists():
        return json.loads(WEIGHTS.read_text())["weights"]
    return DEFAULT_WEIGHTS


def viral_score(scores, w=None):
    w = w or weights()
    missing = [k for k in RUBRIC if k not in scores]
    if missing:
        raise ValueError(f"missing dimensions: {missing}")
    bad = [k for k in RUBRIC if not (0 <= float(scores[k]) <= 10)]
    if bad:
        raise ValueError(f"scores must be 0-10: {bad}")
    total = sum(w[k] * float(scores[k]) for k in RUBRIC)
    return round(100 * total / (10 * sum(w[k] for k in RUBRIC)), 1)


def weaknesses(scores):
    return [f"{k} {scores[k]}/10: {RUBRIC[k]}" for k in RUBRIC if float(scores[k]) <= 5]


def select(concepts):
    """Best concept per slot, label allowed in that slot, no category used twice."""
    ranked = sorted(concepts, key=lambda c: c["viral_score"], reverse=True)
    picked, used_slugs, used_cats = {}, set(), set()
    for slot, labels in SLOTS.items():
        for c in ranked:
            if c["slug"] in used_slugs or c.get("label") not in labels:
                continue
            if c.get("category") in used_cats and any(x.get("category") not in used_cats for x in ranked if x["slug"] not in used_slugs and x.get("label") in labels):
                continue
            picked[slot] = c
            used_slugs.add(c["slug"])
            used_cats.add(c.get("category"))
            break
    return picked


def main(path):
    path = Path(path)
    d = json.loads(path.read_text())
    w = weights()
    for c in d["concepts"]:
        c["viral_score"] = viral_score(c["scores"], w)
        c["weaknesses"] = weaknesses(c["scores"])
        c["score_type"] = "prediction"
        c["selected"] = False
        c.pop("slot", None)
    for slot, c in select(d["concepts"]).items():
        c["selected"] = True
        c["slot"] = slot
    d["weights_used"] = w
    path.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    for c in sorted(d["concepts"], key=lambda c: -c["viral_score"]):
        print(f"{c['viral_score']:5.1f}  {'*' + c['slot'] if c['selected'] else '':14}  [{c.get('label')}] {c['slug']}: {c.get('logline', '')[:70]}")
    if len([c for c in d["concepts"] if c["selected"]]) < 3:
        print("WARNING: fewer than 3 slots filled; add concepts with suitable labels")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
