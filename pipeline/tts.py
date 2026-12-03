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


def voice_sentences(sentences, voice="am_michael", speed=1.2, pause=0.18, out_wav=None):
    """Return (audio float32, sentence_spans [(t0,t1)], words [(word, t0, t1, sentence_idx)])."""
    pipe = _pipe(voice[0])
    audio, spans, words = [], [], []
    voice_sentences.native_timing = True
    t = 0.15  # tiny lead-in
    audio.append(np.zeros(int(SR * t), np.float32))
    for si, text in enumerate(sentences):
        s_start = t
        for res in pipe(text, voice=voice, speed=speed):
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
                words.append((txt, t + float(st), t + float(en), si))
                got_ts = True
            if not got_ts:
                voice_sentences.native_timing = False
                # no timestamps from this Kokoro build: spread words by length
                ws = res.graphemes.split() if hasattr(res, "graphemes") else text.split()
                dur = len(a) / SR
                weights = np.array([len(w) + 1 for w in ws], float)
                edges = t + np.concatenate([[0], np.cumsum(weights)]) / weights.sum() * dur
                words.extend((w, float(e0), float(e1), si) for w, e0, e1 in zip(ws, edges[:-1], edges[1:]))
            audio.append(a)
            t += len(a) / SR
        spans.append((s_start, t))
        audio.append(np.zeros(int(SR * pause), np.float32))
        t += pause
    full = np.concatenate(audio)
    if out_wav:
        import soundfile as sf
        sf.write(out_wav, full, SR)
    return full, spans, words
