"""The same 96 × 80 crop twice, separate process RSS and dedicated memory counters."""

from pixforge.catalog import HOME
from pixforge.pipeline import Pipeline
from pixforge import torch_bridge
from pixforge.files import read_image, write_json
from pixforge.audit import compare
from .gpu_meter import GpuMeter
from pathlib import Path
import numpy as np
import json, time

D = HOME / "lab04"


def main():
    stats = []
    im = read_image(D / "fantasy2-4.png")
    base = {}
    for label in ("span", "swin", "plk", "mosr", "dat", "spandrel32", "spandrel16", "spanCPU", "plkCPU"):
        pipe = Pipeline("cpu" if label.endswith("CPU") else "auto")
        torch = label.startswith("spandrel")
        key = next(iter(torch_bridge.models())) if torch else label.removesuffix("CPU")
        try:
            row = dict(key=label)
            for run in ("cold", "warm"):
                with GpuMeter() as meter:
                    out = pipe.run(
                        im, [dict(op="up", model=key, scale=4, strength=100, half=label == "spandrel16")]
                    )
                row[run] = dict(
                    seconds=meter.elapsed, ram=meter.ram, vram=meter.peak, backend=pipe.engine.backend
                )
                if torch:
                    row[run].update(pipe.engine.torch_info)
                    assert pipe.engine.torch_info["cold"] == (run == "cold")
                if run == "cold":
                    first = out
                else:
                    row["max_repeat_delta"] = int(abs(np.float32(out) - np.float32(first)).max())
            if label.endswith("CPU") or label == "spandrel16":
                ref = base["spandrel32" if torch else key]
                row["comparison"] = compare(ref, out)
                row["max_delta"] = int(abs(np.float32(out) - np.float32(ref)).max())
            out.save(D / f"perf-{label}.png")
            base[label] = out
            if torch:
                proc = pipe.engine.torch_session.proc
                assert pipe.engine.expire(0) and proc.poll() is not None
                row["released"] = True
        except Exception as exc:
            row["error"] = str(exc)[:280]
        finally:
            pipe.engine.reset()
        print(label, row.get("error", row.get("cold")), flush=True)
        stats.append(row)
        write_json(D / "perf.json", stats)


if __name__ == "__main__":
    main()
