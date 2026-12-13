"""Aynı test kareleriyle gerçek PSNR, SSIM ve süre ölçümleri."""

import time
import sys
import io
from PIL import Image, ImageDraw, ImageFont
from pixforge.catalog import HOME
from pixforge.files import read_image, write_json, RES
from pixforge.audit import compare
from pixforge.pipeline import Pipeline
from pixforge import torch_bridge
from .gpu_meter import GpuMeter

D = HOME / "lab03"
Q = HOME / "quality"
D.mkdir(exist_ok=True)


def inputs():
    canvas = Image.new("RGBA", (560, 148), "#192039")
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((8, 8, 551, 138), 14, fill="#252e47", outline="#df994e", width=2)
    draw.text(
        (25, 15),
        "GÖREV • Işık Çağı",
        font=ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 48),
        fill="#ffecc3",
    )
    draw.text(
        (26, 81),
        "Save game  /  Bölüm 17",
        font=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 34),
        fill="#91e7dd",
    )
    canvas.save(D / "ocr.png")
    for name, file, size in [
        ("portrait", "astronaut", (256, 256)),
        ("photo", "camera", (256, 256)),
        ("fantasy", "fantasy", (288, 240)),
        ("anime", "anime_sample", (288, 240)),
        ("pixel", "pixel-out", (256, 256)),
        ("ui", None, (448, 120)),
        ("texture", "brick", (256, 256)),
    ]:
        im = read_image(Q / (file + ".png")) if file else canvas
        im = im.resize(size, RES.NEAREST if name == "pixel" else RES.LANCZOS)
        yield name, im


def run():
    stats = []
    cases = {}
    for name, im in inputs():
        im.save(D / (name + "-ref.png"))
        for scale in (2, 4):
            src = im.resize(
                (im.width // scale, im.height // scale), RES.NEAREST if name == "pixel" else RES.LANCZOS
            )
            if name in ("photo", "portrait", "fantasy") and scale == 2:
                buf = io.BytesIO()
                src.convert("RGB").save(buf, "JPEG", quality=58)
                src = Image.open(buf).convert("RGBA")
            key = name + str(scale)
            src.save(D / (key + ".png"))
            cases[key] = (src, im, scale)
    for model in ("lanczos", "pixel", "span", "general", "swin", "anime", "art", "plus", "two", "torch"):
        pipe = Pipeline()
        actual = next(iter(torch_bridge.models())) if model == "torch" else model
        for idx, (key, (src, ref, scale)) in enumerate(cases.items()):
            if model == "pixel" and not key.startswith(("pixel", "ui")):
                continue
            if model == "torch" and key not in ("portrait4", "fantasy4"):
                continue
            if model == "two" and scale != 2:
                continue
            p = dict(op="up", model=actual, scale=scale, strength=100)
            try:
                with GpuMeter() as meter:
                    out = pipe.run(src, [p])
                t = meter.elapsed
                warm = None
                if idx == 0 and model not in ("lanczos", "pixel"):
                    start = time.perf_counter()
                    second = pipe.run(src, [p])
                    warm = round(time.perf_counter() - start, 4)
                    assert second.size == out.size
                out.save(D / (key + "-" + model + ".png"))
                item = dict(
                    key=key,
                    model=model,
                    backend=pipe.engine.backend or "CPU",
                    sec=t,
                    warm=warm,
                    vram=meter.peak if model != "torch" else pipe.engine.torch_info["allocated"],
                    tile=pipe.engine.last_tile,
                    **compare(ref, out),
                )
                stats.append(item)
                write_json(D / "matrix.json", stats)
            except Exception as e:
                print("ERROR", model, key, str(e)[:180], flush=True)
                raise
        pipe.engine.reset()
        print(model, len(stats), flush=True)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print([n for n, _ in inputs()])
    else:
        run()
