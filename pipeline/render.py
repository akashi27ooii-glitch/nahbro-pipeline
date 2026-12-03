"""Nah Bro Files renderer: narration + scene spec -> 1080x1920 MP4.
Free tools only: Pillow for frames, numpy for sound effects, FFmpeg to encode.
Called by run_daily.py; see SPEC.md for the scene format.
"""
import json
import math
import re
import subprocess
import sys
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
REPO = Path(__file__).resolve().parent.parent
CAST = REPO / "assets" / "cast"
FONTS = REPO / "assets" / "fonts"
TMP = REPO / "build" / "tmp"
TMP.mkdir(parents=True, exist_ok=True)

ANTON = str(FONTS / "Anton-Regular.ttf")
INTER_B = str(FONTS / "Inter-Black.otf")
EMOJI = str(FONTS / "NotoColorEmoji.ttf")

NAVY = (27, 36, 64)
ORANGE = (242, 140, 40)
YELLOW = (255, 214, 10)
RED = (230, 57, 70)
WHITE = (255, 255, 255)
OFFWHITE = (245, 239, 230)

# ------------------------------------------------------------------ assets
@lru_cache(None)
def svg_png(name, height):
    path = CAST / f"{name}.svg"
    png = TMP / f"{name}_{height}.png"
    if not png.exists():
        subprocess.run(["rsvg-convert", "-h", str(height), str(path), "-o", str(png)], check=True)
    return Image.open(png).convert("RGBA")


@lru_cache(None)
def emoji_img(ch, size):
    font = ImageFont.truetype(EMOJI, 109)
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((80, 80), ch, font=font, embedded_color=True, anchor="mm")
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    s = size / max(im.size)
    im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
    # soft drop shadow
    sh = Image.new("RGBA", (im.width + 40, im.height + 40), (0, 0, 0, 0))
    a = im.split()[3].point(lambda v: v * 0.35)
    blk = Image.new("RGBA", im.size, (0, 0, 0, 255))
    blk.putalpha(a)
    sh.paste(blk, (26, 30), blk)
    sh = sh.filter(ImageFilter.GaussianBlur(8))
    sh.alpha_composite(im, (20, 20))
    return sh


@lru_cache(None)
def font(path, size):
    return ImageFont.truetype(path, size)


@lru_cache(None)
def text_img(text, size, fill, stroke=10, path=ANTON, max_w=980):
    f = font(path, size)
    while f.getlength(text) > max_w and size > 40:
        size -= 6
        f = font(path, size)
    l, t, r, b = f.getbbox(text, stroke_width=stroke)
    im = Image.new("RGBA", (r - l + 20, b - t + 20), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10 - l, 10 - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(10, 10, 20))
    return im


@lru_cache(None)
def caption_img(words, hl_flags, active):
    """One caption line. Keywords orange, the word being spoken yellow."""
    size = 112
    f = font(ANTON, size)
    total = sum(f.getlength(w + " ") for w in words)
    while total > 960 and size > 60:
        size -= 6
        f = font(ANTON, size)
        total = sum(f.getlength(w + " ") for w in words)
    stroke = 11
    hgt = int(size * 1.45)
    im = Image.new("RGBA", (int(total) + 40, hgt), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = 20
    for i, (w, hl) in enumerate(zip(words, hl_flags)):
        col = YELLOW if i == active else (ORANGE if hl else WHITE)
        d.text((x, hgt // 2), w, font=f, fill=col, stroke_width=stroke, stroke_fill=(10, 10, 20), anchor="lm")
        x += f.getlength(w + " ")
    return im


@lru_cache(None)
def pill(text, bg, size=44):
    f = font(INTER_B, size)
    tw = f.getlength(text)
    im = Image.new("RGBA", (int(tw) + 60, size + 34), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=(size + 34) // 2, fill=bg + (255,))
    d.text((30, im.height // 2), text, font=f, fill=WHITE, anchor="lm")
    return im


@lru_cache(None)
def dez_bubble(expr):
    d = 330
    im = Image.new("RGBA", (d + 20, d + 20), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.ellipse((10, 10, d + 10, d + 10), fill=OFFWHITE + (255,), outline=ORANGE + (255,), width=10)
    face = svg_png(f"dez_{expr}", 400)
    # crop head + hood area
    face = face.crop((0, 40, face.width, 40 + int(face.width * 1.0)))
    face = face.resize((d - 30, d - 30), Image.LANCZOS)
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).ellipse((15, 15, d + 5, d + 5), fill=255)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    layer.paste(face, (25, 30), face)
    im.paste(layer, (0, 0), Image.composite(layer, Image.new("RGBA", im.size), mask).split()[3])
    dr.ellipse((10, 10, d + 10, d + 10), outline=ORANGE + (255,), width=10)
    return im


@lru_cache(None)
def stamp_img(text):
    f = font(ANTON, 84)
    lines = wrap_words(text, f, 640)
    lh = 96
    w = 760
    h = lh * len(lines) + 120
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 6, w - 6, h - 6), radius=26, outline=RED + (255,), width=14, fill=(255, 255, 255, 235))
    d.rounded_rectangle((28, 28, w - 28, h - 28), radius=16, outline=RED + (255,), width=5)
    for i, ln in enumerate(lines):
        d.text((w // 2, 60 + lh * i + lh // 2), ln, font=f, fill=RED, anchor="mm")
    return im.rotate(8, resample=Image.BICUBIC, expand=True)


def wrap_words(text, f, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if f.getlength(t) > max_w and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    lines.append(cur)
    return lines


@lru_cache(None)
def background(seed):
    """Navy gradient with a soft coloured glow; varies a bit per scene."""
    tints = [(60, 80, 160), (120, 60, 140), (40, 120, 140), (150, 80, 50), (70, 70, 150)]
    tint = tints[seed % len(tints)]
    y = np.linspace(0, 1, H)[:, None]
    x = np.linspace(0, 1, W)[None, :]
    base = np.array(NAVY, float)
    glow = np.exp(-(((x - 0.5) ** 2) / 0.18 + ((y - 0.42) ** 2) / 0.06))
    img = base[None, None, :] * (1 - 0.35 * y[..., None]) + np.array(tint, float)[None, None, :] * glow[..., None] * 0.55
    # subtle diagonal stripes
    stripes = ((np.add.outer(np.arange(H), np.arange(W)) // 60) % 2) * 6
    img = img + stripes[..., None]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


# ------------------------------------------------------------------ helpers
def ease_out_back(t):
    t = min(max(t, 0), 1)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def paste_center(canvas, im, cx, cy, scale=1.0, alpha=1.0):
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    if alpha < 1.0:
        im = im.copy()
        im.putalpha(im.split()[3].point(lambda v: int(v * alpha)))
    canvas.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def paste_bottom(canvas, im, cx, by, scale=1.0):
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    canvas.alpha_composite(im, (int(cx - im.width / 2), int(by - im.height)))


def caption_chunks(words, hl):
    """Group words into 1-3 word captions, never across sentences, break after punctuation.
    Returns (words, flags, word_starts, t0, t1)."""
    hl = {h.upper() for h in hl}
    chunks, cur = [], []
    for i, (w, t0, t1, si) in enumerate(words):
        cur.append((w, t0, t1, si))
        nxt = words[i + 1] if i + 1 < len(words) else None
        end = (
            len(cur) >= 3
            or re.search(r"[.!?,:]$", w)
            or nxt is None
            or nxt[3] != si
            or (len(cur) == 2 and len(w) + len(cur[0][0]) > 14)
        )
        if end:
            ws = tuple(clean(x[0]) for x in cur)
            raw = [re.sub(r"[^\w]", "", x[0]) for x in cur]
            flags = tuple(r.upper() in hl or (r.isupper() and len(r) > 1) or r.isdigit() for r in raw)
            chunks.append((ws, flags, tuple(x[1] for x in cur), cur[0][1], cur[-1][2]))
            cur = []
    out = []
    for i, c in enumerate(chunks):
        end = chunks[i + 1][3] if i + 1 < len(chunks) else c[4] + 1.0
        start = 0.0 if i == 0 else c[3]  # first caption is on screen from frame one (hook)
        out.append((c[0], c[1], c[2], start, max(end, c[4])))
    return out


def clean(w):
    w = w.replace("...", "…")
    w = w.strip(":")
    if w.endswith(".") and not w.endswith("…"):
        w = w[:-1]
    if w.endswith(","):
        w = w[:-1]
    return w.upper()


# ------------------------------------------------------------------ sound
def sfx_track(n_samples, sr, events):
    out = np.zeros(n_samples, np.float32)
    rng = np.random.default_rng(7)
    for kind, t in events:
        i = int(t * sr)
        if kind == "pop":
            d = int(0.09 * sr)
            tt = np.arange(d) / sr
            f = 900 * np.exp(-tt * 25) + 250
            s = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-tt * 40) * 0.35
        elif kind == "whoosh":
            d = int(0.35 * sr)
            tt = np.arange(d) / sr
            noise = rng.standard_normal(d)
            # crude band sweep: moving average of shrinking length
            env = np.sin(np.pi * tt / tt[-1]) ** 2
            s = np.convolve(noise, np.ones(12) / 12, mode="same") * env * 0.22
        elif kind == "ding":
            d = int(0.6 * sr)
            tt = np.arange(d) / sr
            s = (np.sin(2 * np.pi * 1320 * tt) + 0.5 * np.sin(2 * np.pi * 1980 * tt)) * np.exp(-tt * 7) * 0.22
        elif kind == "thud":
            d = int(0.4 * sr)
            tt = np.arange(d) / sr
            s = np.sin(2 * np.pi * (90 * np.exp(-tt * 6) + 40) * tt) * np.exp(-tt * 9) * 0.6
            s += rng.standard_normal(d) * np.exp(-tt * 30) * 0.15
        elif kind == "riser":
            d = int(0.5 * sr)
            tt = np.arange(d) / sr
            s = np.sin(2 * np.pi * (300 + 900 * tt / tt[-1]) * tt) * (tt / tt[-1]) * 0.12
        else:
            continue
        j = min(n_samples, i + len(s))
        if i < n_samples:
            out[i:j] += s[: j - i].astype(np.float32)
    return out


def music_bed(n, sr):
    """Quiet original two-chord loop so the video isn't dry. Generated here, no licence needed."""
    t = np.arange(n) / sr
    bpm = 96
    beat = 60 / bpm
    chords = [(220.0, 277.18, 329.63), (196.0, 246.94, 293.66)]  # A, G
    out = np.zeros(n, np.float32)
    bar = beat * 4
    for k, ch in enumerate(chords * int(t[-1] / bar + 2)):
        s0 = k * bar
        if s0 > t[-1]:
            break
        i0, i1 = int(s0 * sr), min(n, int((s0 + bar) * sr))
        tt = t[i0:i1] - s0
        env = np.minimum(1, tt / 0.3) * np.exp(-tt * 0.6)
        for f in ch:
            out[i0:i1] += (np.sin(2 * np.pi * f * tt) * 0.5 + np.sin(2 * np.pi * f * 2 * tt) * 0.12) * env * 0.018
    # soft kick on each beat
    for b in np.arange(0, t[-1], beat):
        i0 = int(b * sr)
        d = min(n - i0, int(0.18 * sr))
        tt = np.arange(d) / sr
        out[i0:i0 + d] += np.sin(2 * np.pi * (55 + 60 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 18) * 0.07
    return out


# ------------------------------------------------------------------ main
def render(spec, voice_audio, sr, spans, words, out_path):
    """spec: one video's JSON (see SPEC.md). spans: per-sentence (t0, t1). words: (w, t0, t1, sentence)."""
    scenes = [s["scene"] for s in spec["sentences"]]
    assert len(scenes) == len(spans)
    caps = caption_chunks(words, spec.get("highlight", []))
    audio_dur = len(voice_audio) / sr
    tail = 0.7  # short tail so the end flows back into the start (loop)
    total = audio_dur + tail
    n_frames = int(total * FPS)
    sstart = [0.0] + [spans[i][0] - 0.05 for i in range(1, len(spans))]
    label_color = tuple(spec.get("label_color", ORANGE))

    events = [("thud", 0.0)]
    for i, sc in enumerate(scenes):
        if i:
            events.append(("pop", sstart[i]))
        if sc.get("big"):
            events.append(("whoosh", max(0, sstart[i] - 0.05)))
        if i and sc.get("flags", 0) > scenes[i - 1].get("flags", 0):
            events.append(("ding", sstart[i] + 0.1))
        if sc.get("stamp"):
            events.append(("thud", sstart[i] + 0.9))

    vid_tmp = TMP / (Path(out_path).stem + "_video.mp4")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(vid_tmp)],
        stdin=subprocess.PIPE,
    )
    label = pill(spec["label"], label_color, 40)
    brand = text_img("NAH BRO FILES", 54, ORANGE, stroke=6)

    for fi in range(n_frames):
        t = fi / FPS
        si = max(i for i in range(len(scenes)) if sstart[i] <= t)
        sc = scenes[si]
        lt = t - sstart[si]
        enter = ease_out_back(lt / 0.28)
        canvas = background(si).copy()

        stage_floor = 1335
        for ci, (name, xf, sc_k) in enumerate(sc.get("chars", [])):
            im = svg_png(name, min(int(820 * sc_k), 800))
            bob = math.sin(t * 3.2 + ci * 1.7) * 10
            paste_bottom(canvas, im, W * xf, stage_floor + bob + (1 - enter) * 120, 0.75 + 0.25 * enter)

        for ei, (ch, xf, yf, size) in enumerate(sc.get("emoji", [])):
            e = ease_out_back((lt - ei * 0.08) / 0.3)
            if e <= 0:
                continue
            paste_center(canvas, emoji_img(ch, size), W * xf, 480 + yf * 820 + math.sin(t * 2.6 + ei) * 12, max(0.05, e))

        if sc.get("big"):
            e = ease_out_back(lt / 0.25)
            if e > 0:
                paste_center(canvas, text_img(sc["big"], 150, ORANGE, stroke=12), W / 2, 440, max(0.05, e), alpha=min(1, lt / 0.1))

        if sc.get("stamp") and lt > 0.9:
            e = min(1, (lt - 0.9) / 0.18)
            paste_center(canvas, stamp_img(sc["stamp"]), W / 2, 880, 2.2 - 1.2 * e, alpha=e)

        canvas.alpha_composite(brand, (40, 70))
        canvas.alpha_composite(label, (W - label.width - 40, 80))
        if "flags" in sc:
            canvas.alpha_composite(emoji_img("\U0001F6A9", 90), (W - 250, 170))
            pulse = 1 + 0.4 * max(0, 1 - lt / 0.35) if si and sc["flags"] > scenes[si - 1].get("flags", 0) else 1.0
            paste_center(canvas, text_img(f"x{sc['flags']}", 90, RED, stroke=8), W - 85, 222, pulse)

        if sc.get("dez"):
            e = ease_out_back((lt - 0.1) / 0.3)
            if e > 0:
                paste_center(canvas, dez_bubble(sc["dez"]), W - 200, 1700 + math.sin(t * 5) * 4, max(0.05, e))

        cur = [c for c in caps if c[3] <= t < c[4]]
        if cur:
            ws, flags, starts, c0, c1 = cur[-1]
            active = max(i for i, st in enumerate(starts) if st <= t) if any(st <= t for st in starts) else 0
            k = ease_out_back((t - c0) / 0.16)
            paste_center(canvas, caption_img(ws, flags, active), W / 2, 1460, 0.6 + 0.4 * k)

        # hook: punch-in zoom on the opening second (pattern interrupt)
        if t < 0.5:
            z = 1.12 - 0.12 * (t / 0.5)
            cw, ch_ = int(W / z), int(H / z)
            canvas = canvas.crop(((W - cw) // 2, (H - ch_) // 2, (W - cw) // 2 + cw, (H - ch_) // 2 + ch_)).resize((W, H), Image.BILINEAR)

        proc.stdin.write(canvas.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()

    n = int(total * sr)
    mix = np.zeros(n, np.float32)
    mix[: len(voice_audio)] += voice_audio
    mix += sfx_track(n, sr, events)
    fade = np.ones(n, np.float32)
    fl = int(0.6 * sr)
    fade[-fl:] = np.linspace(1, 0, fl)
    mix += music_bed(n, sr) * fade
    mix = np.clip(mix / max(1.0, np.abs(mix).max() / 0.95), -1, 1)
    wav_path = TMP / (Path(out_path).stem + "_mix.wav")
    with wave.open(str(wav_path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid_tmp), "-i", str(wav_path), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    # cover image for platforms that want one: a frame from the first second after the hook
    cover = Path(out_path).with_suffix(".jpg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.8", "-i", str(out_path), "-frames:v", "1", "-q:v", "3", str(cover)], check=True)
    return out_path, total
