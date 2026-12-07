"""Round 2: more voices with emotion. Chatterbox copies the *character* of each reference clip
(the references are made with Kokoro's synthetic voices, so no real person is copied) and adds
emotion control. Output: voicetest2/*.mp3 + timings.json."""
import json, subprocess, time, traceback
from pathlib import Path
import numpy as np
import soundfile as sf

OUT = Path("build/voicetest2"); OUT.mkdir(parents=True, exist_ok=True)
REF = OUT / "refs"; REF.mkdir(exist_ok=True)
LINES = [
    "Okay... this is the craziest thing that ever happened at my school.",
    "Everybody was staring at him. Nobody said a word.",
    "And then he just... floated. Like, actually floated!",
    "Bro. I'm not even kidding.",
]
TAGGED = [
    "Okay... [sigh] this is the craziest thing that ever happened at my school.",
    "Everybody was staring at him. Nobody said a word.",
    "And then he just... [gasp] floated. Like, actually floated!",
    "[laugh] Bro. I'm not even kidding.",
]
timings = {}

def save(name, parts, sr, t0):
    a = np.concatenate(parts)
    sf.write(OUT / f"{name}.wav", a, sr)
    timings[name] = {"seconds_to_make": round(time.time() - t0, 1), "audio_seconds": round(len(a) / sr, 1)}
    print(name, timings[name], flush=True)

# 1) synthetic reference clips from Kokoro voices (character only; emotion comes from Chatterbox)
from kokoro import KPipeline
refs = {}
REF_TEXT = "So this one time, my friend told me the wildest story, and honestly, I still think about it every single day."
for v in ["am_michael", "am_fenrir", "am_puck", "bm_george", "af_heart", "af_bella"]:
    try:
        pipe = KPipeline(lang_code=v[0])
        a = np.concatenate([r.audio.numpy() for r in pipe(REF_TEXT, voice=v, speed=1.0)])
        p = REF / f"{v}.wav"; sf.write(p, a, 24000); refs[v] = str(p)
    except Exception:
        traceback.print_exc()

# 2) Chatterbox original: each voice, expressive setting
try:
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu")
    plan = [("01_deep_storyteller_male", "am_fenrir", .7, .35), ("02_warm_male", "am_michael", .7, .35),
            ("03_young_hype_male", "am_puck", .9, .3), ("04_british_male", "bm_george", .65, .4),
            ("05_warm_female", "af_heart", .7, .35), ("06_hype_female", "af_bella", .9, .3),
            ("07_default_max_drama", None, 1.0, .25)]
    for name, ref, ex, cfg in plan:
        try:
            t0 = time.time(); parts = []
            for line in LINES:
                kw = dict(exaggeration=ex, cfg_weight=cfg)
                if ref and ref in refs: kw["audio_prompt_path"] = refs[ref]
                wav = m.generate(line, **kw)
                parts += [wav.squeeze().cpu().numpy(), np.zeros(int(m.sr * .35), np.float32)]
            save(name, parts, m.sr, t0)
        except Exception:
            traceback.print_exc()
except Exception:
    traceback.print_exc()

# 3) Chatterbox Turbo: sighs, gasps, laughs
try:
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    m = ChatterboxTurboTTS.from_pretrained(device="cpu")
    for name, ref in [("08_reactions_deep_male", "am_fenrir"), ("09_reactions_female", "af_heart"), ("10_reactions_young_male", "am_puck")]:
        try:
            t0 = time.time(); parts = []
            for line in TAGGED:
                kw = {"audio_prompt_path": refs[ref]} if ref in refs else {}
                wav = m.generate(line, **kw)
                parts += [wav.squeeze().cpu().numpy(), np.zeros(int(m.sr * .35), np.float32)]
            save(name, parts, m.sr, t0)
        except Exception:
            traceback.print_exc()
except Exception:
    traceback.print_exc()

(OUT / "timings.json").write_text(json.dumps(timings, indent=1))
