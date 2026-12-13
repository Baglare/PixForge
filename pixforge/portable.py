"""Kullanıcının seçtiği ComfyUI taşınabilir kurulumunu ayrı, yerel süreçte çalıştır."""

from pathlib import Path, PurePosixPath
import shutil
import os
import socket
import subprocess
import tempfile
import time

from .catalog import HOME, runtime_storage
from .comfy import request, options
from .files import write_json
from .model_store import Resource, fetch, model_lock


COMFY_VERSION = "0.48.0"
COMFY_ARCHIVE = Resource(
    "https://github.com/Comfy-Org/ComfyUI/releases/download/v0.48.0/ComfyUI_windows_portable_nvidia.7z",
    "66356e4e1bf2271f1198c52c6b4260ed6efbc7b606c951aac53df21ab41d3d08",
    2_049_102_226,
    "ComfyUI_windows_portable_nvidia.7z",
)
CHECKPOINT = Resource(
    "https://huggingface.co/ByteDance/SDXL-Lightning/resolve/c9a24f48e1c025556787b0c58dd67a091ece2e44/"
    "sdxl_lightning_4step.safetensors",
    "e0d996ee0013e79d9d3561f50fcafb9a17e3ff07b780358e3b66d67932c4d490",
    6_938_040_682,
    "sdxl_lightning_4step.safetensors",
)
CHECKPOINT_LICENSE = "https://huggingface.co/ByteDance/SDXL-Lightning"
COMFY_DISK = 12_000_000_000


def managed_comfy():
    return runtime_storage() / "runtimes" / f"comfy-{COMFY_VERSION}"


def comfy_paths(root):
    return root / "python_embeded/python.exe", root / "ComfyUI/main.py"


def archive_process(tar, args, tick):
    with tempfile.TemporaryFile(dir=HOME) as stdout, tempfile.TemporaryFile(dir=HOME) as stderr:
        process = subprocess.Popen(
            [tar, *args], stdout=stdout, stderr=stderr, stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            started = time.monotonic()
            while process.poll() is None:
                if time.monotonic() - started > 600:
                    raise TimeoutError("ComfyUI · tar")
                tick()
                time.sleep(0.2)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(10)
        if process.returncode:
            stderr.seek(0)
            raise OSError(stderr.read(4000).decode("utf8", "replace"))
        stdout.seek(0)
        data = stdout.read(20_000_001)
        if len(data) > 20_000_000:
            raise ValueError("ComfyUI · archive listing")
        return data.decode("utf8", "strict").splitlines()


def probe_comfy(root, tick, *, checkpoint=False):
    server = LocalServer()
    try:
        port = server.start(root, tick)
        version, checkpoints, _ = options(port)
        stats = request(port, "/system_stats")
        if version != COMFY_VERSION or not any(
            str(device.get("type", "")).lower() == "cuda" for device in stats.get("devices", [])
        ):
            raise RuntimeError("ComfyUI · NVIDIA CUDA doğrulanmadı / NVIDIA CUDA unverified")
        if checkpoint and CHECKPOINT.label not in checkpoints:
            raise RuntimeError("ComfyUI · checkpoint unavailable")
    finally:
        server.close()


def install_comfy(tick):
    from .hardware import adapters
    from .runtimes import downloads, publish

    tar = Path(os.environ.get("WINDIR", "C:/Windows")) / "System32/tar.exe"
    if not tar.is_file() or not any(v == 0x10DE for _, _, v in adapters().values()):
        raise ValueError("ComfyUI · Windows tar + NVIDIA GPU")
    HOME.mkdir(parents=True, exist_ok=True)
    dest = managed_comfy()
    cache = downloads()
    cache.mkdir(parents=True, exist_ok=True)
    with model_lock(dest):
        if dest.is_junction():
            raise ValueError("ComfyUI · runtime path")
        if (dest / "pixforge-runtime.json").is_file():
            probe_comfy(dest, tick)
            return dest
        if dest.exists():
            raise FileExistsError(dest)
        if shutil.disk_usage(cache).free < COMFY_DISK:
            raise OSError("ComfyUI · 12 GB")
        archive = fetch(COMFY_ARCHIVE, cache / COMFY_ARCHIVE.label,
                        lambda progress, label: tick(progress * 0.7, label))
        with tempfile.TemporaryDirectory(dir=dest.parent, prefix="runtime-") as directory:
            stage = Path(directory) / "comfy"
            stage.mkdir()
            names = archive_process(tar, ["-tf", archive], lambda: tick(0.72, "ComfyUI · archive"))
            attrs = archive_process(tar, ["-tvf", archive], lambda: tick(0.74, "ComfyUI · archive"))
            if (not names or len(names) != len(attrs)
                or any(row[0:1] not in ("d", "-") for row in attrs)):
                raise ValueError("ComfyUI · archive entries")
            for name in names:
                rel = PurePosixPath(name)
                if (not rel.parts or rel.is_absolute()
                    or any(part == ".." or "\\" in part or os.path.isreserved(part) for part in rel.parts)
                    or rel.parts[0] != "ComfyUI_windows_portable"):
                    raise ValueError("ComfyUI · archive path")
            archive_process(tar, ["-xf", archive, "-C", stage, "--no-same-owner", "--no-same-permissions"],
                            lambda: tick(0.78, "ComfyUI · extraction"))
            root = stage / "ComfyUI_windows_portable"
            probe_comfy(root, lambda progress, label: tick(0.8 + 0.18 * progress, label))
            write_json(root / "pixforge-runtime.json", {"comfy": COMFY_VERSION})
            publish(root, dest)
    return dest


def install_checkpoint(tick):
    dest = managed_comfy()
    if not (dest / "pixforge-runtime.json").is_file() or dest.is_symlink() or dest.is_junction():
        raise ValueError("Önce PixForge ComfyUI kurulumu / Install PixForge ComfyUI first")
    folder = dest / "ComfyUI/models/checkpoints"
    target = folder / CHECKPOINT.label
    if folder.resolve() != folder or not folder.is_dir():
        raise ValueError("ComfyUI · checkpoint path")
    with model_lock(dest):
        if not target.is_file() and shutil.disk_usage(folder).free < CHECKPOINT.limit + 300_000_000:
            raise OSError("SDXL · 7.24 GB")
        fetch(CHECKPOINT, target, lambda progress, label: tick(progress * 0.9, label))
        probe_comfy(dest, lambda progress, label: tick(0.9 + progress * 0.09, label), checkpoint=True)
    return dest


class LocalServer:
    def __init__(self):
        self.process = None
        self.data = None
        self.port = None

    def start(self, root, tick):
        if self.process is not None:
            self.close()
        root = Path(root).resolve()
        exe, main = comfy_paths(root)
        if not exe.is_file() or not main.is_file():
            raise ValueError("ComfyUI_windows_portable · python_embeded/python.exe + ComfyUI/main.py")
        HOME.mkdir(exist_ok=True)
        self.data = tempfile.TemporaryDirectory(prefix="comfy-", dir=HOME, ignore_cleanup_errors=True)
        work = Path(self.data.name)
        for sub in ("user", "temp", "input", "output"):
            (work / sub).mkdir()
        # A private port means the application never interrupts an existing user's queue.
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        args = [
            exe,
            "-B",
            "-s",
            main,
            "--listen",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--disable-auto-launch",
            "--disable-all-custom-nodes",
            "--disable-api-nodes",
            "--disable-metadata",
            "--lowvram",
            "--reserve-vram",
            "1.6",
            "--cache-none",
            "--database-url",
            "sqlite:///:memory:",
        ]
        for sub in ("user", "temp", "input", "output"):
            args.extend(["--" + sub + "-directory", work / sub])
        env = dict(os.environ, PYTHONUTF8="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        try:
            with (work / "server.log").open("wb") as log:
                self.process = subprocess.Popen(
                    args,
                    cwd=root,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    env=env,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            start = time.monotonic()
            while time.monotonic() - start < 150:
                tick(min(0.95, (time.monotonic() - start) / 70), "ComfyUI · 127.0.0.1")
                if self.process.poll() is not None:
                    raise RuntimeError(
                        (work / "server.log").read_text(encoding="utf8", errors="replace")[-1300:]
                    )
                try:
                    with socket.create_connection(("127.0.0.1", self.port), 0.3):
                        pass
                    if "system" in request(self.port, "/system_stats"):
                        return self.port
                except OSError:
                    pass
                time.sleep(0.35)
            raise TimeoutError("ComfyUI · 150 s")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(10)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(5)
            self.process = None
        if self.data:
            self.data.cleanup()
            self.data = None
        self.port = None
