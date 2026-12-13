"""Repeat real Windows DirectML pipelines in a disposable home and record resources."""
from argparse import ArgumentParser
import json
from pathlib import Path
import shutil
import subprocess
from time import monotonic, sleep

from PIL import Image
import psutil

from pixforge import __version__, catalog, projects
from pixforge.files import Cancelled, export, read_image, write_json
from pixforge.pipeline import Pipeline


def main():
    parser = ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--interval", type=float, default=24)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    process = psutil.Process()
    process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = args.output / "source.png"
    image = Image.effect_noise((512, 384), 18).convert("RGBA")
    image.putalpha(133)
    image.save(source)
    write_json(catalog.HOME / "settings.json", {"cache_mb": 8})
    pipe = Pipeline("gpu")
    count = operations = cancellations = releases = 0
    start = monotonic()
    sample_path = args.output / "soak.jsonl"

    def sample(label):
        report = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
            text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
        ).splitlines()[0]
        used, capacity = map(int, report.split(","))
        data = dict(version=__version__, event=label, seconds=round(monotonic() - start, 3), chains=count,
                    operations=operations, cancellations=cancellations, releases=releases,
                    rss_mib=round(process.memory_info().rss / 2**20, 1), vram_used_mib=used,
                    vram_total_mib=capacity, disk_free_bytes=shutil.disk_usage(args.output).free,
                    cache_bytes=projects.prune())
        with sample_path.open("a", encoding="utf8") as log:
            print(json.dumps(data), file=log)

    def cancel(progress, _):
        if progress >= 0.4:
            raise Cancelled()

    sample("start")
    try:
        while monotonic() - start < args.seconds:
            step = dict(op="up", model=("span", "general")[count % 2], scale=2, strength=85)
            chain = [dict(op="adjust", light=count % 39), step, dict(op="light", mode="clarity"),
                     dict(op="restore", mode="auto", strength=20)]
            if count % 11 == 0:
                try:
                    pipe.run(image, [step], cancel)
                except Cancelled:
                    cancellations += 1
                else:
                    raise AssertionError("Operation ignored cancellation")
            out = pipe.run(image, chain)
            assert out.size == (1024, 768) and out.getchannel("A").getextrema() == (133, 133)
            assert pipe.engine.backend.startswith("DirectML"), pipe.engine.backend
            projects.freeze(out)
            dest = export(out, source, dict(dir=args.output))
            assert read_image(dest).size == out.size
            dest.unlink()
            count += 1
            operations += len(chain)
            sample("render")
            if count % 10 == 0:
                pipe.engine.reset()
                assert pipe.engine.session is None
                releases += 1
                sleep(1)
                sample("release")
            sleep(max(0, min(args.interval, args.seconds - (monotonic() - start))))
    finally:
        pipe.engine.reset()
    sample("complete")


if __name__ == "__main__":
    main()
