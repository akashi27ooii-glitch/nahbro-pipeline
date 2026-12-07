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


def render(spec, voice_audio, sr, spans, words, out_path):
    from playwright.sync_api import sync_playwright

    scenes = [s["scene"] for s in spec["sentences"]]
    assert len(scenes) == len(spans)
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
                heads = [(hx * W, hy * H, ok) for hx, hy, ok in res["heads"]]
                frame = Image.open(io.BytesIO(base64.b64decode(res["img"].split(",", 1)[1]))).convert("RGB")
                frame = frame.resize((W, H), Image.LANCZOS).convert("RGBA")
                _overlays(frame, scenes, sstart, send, t, fi, heads, caps, label, brand)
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


def _overlays(canvas, scenes, sstart, send, t, fi, heads, caps, label, brand):
    si = max(i for i in range(len(scenes)) if sstart[i] <= t)
    sc = scenes[si]
    lt = t - sstart[si]
    chars = sc.get("chars", [])

    for ei, (ch, xf, yf, size) in enumerate(sc.get("emoji", [])):
        e = R2.ease_out_back((lt - ei * 0.08) / 0.3)
        if e > 0:
            R2.paste_center(canvas, R2.emoji_img(ch, size), W * xf, 480 + yf * 820 + math.sin(t * 2.6 + ei) * 12, max(0.05, e))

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
            R2.paste_center(canvas, R2.text_img(sc["big"], 150 if not sc.get("bubble") else 120, R2.ORANGE, stroke=12), W / 2, big_y, max(0.05, e), alpha=min(1, lt / 0.1))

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
