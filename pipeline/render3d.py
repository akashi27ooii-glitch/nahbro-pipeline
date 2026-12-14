"""3D renderer: the same scene JSON as render.py, but the world is a blocky 3D set with
acting characters and an automatic camera director (pipeline/stage3d/stage.js, three.js in
headless Chromium). Captions, bubbles, phone cards, labels and props are drawn on top here
with the 2D renderer's helpers, so both renderers look like one brand.

Free tools only: Playwright's Chromium (software WebGL), Pillow, numpy, FFmpeg.
"""
import base64
import functools
import http.server
import io
import math
import socket
import subprocess
import threading
from pathlib import Path

from PIL import Image

import render as R2  # 2D renderer: overlays, captions, audio

W, H, FPS = R2.W, R2.H, R2.FPS
STAGE = Path(__file__).resolve().parent / "stage3d"
try:
    import json as _json
    _CFG = _json.loads((Path(__file__).resolve().parent.parent / "config.json").read_text())
except Exception:
    _CFG = {}
CAPTION_WORDS = int(_CFG.get("caption_words", 3))  # 1 = big single-word captions mid-screen
RW, RH = 720, 1280  # 3D is drawn at this size and upscaled: ~2.5x faster on CPU-only runners


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def _serve():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(_Quiet, directory=str(STAGE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def _vignette():
    """Soft dark edges + a faint warm wash: the cheap cinematic grade laid under the captions."""
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * .45) / (H * .62)) ** 2)
    a = np.clip((r - .55) / .75, 0, 1) ** 1.6 * 150
    img = np.zeros((H, W, 4), np.uint8); img[..., 0] = 18; img[..., 1] = 8; img[..., 2] = 4; img[..., 3] = a.astype(np.uint8)
    return Image.fromarray(img, "RGBA")


def render(spec, voice_audio, sr, spans, words, out_path):
    from playwright.sync_api import sync_playwright

    scenes = [s["scene"] for s in spec["sentences"]]
    assert len(scenes) == len(spans)
    _FACE_MEMO.clear()  # prop escape directions are per video
    voice_audio, words = R2.bleep(voice_audio, sr, words)
    caps = R2.caption_chunks(words, spec.get("highlight", []), max_words=spec.get("caption_words", CAPTION_WORDS))
    total = len(voice_audio) / sr + 0.7
    n_frames = int(total * FPS)
    sstart = [0.0] + [spans[i][0] - 0.05 for i in range(1, len(spans))]
    send = sstart[1:] + [total]
    label_color = tuple(spec.get("label_color", R2.ORANGE))
    events = R2.scene_events(scenes, sstart, total)

    timeline = {"seed": sum(map(ord, spec.get("title", ""))) % 7, "scenes": [
        {"t0": sstart[i], "t1": send[i], "bg": sc.get("bg"), "chars": sc.get("chars", []), "swap": sc.get("swap"),
         "motion": sc.get("motion"), "camera": sc.get("camera"), "shot": sc.get("shot"), "bubble": sc.get("bubble"),
         "speaker": _speaker_index(spec["sentences"][i], sc)}
        for i, sc in enumerate(scenes)]}

    vid_tmp = R2.TMP / (Path(out_path).stem + "_video.mp4")
    enc = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(vid_tmp)],
        stdin=subprocess.PIPE)
    vignette = _vignette()
    label = R2.pill(spec["label"], label_color, 40)
    brand = R2.text_img("NAH BRO FILES", 54, R2.ORANGE, stroke=6)

    srv, port = _serve()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
            pg = b.new_page(viewport={"width": RW, "height": RH}, device_scale_factor=1)
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.goto(f"http://127.0.0.1:{port}/stage.html?w={RW}&h={RH}&aa=1&sm=1024")
            pg.wait_for_function("window.stageReady === true", timeout=60000)
            pg.evaluate("tl => setup(tl)", timeline)
            pg.evaluate("window.WANT_IMAGE = true")
            if errors:
                raise RuntimeError("3D stage error: " + "; ".join(errors))
            for fi in range(n_frames):
                t = fi / FPS
                res = pg.evaluate(f"renderAt({t:.4f})")
                heads = [(h[0] * W, h[1] * H, h[2]) for h in res["heads"]]
                faces = [(h[3] * W, h[4] * H, h[5] * H) for h in res["heads"] if len(h) > 5 and h[2]]
                frame = Image.open(io.BytesIO(base64.b64decode(res["img"].split(",", 1)[1]))).convert("RGB")
                frame = frame.resize((W, H), Image.LANCZOS).convert("RGBA")
                frame.alpha_composite(vignette)
                _overlays(frame, scenes, sstart, send, t, fi, heads, caps, label, brand, faces)
                enc.stdin.write(frame.convert("RGB").tobytes())
            if errors:
                raise RuntimeError("3D stage error: " + "; ".join(errors))
            b.close()
    finally:
        srv.shutdown()
        enc.stdin.close()
        enc.wait()
    R2.finish(vid_tmp, voice_audio, sr, total, events, out_path, R2.mood_for(spec))
    return out_path, total


def _speaker_index(sentence, sc):
    """Which character on stage is talking this line (they get the talking face and gestures)."""
    who = (sentence.get("speaker") or "narrator").split("_")[0]
    if who == "narrator":
        who = "dez"  # Dez is the storyteller: when he is on stage, he talks the narration
    for k, c in enumerate(sc.get("chars", [])):
        if str(c[0]).split("_")[0] == who:
            return k
    return None


_FACE_MEMO = {}


def _face_safe(x, y, size, faces, key, memo=_FACE_MEMO):
    """Move a prop so it never covers a face. Faces are (cx, cy, half-height) in output pixels.
    The prop keeps its spot when it is clear; otherwise it slides sideways (away from the
    nearest face, toward the roomier side), then above the head, and in tight close-ups it
    shrinks into the upper corner. The chosen escape direction is remembered per scene/prop
    so it doesn't flip between frames."""
    r = size / 2

    def hits(px, py, pr):
        return [f for f in faces if abs(px - f[0]) < pr + f[2] * 1.15 and abs(py - f[1]) < pr + f[2] * 1.25]

    if not hits(x, y, r):
        return x, y, 1.0
    choice = memo.get(key)
    if choice is None:
        f = min(hits(x, y, r), key=lambda f: abs(x - f[0]))
        choice = memo[key] = "left" if f[0] > W / 2 else "right"
    for _ in range(3):
        hs = hits(x, y, r)
        if not hs:
            return x, y, 1.0
        if choice == "left":
            x = min(f[0] - f[2] * 1.15 - r - 10 for f in hs)
        elif choice == "right":
            x = max(f[0] + f[2] * 1.15 + r + 10 for f in hs)
        else:
            y = min(f[1] - f[2] * 1.25 - r - 10 for f in hs)
        if x < r + 20 or x > W - r - 20 or y < 520:
            if choice in ("left", "right"):
                choice = memo[key] = "up"
                x = min(max(x, r + 20), W - r - 20)
            else:
                break
    if not hits(x, y, r) and y >= 520:
        return x, y, 1.0
    # tight close-up: small, in the corner on the far side of the main face, under the headline
    f = max(faces, key=lambda f: f[2])
    s = 0.6
    return (W - 150 if f[0] < W / 2 else 150), 600, s


_NUM = __import__("re").compile(r"\d[\d,]*")


def _count_up(text, prev_text, lt, dur=0.5):
    """Running counter: a number in a `big` headline ticks up from the previous scene's number
    (or from 0) over `dur` seconds, e.g. "$700,000" or "900 HRS". Text without a number is unchanged."""
    m = _NUM.search(text or "")
    if not m or lt >= dur:
        return text, False
    target = int(m.group().replace(",", ""))
    pm = _NUM.search(prev_text or "")
    start = int(pm.group().replace(",", "")) if pm else 0
    if target < 10 or start >= target or (len(m.group()) == 4 and 1800 <= target <= 2100):  # years stay put
        return text, False
    k = 1 - (1 - lt / dur) ** 3
    val = int(start + (target - start) * k)
    shown = f"{val:,}" if "," in m.group() or target >= 10000 else str(val)
    return text[:m.start()] + shown + text[m.end():], True


def _overlays(canvas, scenes, sstart, send, t, fi, heads, caps, label, brand, faces=()):
    si = max(i for i in range(len(scenes)) if sstart[i] <= t)
    sc = scenes[si]
    lt = t - sstart[si]
    chars = sc.get("chars", [])

    for ei, (ch, xf, yf, size) in enumerate(sc.get("emoji", [])):
        e = R2.ease_out_back((lt - ei * 0.08) / 0.3)
        if e > 0:
            px, py, k = _face_safe(W * xf, 480 + yf * 820, size, faces, (si, ei))
            R2.paste_center(canvas, R2.emoji_img(ch, int(size * k)), px, py + math.sin(t * 2.6 + ei) * 12, max(0.05, e))

    bub = sc.get("bubble")
    if bub and lt > 0.15:
        who = bub.get("who", 0)
        if isinstance(who, int) and who < len(heads) and heads[who][2]:
            hx, hy = heads[who][0], heads[who][1]
        else:
            hx, hy = W * (chars[who][1] if isinstance(who, int) and who < len(chars) else 0.5), 700
        tail = "left" if hx < W * 0.55 else "right"
        im = R2.bubble_img(bub["text"], tail)
        e = R2.ease_out_back((lt - 0.15) / 0.25)
        bx = min(max(im.width / 2 + 20, hx + (110 if tail == "left" else -110)), W - im.width / 2 - 20)
        top_limit = 470 if sc.get("big") else 250
        by = min(max(hy - 40 - im.height / 2, top_limit + im.height / 2), 1250 - im.height / 2)
        R2.paste_center(canvas, im, bx, by, max(0.05, e))

    ph = sc.get("phone")
    if ph:
        e = min(1, max(0, (lt - 0.1) / 0.25))
        if e > 0:
            R2.paste_center(canvas, R2.phone_img(ph.get("from", "Unknown"), ph["text"]), W / 2, 760 + (1 - R2.ease_out_back(e)) * 600)

    if sc.get("big"):
        e = R2.ease_out_back(lt / 0.25)
        if e > 0:
            big_y = 330 if sc.get("bubble") else 400
            prev_big = next((scenes[j].get("big") for j in range(si - 1, -1, -1) if scenes[j].get("big")), None)
            shown, ticking = _count_up(sc["big"], prev_big, lt)
            landed = not ticking and shown != _count_up(sc["big"], prev_big, 0)[0] and 0.5 <= lt < 0.7
            pop = 1 + 0.12 * (1 - (lt - 0.5) / 0.2) if landed else 1.0  # small hit when the counter lands
            R2.paste_center(canvas, R2.text_img(shown, 150 if not sc.get("bubble") else 120, R2.ORANGE, stroke=12), W / 2, big_y, max(0.05, e) * pop, alpha=min(1, lt / 0.1))

    if sc.get("stamp") and lt > 0.9:
        e = min(1, (lt - 0.9) / 0.18)
        R2.paste_center(canvas, R2.stamp_img(sc["stamp"]), W / 2, 880, 2.2 - 1.2 * e, alpha=e)

    if si and lt < 0.06:  # tiny flash on the cut
        canvas.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, int(60 * (1 - lt / 0.06)))))

    canvas.alpha_composite(brand, (40, 70))
    canvas.alpha_composite(label, (W - label.width - 40, 80))
    if "flags" in sc:
        canvas.alpha_composite(R2.emoji_img("\U0001F6A9", 90), (W - 250, 170))
        pulse = 1 + 0.4 * max(0, 1 - lt / 0.35) if si and sc["flags"] > scenes[si - 1].get("flags", 0) else 1.0
        R2.paste_center(canvas, R2.text_img(f"x{sc['flags']}", 90, R2.RED, stroke=8), W - 85, 222, pulse)

    on_stage = any(str(c[0]).startswith("dez") for c in chars)
    if sc.get("dez") and not on_stage:
        e = R2.ease_out_back((lt - 0.1) / 0.3)
        if e > 0:
            R2.paste_center(canvas, R2.dez_bubble(sc["dez"]), W - 200, 1700 + math.sin(t * 5) * 4, max(0.05, e))

    cur = [c for c in caps if c[3] <= t < c[4]]
    if cur:
        ws, flags, starts, c0, c1 = cur[-1]
        active = max(i for i, st in enumerate(starts) if st <= t) if any(st <= t for st in starts) else 0
        k = R2.ease_out_back((t - c0) / 0.16)
        if len(ws) == 1:  # single-word style: bigger, a bit higher, pops on every word
            R2.paste_center(canvas, R2.caption_img(ws, flags, 0), W / 2, 1180, (0.7 + 0.3 * k) * 1.35)
        else:
            R2.paste_center(canvas, R2.caption_img(ws, flags, active), W / 2, 1460, 0.6 + 0.4 * k)
