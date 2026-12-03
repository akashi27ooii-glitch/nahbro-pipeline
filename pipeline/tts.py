"""Free narration with Kokoro (Apache-2.0 open weights), run on the GitHub runner.

Each sentence is voiced on its own and joined with a short pause, so scene cuts
land exactly on sentence boundaries. Kokoro also reports when each word starts
and ends, which drives the word-by-word captions.
"""
import numpy as np

SR = 24000
_pipes = {}


def _pipe(lang="a"):
    if lang not in _pipes:
        from kokoro import KPipeline
        _pipes[lang] = KPipeline(lang_code=lang)
    return _pipes[lang]


def dramatic_pause(sentences, si, base):
    """Storyteller timing: a beat after the hook, a held breath before the last line,
    a little air after questions and ellipses, and quick cuts everywhere else."""
    last = len(sentences) - 1
    text = sentences[si].strip()
    if si == last:
        return base
    if si == 0:
        return base + 0.22
    if si == last - 1:
        return base + 0.38
    if text.endswith("?") or text.endswith("...") or text.endswith("\u2026"):
        return base + 0.2
    if len(text.split()) <= 3:  # punchy fragments land fast
        return max(0.08, base - 0.06)
    return base


def voice_sentences(sentences, voice="am_michael", speed=1.2, pause=0.18, out_wav=None, dramatic=True, lines=None):
    """Return (audio float32, sentence_spans [(t0,t1)], words [(word, t0, t1, sentence_idx)]).

    lines (optional, one per sentence): {"voice", "speed", "pitch" (semitones), "gain", "fx"}
    gives every sentence its own character voice and emotion (see cast_lines)."""
    audio, spans, words = [], [], []
    voice_sentences.native_timing = True
    t = 0.15  # tiny lead-in
    audio.append(np.zeros(int(SR * t), np.float32))
    prev_gap = 0.0
    for si, text in enumerate(sentences):
        ln = lines[si] if lines else {}
        v = ln.get("voice") or voice
        sp = ln.get("speed") or speed
        pipe = _pipe(v[0])
        # a soft breath in the silence before longer lines, like a real narrator
        if lines and prev_gap >= 0.2 and len(text.split()) >= 7 and si:
            b = breath(min(0.2, prev_gap - 0.02))
            audio[-1][-len(b):] += b
        s_start = t
        seg, seg_t = [], t
        r = 2 ** (float(ln.get("pitch", 0.0)) / 12) if lines else 1.0  # pitch by resampling (see color)
        first_word = len(words)
        for res in pipe(text, voice=v, speed=float(min(1.8, max(0.6, sp / r)))):
            a = res.audio.detach().cpu().numpy().astype(np.float32) if hasattr(res.audio, "detach") else np.asarray(res.audio, np.float32)
            toks = getattr(res, "tokens", None) or []
            got_ts = False
            for tok in toks:
                st, en = getattr(tok, "start_ts", None), getattr(tok, "end_ts", None)
                txt = (getattr(tok, "text", "") or "").strip()
                if st is None or en is None or not txt:
                    continue
                if all(not c.isalnum() for c in txt):
                    # punctuation: glue onto previous word
                    if words and words[-1][3] == si:
                        w, a0, a1, s = words[-1]
                        words[-1] = (w + txt, a0, a1, s)
                    continue
                words.append((txt, seg_t + float(st), seg_t + float(en), si))
                got_ts = True
            if not got_ts:
                voice_sentences.native_timing = False
                # no timestamps from this Kokoro build: spread words by length
                ws = res.graphemes.split() if hasattr(res, "graphemes") else text.split()
                dur = len(a) / SR
                weights = np.array([len(w) + 1 for w in ws], float)
                edges = seg_t + np.concatenate([[0], np.cumsum(weights)]) / weights.sum() * dur
                words.extend((w, float(e0), float(e1), si) for w, e0, e1 in zip(ws, edges[:-1], edges[1:]))
            seg.append(a)
            seg_t += len(a) / SR
        a = np.concatenate(seg) if seg else np.zeros(1, np.float32)
        if lines:
            if abs(r - 1) > 0.005:
                a = resample(a, r)
                words[first_word:] = [(w, s_start + (a0 - s_start) / r, s_start + (a1 - s_start) / r, k) for w, a0, a1, k in words[first_word:]]
            a = color(a, 0.0, ln.get("gain", 1.0), ln.get("fx"))  # same length: word times stay valid
        audio.append(a)
        t = s_start + len(a) / SR
        spans.append((s_start, t))
        gap = dramatic_pause(sentences, si, pause) if dramatic else pause
        if lines and ln.get("pause_after") is not None:
            gap = ln["pause_after"]
        audio.append(np.zeros(int(SR * gap), np.float32))
        t += gap
        prev_gap = gap
    full = np.concatenate(audio)
    if out_wav:
        import soundfile as sf
        sf.write(out_wav, full, SR)
    return full, spans, words


# ------------------------------------------------------------------ voice acting
# The free engine (Kokoro) has no emotion or pitch controls, only voice + speed. So the
# acting is done here: speed per emotion goes to Kokoro, and pitch, energy (loudness),
# whisper, shake and grit are applied to each line afterwards without changing its length.

def _lowpass(x, k):
    return np.convolve(x, np.ones(k, np.float32) / k, mode="same").astype(np.float32)


def breath(dur):
    n = int(SR * dur)
    if n <= 0:
        return np.zeros(0, np.float32)
    rng = np.random.default_rng(n)
    noise = rng.standard_normal(n).astype(np.float32)
    noise = noise - _lowpass(noise, 6)          # airy, no rumble
    noise = _lowpass(noise, 3)
    env = np.sin(np.pi * np.arange(n) / n) ** 2
    return (noise * env * 0.018).astype(np.float32)


def resample(a, r):
    """Play the line r times faster: pitch goes up by r. Kokoro already generated it 1/r slower,
    so the final speed is what the emotion asked for. Cleaner than a phase-vocoder pitch shift."""
    n_out = max(1, int(round(len(a) / r)))
    try:
        from fractions import Fraction
        from scipy.signal import resample_poly
        f = Fraction(1 / r).limit_denominator(200)
        out = resample_poly(a, f.numerator, f.denominator).astype(np.float32)
    except Exception:
        out = np.interp(np.arange(n_out) * r, np.arange(len(a)), a).astype(np.float32)
    if len(out) < n_out:
        out = np.concatenate([out, np.zeros(n_out - len(out), np.float32)])
    return out[:n_out]


def color(a, pitch=0.0, gain=1.0, fx=None):
    a = a.astype(np.float32)
    if abs(pitch) >= 0.1:
        a = resample(a, 2 ** (pitch / 12))
    n = len(a)
    tt = np.arange(n) / SR
    if fx == "whisper":
        env = np.sqrt(_lowpass(a ** 2, 240))
        hiss = np.random.default_rng(1).standard_normal(n).astype(np.float32)
        hiss = hiss - _lowpass(hiss, 8)
        a = (a - _lowpass(a, 10)) * 0.5 + hiss * env * 0.35   # thin the voice, add air that follows the words
    elif fx == "shaky":
        a = a * (1 + 0.22 * np.sin(2 * np.pi * 7.5 * tt)).astype(np.float32)
    elif fx == "grit":
        m = float(np.max(np.abs(a))) or 1.0
        a = np.tanh(a / m * 2.2) / np.tanh(2.2) * m
    elif fx == "soft":
        a = _lowpass(a, 4)
    return (a * gain).astype(np.float32)


DEFAULT_PROFILES = {
    "main": {"voice": "am_puck", "pitch": 1.0, "speed": 1.12, "energy": 90},
    "best_friend": {"voice": "am_michael", "pitch": -1.0, "speed": 1.05, "energy": 85},
    "female": {"voice": "af_heart", "pitch": 0.5, "speed": 1.08, "energy": 85},
    "female_2": {"voice": "af_bella", "pitch": 1.5, "speed": 1.1, "energy": 85},
    "bully": {"voice": "am_fenrir", "pitch": -2.0, "speed": 0.95, "energy": 90},
}
DEFAULT_EMOTIONS = {
    "normal": {"speed": 1.0, "pitch": 0, "energy": 65},
    "excited": {"speed": 1.15, "pitch": 1.5, "energy": 95},
    "angry": {"speed": 1.08, "pitch": 0, "energy": 100, "fx": "grit"},
    "scared": {"speed": 1.12, "pitch": 1.0, "energy": 85, "fx": "shaky"},
    "sad": {"speed": 0.85, "pitch": -1.0, "energy": 35, "fx": "soft"},
    "sarcastic": {"speed": 0.95, "pitch": -0.5, "energy": 70},
    "shocked": {"speed": 1.2, "pitch": 2.5, "energy": 100},
    "whispering": {"speed": 0.9, "pitch": 0, "energy": 20, "fx": "whisper"},
    "laughing": {"speed": 1.15, "pitch": 2.0, "energy": 95},
    "dramatic": {"speed": 0.88, "pitch": -1.5, "energy": 75},
    "smug": {"speed": 0.95, "pitch": -0.5, "energy": 75},
    "panicking": {"speed": 1.25, "pitch": 1.5, "energy": 95, "fx": "shaky"},
    "confused": {"speed": 0.95, "pitch": 1.0, "energy": 60},
    "disgusted": {"speed": 0.95, "pitch": -1.0, "energy": 70},
}
DEFAULT_ROLES = {"narrator": "main", "dez": "main", "marcus": "best_friend", "kayla": "female", "tash": "female_2"}


def guess_emotion(text):
    t = text.strip()
    if t.endswith("!") and any(w.isupper() and len(w) > 2 for w in t.split()):
        return "shocked"
    if t.endswith("!"):
        return "excited"
    if t.endswith("...") or t.endswith("\u2026"):
        return "dramatic"
    return "normal"


def cast_lines(spec, cfg):
    """One acting direction per sentence: who speaks (their voice identity) and how (emotion)."""
    profiles = {**DEFAULT_PROFILES, **cfg.get("voice_profiles", {})}
    emotions = {**DEFAULT_EMOTIONS, **cfg.get("emotion_presets", {})}
    roles = {**DEFAULT_ROLES, **cfg.get("cast_roles", {}), **spec.get("roles", {})}
    out = []
    for s in spec["sentences"]:
        who = (s.get("speaker") or "narrator").split("_")[0]
        prof = profiles.get(roles.get(who, who), profiles["main"])
        emo = emotions.get((s.get("emotion") or guess_emotion(s["text"])).lower(), emotions["normal"])
        energy = emo["energy"] * prof.get("energy", 85) / 85
        out.append({
            "voice": prof["voice"],
            "speed": float(min(1.3, max(0.8, prof["speed"] * emo["speed"]))),
            "pitch": float(min(3.0, max(-3.0, prof.get("pitch", 0) + emo.get("pitch", 0)))),
            "gain": 0.5 + 0.6 * min(1.15, energy / 100),
            "fx": emo.get("fx"),
            "pause_after": s.get("pause_after"),
        })
    return out
