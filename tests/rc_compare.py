"""Compare both shipped engines on the same synthetic UI fixture and pinned weight."""
import json
from pathlib import Path
import subprocess
from time import perf_counter

import numpy as np
from PIL import Image
from pixforge.neural import Engine
from pixforge import catalog


def main():
    root = Path(__file__).resolve().parents[1]
    evidence = root / ".local/rc-check"
    outputs = evidence / "compare"
    outputs.mkdir(exist_ok=True)
    source = evidence / "evidence-c/Source.png"
    old = root.parents[1] / "Artifacts/PixForge-0.4/PixForge-x64"
    old_png = outputs / "0.4-SPAN.png"
    new_png = outputs / "RC-SPAN.png"
    code = (
        "from pathlib import Path; from pixforge import catalog; "
        "from pixforge.files import read_image; from pixforge.neural import Engine; "
        "import time,sys; catalog.MODELS=Path(sys.argv[1]); "
        "eng=Engine('gpu'); im=read_image(sys.argv[2]); t=time.perf_counter(); "
        "res=eng.upscale(im,'span',2,1,lambda *_: None); print(time.perf_counter()-t); res.save(sys.argv[3]); eng.reset()"
    )
    elapsed = subprocess.check_output(
        [old / "runtime/python.exe", "-B", "-c", code, catalog.models_dir(), source, old_png],
        cwd=old, text=True, timeout=60,
    )
    engine = Engine("gpu")
    try:
        im = Image.open(source).convert("RGBA")
        start = perf_counter()
        result = engine.upscale(im, "span", 2, 1, lambda *_: None)
        seconds = perf_counter() - start
        provider = engine.backend
        result.save(new_png)
    finally:
        engine.reset()
    lhs = np.asarray(Image.open(old_png), dtype=np.int16)
    rhs = np.asarray(Image.open(new_png), dtype=np.int16)
    delta = np.abs(lhs - rhs)
    report = dict(case="synthetic UI fixture", model="SPAN 2x", provider=provider,
                  max_channel_delta=int(delta.max()), mean_channel_delta=float(delta.mean()),
                  alpha_equal=bool(np.array_equal(lhs[:, :, 3], rhs[:, :, 3])),
                  old_seconds=float(elapsed.strip().splitlines()[-1]), rc_seconds=seconds)
    print(json.dumps(report))
    (outputs / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
