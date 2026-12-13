"""End-to-end LaMa CPU / isolated CUDA, session reuse and failover."""

import json
import os
from pathlib import Path
from time import perf_counter
import numpy as np
from PIL import Image
from pixforge.neural import Engine
from pixforge.catalog import HOME
from pixforge.files import read_image


def main():
    d = HOME / "lab04"
    if not os.environ.get("PIXFORGE_CUDA_PYTHON"):
        raise SystemExit("Set PIXFORGE_CUDA_PYTHON to the CUDA worker Python executable.")
    os.environ.setdefault("PIXFORGE_CUDA_ORT", str(d / "ort"))
    source = read_image(d / "gen-source.png")
    mask = Image.open(d / "zone.png").convert("L")
    rows = []
    engine = Engine("cpu")
    try:
        for label in ("cpu", "cold", "warm", "recovery"):
            if label == "cold":
                engine.reset()
                engine.device = "auto"
            if label == "recovery":
                p = engine.torch_session.proc
                assert engine.expire(0) and p.poll() is not None
                os.environ["PIXFORGE_CUDA_PYTHON"] = str(d / "missing-runtime.exe")
            start = perf_counter()
            out = engine.inpaint(source, mask)
            elapsed = round(perf_counter() - start, 4)
            if label == "cpu":
                ref = np.asarray(out, np.int16)
            if label == "cold":
                worker = engine.torch_session
                assert worker and "CUDA" in engine.backend
            if label == "warm":
                assert worker is engine.torch_session and "CUDA" in engine.backend
            if label in ("cpu", "recovery"):
                assert engine.backend == "CPU"
            if label == "recovery":
                assert "lama" in engine.failed
            diff = np.abs(ref - np.asarray(out, np.int16))
            outside = int(
                np.count_nonzero(
                    (np.asarray(mask) == 0) & np.any(np.asarray(out) != np.asarray(source), axis=2)
                )
            )
            row = dict(
                run=label,
                backend=engine.backend,
                seconds=elapsed,
                mean=float(diff.mean()),
                maximum=int(diff.max()),
                outside=outside,
            )
            print(row, flush=True)
            assert outside == 0 and row["maximum"] <= 2
            out.save(d / f"fill-{label}.png")
            rows.append(row)
    finally:
        engine.reset()
    (d / "fill.json").write_text(json.dumps(rows, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
