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



# ------------------------------------------------------------------ locations
@lru_cache(None)
def location(kind, seed):
    """Simple flat-colour sets so scenes happen somewhere. kind=None -> brand gradient."""
    if not kind:
        return background(seed)
    if kind == "dining":  # 3D-only set; the 2D fallback uses the room
        kind = "room"
    im = background(seed).copy()
    d = ImageDraw.Draw(im)
    floor_y = 1335
    if kind == "room":
        d.rectangle((0, 0, W, floor_y), fill=(58, 70, 110))
        d.rectangle((0, floor_y, W, H), fill=(92, 64, 51))
        d.rectangle((90, 300, 430, 640), fill=(140, 190, 230), outline=NAVY, width=10)   # window
        d.line((260, 300, 260, 640), fill=NAVY, width=8); d.line((90, 470, 430, 470), fill=NAVY, width=8)
        d.rounded_rectangle((560, 1060, 1010, 1300), radius=40, fill=(200, 90, 70), outline=NAVY, width=8)  # couch
        d.rectangle((700, 360, 960, 560), fill=(30, 30, 40), outline=NAVY, width=10)  # tv
    elif kind == "restaurant":
        d.rectangle((0, 0, W, floor_y), fill=(110, 40, 50))
        for x in range(0, W, 120):
            d.rectangle((x, 0, x + 60, floor_y), fill=(125, 48, 58))
        d.rectangle((0, floor_y, W, H), fill=(70, 45, 35))
        for cx in (200, 540, 880):
            d.ellipse((cx - 40, 220, cx + 40, 300), fill=(255, 214, 120))  # lamps
            d.line((cx, 0, cx, 220), fill=(40, 20, 20), width=6)
        d.rounded_rectangle((160, 1180, 920, 1240), radius=20, fill=OFFWHITE, outline=NAVY, width=8)  # table
    elif kind == "street_night":
        d.rectangle((0, 0, W, floor_y), fill=(20, 26, 52))
        for i, (x, h_) in enumerate([(0, 700), (220, 900), (430, 640), (620, 980), (840, 760)]):
            d.rectangle((x, floor_y - h_, x + 200, floor_y), fill=(38, 46, 82), outline=NAVY, width=6)
            for wy in range(floor_y - h_ + 50, floor_y - 60, 110):
                for wx in (x + 40, x + 120):
                    d.rectangle((wx, wy, wx + 40, wy + 50), fill=(255, 214, 120) if (wx + wy + i) % 3 else (60, 70, 110))
        d.rectangle((0, floor_y, W, H), fill=(230, 236, 245))  # snow
        rng = np.random.default_rng(seed)
        for _ in range(90):
            x, y = rng.integers(0, W), rng.integers(0, floor_y)
            d.ellipse((x, y, x + 9, y + 9), fill=(255, 255, 255))
    elif kind == "office":
        d.rectangle((0, 0, W, floor_y), fill=(205, 214, 225))
        d.rectangle((0, floor_y, W, H), fill=(120, 130, 145))
        d.rectangle((120, 260, 960, 300), fill=(160, 170, 185))
        d.rounded_rectangle((640, 1100, 1040, 1180), radius=12, fill=(150, 110, 80), outline=NAVY, width=8)
    elif kind == "school":
        d.rectangle((0, 0, W, floor_y), fill=(240, 220, 170))
        d.rectangle((0, floor_y, W, H), fill=(150, 110, 80))
        d.rectangle((140, 260, 940, 700), fill=(40, 80, 60), outline=(120, 80, 50), width=18)  # chalkboard
    elif kind == "space":
        d.rectangle((0, 0, W, H), fill=(8, 10, 30))
        rng = np.random.default_rng(seed)
        for _ in range(160):
            x, y = rng.integers(0, W), rng.integers(0, H)
            r = rng.integers(1, 4)
            d.ellipse((x, y, x + r, y + r), fill=(255, 255, 255))
        d.ellipse((620, 180, 1000, 560), fill=(210, 210, 220), outline=(150, 150, 165), width=8)
    elif kind == "desert":
        d.rectangle((0, 0, W, floor_y), fill=(250, 190, 110))
        d.rectangle((0, floor_y, W, H), fill=(220, 160, 90))
        d.ellipse((760, 220, 960, 420), fill=(255, 240, 180))
    # darken edges a touch so characters and captions read
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle((0, 1380, W, H), fill=(0, 0, 0, 90))
    im.alpha_composite(shade)
    return im


@lru_cache(None)
def no_emoji(text):
    return "".join(ch for ch in text if ord(ch) < 0x2190 or ch in "…’‘“”—–").strip()


@lru_cache(None)
def bubble_img(text, tail="left"):
    """Comic speech bubble; tail points down-left or down-right."""
    text = no_emoji(text)
    f = font(INTER_B, 46)
    lines = wrap_words(text, f, 560)
    w = int(max(f.getlength(l) for l in lines)) + 70
    h = 62 * len(lines) + 50
    im = Image.new("RGBA", (w + 20, h + 70), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tx = 70 if tail == "left" else w - 70
    d.polygon([(tx - 30, h - 6), (tx + 30, h - 6), (tx - 50 if tail == "left" else tx + 50, h + 60)], fill=WHITE, outline=NAVY)
    d.rounded_rectangle((4, 4, w, h), radius=36, fill=WHITE, outline=NAVY, width=7)
    d.polygon([(tx - 26, h - 10), (tx + 26, h - 10), (tx - 44 if tail == "left" else tx + 44, h + 50)], fill=WHITE)
    for i, l in enumerate(lines):
        d.text((36, 30 + 62 * i), l, font=f, fill=NAVY)
    return im


@lru_cache(None)
def phone_img(sender, text):
    """A message notification card (illustration; stories using it are labelled)."""
    f1, f2 = font(INTER_B, 38), font(INTER_B, 48)
    text, sender = no_emoji(text), no_emoji(sender)
    lines = wrap_words(text, f2, 640)
    w, h = 760, 120 + 62 * len(lines) + 40
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=40, fill=(245, 245, 250, 245), outline=NAVY, width=6)
    d.ellipse((30, 30, 100, 100), fill=(155, 138, 196))
    d.text((65, 65), sender[:1].upper(), font=f1, fill=WHITE, anchor="mm")
    d.text((120, 46), sender, font=f1, fill=NAVY)
    d.text((w - 40, 46), "now", font=font(INTER_B, 30), fill=(120, 120, 140), anchor="ra")
    for i, l in enumerate(lines):
        d.text((40, 120 + 62 * i), l, font=f2, fill=(20, 20, 30))
    return im


# ------------------------------------------------------------------ bleeps
STRONG = {"fuck", "fucking", "fucked", "motherfucker", "shit", "bullshit", "bitch", "bitches", "asshole", "dick", "pussy", "cunt", "bastard"}


def bleep(audio, sr, words):
    """Beep over strong swears (audio) and mask them in captions. Mild words (damn, hell, ass) stay."""
    audio = audio.copy()
    out = []
    for w, t0, t1, si in words:
        core = re.sub(r"[^a-z]", "", w.lower())
        if core in STRONG:
            i0, i1 = int(t0 * sr), int(min(len(audio), t1 * sr))
            tt = np.arange(i1 - i0) / sr
            audio[i0:i1] = 0.35 * np.sin(2 * np.pi * 1000 * tt)
            w = w[0] + "*" * (len(core) - 1) + re.sub(r"[a-zA-Z]", "", w)[-1:] if re.search(r"[^a-zA-Z]$", w) else w[0] + "*" * (len(w) - 1)
        out.append((w, t0, t1, si))
    return audio, out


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


def caption_chunks(words, hl, max_words=3):
    """Group words into 1-3 word captions, never across sentences, break after punctuation.
    Returns (words, flags, word_starts, t0, t1)."""
    hl = {h.upper() for h in hl}
    chunks, cur = [], []
    for i, (w, t0, t1, si) in enumerate(words):
        cur.append((w, t0, t1, si))
        nxt = words[i + 1] if i + 1 < len(words) else None
        end = (
            len(cur) >= max_words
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
            s = np.sin(2 * np.pi * np.cumsum(300 + 900 * tt / tt[-1]) / sr) * (tt / tt[-1]) ** 2 * 0.16
            s += rng.standard_normal(d) * (tt / tt[-1]) ** 3 * 0.08
        elif kind == "boom":
            d = int(0.9 * sr)
            tt = np.arange(d) / sr
            s = np.sin(2 * np.pi * (38 + 70 * np.exp(-tt * 9)) * tt) * np.exp(-tt * 3.2) * 0.75
            s += rng.standard_normal(d) * np.exp(-tt * 25) * 0.12
        elif kind == "scratch":
            d = int(0.28 * sr)
            tt = np.arange(d) / sr
            f = 400 + 1400 * np.abs(np.sin(tt / tt[-1] * np.pi * 2))
            s = (np.sin(2 * np.pi * np.cumsum(f) / sr) * 0.5 + rng.standard_normal(d) * 0.5) * np.sin(np.pi * tt / tt[-1]) * 0.22
        elif kind == "boing":
            d = int(0.4 * sr)
            tt = np.arange(d) / sr
            f = 180 + 260 * np.sin(tt * 40) * np.exp(-tt * 6) + 200 * tt
            s = np.sin(2 * np.pi * np.cumsum(f) / sr) * np.exp(-tt * 7) * 0.3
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



MOODS = {
    "relationship drama": "tense", "crazy relationship story": "tense", "internet drama": "tense", "who's right": "tense",
    "controversial everyday situation": "tense", "unexpected twist": "tense",
    "funny confession": "funny", "funny situation": "funny",
    "crazy facts": "mystery", "unbelievable true story": "mystery",
}


def mood_for(spec):
    return spec.get("mood") or MOODS.get(spec.get("category", ""), "funny" if spec.get("label") == "FICTION" else "mystery")


def _note(f, d, sr, decay=6.0, wave="sine"):
    tt = np.arange(int(d * sr)) / sr
    if wave == "pluck":
        s = np.sign(np.sin(2 * np.pi * f * tt)) * 0.3 + np.sin(2 * np.pi * f * tt)
    elif wave == "saw":
        s = 2 * ((f * tt) % 1) - 1
    else:
        s = np.sin(2 * np.pi * f * tt) + 0.25 * np.sin(4 * np.pi * f * tt)
    return (s * np.exp(-tt * decay) * np.minimum(1, tt / 0.005)).astype(np.float32)


def music_bed_v2(n, sr, mood):
    """Original generated loops (no licence needed). tense = minor pulse + ticking hats,
    funny = bouncy plucks, mystery = slow minor arpeggio over a pad."""
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(3)
    T = n / sr
    def add(sig, t0, gain):
        i = int(t0 * sr)
        if i >= n:
            return
        j = min(n, i + len(sig))
        out[i:j] += sig[: j - i] * gain
    if mood == "tense":
        bpm = 100; b = 60 / bpm
        roots = [110.0, 110.0, 87.31, 98.0]  # A A F G (minor feel)
        for k, t0 in enumerate(np.arange(0, T, b / 2)):
            r = roots[int(t0 / (b * 4)) % 4]
            add(_note(r, b / 2, sr, 9, "saw"), t0, 0.05)
            hat = rng.standard_normal(int(0.03 * sr)).astype(np.float32) * np.exp(-np.arange(int(0.03 * sr)) / sr * 160)
            add(hat, t0 + b / 4, 0.035)
        for t0 in np.arange(0, T, b):
            add(_note(55, 0.25, sr, 16), t0, 0.32)
        for t0 in np.arange(0, T, b * 4):
            r = roots[int(t0 / (b * 4)) % 4]
            for f in (r * 2, r * 2 * 1.189, r * 3):
                add(_note(f, b * 4, sr, 0.5), t0, 0.022)
    elif mood == "funny":
        bpm = 118; b = 60 / bpm
        prog = [(261.63, 329.63, 392.0), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66)]
        pattern = [0, 2, 1, 2, 0, 2, 1, 2]
        for k, t0 in enumerate(np.arange(0, T, b / 2)):
            ch = prog[int(t0 / (b * 4)) % 4]
            add(_note(ch[pattern[k % 8]] * 2, 0.18, sr, 18, "pluck"), t0, 0.045)
        for k, t0 in enumerate(np.arange(0, T, b)):
            ch = prog[int(t0 / (b * 4)) % 4]
            add(_note(ch[0] / 2, b * 0.9, sr, 5), t0, 0.13 if k % 2 == 0 else 0.09)
            if k % 2 == 1:
                sn = rng.standard_normal(int(0.08 * sr)).astype(np.float32) * np.exp(-np.arange(int(0.08 * sr)) / sr * 45)
                add(sn, t0, 0.05)
            add(_note(50, 0.2, sr, 18), t0, 0.28 if k % 2 == 0 else 0)
    else:  # mystery
        bpm = 84; b = 60 / bpm
        chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (196.0, 246.94, 293.66), (164.81, 207.65, 246.94)]
        for k, t0 in enumerate(np.arange(0, T, b / 2)):
            ch = chords[int(t0 / (b * 4)) % 4]
            add(_note(ch[k % 3] * 2, 0.5, sr, 5), t0, 0.04)
        for t0 in np.arange(0, T, b * 4):
            ch = chords[int(t0 / (b * 4)) % 4]
            for f in ch:
                add(_note(f / 2, b * 4.2, sr, 0.35), t0, 0.03)
        for t0 in np.arange(0, T, b * 2):
            add(_note(45, 0.5, sr, 8), t0, 0.3)
    return out


def scene_events(scenes, sstart, total):
    events = [("thud", 0.0)]
    last = len(scenes) - 1
    for i, sc in enumerate(scenes):
        if i:
            events.append(("pop", sstart[i]))
        if sc.get("big"):
            events.append(("whoosh", max(0, sstart[i] - 0.05)))
        if i and sc.get("flags", 0) > scenes[i - 1].get("flags", 0):
            events.append(("ding", sstart[i] + 0.1))
        if sc.get("stamp"):
            events.append(("thud", sstart[i] + 0.9))
        if sc.get("camera") in ("punch", "shake"):
            events.append(("boom", sstart[i] + 0.02))
        if sc.get("camera") == "whip":
            events.append(("whoosh", sstart[i]))
        if sc.get("phone"):
            events.append(("ding", sstart[i] + 0.15))
        if sc.get("bubble"):
            events.append(("pop", sstart[i] + 0.15))
        if sc.get("swap"):
            nxt = sstart[i + 1] if i < last else total
            events.append(("scratch", sstart[i] + (nxt - sstart[i]) * sc["swap"].get("at", 0.5)))
        if sc.get("motion") == "jump":
            events.append(("boing", sstart[i]))
    if last > 0:
        events.append(("riser", max(0, sstart[last] - 0.5)))
        events.append(("boom", sstart[last]))
    return events


def finish(vid_tmp, voice_audio, sr, total, events, out_path, mood="funny"):
    """Mix voice + effects + music (ducked under the voice), mux with the video, write a cover."""
    n = int(total * sr)
    mix = np.zeros(n, np.float32)
    v = np.zeros(n, np.float32)
    v[: min(n, len(voice_audio))] = voice_audio[:n]
    mix += v
    mix += sfx_track(n, sr, events)
    bed = music_bed_v2(n, sr, mood)
    # duck: music dips while the narrator talks, swells in the gaps
    win = int(0.05 * sr)
    env = np.sqrt(np.convolve(v ** 2, np.ones(win) / win, mode="same"))
    duck = 1 - 0.55 * np.clip(env / 0.05, 0, 1)
    sm = int(0.12 * sr)
    duck = np.convolve(duck, np.ones(sm) / sm, mode="same")
    fade = np.ones(n, np.float32)
    fl = int(0.6 * sr)
    fade[-fl:] = np.linspace(1, 0, fl)
    mix += bed * duck * fade
    mix = np.clip(mix / max(1.0, np.abs(mix).max() / 0.95), -1, 1)
    wav_path = TMP / (Path(out_path).stem + "_mix.wav")
    with wave.open(str(wav_path), "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vid_tmp), "-i", str(wav_path), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-ar", "48000", "-shortest", "-movflags", "+faststart", str(out_path)], check=True)
    cover = Path(out_path).with_suffix(".jpg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "0.8", "-i", str(out_path), "-frames:v", "1", "-q:v", "3", str(cover)], check=True)


# ------------------------------------------------------------------ main
def render(spec, voice_audio, sr, spans, words, out_path):
    """spec: one video's JSON (see SPEC.md). spans: per-sentence (t0, t1). words: (w, t0, t1, sentence)."""
    scenes = [s["scene"] for s in spec["sentences"]]
    assert len(scenes) == len(spans)
    voice_audio, words = bleep(voice_audio, sr, words)
    caps = caption_chunks(words, spec.get("highlight", []))
    audio_dur = len(voice_audio) / sr
    tail = 0.7  # short tail so the end flows back into the start (loop)
    total = audio_dur + tail
    n_frames = int(total * FPS)
    sstart = [0.0] + [spans[i][0] - 0.05 for i in range(1, len(spans))]
    label_color = tuple(spec.get("label_color", ORANGE))

    events = scene_events(scenes, sstart, total)

    vid_tmp = TMP / (Path(out_path).stem + "_video.mp4")
    proc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(vid_tmp)],
        stdin=subprocess.PIPE,
    )
    label = pill(spec["label"], label_color, 40)
    brand = text_img("NAH BRO FILES", 54, ORANGE, stroke=6)

    send = sstart[1:] + [total]
    for fi in range(n_frames):
        t = fi / FPS
        si = max(i for i in range(len(scenes)) if sstart[i] <= t)
        sc = scenes[si]
        lt = t - sstart[si]
        sdur = max(0.3, send[si] - sstart[si])
        enter = ease_out_back(lt / 0.28)
        canvas = location(sc.get("bg"), si).copy()
        motion = sc.get("motion")

        # ---- stage: characters (with motion + mid-scene expression swaps)
        stage_floor = 1335
        chars = [list(c) for c in sc.get("chars", [])]
        sw = sc.get("swap")
        if sw and lt >= sw.get("at", 0.5) * sdur and sw.get("index", 0) < len(chars):
            chars[sw.get("index", 0)][0] = sw["to"]
            swap_t = lt - sw.get("at", 0.5) * sdur
        else:
            swap_t = None
        for ci, (name, xf, sc_k) in enumerate(chars):
            im = svg_png(name, min(int(820 * sc_k), 800))
            x, y = W * xf, stage_floor + math.sin(t * 3.2 + ci * 1.7) * 10
            if motion == "slide_in":
                side = -1 if xf < 0.5 else 1
                x += side * (1 - min(1, ease_out_back(lt / 0.4))) * 700
            elif motion == "jump":
                y -= max(0, math.sin(min(lt, 0.5) / 0.5 * math.pi)) * 140
            elif motion == "shiver":
                x += math.sin(t * 60 + ci) * 7
            else:
                y += (1 - enter) * 120
            scale = 0.75 + 0.25 * enter if motion not in ("slide_in",) else 1.0
            if swap_t is not None and sw.get("index", 0) == ci and swap_t < 0.25:
                scale *= 1 + 0.12 * (1 - swap_t / 0.25)  # pop on expression change
            paste_bottom(canvas, im, x, y, scale)

        # ---- props
        for ei, (ch, xf, yf, size) in enumerate(sc.get("emoji", [])):
            e = ease_out_back((lt - ei * 0.08) / 0.3)
            if e <= 0:
                continue
            paste_center(canvas, emoji_img(ch, size), W * xf, 480 + yf * 820 + math.sin(t * 2.6 + ei) * 12, max(0.05, e))

        # ---- speech bubble over a character
        bub = sc.get("bubble")
        if bub and lt > 0.15:
            who = bub.get("who", 0)
            xf = chars[who][1] if isinstance(who, int) and who < len(chars) else 0.5
            tail = "left" if xf < 0.55 else "right"
            im = bubble_img(bub["text"], tail)
            e = ease_out_back((lt - 0.15) / 0.25)
            bx = min(max(im.width / 2 + 20, W * xf + (120 if tail == "left" else -120)), W - im.width / 2 - 20)
            by = (690 if sc.get("big") else 640) - im.height / 2
            paste_center(canvas, im, bx, by, max(0.05, e))

        # ---- phone message card
        ph = sc.get("phone")
        if ph:
            e = min(1, max(0, (lt - 0.1) / 0.25))
            yy = 760 + (1 - ease_out_back(e)) * 600 if e > 0 else None
            if yy is not None:
                paste_center(canvas, phone_img(ph.get("from", "Unknown"), ph["text"]), W / 2, yy)

        if sc.get("big"):
            e = ease_out_back(lt / 0.25)
            if e > 0:
                big_y = 330 if sc.get("bubble") else 440
                paste_center(canvas, text_img(sc["big"], 150 if not sc.get("bubble") else 120, ORANGE, stroke=12), W / 2, big_y, max(0.05, e), alpha=min(1, lt / 0.1))

        if sc.get("stamp") and lt > 0.9:
            e = min(1, (lt - 0.9) / 0.18)
            paste_center(canvas, stamp_img(sc["stamp"]), W / 2, 880, 2.2 - 1.2 * e, alpha=e)

        # ---- camera on the scene layer
        cam = sc.get("camera")
        z, dx, dy = 1.0, 0.0, 0.0
        if cam == "punch":
            z = 1.0 + 0.16 * min(1, ease_out_back(lt / 0.22))
        elif cam == "push":
            z = 1.0 + 0.09 * min(1, lt / sdur)
        elif cam == "shake" and lt < 0.5:
            amp = 22 * (1 - lt / 0.5)
            dx, dy = math.sin(lt * 90) * amp, math.cos(lt * 77) * amp
        if fi / FPS < 0.5:  # opening hook punch-in, every video
            z *= 1.12 - 0.12 * (t / 0.5)
        if z != 1.0 or dx or dy:
            cw, ch_ = int(W / z), int(H / z)
            cx0 = int((W - cw) / 2 - dx)
            cy0 = int((H - ch_) / 2.6 - dy)
            cx0, cy0 = min(max(cx0, 0), W - cw), min(max(cy0, 0), H - ch_)
            canvas = canvas.crop((cx0, cy0, cx0 + cw, cy0 + ch_)).resize((W, H), Image.BILINEAR)
        if cam == "whip" and lt < 0.2 and si:
            off = int((1 - lt / 0.2) * W * 0.35)
            canvas = Image.fromarray(np.roll(np.asarray(canvas), off, axis=1))
        elif si and lt < 0.08:  # quick flash cut between scenes
            fl = Image.new("RGBA", (W, H), (255, 255, 255, int(70 * (1 - lt / 0.08))))
            canvas.alpha_composite(fl)

        # ---- HUD (not affected by camera)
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

        proc.stdin.write(canvas.convert("RGB").tobytes())
    proc.stdin.close()
    proc.wait()

    finish(vid_tmp, voice_audio, sr, total, events, out_path, mood_for(spec))
    return out_path, total
