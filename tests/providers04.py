"""Cross-provider validation. Use the application Python first, then an isolated CUDA Python with --cuda."""

import hashlib, json, time, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / ".local/lab04"
CACHE = D / "provider"
CACHE.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT))
from pixforge.catalog import CATALOG, location

cuda = "--cuda" in sys.argv
if cuda:
    import torch

    sys.path.insert(0, str(D / "ort"))
import onnxruntime as ort

report = D / "providers.json"
data = json.loads(report.read_text(encoding="utf8")) if report.exists() else {}


def prepare():
    from pixforge.files import read_image
    from pixforge.neural import Engine

    class Captured(Exception):
        pass

    def capture(key, arr, **kwargs):
        np.save(CACHE / (key + ".npy"), np.ascontiguousarray(arr.transpose(2, 0, 1)[None], dtype=np.float32))
        raise Captured

    e = Engine("cpu")
    e.predict = capture
    for task in [
        lambda: e.colorize(read_image(D / "astronaut.png"), 1),
        lambda: e.restore_faces(read_image(D / "astronaut.png"), 1, lambda *_: None, "gfpgan"),
        lambda: e.inpaint(read_image(D / "gen-source.png"), Image.open(D / "zone.png").convert("L")),
        lambda: e.upscale(read_image(D / "fantasy2-4.png"), "span", 4, 1, lambda *_: None),
        lambda: e.upscale(read_image(D / "fantasy2-4.png"), "deblur", 1, 1, lambda *_: None),
    ]:
        try:
            task()
        except Captured:
            pass


def run(key, provider):
    path = location(key)
    assert hashlib.sha256(path.read_bytes()).hexdigest() == CATALOG[key].sha
    opts = ort.SessionOptions()
    opts.log_severity_level = 3
    opts.enable_mem_pattern = False
    opts.intra_op_num_threads = 4
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.enable_profiling = True
    opts.profile_file_prefix = str(CACHE / f"{provider}-{key}")
    providers = ["CPUExecutionProvider"]
    if provider == "dml":
        from pixforge.hardware import preferred

        providers.insert(0, ("DmlExecutionProvider", {"device_id": str(preferred())}))
    if provider == "cuda":
        providers.insert(
            0,
            (
                "CUDAExecutionProvider",
                {
                    "device_id": "0",
                    "use_tf32": "0",
                    "gpu_mem_limit": str(5 * 1024**3),
                    "arena_extend_strategy": "kSameAsRequested",
                },
            ),
        )
    start = time.monotonic()
    session = ort.InferenceSession(path.read_bytes(), sess_options=opts, providers=providers)
    session.disable_fallback()
    inp = session.get_inputs()[0]
    a = np.load(CACHE / f"{key}.npy").astype(np.float16 if inp.type == "tensor(float16)" else np.float32)
    vals = []
    for i in range(2):
        b = session.run(None, {inp.name: a})[0].astype(np.float32)
        vals.append(round(time.monotonic() - start, 4))
        start = time.monotonic()
    profile = Path(session.end_profiling())
    ops = json.loads(profile.read_text(encoding="utf8"))
    placed = {}
    for row in ops:
        p = row.get("args", {}).get("provider")
        if p:
            placed[p] = placed.get(p, 0) + 1
    if provider == "cuda" and not placed.get("CUDAExecutionProvider"):
        raise RuntimeError("CUDA EP was not used")
    if provider == "dml" and not placed.get("DmlExecutionProvider"):
        raise RuntimeError("DML EP was not used")
    if not np.isfinite(b).all():
        raise ValueError("NaN")
    ref = CACHE / f"{key}-ref.npy"
    if provider == "cpu":
        np.save(ref, b)
    delta = np.abs(np.load(ref) - b)
    if key in ("face", "color", "lama"):
        rgb = b[0].transpose(1, 2, 0)
        if key == "face":
            rgb = (rgb + 1) * 127.5
        elif key == "color":
            # Save predicted chromatic channels for identical conversion in the host.
            np.save(CACHE / f"ab-{provider}.npy", rgb)
            rgb = None
        else:
            rgb *= 255
        if rgb is not None:
            Image.fromarray(np.rint(np.clip(rgb, 0, 255)).astype("uint8")).save(
                D / f"ep-{key}-{provider}.png"
            )
    return dict(
        version=ort.__version__,
        seconds=vals,
        operators=placed,
        mean_abs=float(delta.mean()),
        max_abs=float(delta.max()),
        input=str(a.dtype),
        shape=list(a.shape),
    )


if __name__ == "__main__":
    if not cuda:
        prepare()
    for key in ("span", "face", "color", "lama", "deblur"):
        for p in ["cuda"] if cuda else ["cpu", "dml"]:
            try:
                record = run(key, p)
            except Exception as ex:
                record = {"error": str(ex).replace(str(ROOT), "PixForge")[:300]}
            print(key, p, record, flush=True)
            data.setdefault(key, {})[p] = record
            report.write_text(json.dumps(data, indent=2), encoding="utf8")
