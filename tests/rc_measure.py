"""Measure real model transfer and 4K/8K inference in a private test folder."""
import argparse
import json
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageDraw
import psutil
from pixforge import catalog, model_store
from pixforge.files import Cancelled
from pixforge.neural import Engine


def transfer():
    calls = []
    original = model_store.OPEN

    def track(req, timeout):
        response = original(req, timeout=timeout)
        calls.append(dict(range=req.get_header("Range"), status=response.status,
                          content_range=response.headers.get("Content-Range")))
        return response

    def stop(value, _):
        if 0.05 < value < 0.98:
            raise Cancelled()

    model_store.OPEN = track
    start = perf_counter()
    try:
        try:
            model_store.download("span", stop)
        except Cancelled:
            pass
        path = catalog.location("span")
        assert not path.exists()
        part = model_store.part_path(path, catalog.CATALOG["span"].sha)
        saved = part.stat().st_size
        model_store.download("span", lambda *_: None)
        assert model_store.verified("span")
        with path.open("r+b") as f:
            f.write(b"corrupt")
        assert not model_store.verified("span")
        model_store.download("span", lambda *_: None)
        assert model_store.verified("span")
    finally:
        model_store.OPEN = original
    return dict(partial_bytes=saved, requests=calls, sha256=model_store.file_sha(path),
                repaired=True, seconds=round(perf_counter() - start, 3))


def imaging(dest):
    variants = []
    engine = Engine("gpu")
    try:
        for name, size in (("4K", (1920, 1080)), ("8K", (3840, 2160))):
            im = Image.new("RGBA", size, (20, 29, 53, 151))
            draw = ImageDraw.Draw(im)
            draw.rectangle((32, 32, im.width - 32, im.height - 32), outline=(255, 126, 78, 151), width=6)
            draw.text((64, 64), "PixForge / Game UI / 012345", fill=(255, 235, 212, 151))
            for x in range(0, im.width, 22):
                draw.line((x, im.height//2, x, im.height-120), fill=(94, 137, 190, 151), width=4)
            start = perf_counter()
            out = engine.upscale(im, "span", 2, 1, lambda *_: None)
            seconds = perf_counter() - start
            assert out.size == (im.width * 2, im.height * 2)
            assert out.getchannel("A").getextrema() == (151, 151)
            variants.append(dict(case=name, output=out.size, seconds=round(seconds, 3),
                                 backend=engine.backend, alpha=[151, 151],
                                 process_rss_mib=psutil.Process().memory_info().rss // 2**20))
            out.thumbnail((960, 540))
            out.save(dest / (name + "-SPAN.png"))
    finally:
        engine.reset()
    return variants


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("scenario", choices=("transfer", "imaging"))
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    result = transfer() if args.scenario == "transfer" else imaging(args.output)
    print(json.dumps(result))
    (args.output / (args.scenario + ".json")).write_text(json.dumps(result, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
