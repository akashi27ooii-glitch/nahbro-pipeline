# Script format (what the daily writer produces)

Each day gets a folder `content/queue/YYYY-MM-DD/` with:

- `concepts.json`: 6-8 scored candidate ideas (see Viral Score below). `pipeline/score.py` ranks them and marks the 3 selected.
- `v1_morning.json`, `v2_afternoon.json`, `v3_evening.json`: the 3 selected scripts.

Pushing that folder to `main` starts the build automatically.

## concepts.json

```json
{"date": "2026-12-04", "concepts": [
  {"slug": "wrong-groupchat", "label": "FICTION", "category": "relationship drama",
   "logline": "One sentence of the story.", "hook": "The first spoken line.",
   "inspired_by": ["research url or pattern name: what we borrowed (structure only, never the script)"],
   "scores": {"hook": 8, "emotion": 7, "curiosity": 9, "relatability": 8, "originality": 6,
              "retention": 7, "shareability": 8, "comments": 9, "visual": 7, "audience": 7},
   "why": "Short reasoning for the scores."}
]}
```

Scores are **predictions** (0-10 per dimension, rubric in `pipeline/score.py`). Run
`python pipeline/score.py content/queue/<date>/concepts.json`. It adds `viral_score` (0-100), `weaknesses` and `selected`.

## One video

```json
{
  "concept": "wrong-groupchat",
  "viral_score": 78.4,
  "label": "TRUE STORY | INTERNET STORY | DRAMATIZED | FICTION | FACTS",
  "label_color": [46, 160, 90],
  "category": "relationship drama | crazy relationship story | funny confession | unbelievable true story | internet drama | funny situation | crazy facts | unexpected twist | controversial everyday situation | who's right",
  "structure": "e.g. cold open -> rewind -> escalation -> twist | countdown, worst last | confession that gets worse | argument that escalates | choose-a-side debate",
  "hook_style": "statement | question | mid-action | confession | number",
  "length_arm": "standard | short (length experiment, see config.json active_experiment)",
  "slot": "morning", "post_time": "12:00",
  "title": "YouTube title, under 70 characters, no lies",
  "caption": "One or two lines. Say (Fictional story) when it is.",
  "hashtags": "#storytime #plottwist ...",
  "sources": ["full URLs, 2+ for TRUE STORY and FACTS"],
  "highlight": ["WORDS", "TO", "COLOUR", "ORANGE"],
  "voice": "leave empty (voices come from the cast, see Voice acting)",
  "roles": {"marcus": "bully"},
  "sentences": [{"text": "One spoken sentence.", "speaker": "narrator", "emotion": "excited", "scene": {}}]
}
```

Label colours: TRUE STORY `[46,160,90]`, FACTS `[242,140,40]`, FICTION `[155,138,196]`,
INTERNET STORY `[70,130,220]`, DRAMATIZED `[200,90,140]`.

## Voice acting (every sentence)

Each sentence is performed by one voice. `speaker` says who: `narrator` (the main storyteller, also Dez) or a cast member on screen: `kayla`, `marcus`, `tash`. `emotion` says how, one of:
`normal`, `excited`, `angry`, `scared`, `sad`, `sarcastic`, `shocked`, `whispering`, `laughing`, `dramatic`, `smug`, `panicking`, `confused`, `disgusted`.

| Role | Voice | Used for |
|---|---|---|
| `main` | young guy, medium-high, fast, high energy | narrator and Dez |
| `best_friend` | medium-low, relaxed, teasing | Marcus by default |
| `female` | medium-high, expressive, confident | Kayla |
| `female_2` | brighter, higher | Tash |
| `bully` | low-medium, slower, cocky, intimidating | whoever the antagonist is: set `"roles": {"marcus": "bully"}` |

- Write it like a conversation, not a reading: the narrator sets up, the characters say their own lines (`speaker` = that character, who should be on stage in that scene; they get the talking animation). Aim for 30-50% character lines in stories with characters.
- Change the emotion often. Never three sentences in a row with the same emotion; put a quiet beat (`whispering`, `dramatic`, `sarcastic`) before the loudest line (`shocked`, `angry`, `panicking`).
- Character lines are short (2-10 words), spoken the way people talk: "Nah. Absolutely not.", "Wait, WHAT?", "Bro, I can hear you."
- Put laughter in the words when someone laughs ("HAHA, you hired a NOOB?") with `laughing`.
- Optional `pause_after` (seconds) on a sentence holds a beat before a punchline (0.4-0.7). Otherwise timing is automatic.
- The voices are original (free Kokoro voices with our own pitch/energy settings). Never write lines meant to imitate a real person or creator.

## Scene (one per sentence)

| key | what it does |
|---|---|
| `bg` | 3D set: `studio` (brand hangout set, the default), `room`, `dining`, `restaurant`, `street`, `street_night`, `office`, `school`, `space`, `desert` |
| `chars` | list of `[asset, x (0-1), scale]`. Assets: `dez_neutral`, `dez_shocked`, `dez_smug`; `kayla_main`, `kayla_shocked`, `kayla_angry`, `kayla_smug`; `marcus_boyfriend`, `marcus_shocked`, `marcus_angry`, `marcus_smug`; `tash_bestie`, `tash_shocked`, `tash_angry`, `tash_smug`. Scale 1.0 = two people, 1.15 = one, 1.5-1.6 = Dez full body. |
| `swap` | visual punchline: `{"index": 0, "to": "kayla_shocked", "at": 0.5}` changes that character's face partway through the sentence |
| `motion` | `slide_in` (enter from the sides), `jump` (shock hop), `shiver` (cold/nervous) |
| `camera` | `punch` (fast zoom + hit), `push` (slow zoom), `shake` (impact), `whip` (fast slide transition) |
| `shot` | optional framing override: `wide`, `medium`, `close`, `two` (over one character's shoulder onto the focus), `low` (hero/drama angle), `high`. Leave it out and the director picks a different angle each sentence. |
| `bubble` | `{"who": 0, "text": "short line of dialogue"}` speech bubble over character 0/1 |
| `phone` | `{"from": "Tash", "text": "message text"}` message card (stories using it are FICTION/INTERNET STORY) |
| `emoji` | `[[emoji, x, y, size px]]` props, 2-3 max, sizes 160-460 |
| `dez` | corner reaction: `neutral`, `shocked`, `smug`, or null when Dez is on stage |
| `big` | 1-4 word headline above the stage, about a third of scenes |
| `flags` | red-flag counter (relationship stories) |
| `stamp` | last scene only: 2-5 word verdict |

Something should change visually every sentence: new location, camera move, expression swap, bubble, prop or cut to Dez.
No emoji inside `bubble`/`phone` text.

### 3D look (current renderer, `config.json` "renderer": "3d")

Videos render as a blocky 3D world (think the animated storytime reels Steven picked as reference): full sets with depth and light, characters who act, and a camera that changes angle every sentence. To use it well:

- **Pick a real place for each beat** with `bg`, and change it when the story moves (2-4 locations per video: room -> street_night -> restaurant). Never leave a whole video on the default set.
- **Characters act from their expression**: `_shocked` throws hands up, `_angry` leans in with hands on hips, `_smug` crosses arms, a character with a `bubble` talks and gestures. Use `swap` for the reaction beat in most stories (it adds a hop, a camera jolt and a record-scratch).
- **Movement**: `slide_in` makes a character walk into frame (entrances), `jump` for shock, `shiver` for cold or nerves.
- **Camera**: `punch` slams into a close-up (twists, "Bro, what?"), `push` slowly creeps in (tension), `shake` hits on impact. The last sentence automatically gets a riser and a bass hit.
- Keep emoji props to 0-2 per scene: the set itself should tell you where we are.
- Props must not cover faces (since Dec 7 the 3D renderer also moves a prop off any face automatically: sideways, then above, and in tight close-ups it shrinks into the upper corner; still place them well): in the 3D renderer an emoji at x 0.5, y 0.25-0.35 lands on the head of a centred character (seen on all three Dec 6 previews). With one character on stage, put props at x 0.2 or 0.8 (or y 0.12-0.15 above the head); with two, put them between or beside them.
- Dez in `chars` (`dez_*`) appears as a 3D raccoon on stage; the corner `dez` reaction stays for scenes without him.

## Writing rules

1. **First 1-2 seconds**: start with the most interesting part (mid-action, outrageous claim, confession). No intro, no "so today".
2. **Seconds 2-8**: set up the situation and the open question.
3. **Middle**: a new turn, detail or joke every sentence. No filler, no repeating.
4. **End**: payoff, reveal or twist; for debate stories, a genuine "who's wrong?" Endings that flow back into the opening line help loops. No "like and subscribe".
5. 30-60 seconds (about 80-150 words); quality over a fixed length. Write numbers as spoken.
6. Dez talks like a friend: "Bro, what?", "Nah, that's crazy", "This girl really said...". Natural, not forced.
7. **Profanity**: allowed where natural. Strong swears (f-word, s-word, b-word...) are auto-bleeped and masked in captions; never in the title or first line (ad suitability). Mild words (damn, hell) are fine. No slurs, ever; no mocking looks, race, disability or sexuality.
8. TRUE STORY: cast characters may stand in for real people as illustration, but a `bubble` or `phone` card on a real person may only show a verified quote (or close paraphrase marked by the narration), never invented lines. Real people are never shown doing something the sources don't support.
9. TRUE STORY and FACTS: every claim verified with 2+ independent reliable sources, full URLs in `sources`. Unsure = cut it.
10. Relationship drama is FICTION or INTERNET STORY (retold premise, details changed). No real identifiable private person. No minors in relationship stories.
11. Never copy another creator's script, wording, characters or voice. Borrow structures and techniques only, and record what was borrowed in `inspired_by`.
12. **Storytelling that works for the big storytime channels** (structure only, never their scripts):
    - Hook in the first line with stakes or a contradiction: "I paid two Robux for a bodyguard and he got launched into space." Second-person hooks ("Imagine you wake up on a plane and...") are a proven alternative; use them in some stories.
    - Let the characters talk. At least 3 scenes per story carry a short `bubble` line (2-8 words) from a character, written the way people actually talk, with interruptions and slang. The narrator sets up the scene and the characters land the jokes.
    - Raise the stakes on screen: a running counter (`flags`, or a `big` headline that escalates: "$500" -> "$1,000" -> "EVERYTHING") so viewers track the escalation.
    - Comedy timing: end the line before a punchline with "..." (the voice holds a beat there), then a short punchline sentence of 1-4 words with a `swap` or `punch`.
    - Vary the energy: a quiet or deadpan beat before the loudest moment. Never three loud sentences in a row.
    - Double payoff: the twist, then one more turn in the last 3 seconds. The last line should make the first line hit differently on a rewatch (loops).
    - Every video ends on something worth commenting: a choice, a verdict or a "what would you do?" Never "like and subscribe".


## 3D upgrade (Dec 6)

- New locations: `sky` (a world above the clouds, floating islands, a tower), `school_ext` (outside "TOWN HIGH" with a crowd). Streets, school, restaurant and office now have background crowds automatically.
- New characters (3D): `kai` (white spiky hair, black hoodie), `mia` (purple hair with bangs), `jay` (red tee, cap), `gramps` (older man, glasses). Use them like the others: `kai_neutral`, `mia_shocked`, `jay_angry`, `gramps_smug`. Don't make every video about Dez: give stories their own main character and use Dez as the narrator/reactor.
- The first sentence in each new location gets an automatic establishing crane shot, so start a new place with a sentence of at least ~1.5 s.
- Captions are big single words (config `caption_words: 1`).
- High-concept "world rules" hooks work well with this look ("In this town, every lie...", "When you fall asleep here, you wake up in the clouds"). Write our own; never reuse another creator's premise or lines.

## 3D upgrade (Dec 21): `dining`

- New location `dining`: a family dining room on a winter evening: dinner table with a turkey and candles behind the actors, a decorated tree with twinkling bulbs on the left, string lights and a snowy window. Use it for family dinners, meeting her parents, holiday confessions (our best category) instead of `room` or `restaurant`. The 2D fallback draws it as `room`.

## Learned so far

From the weekly review (`logs/weekly/`). Small samples: groups of 3-8 videos, one week of data. Treat as direction, not law.

- 2026-12-07: FICTION with on-screen characters beat TRUE STORY (+0.46 over 6 videos vs -0.26 over 3). Next week: keep the 12:00 true slot, but tell true stories with a cast stand-in, escalation and a comment question; the 20:30 slot goes to FICTION/INTERNET STORY unless a true story clearly scores higher.
- 2026-12-07: 35-50 s videos beat 50 s+ (+0.58 vs -0.21, 5 videos each). Aim for about 110-140 words (we run about 2.7 spoken words per second).
- 2026-12-07: Videos with speech bubbles beat those without (+0.38 over 8 vs -0.95 over 3; the no-bubble ones were also our first-day videos, so this is partly confounded). Keep 3+ bubble lines per story.
- Experiment running from 2026-12-07: hook_style statement vs question. Alternate the two across each day's videos (flip the order daily); keep everything else as usual until both arms have 6+ videos.
- 2026-12-14: FICTION beat TRUE STORY again (+0.41 over 20 vs -0.32 over 10). Caveat: every true story ran at 12:00 (that slot averages -0.33 vs +0.50 at 17:00), so label and post time are confounded. Keep one true story a day as the experimental slot; tell it as a who's-right debate with a cast stand-in and a money/number counter.
- 2026-12-14: Relationship drama is the best category with enough data (+0.52 over 9). Keep it in the 17:00 slot daily; 20:30 goes to another FICTION category (twist, funny situation, who's right).
- 2026-12-14: 35-50 s beat 50 s+ for the second week (+0.42 over 15 vs -0.11 over 16). Hard cap 140 words; cut a sentence before adding one.
- 2026-12-14: The Viral Score barely predicted results (Spearman 0.32 over 29). Relatability, comments and audience fit tracked real performance; our retention and hook guesses did not, so weights were rebalanced automatically. Score relatability and comment-pull honestly; don't inflate retention for true stories.
- Hook experiment concluded 2026-12-21: statement +0.25 (21 videos) vs question +0.12 (20), gap 0.19 SD. No meaningful difference: pick whichever hook fits the story.
- Since Dec 14 (3D renderer): a number in `big` ticks up from the previous scene's number (or from 0) in half a second, then lands with a small hit. Write escalating counters as numbers ("40 HRS" -> "900 HRS" -> "2,000 HRS", "$700,000"); years (1800-2100) stay put.
- 2026-12-21: FICTION beat TRUE STORY for the third week (+0.31 over 34 vs -0.41 over 16; still all true stories at 12:00, so slot is confounded). Keep exactly one true story a day; it stays the experimental slot.
- 2026-12-21: Funny confession is our best category (+0.72 over 3, including our #1 video, the fake-French confession at +1.68), then unexpected twist (+0.36 over 6) and relationship drama (+0.30 over 16). Next week: 17:00 relationship drama; 20:30 alternates funny confession and unexpected twist (lying to her family / a secret that snowballs works best).
- 2026-12-21: Speech bubbles again (+0.13 over 48 vs -0.59 over 5). Every story with characters keeps 3+ bubble lines.
- 2026-12-21: Viral Score vs reality dropped to Spearman 0.22 over 50 videos. Treat it as a tie-breaker between concepts, not a forecast; the weekly review keeps re-weighting it.
- Length experiment from 2026-12-21: each script sets `length_arm` "standard" (110-140 words) or "short" (70-90 words, ~25-35 s); alternate across the day's videos and flip the order daily. A short version keeps the hook, one escalation, the twist and the comment question; it cuts setup and the middle beats, not the payoff.
