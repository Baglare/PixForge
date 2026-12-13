"""Çift referanslı 2× / 4× karşılaştırma. Yerel, sabit örnekler ve deterministik JPEG."""

from PIL import Image, ImageDraw, ImageFont
from pixforge.catalog import HOME
from pixforge.pipeline import Pipeline
from pixforge.files import read_image, write_json, RES
from pixforge.audit import compare
from .gpu_meter import GpuMeter
from io import BytesIO
import numpy as np
import time, json, sys

D = HOME / "lab04"
D.mkdir(exist_ok=True)
Q = HOME / "quality"
OLD = HOME / "lab03"
MODELS = ["lanczos", "span", "swin", "mosr", "plk", "dat", "pixel"]


def inputs():
    gem = Image.new("RGBA", (32, 32))
    dr = ImageDraw.Draw(gem)
    dr.polygon([(3, 10), (9, 4), (23, 4), (29, 10), (16, 27)], "#183250")
    dr.polygon([(6, 10), (10, 6), (22, 6), (26, 10), (16, 24)], "#32d4d0")
    dr.polygon([(6, 11), (26, 11), (16, 24)], "#126cb2")
    dr.polygon([(11, 11), (20, 11), (16, 23)], "#49a1dd")
    dr.line((9, 9, 12, 7, 18, 7), "white", 2)
    gem.resize((256, 256), RES.NEAREST).save(D / "gem.png")
    hud = Image.new("RGBA", (512, 160), "#151c30")
    dr = ImageDraw.Draw(hud)
    hud.alpha_composite(gem.resize((112, 112), RES.NEAREST), (4, 22))
    dr.text(
        (126, 23),
        "Kristal   1.280",
        fill="white",
        font=ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", 42),
    )
    dr.rounded_rectangle((124, 104, 472, 119), 6, fill="#384b68")
    dr.rounded_rectangle((124, 104, 396, 119), 6, fill="#f19851")
    hud.save(D / "crystal.png")
    for name in ["photo", "portrait", "fantasy", "anime", "texture", "ui", "pixel"]:
        for i in (1, 2):
            if i == 1:
                ref = read_image(OLD / (name + "-ref.png"))
            else:
                file = {
                    "photo": "coffee",
                    "portrait": "grace",
                    "fantasy": "character",
                    "anime": "manga",
                    "texture": "grass",
                    "ui": "crystal",
                    "pixel": "gem",
                }[name]
                ref = read_image((OLD if file == "character" else D) / (file + ".png"))
                if name not in ("ui", "pixel"):
                    ref = ref.resize((384, round(ref.height / ref.width * 96) * 4), RES.LANCZOS)
            label = f"{name}{i}-"
            ref.save(D / (label + "-ref.png"))
            for scale in (2, 4):
                src = ref.resize(
                    (ref.width // scale, ref.height // scale), RES.NEAREST if name == "pixel" else RES.LANCZOS
                )
                distortion = "nearest" if name == "pixel" else "lanczos"
                if name not in ("ui", "pixel") and scale == (2 if i == 1 else 4):
                    raw = BytesIO()
                    src.convert("RGB").save(raw, "JPEG", quality=58)
                    src = Image.open(raw).convert("RGBA")
                    distortion = "JPEG 58"
                key = label + str(scale)
                src.save(D / (key + ".png"))
                yield key, name, ref, src, distortion, scale


def main():
    data = []
    cases = list(inputs())
    for model in MODELS:
        pipe = Pipeline()
        for idx, (key, name, ref, src, distortion, scale) in enumerate(cases):
            if model == "pixel" and name not in ("pixel", "ui"):
                continue
            try:
                p = dict(op="up", model=model, scale=scale, strength=100)
                with GpuMeter() as m:
                    out = pipe.run(src, [p])
                warm = None
                if idx == 0:
                    t = time.perf_counter()
                    repeat = pipe.run(src, [p])
                    warm = round(time.perf_counter() - t, 4)
                    assert np.array_equal(np.array(out), np.array(repeat))
                out.save(D / f"{key}-{model}.png")
                data.append(
                    dict(
                        key=key,
                        group=name,
                        scale=scale,
                        input=src.size,
                        output=out.size,
                        distortion=distortion,
                        model=model,
                        backend=pipe.engine.backend or "CPU",
                        sec=m.elapsed,
                        warm=warm,
                        vram=m.peak,
                        ram=m.ram,
                        tile=pipe.engine.last_tile,
                        **compare(ref, out),
                    )
                )
                write_json(D / "matrix.json", data)
            except Exception as exc:
                print("FAIL", model, key, repr(exc)[:220], flush=True)
                break
        pipe.engine.reset()
        print(model, len(data), flush=True)


if __name__ == "__main__":
    main()
