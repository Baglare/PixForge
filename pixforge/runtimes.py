"""Isolated Windows runtimes from pinned official Python and PyTorch artifacts."""

import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic
from zipfile import ZipFile

from . import catalog, model_store
from .catalog import runtime_storage
from .files import load_json, write_json
from .model_store import Resource, fetch, model_lock

PROFILES = {"cpu": "PyTorch · CPU", "cu130": "PyTorch · NVIDIA CUDA 13"}
PYTHON = {
    "name": "python-3.14.3-embed-amd64.zip",
    "url": "https://www.python.org/ftp/python/3.14.3/python-3.14.3-embed-amd64.zip",
    "sha": "ad4961a479dedbeb7c7d113253f8db1b1935586b73c27488712beec4f2c894e6",
    "bytes": 12_023_245,
}


ORT_GPU = Resource(
    "https://files.pythonhosted.org/packages/b9/58/d5c8662e1ca5a5ce06ae202dc9c92959f2cd1f4491c2c1fd80297edd7cf3/"
    "onnxruntime_gpu-1.32.0-cp314-cp314-win_amd64.whl",
    "03905e264ed72ac091b8b77acbfa7cc191cedf912c27c6fd26ee25e7b877b53b",
    158_530_311,
    "onnxruntime_gpu-1.32.0-cp314-cp314-win_amd64.whl",
)


def downloads():
    return runtime_storage() / "runtimes" / "downloads"


def required_bytes(size):
    return size * 3 + 300_000_000


def files(profile):
    manifest = json.loads(Path(__file__).with_name("runtimes.json").read_text(encoding="utf8"))
    return [PYTHON, *manifest["common"], *manifest[profile]]


def root(profile):
    if profile not in PROFILES:
        raise ValueError(profile)
    return runtime_storage() / "runtimes" / ("torch-2.10.0-spandrel-0.4.2-" + profile)


def installed(profile):
    if not isinstance(profile, str) or profile not in PROFILES:
        return False
    path = root(profile)
    try:
        marker = load_json(path / "pixforge-runtime.json")
        return (isinstance(marker, dict) and marker.get("profile") == profile
                and (path / "python.exe").is_file()
                and (path / "site-packages/torch/__init__.py").is_file())
    except (OSError, ValueError):
        return False


def activate(profile):
    if installed(profile):
        os.environ["PIXFORGE_TORCH_PYTHON"] = str(root(profile) / "python.exe")
        return True
    return False


def unpack(file, folder, tick):
    with ZipFile(file) as z:
        entries = z.infolist()
        if len(entries) > 200000 or sum(f.file_size for f in entries) > 16 * 2**30:
            raise ValueError("Runtime archive size")
        for i, entry in enumerate(entries):
            path = PurePosixPath(entry.filename)
            parts = path.parts
            if (path.is_absolute() or ".." in parts or not parts
                or any(chr(92) in part or ":" in part or part.endswith((" ", ".")) for part in parts)
                or stat.S_ISLNK(entry.external_attr >> 16)):
                raise ValueError("Invalid runtime archive entry")
            if entry.is_dir():
                continue
            if parts[0].endswith(".data"):
                if len(parts) < 3 or parts[1] not in ("platlib", "purelib"):
                    continue
                parts = parts[2:]
            dest = folder.joinpath(*parts)
            if not dest.resolve().is_relative_to(folder.resolve()):
                raise ValueError("Invalid runtime archive path")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if i % 20 == 0:
                tick(i / len(entries), file.name)
            with z.open(entry) as source, dest.open("xb") as target:
                while block := source.read(4 * 2**20):
                    target.write(block)
                    if entry.file_size > 16 * 2**20:
                        tick(i / len(entries), file.name)


def probe(folder, profile, tick):
    dev = "cuda" if profile == "cu130" else "cpu"
    code = ("import torch,spandrel,torchvision,safetensors,numpy; "
            f"v=torch.tensor([2.,3.],device={dev!r}); "
            "assert (v*v).cpu().tolist()==[4.,9.]; print(torch.__version__,v.device)")
    with TemporaryDirectory() as tmp:
        log = Path(tmp) / "probe"
        with log.open("wb") as output:
            proc = subprocess.Popen(
                [folder / "python.exe", "-I", "-B", "-c", code], cwd=folder,
                stdout=output, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            started = monotonic()
            try:
                while proc.poll() is None:
                    if monotonic() - started > 75:
                        raise TimeoutError(PROFILES[profile])
                    tick(0.98, PROFILES[profile])
                    try:
                        proc.wait(0.2)
                    except subprocess.TimeoutExpired:
                        pass
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(5)
        result = log.read_text(encoding="utf8", errors="replace").strip()
        if proc.returncode:
            raise RuntimeError(result[-1700:] or PROFILES[profile])
        return result


def install(profile, tick):
    from .hardware import adapters

    if profile == "cu130" and not any(v == 0x10DE for _, _, v in adapters().values()):
        raise ValueError("NVIDIA GPU required")
    dest = root(profile)
    assets = files(profile)
    size = sum(x["bytes"] for x in assets)
    cache = downloads()
    cache.mkdir(parents=True, exist_ok=True)
    with model_lock(dest):
        if dest.is_symlink() or dest.is_junction():
            raise ValueError("Runtime path")
        if installed(profile):
            try:
                return probe(dest, profile, tick)
            except (OSError, RuntimeError, TimeoutError):
                pass
        if shutil.disk_usage(cache).free < required_bytes(size):
            raise OSError("Yetersiz disk alanı / Insufficient runtime disk space")
        with TemporaryDirectory(dir=dest.parent, prefix="runtime-") as directory:
            stage = Path(directory) / "image"
            site = stage / "site-packages"
            site.mkdir(parents=True)
            for i, item in enumerate(assets):
                resource = Resource(item["url"], item["sha"], item["bytes"], item["name"])
                file = cache / item["name"]
                fetch(resource, file, lambda p, label: tick((i + p * 0.8) / (len(assets) + 1), label))
                unpack(file, stage if i == 0 else site,
                       lambda p, label: tick((i + 0.8 + p * 0.2) / (len(assets) + 1), label))
            (stage / "python314._pth").write_text("python314.zip\n.\nsite-packages\n", encoding="ascii")
            result = probe(stage, profile, tick)
            (stage / "pixforge-runtime.json").write_text(json.dumps({"profile": profile, "probe": result}), encoding="utf8")
            publish(stage, dest)
    return result


def publish(stage, dest):
    """Keep the previous environment in place until the candidate passes its probe."""
    backup = stage.parent / "previous"
    if dest.exists():
        dest.rename(backup)
    try:
        stage.rename(dest)
    except BaseException:
        if backup.exists():
            backup.rename(dest)
        raise


def lama_root():
    return runtime_storage() / "runtimes" / "lama-ort-1.32.0-cu130"


def activate_lama():
    dest = lama_root()
    if not installed("cu130") or not (dest / "pixforge-runtime.json").is_file() or not (
        dest / "onnxruntime/capi/onnxruntime_providers_cuda.dll"
    ).is_file():
        return False
    os.environ["PIXFORGE_CUDA_PYTHON"] = str(root("cu130") / "python.exe")
    os.environ["PIXFORGE_CUDA_ORT"] = str(dest)
    return True


def lama_download_bytes():
    return (
        ORT_GPU.limit
        + sum(x["bytes"] for x in files("cu130"))
        + model_store.resource("lama").limit
    )


def install_lama(tick):
    import numpy as np

    from .neural import Engine
    from .torch_bridge import cuda_fill

    install("cu130", lambda progress, label: tick(progress * 0.65, label))
    cache = downloads()
    model = model_store.download("lama", lambda progress, label: tick(0.65 + progress * 0.10, label))
    dest = lama_root()
    with model_lock(dest):
        if dest.is_junction():
            raise ValueError("Runtime path")
        if shutil.disk_usage(cache).free < required_bytes(ORT_GPU.limit):
            raise OSError("Yetersiz disk alanı / Insufficient runtime disk space")
        archive = fetch(ORT_GPU, cache / ORT_GPU.label,
                        lambda progress, label: tick(0.75 + progress * 0.12, label))
        with TemporaryDirectory(dir=dest.parent, prefix="runtime-") as directory:
            stage = Path(directory) / "ort"
            stage.mkdir()
            unpack(archive, stage, lambda progress, label: tick(0.87 + progress * 0.08, label))
            engine = Engine("gpu")
            try:
                pixels = np.full((512, 512, 4), 0.5, dtype=np.float32)
                pixels[:, :, 3] = 0
                pixels[232:280, 232:280, 3] = 1
                cuda_fill(engine, model, pixels, lambda *_: tick(0.97, "LaMa · ONNX CUDA"),
                          runtime=(root("cu130") / "python.exe", stage))
            finally:
                engine.reset()
            write_json(stage / "pixforge-runtime.json", {"profile": "lama-cu130", "ort": "1.32.0"})
            publish(stage, dest)
    return "LaMa · ONNX Runtime GPU 1.32.0 · CUDA 13 · 512 × 512 OK"
