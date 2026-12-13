"""Çözünürlük sınırları, tekrar kullanımı, iptal ve GPU kaynak ömrü."""

import gc
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from PIL import Image, ImageChops
import psutil
from .quality_run import OUT, read_image, RES, write_json, Pipeline, GpuMeter
from pixforge.files import check_size, Cancelled


def main():
    art = read_image(OUT / "fantasy.png")
    pipe = Pipeline()
    stats = {}

    def record(key, m, **kwargs):
        stats[key] = dict(seconds=m.elapsed, peak=m.peak, ram=m.ram, **kwargs)
        print(key, stats[key], flush=True)
        write_json(OUT / "stress.json", stats)

    for w, h in ((1920, 1080), (3840, 2160)):
        src = art.resize((w, h), RES.LANCZOS)
        src.putalpha(Image.linear_gradient("L").resize(src.size))
        with GpuMeter() as meter:
            result = pipe.run(src, [dict(op="up", scale=2, model="span", strength=100)])
        assert result.size == (w * 2, h * 2)
        expected = src.getchannel("A").resize(result.size, RES.LANCZOS)
        assert not ImageChops.difference(expected, result.getchannel("A")).getbbox()
        result.crop((w - 192, h - 192, w + 192, h + 192)).save(OUT / f"alpha-{w*2}.png")
        record(str(w * 2), meter, backend=pipe.engine.backend, tile=pipe.engine.last_tile)
        del result, expected, src
    pipe.engine.reset()
    with TemporaryDirectory(dir=OUT) as tmp:
        target = Path(tmp) / "large.png"
        with GpuMeter() as meter:
            check_size((9600, 9600))
            large = art.resize((9600, 9600), RES.NEAREST)
            large.putalpha(143)
            large.save(target, compress_level=1)
            del large
            image = read_image(target)
            assert image.size == (9600, 9600) and image.getchannel("A").getextrema() == (143, 143)
            del image
        record("large", meter)
    checks = []

    def stop(p, label):
        if p > 0:
            raise Cancelled()

    step = [dict(op="up", scale=2, model="span", strength=100, tile=128)]
    try:
        pipe.run(art, step, stop)
        raise AssertionError()
    except Cancelled:
        pass
    try:
        pipe.run(art, [dict(op="up", scale=7)])
        raise AssertionError()
    except ValueError:
        pass
    tiny = art.resize((96, 96))
    baseline = pipe.run(tiny, step).tobytes()
    with GpuMeter() as meter:
        for i in range(100):
            result = pipe.run(tiny, step)
            assert result.tobytes() == baseline
            if i % 10 == 9:
                gc.collect()
                checks.append(
                    [
                        i + 1,
                        psutil.Process().memory_info().rss >> 20,
                        meter.samples[-1][0] if meter.samples else None,
                    ]
                )
        assert pipe.engine.expire(0) and pipe.engine.session is None
        gc.collect()
        time.sleep(1)
    record("repeat", meter, checks=checks, after=meter.samples[-1])


if __name__ == "__main__":
    main()
