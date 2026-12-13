"""Taşınabilir kaynak paketi ve içerik adresli, kayıpsız çıktı önbelleği."""

from pathlib import Path
from copy import deepcopy
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile, ZIP_STORED
import hashlib
import shutil
import json
import os
import re
import stat
from time import time
import cv2
import numpy as np
from .files import EXT, load_json, read_image
from .model_store import model_lock
from . import __version__
from .catalog import HOME, CATALOG, location

PATH_FIELDS = {
    "file",
    "layer_file",
    "guard_file",
    "light_file",
    "bg",
    "reference",
    "depthmap",
    "workflow",
    "generation_mask",
    "lut",
    "shield",
    "R_file",
    "G_file",
    "B_file",
    "A_file",
}
MAX_BYTES = 3 * 2**30


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stamp(step):
    out = deepcopy(step)
    out["weights"] = {
        v: CATALOG[v].sha if v in CATALOG else v
        for v in (step.get(k) for k in ("model", "first", "second", "task", "source", "method", "op"))
        if isinstance(v, str) and (v in CATALOG or v.startswith(("pt-", "user-")))
    }
    from .semantic import required as segmentation

    required = segmentation(step.get("source"))
    if step.get("guard_face"):
        required.append("parse")
    if step.get("mode") == "pixl":
        required.extend(["pixlrelight_renderer_int4", "pixldata"])
    if step["op"] == "face":
        required += ["yunet", "face" if step.get("method") == "gfpgan" else "general"]
    if step.get("protect_faces") or step.get("source") in ("skin", "faces", "hair", "clothes"):
        required.append("yunet")
    if step.get("source") in ("clothes", "hair"):
        required.append("portrait")
    if (step["op"] in ("light", "depth") and not step.get("depthmap")
        and (step.get("mode") == "relight" or step["op"] == "depth" and not step.get("existing"))):
        required.append("depth")
    if step.get("guide_fill") and step.get("zone") == "expand":
        required.append("lama")
    if step["op"] == "letters" and step.get("method") == "lama":
        required.append("lama")
    if step["op"] == "geometry" and step.get("smart"):
        required.append("u2netp")
    if step.get("source") == "background":
        required.append("u2netp")
    if step.get("layer_source") in {"file", "person", "face"}:
        required.append("yunet")
    if step["op"] in ("up", "enhance") and not step.get("model"):
        required.append("general")
    if step["op"] in ("smart", "up") and (step["op"] == "smart" or step.get("model", "auto") == "auto"):
        required.extend(("general", "anime", "art", "swin", "jpeg", "span", "dat", "mosr", "plk", "u2netp", "yunet", "denoise", "face"))
    out["weights"].update({key: CATALOG[key].sha for key in required})
    return out


def model_versions(steps):
    return [stamp(step)["weights"] for step in steps]


def changed_model_versions(data):
    changed = set()
    for stack, field in (("steps", "weights"), ("redo", "redo_weights")):
        recorded = data.get(field)
        if not isinstance(recorded, list):
            continue
        for before, after in zip(recorded, model_versions(data.get(stack, []))):
            if isinstance(before, dict):
                changed.update(key for key, value in before.items() if key in after and after[key] != value)
    return changed


def checkpoint_key(image, steps, signature=None, backends=()):
    """Cache expensive results only with a validated identity for the input."""
    if not signature or any(s["op"] == "comfy" for s in steps):
        return None
    if image.width * image.height <= 16_000_000 and any(
        s.get("mode") == "hybrid" and s["op"] == "mask" for s in steps
    ):
        try:
            key = freeze(image)
            if key:
                return {"png": key, "inputs": signature, "backends": list(backends)}
        except (OSError, ValueError):
            return None
    return None


def stored_render(record, source, steps, device="auto"):
    if not isinstance(record, dict) or any(s["op"] == "comfy" for s in steps):
        return None
    signature = dependencies(source, steps, device)
    if signature and signature == record.get("inputs"):
        return thaw(record.get("png"))
    return None


def fingerprint(path):
    path = Path(path)
    if path.is_symlink() or str(path).startswith(("//", chr(92) * 2)):
        raise ValueError("Local render dependency")
    before = path.stat()
    digest = sha(path)
    after = path.stat()
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_size, after.st_mtime_ns, after.st_ctime_ns
    ):
        raise OSError("Render dependency changed")
    return digest


def dependencies(source, steps, device="auto"):
    from .hardware import adapters, preferred
    from importlib.metadata import version, PackageNotFoundError

    try:
        document = deepcopy(steps)
        weights = {}
        ocr = {}
        for step in document:
            for field in PATH_FIELDS:
                if step.get(field):
                    step[field] = fingerprint(step[field])
            if step.get("op") == "letters":
                from .letters import ROOT, DIGESTS

                for lang in DIGESTS:
                    path = ROOT / (lang + ".traineddata")
                    ocr[lang] = fingerprint(path) if path.is_file() else None
            if step.get("hidden"):
                continue
            for key in stamp(step)["weights"]:
                if key not in weights:
                    try:
                        path = location(key)
                        weights[key] = fingerprint(path) if path.is_file() else None
                    except (ValueError, KeyError, FileNotFoundError):
                        weights[key] = None
        runtimes = {}
        for name in ("onnxruntime-directml", "numpy", "Pillow", "opencv-python-headless"):
            try:
                runtimes[name] = version(name)
            except PackageNotFoundError:
                runtimes[name] = None
        data = dict(
            source=fingerprint(source), chain=document, weights=weights, version=__version__,
            device=device, adapter=adapters().get(preferred()) if device != "cpu" else None,
            runtimes=runtimes, ocr=ocr,
            cuda_python=os.getenv("PIXFORGE_CUDA_PYTHON"), cuda_ort=os.getenv("PIXFORGE_CUDA_ORT"),
            torch_python=os.getenv("PIXFORGE_TORCH_PYTHON"),
        )
        return hashlib.sha256(json.dumps(data, sort_keys=True, allow_nan=False).encode("utf8")).hexdigest()
    except (OSError, TypeError, ValueError):
        return None


def checked(source, steps, device, render):
    """A render obtained across two different dependency states cannot be approved."""
    signature = dependencies(source, steps, device)
    if signature is None:
        raise ValueError("Eksik veya okunamayan proje varlığı / Missing or unreadable project asset")
    result = render()
    if signature != dependencies(source, steps, device):
        raise ValueError("İşlem sırasında kaynak, maske veya model değişti / Render inputs changed")
    return result, signature


class TabCache:
    """Keep recently viewed renders in RAM. Never use an old render for a changed input."""

    def __init__(self):
        self.entries = {}

    def store(self, path, steps, im, signature, device="auto"):
        self.entries.pop(path, None)
        if im is None or any(s["op"] == "comfy" for s in steps):
            return
        size = im.width * im.height * 4
        limit = 128 * 1024**2
        if not steps or not signature or size > limit:
            return
        while self.entries and sum(v[-1] for v in self.entries.values()) + size > limit:
            self.entries.pop(next(iter(self.entries)))
        self.entries[path] = (deepcopy(steps), signature, im, size)

    def get(self, path, steps, device="auto"):
        entry = self.entries.get(path)
        if not entry or entry[0] != steps or dependencies(path, steps, device) != entry[1]:
            return None
        return entry[2]


DEFAULT_CACHE_MB = 1024
RENDER_NAME = re.compile(r"[0-9a-f]{64}\.png")
STAGING_NAME = re.compile(r"(?:tmp[a-z0-9_]{8}|render-[a-z0-9_]{8})\.part")


def cache_mb(settings=None):
    if settings is None:
        try:
            settings = load_json(HOME / "settings.json")
        except (OSError, ValueError):
            settings = {}
    value = settings.get("cache_mb") if isinstance(settings, dict) else None
    return value if type(value) is int and 0 <= value <= 32768 else DEFAULT_CACHE_MB


def cache_root(name):
    root = HOME / name
    if root.is_symlink() or root.is_junction() or root.resolve().parent != HOME.resolve():
        raise ValueError("PixForge cache path")
    return root


def trim_renders(root, limit, *, keep=None, protected=()):
    # PixPack assets live in HOME/projects. A saved project can refer to them indefinitely.
    protected = {Path(path).resolve() for path in protected if path}
    entries = []
    total = 0
    for path in root.iterdir():
        try:
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                continue
            if STAGING_NAME.fullmatch(path.name) and info.st_mtime < time() - 86400:
                path.unlink()
            elif RENDER_NAME.fullmatch(path.name):
                total += info.st_size
                if path != keep and path not in protected:
                    entries.append((info.st_mtime_ns, path, info.st_size))
        except OSError:
            continue
    for _, path, size in sorted(entries):
        if total <= limit:
            break
        try:
            path.unlink()
            total -= size
        except OSError:
            continue
    return total


def prune(size=None, protected=()):
    """Apply the byte limit to disposable, content-addressed renders only."""
    dest = cache_root("render-cache")
    if not dest.is_dir():
        return 0
    with model_lock(dest / "render-cache"):
        return trim_renders(dest, (cache_mb() if size is None else size) * 2**20, protected=protected)


def freeze(im):
    limit = cache_mb() * 2**20
    if not limit:
        return None
    dest = cache_root("render-cache")
    dest.mkdir(exist_ok=True, parents=True)
    with model_lock(dest / "render-cache"):
        f = NamedTemporaryFile(dir=dest, prefix="render-", suffix=".part", delete=False)
        try:
            with f:
                im.save(f, format="PNG", compress_level=2)
            size = Path(f.name).stat().st_size
            if size > limit:
                return None
            key = sha(f.name)
            target = dest / (key + ".png")
            if target.is_file() and not target.is_symlink() and sha(target) == key:
                os.utime(target, None)
                trim_renders(dest, limit, keep=target)
                return key
            if trim_renders(dest, limit - size) > limit - size:
                return None
            os.replace(f.name, target)
            return key
        finally:
            Path(f.name).unlink(missing_ok=True)


def thaw(key):
    if not isinstance(key, str) or not re.fullmatch("[0-9a-f]{64}", key):
        return None
    try:
        path = cache_root("render-cache") / (key + ".png")
        if not path.is_file() or path.is_symlink() or sha(path) != key:
            return None
        os.utime(path, None)
        return read_image(path)
    except (OSError, ValueError, MemoryError):
        return None


def map_paths(data, convert):
    data["paths"] = [convert(p, "source") for p in data["paths"]]
    groups = [data, *data.get("individual", {}).values()]
    for g in groups:
        for s in g.get("steps", []) + g.get("redo", []):
            for k in PATH_FIELDS:
                if s.get(k):
                    s[k] = convert(s[k], k)


def pack(filename, state, result, tick):
    """Never package an executable model or a project-supplied relative destination."""
    target = Path(filename)
    if target.suffix.lower() != ".pixpack" or target.is_symlink():
        raise ValueError("*.pixpack")
    data = deepcopy(state)
    data.pop("snapshot", None)
    data.pop("preview_key", None)
    files = {}

    def include(src, kind):
        if src in files:
            return files[src]
        p = Path(src)
        ext = p.suffix.lower()
        if not p.is_file() or p.is_symlink() or ext not in (EXT | {".cube", ".json"}):
            raise ValueError("Kaynak eksik / Missing source · " + p.name)
        files[src] = f"media/{len(files):05d}{ext}"
        return files[src]

    map_paths(data, include)
    if sum(Path(p).stat().st_size for p in files) + result.width * result.height * 5 > MAX_BYTES:
        raise ValueError("PixPack ≤ 3 GiB")
    tmp = NamedTemporaryFile(dir=target.parent, suffix=".part", delete=False)
    try:
        with tmp, ZipFile(tmp, "w", compression=ZIP_STORED) as z:
            for n, (src, arc) in enumerate(files.items()):
                tick(n / (len(files) + 1), Path(src).name)
                z.write(src, arc)
            with z.open("render.png", "w", force_zip64=True) as f:
                result.save(f, format="PNG", compress_level=2)
            cfg = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf8")
            if len(cfg) > 16_000_000:
                raise ValueError("JSON > 16 MB")
            z.writestr("project.json", cfg)
        tick(0.99, "PixPack")
        os.replace(tmp.name, target)
        return str(target)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def unpack(filename, tick):
    cache = cache_root("projects")
    cache.mkdir(exist_ok=True, parents=True)
    target = cache / sha(filename)
    with ZipFile(filename) as z:
        members = z.infolist()
        names = set(z.namelist())
        if (
            len(members) > 50500
            or len(names) != len(members)
            or sum(x.file_size for x in members) > MAX_BYTES
            or z.getinfo("project.json").file_size > 16_000_000
        ):
            raise ValueError("PixPack · manifest")
        data = json.loads(z.read("project.json"))
        if not isinstance(data, dict) or data.get("version") != 1 or "render.png" not in names:
            raise ValueError("PixPack v1")
        selected = {"render.png"}

        def local(arc, kind):
            if not re.fullmatch(r"media/[0-9]{5}\.[a-z0-9]+", arc) or arc not in names:
                raise ValueError("PixPack · media")
            suffix = Path(arc).suffix
            if suffix not in (EXT if kind == "source" else EXT | {".cube", ".json"}):
                raise ValueError("PixPack · format")
            selected.add(arc)
            return str(target / Path(arc).name)

        map_paths(data, local)
        def valid_media():
            if not target.is_dir() or target.is_symlink() or target.is_junction() or target.resolve().parent != cache.resolve():
                return False
            import zlib

            for arc in selected:
                file = target / Path(arc).name
                info = z.getinfo(arc)
                if not file.is_file() or file.is_symlink() or file.stat().st_size != info.file_size:
                    return False
                crc = 0
                with file.open("rb") as f:
                    while block := f.read(1024**2):
                        crc = zlib.crc32(block, crc)
                if crc != info.CRC:
                    return False
            return True

        if not target.exists():
            with TemporaryDirectory(dir=cache) as tmp:
                new = Path(tmp) / "media"
                new.mkdir()
                for n, arc in enumerate(sorted(selected)):
                    tick(n / len(selected), "PixPack")
                    with z.open(arc) as src, (new / Path(arc).name).open("xb") as dst:
                        shutil.copyfileobj(src, dst, 1024**2)
                try:
                    new.rename(target)
                except FileExistsError:
                    pass  # A second process extracted the same content; validate it below.
        if not valid_media():
            raise ValueError("PixPack · çıkarılan dosya değişmiş / extracted asset changed")
        return data, read_image(target / "render.png")


def duplicates(paths, tick):
    exact = {}
    values = []
    found = []
    for n, path in enumerate(paths):
        tick(n / len(paths), Path(path).name)
        try:
            digest = sha(path)
            if digest in exact:
                found.append(("=", exact[digest], path))
                continue
            exact[digest] = path
            im = read_image(path).convert("RGB").resize((32, 32))
            arr = np.float32(im)
            p = cv2.dct(cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY))[:8, :8].ravel()[1:]
            code = int.from_bytes(np.packbits(p > np.median(p)).tobytes(), "big")
            color = arr.mean((0, 1))
            for old, avg, src in values:
                if (code ^ old).bit_count() <= 5 and np.linalg.norm(color - avg) < 30:
                    found.append(("≈", src, path))
                    break
            values.append((code, color, path))
        except (OSError, ValueError, MemoryError):
            found.append(("!", path, ""))
    return found
