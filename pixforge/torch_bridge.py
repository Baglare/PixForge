"""Yerel, güvenilen Spandrel ağırlıkları. Aynı model için tek izole süreç."""

from pathlib import Path
import hashlib
import os
import subprocess
import shutil
import tempfile
import time
import re
from PIL import Image
from .catalog import HOME, storage
from .files import write_json, load_json, read_image, RES

def store():
    return storage() / "torch"


def runtime():
    candidate = Path(os.environ.get("PIXFORGE_TORCH_PYTHON", ""))
    if not candidate.is_absolute() or not candidate.is_file():
        raise FileNotFoundError("PIXFORGE_TORCH_PYTHON · Python + PyTorch + Spandrel")
    return candidate


def models():
    out = {}
    for path in store().glob("pt-*.json"):
        if not re.fullmatch(r"pt-[0-9a-f]{64}", path.stem):
            continue
        try:
            meta = load_json(path)
            if meta["ext"] in (".pth", ".pt", ".safetensors") and path.with_suffix(meta["ext"]).is_file():
                out[path.stem] = meta
        except (OSError, KeyError, ValueError):
            pass
    return out


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


class Session:
    def __init__(self, key, *, cuda_python=None, cuda_ort=None):
        self.key = key
        self.label = "LaMa · CUDA" if cuda_python else "Spandrel · PyTorch"
        worker = "cuda_worker.py" if cuda_python else "torch_worker.py"
        self.log = tempfile.TemporaryFile(dir=HOME)
        self.proc = subprocess.Popen(
            [cuda_python or runtime(), "-I", "-B", Path(__file__).with_name(worker), "--serve"],
            stdin=subprocess.PIPE,
            stdout=self.log,
            stderr=self.log,
            cwd=HOME,
            env=dict(os.environ, PIXFORGE_CUDA_ORT=str(cuda_ort)) if cuda_ort else None,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(10)
        if not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        self.log.close()

    def submit(self, work, tick):
        self.proc.stdin.write((str(work) + "\n").encode("utf8"))
        self.proc.stdin.flush()
        started = time.monotonic()
        while not (work / "answer.json").is_file():
            if time.monotonic() - started > (120 if self.key[0] == "lama" else 3600):
                raise TimeoutError(self.label)
            if self.proc.poll() is not None:
                self.log.seek(0)
                raise RuntimeError(self.label + " · " + self.log.read().decode("utf8", "replace")[-730:])
            try:
                pct = float((work / "progress").read_text())
            except (ValueError, OSError):
                pct = 0.01
            tick(min(0.99, pct), self.label)
            time.sleep(0.05)


def cuda_fill(engine, path, data, tick=lambda *_: None, *, runtime=None):
    """One pinned LaMa graph, isolated from the DirectML runtime in the editor."""
    import numpy as np
    from .catalog import CATALOG

    executable, ort = runtime or (os.environ["PIXFORGE_CUDA_PYTHON"], os.getenv("PIXFORGE_CUDA_ORT"))
    python = Path(executable)
    if not python.is_absolute() or not python.is_file():
        raise FileNotFoundError("PIXFORGE_CUDA_PYTHON")
    token = ("lama", str(python), str(path), str(ort))
    engine.active = engine.session = None
    if engine.torch_session and (
        engine.torch_session.key != token or engine.torch_session.proc.poll() is not None
    ):
        engine.close_torch()
    if not engine.torch_session:
        engine.torch_session = Session(token, cuda_python=python, cuda_ort=ort)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        work = Path(tmp)
        np.save(work / "image.npy", np.ascontiguousarray(data.transpose(2, 0, 1)[None], np.float32))
        write_json(work / "request.json", dict(file=str(path.resolve()), sha=CATALOG["lama"].sha))
        try:
            engine.torch_session.submit(work, tick)
        except BaseException:
            engine.close_torch()
            raise
        out = np.load(work / "result.npy", allow_pickle=False)
        if out.shape != (3, 512, 512) or not np.isfinite(out).all() or out.min() < -1 or out.max() > 2:
            raise ValueError("LaMa · CUDA")
        engine.backend = "LaMa · ONNX CUDA"
        engine.last_run = time.monotonic()
        if ("lama", engine.backend) not in engine.used:
            engine.used.append(("lama", engine.backend))
        return out


def execute(path, tick, image=None, scale=1, tile=0, device="auto", session=None, half=False):
    HOME.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        work = Path(tmp)
        if image:
            if image.getchannel("A").getextrema()[0] == 0:
                from .assets import cleanup

                image = cleanup(image, dict(low=0, high=255, bleed=True))
            image.save(work / "src.png", compress_level=1)
        write_json(
            work / "request.json",
            dict(
                file=str(path.resolve()),
                scale=scale,
                tile=tile,
                device=device,
                inspect=image is None,
                half=half,
            ),
        )
        if session:
            try:
                session.submit(work, tick)
                return load_json(work / "answer.json"), read_image(work / "out.png")
            except BaseException:
                session.close()
                raise
        log = work / "worker.log"
        tick(0.01, "Spandrel · PyTorch")
        with log.open("wb") as f:
            proc = subprocess.Popen(
                [runtime(), "-I", "-B", Path(__file__).with_name("torch_worker.py"), work],
                stdin=subprocess.DEVNULL,
                stdout=f,
                stderr=f,
                cwd=work,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                while proc.poll() is None:
                    try:
                        pct = float((work / "progress").read_text())
                    except (ValueError, OSError):
                        pct = 0.01
                    tick(min(0.99, pct), "Spandrel · PyTorch")
                    time.sleep(0.1)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(10)
        if proc.returncode:
            raise RuntimeError("Spandrel · " + log.read_text(encoding="utf8", errors="replace")[-730:])
        return load_json(work / "answer.json"), read_image(work / "out.png") if image else None


def install(path, tick):
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in (".pth", ".pt", ".safetensors") or path.stat().st_size > 800_000_000:
        raise ValueError("PTH / PT / SAFETENSORS ≤ 800 MB")
    STORE = store()
    STORE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        local = Path(tmp) / ("model" + ext)
        shutil.copyfile(path, local)
        key = "pt-" + digest(local)
        if key in models():
            return key
        info, _ = execute(local, tick, device="cpu")
        info.update(ext=ext, label=f"{info['arch']} · {path.stem[:44]} · {info['scale']}×")
        local.replace(STORE / (key + ext))
        write_json(STORE / (key + ".json"), info)
        return key


def run(engine, key, im, scale, strength, tick, tile):
    meta = models().get(key)
    if not meta:
        raise ValueError("Spandrel · Model gerekli / Reimport model")
    path = store() / (key + meta["ext"])
    if "pt-" + digest(path) != key:
        raise ValueError("Spandrel SHA-256")
    engine.active = engine.session = None
    token = (key, engine.device, engine.half)
    if engine.torch_session and (
        engine.torch_session.key != token or engine.torch_session.proc.poll() is not None
    ):
        engine.close_torch()
    if not engine.torch_session:
        engine.torch_session = Session(token)
    try:
        info, output = execute(path, tick, im, scale, tile, engine.device, engine.torch_session, engine.half)
    except RuntimeError as exc:
        engine.close_torch()
        if engine.device != "auto" or "out of memory" not in str(exc).lower():
            raise
        info, output = execute(path, tick, im, scale, 64, "cpu")
    finally:
        engine.last_run = time.monotonic()
    engine.backend = "Spandrel · " + info["device"].upper()
    engine.used.append((key, engine.backend))
    engine.last_tile = info["tile"]
    engine.torch_info = info
    if output.size != (im.width * scale, im.height * scale):
        raise ValueError("Spandrel · size")
    if strength < 1:
        output = Image.blend(im.resize(output.size, RES.LANCZOS), output, strength)
    output.putalpha(im.getchannel("A").resize(output.size, RES.LANCZOS))
    return output
