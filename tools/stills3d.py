"""Render one still per scene of a 3D spec (fake 2.2s timings, no audio) into a contact sheet.
Usage: python tools/stills3d.py content/done/2026-12-08/v1_morning.json out.jpg [frac]"""
import base64, io, json, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
import render3d as R3
from playwright.sync_api import sync_playwright

spec = json.load(open(sys.argv[1])); out = sys.argv[2]; frac = float(sys.argv[3]) if len(sys.argv) > 3 else .6
scenes = [s["scene"] for s in spec["sentences"]]
D = 2.2
tl = {"seed": sum(map(ord, spec.get("title", ""))) % 7, "scenes": [
    {"t0": i * D, "t1": (i + 1) * D, "bg": sc.get("bg"), "chars": sc.get("chars", []), "swap": sc.get("swap"),
     "motion": sc.get("motion"), "camera": sc.get("camera"), "shot": sc.get("shot"), "bubble": sc.get("bubble"),
     "speaker": R3._speaker_index(spec["sentences"][i], sc)} for i, sc in enumerate(scenes)]}
srv, port = R3._serve()
imgs = []
try:
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        pg = b.new_page(viewport={"width": 540, "height": 960})
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(f"http://127.0.0.1:{port}/stage.html?w=540&h=960&aa=1&sm=1024")
        pg.wait_for_function("window.stageReady === true", timeout=60000)
        pg.evaluate("tl => setup(tl)", tl); pg.evaluate("window.WANT_IMAGE = true")
        for i in range(len(scenes)):
            res = pg.evaluate(f"renderAt({i * D + D * frac:.3f})")
            imgs.append(Image.open(io.BytesIO(base64.b64decode(res["img"].split(",", 1)[1]))).convert("RGB").resize((270, 480)))
        if errs: print("ERRORS", errs)
        b.close()
finally:
    srv.shutdown()
cols = 6; rows = (len(imgs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 270, rows * 480), "black")
for k, im in enumerate(imgs): sheet.paste(im, ((k % cols) * 270, (k // cols) * 480))
sheet.save(out, quality=85); print(out, len(imgs))
