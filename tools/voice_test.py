"""Voice comparison: same lines through Kokoro (current) and Chatterbox (MIT, emotion control).
Writes build/voicetest/*.wav + timings.json. Run by .github/workflows/voicetest.yml."""
import json, time, traceback
from pathlib import Path
import numpy as np
import soundfile as sf

OUT = Path("build/voicetest"); OUT.mkdir(parents=True, exist_ok=True)
LINES = [
    "In this town, every lie puts a red flag over your head.",
    "I learned that the hard way... on the worst day of my life.",
    "Because the second I told my girlfriend I was at the gym... a flag popped up. A big one.",
    "And then I saw her flag. Bro. Hers was bigger.",
]
TEXT = " ".join(LINES)
timings = {}

def save(name, audio, sr, t0):
    sf.write(OUT / f"{name}.wav", np.asarray(audio, dtype=np.float32).reshape(-1), sr)
    timings[name] = {"seconds_to_make": round(time.time() - t0, 1), "audio_seconds": round(len(np.asarray(audio).reshape(-1)) / sr, 1)}
    print(name, timings[name], flush=True)

# A/B: Kokoro, current fast setting vs slower storyteller setting
try:
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="a")
    for name, voice, speed in [("A_kokoro_current_puck_fast", "am_puck", 1.12), ("B_kokoro_storyteller_michael_slow", "am_michael", 0.92)]:
        t0 = time.time()
        parts = []
        for line in LINES:
            for r in pipe(line, voice=voice, speed=speed):
                parts.append(r.audio.numpy()); parts.append(np.zeros(int(24000 * (0.45 if speed < 1 else 0.18)), np.float32))
        save(name, np.concatenate(parts), 24000, t0)
except Exception:
    traceback.print_exc()

# C/D: Chatterbox (original model): built-in default voice, two emotion settings
try:
    import torch
    from chatterbox.tts import ChatterboxTTS
    m = ChatterboxTTS.from_pretrained(device="cpu")
    for name, ex, cfg in [("C_chatterbox_natural", 0.5, 0.5), ("D_chatterbox_dramatic", 0.85, 0.3)]:
        t0 = time.time()
        parts = []
        for line in LINES:
            wav = m.generate(line, exaggeration=ex, cfg_weight=cfg)
            parts.append(wav.squeeze().cpu().numpy()); parts.append(np.zeros(int(m.sr * 0.3), np.float32))
        save(name, np.concatenate(parts), m.sr, t0)
except Exception:
    traceback.print_exc()

# E: Chatterbox Turbo with vocal reactions, if this version ships it
try:
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    m = ChatterboxTurboTTS.from_pretrained(device="cpu")
    t0 = time.time()
    tagged = ["In this town, every lie puts a red flag over your head.", "I learned that the hard way. [sigh] On the worst day of my life.",
              "Because the second I told my girlfriend I was at the gym, a flag popped up. A big one.", "And then I saw her flag. [laugh] Bro. Hers was bigger."]
    parts = []
    for line in tagged:
        wav = m.generate(line)
        parts.append(wav.squeeze().cpu().numpy()); parts.append(np.zeros(int(m.sr * 0.3), np.float32))
    save("E_chatterbox_turbo_reactions", np.concatenate(parts), m.sr, t0)
except Exception:
    traceback.print_exc()

(OUT / "timings.json").write_text(json.dumps(timings, indent=1))
