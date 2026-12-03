# Script format (what the daily writer produces)

Each day gets a folder `content/queue/YYYY-MM-DD/` with three files:
`v1_morning.json`, `v2_afternoon.json`, `v3_evening.json`.
Pushing that folder to `main` starts the build automatically.

## One video

```json
{
  "label": "TRUE STORY | INTERNET STORY | DRAMATIZED | FICTION | FACTS",
  "label_color": [46, 160, 90],
  "slot": "morning",
  "post_time": "12:00",
  "title": "YouTube title, under 70 characters, no clickbait lies",
  "caption": "One or two lines for the post. Say (Fictional story) when it is.",
  "hashtags": "#storytime #plottwist ...",
  "sources": ["two or more for TRUE STORY and FACTS"],
  "highlight": ["WORDS", "TO", "COLOUR", "ORANGE", "IN", "CAPTIONS"],
  "voice": "optional: am_michael | am_puck | am_fenrir (else rotates)",
  "sentences": [
    {"text": "One spoken sentence.", "scene": { ... }}
  ]
}
```

Label colours: TRUE STORY `[46,160,90]`, FACTS `[242,140,40]`, FICTION `[155,138,196]`,
INTERNET STORY `[70,130,220]`, DRAMATIZED `[200,90,140]`.

## Scene (one per sentence)

| key | what it does |
|---|---|
| `chars` | list of `[asset, x (0-1), scale]`. Assets: `dez_neutral`, `dez_shocked`, `dez_smug`, `kayla_main`, `marcus_boyfriend`, `tash_bestie`. Scale 1.0 = two people side by side, 1.15 = one person, 1.5-1.6 = Dez full body. |
| `emoji` | list of `[emoji, x (0-1), y (0-1), size px]` props. 2-3 max. Sizes 160-460. |
| `dez` | corner reaction bubble: `neutral`, `shocked`, `smug`, or null. Null when Dez is already on stage. |
| `big` | 1-4 word headline above the stage. Use on maybe a third of scenes. |
| `flags` | red-flag counter (relationship stories only). Increase it on the sentence that names the flag. |
| `stamp` | last scene only: verdict text, 2-5 words. |

## Writing rules

1. First sentence is the hook: a curiosity gap plus the payoff promise, no intro. ("Bro paid for two pizzas with something now worth millions.")
2. 25-50 seconds spoken (about 70-140 words). Sentences short. Write numbers the way they are said ("ten thousand", "eighteen-thirties").
3. The last line should flow back into the first line, so the loop feels seamless.
4. Narrator is Dez: talks like a friend, slang where natural (bro, nah, this dude, lowkey). No profanity, no slurs, no mocking looks, race, disability or sexuality.
5. TRUE STORY and FACTS: every claim checked against 2 independent sources, listed in `sources`. Unsure = cut it.
6. Relationship drama is FICTION or INTERNET STORY (retold, details changed). Never a real, identifiable private person. No minors in relationship stories. No fake screenshots.
7. Vary formats day to day; don't reuse the same hook wording twice in a week.
