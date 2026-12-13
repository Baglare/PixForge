"""Ölçümler doğrudan PixForge'un gerçek işlem zincirini kullanır."""

from io import BytesIO
import gc
import sys
import json
import traceback
import numpy as np
import cv2
from PIL import Image, ImageChops
from .gpu_meter import GpuMeter
from pixforge.catalog import HOME
from pixforge.files import read_image, write_json, RES
from pixforge.pipeline import Pipeline

OUT = HOME / "quality"


def psnr(a, b):
    a, b = [np.float32(x.convert("RGB")) for x in (a, b)]
    return round(float(cv2.PSNR(a, b, 255)), 2)


def cases():
    original = read_image(OUT / "astronaut.png")
    camera = read_image(OUT / "camera.png")
    texture = read_image(OUT / "brick.png")
    art = read_image(OUT / "fantasy.png").resize((512, 416), RES.LANCZOS)
    anime = read_image(OUT / "anime_sample.png").resize((512, 416), RES.LANCZOS)
    for model in ("span", "general", "two", "plus", "swin", "anime", "art"):
        ref = anime if model == "anime" else art if model == "art" else original
        scale = 2 if model in ("two", "span", "general") else 4
        src = ref.resize((ref.width // scale, ref.height // scale), RES.LANCZOS)
        yield model, src, dict(op="up", model=model, scale=scale, strength=100), ref
    small = original.resize((384, 384), RES.LANCZOS)
    noise = np.random.default_rng(2026).normal(0, 14, (384, 384, 3))
    noisy = Image.fromarray(
        np.clip(np.asarray(small.convert("RGB")) + noise, 0, 255).astype("uint8")
    ).convert("RGBA")
    motion = np.zeros((7, 7), np.float32)
    motion[3, :] = 1 / 7
    blur = Image.fromarray(cv2.filter2D(np.asarray(small), -1, motion))
    b = BytesIO()
    small.convert("RGB").save(b, format="JPEG", quality=14)
    compressed = Image.open(b).convert("RGBA")
    for key, src in [("denoise", noisy), ("deblur", blur), ("jpeg", compressed)]:
        yield key, src, dict(op="repair", task=key, strength=100), small
    for k in ("face", "gentle"):
        yield (
            k,
            compressed,
            dict(op="face", method="gfpgan" if k == "face" else "gentle", strength=75, fidelity=48),
            small,
        )
    for key in ("portrait", "u2netp", "biref"):
        yield key, original, dict(op="mask", mode="cut", source=key, edge=True), None
    yield "color", camera, dict(op="color"), None
    yield "depth", art, dict(op="depth"), None
    yield (
        "lama",
        art,
        dict(
            op="mask", source="brush", mode="lama", strokes=[[False, 0.21, [[0.494, 0.252], [0.52, 0.276]]]]
        ),
        None,
    )
    yield "extend", art, dict(op="extend", x=16, y=10), None
    yield "normal", texture, dict(op="pbr", mode="normal"), None
    yield "seam", texture, dict(op="seam"), None


def run():
    path = OUT / "measure.json"
    stats = json.loads(path.read_text()) if path.exists() else {}
    for key, im, p, ref in cases():
        if sys.argv[1:] and key not in sys.argv[1:]:
            continue
        im.save(OUT / (key + "-in.png"))
        if ref:
            ref.save(OUT / (key + "-ref.png"))
        pipe = Pipeline()
        try:
            with GpuMeter() as meter:
                result = pipe.run(im, [p])
            data = dict(
                sec=meter.elapsed,
                vram=meter.peak,
                ram=meter.ram,
                backend=pipe.engine.backend or "CPU",
                tile=pipe.engine.last_tile,
                source=im.size,
                size=result.size,
                steps=p,
            )
            if ref is not None:
                data.update(before=psnr(im.resize(ref.size, RES.LANCZOS), ref), after=psnr(result, ref))
            if key in ("portrait", "biref", "u2netp"):
                assert (
                    result.getchannel("A").getextrema()[0] < 50
                    and result.getchannel("A").getextrema()[1] > 180
                )
            elif key == "extend":
                l, t = (result.width - im.width) // 2, (result.height - im.height) // 2
                assert result.crop((l, t, l + im.width, t + im.height)).tobytes() == im.tobytes()
                assert result.getchannel("A").getextrema() == (255, 255)
            elif key == "lama":
                diff = ImageChops.difference(im.convert("RGB"), result.convert("RGB")).getbbox()
                assert diff and diff[0] > 100 and diff[2] < 400
            elif key in ("face", "gentle"):
                data["region"] = ImageChops.difference(im.convert("RGB"), result.convert("RGB")).getbbox()
                assert data["region"]
            if result.size == im.size:
                assert result.tobytes() != im.tobytes()
            result.save(OUT / (key + "-out.png"))
            print(
                key,
                meter.elapsed,
                meter.peak,
                meter.ram,
                pipe.engine.backend,
                data.get("before"),
                data.get("after"),
                flush=True,
            )
            if key == "face" and (stats.get("face") or {}).get("backend", "").startswith("DirectML"):
                write_json(OUT / "face-dml-rejected.json", stats["face"])
            stats[key] = data
        except Exception as exc:
            print(key, "ERROR", str(exc)[:300], flush=True)
            traceback.print_exc(limit=3)
            stats[key] = {"error": str(exc)[:300]}
        finally:
            pipe.engine.reset()
            gc.collect()
            write_json(path, stats)


if __name__ == "__main__":
    run()
