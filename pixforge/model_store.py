"""Catalogue downloads and offline weights share the same validation and placement."""

from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
from tempfile import NamedTemporaryFile
from time import monotonic, time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZIP_STORED, ZipFile

from . import __version__, catalog

CHUNK = 256 * 1024
LICENSE_DIR = catalog.APP_DIR / "licenses"
# Reviewed weight licenses. A notice for the upstream code alone is insufficient.
REDISTRIBUTABLE = {
    "span": ("CC-BY-4.0-Legal.txt", "Helaman · ONNX conversion by kortique / Photoview-AI"),
    "plk": ("CC-BY-4.0-Legal.txt", "Philip Hofmann (Helaman) · ONNX conversion by kortique / Photoview-AI"),
    "mosr": ("CC-BY-4.0-Legal.txt", "Philip Hofmann (Helaman) · ONNX conversion by kortique / Photoview-AI"),
    "dat": ("CC-BY-4.0-Legal.txt", "Philip Hofmann (Helaman) · ONNX conversion by kortique / Photoview-AI"),
    "yunet": ("YuNet.txt", "OpenCV YuNet · Shiqi Yu"),
    "u2netp": ("U-2-Net.txt", "Xuebin Qin et al. · ONNX distributed by rembg"),
    "depth": ("Apache-2.0.txt", "Depth Anything V2 team · Small checkpoint, ONNX Community conversion"),
    "jpeg": ("CC-BY-4.0-Legal.txt", "Helaman · ONNX conversion by notaneimu"),
    "deblur": ("NAFNet.txt", "Megvii model · OpenCV Zoo ONNX conversion"),
    "portrait": ("MODNet.txt", "Zhanghan Ke et al. · HivisionIDPhotos ONNX via OpenPixels"),
    "plus": ("Real-ESRGAN.txt", "Xintao Wang · ONNX from kortique / Photoview-AI"),
}
STANDARD = ("span", "yunet", "u2netp", "jpeg", "depth")
EXTRA_NOTICES = {"u2netp": "rembg.txt", "portrait": "HivisionIDPhotos.txt"}


def license_files(keys):
    names = {REDISTRIBUTABLE[key][0] for key in keys}
    names.update(EXTRA_NOTICES[key] for key in keys if key in EXTRA_NOTICES)
    return names

GROUPS = {
    "Temel AI|Basic AI": ("span", "general", "u2netp", "yunet", "jpeg"),
    "Premium büyütme|Premium upscale": ("swin", "span", "plk", "dat", "mosr", "two", "plus"),
    "Restorasyon|Restoration": ("denoise", "deblur", "jpeg", "yunet", "face", "color"),
    "Segmentasyon|Segmentation": ("sam2", "biref", "parse", "garment", "portrait", "u2net"),
    "Işık ve derinlik|Lighting and depth": ("depth", "pixlrelight_renderer_int4"),
    "Oyun ve çizim|Game and art": ("dat", "swin", "art", "mosr", "span"),
    "Ticari kullanım|Commercial use": tuple(REDISTRIBUTABLE),
}
PAIRS = (("sam2", "sam2dec"), ("pixlrelight_renderer_int4", "pixldata"))


@dataclass(frozen=True)
class Resource:
    url: str
    sha: str
    limit: int
    label: str


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def resource(key):
    model = catalog.CATALOG[key]
    return Resource(model.url, model.sha, int(model.mb * 1_120_000), model.label)


def verified(key):
    path = catalog.location(key)
    try:
        return path.is_file() and not path.is_symlink() and file_sha(path) == catalog.CATALOG[key].sha
    except OSError:
        return False


def expand(keys):
    result = dict.fromkeys(keys)
    for pair in PAIRS:
        if any(key in result for key in pair):
            result.update(dict.fromkeys(pair))
    return tuple(result)


def part_path(target, digest):
    return target.with_name(f".{target.name}.{digest[:12]}.part")


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme != "https":
            raise ValueError("HTTPS gerekli / HTTPS required")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPEN = build_opener(SecureRedirect()).open


@contextmanager
def model_lock(target):
    target.parent.mkdir(parents=True, exist_ok=True)
    lock = target.with_name("." + target.name + ".lock")
    if target.is_symlink() or lock.is_symlink():
        raise ValueError("Model path · symlink")
    with lock.open("a+b") as stream:
        if os.name == "nt":
            from msvcrt import locking, LK_NBLCK, LK_UNLCK

            def change(acquire):
                stream.seek(0)
                locking(stream.fileno(), LK_NBLCK if acquire else LK_UNLCK, 1)
        else:
            from fcntl import flock, LOCK_NB, LOCK_EX, LOCK_UN

            def change(acquire):
                flock(stream.fileno(), LOCK_EX | LOCK_NB if acquire else LOCK_UN)

        try:
            change(True)
        except OSError as exc:
            raise ValueError("Model başka bir işlemde kullanılıyor / Model file is busy") from exc
        try:
            yield
        finally:
            change(False)


def fetch(item, target, progress, *, reinstall=False):
    """Publish only the exact pinned payload. A cancelled transfer leaves a resumable part."""
    with model_lock(target):
        if not reinstall and target.is_file() and file_sha(target) == item.sha:
            progress(1, item.label)
            return target
        part = part_path(target, item.sha)
        if part.is_symlink():
            raise ValueError("Download path · symlink")
        if part.exists() and part.stat().st_size > item.limit:
            part.unlink()
        offset = part.stat().st_size if part.is_file() else 0
        if offset and file_sha(part) == item.sha:
            os.replace(part, target)
            progress(1, item.label)
            return target
        if urlsplit(item.url).scheme != "https":
            raise ValueError("HTTPS gerekli / HTTPS required")
        headers = {"User-Agent": "PixForge/" + __version__, "Accept-Encoding": "identity"}
        progress(0, item.label)
        start = monotonic()
        start_offset = offset
        while True:
            segment = dict(headers)
            if item.limit >= 512 * 2**20:
                stop = min(item.limit, offset + 32 * 2**20) - 1
                segment["Range"] = f"bytes={offset}-{stop}"
            elif offset:
                segment["Range"] = f"bytes={offset}-"
            try:
                src = OPEN(Request(item.url, headers=segment), timeout=20)
            except HTTPError as exc:
                if exc.code != 416 or not offset:
                    raise
                exc.close()
                src = OPEN(Request(item.url, headers=headers), timeout=20)
            with src:
                if urlsplit(src.url).scheme != "https":
                    raise ValueError("HTTPS gerekli / HTTPS required")
                if src.status == 206:
                    span = re.fullmatch(r"bytes ([0-9]+)-([0-9]+)/([0-9]+)", src.headers.get("Content-Range", ""))
                    if not span or "Range" not in segment:
                        raise ValueError("Geçersiz indirme aralığı / Invalid download range")
                    first, last, total = map(int, span.groups())
                    if first != offset or not first <= last < total <= item.limit:
                        raise ValueError("Geçersiz indirme aralığı / Invalid download range")
                    end = last + 1
                elif src.status == 200:
                    offset = start_offset = 0
                    total = int(src.headers.get("Content-Length", 0))
                    if total < 0 or total > item.limit:
                        raise ValueError("Dosya çok büyük / File too large")
                    end = total
                else:
                    raise ValueError(f"HTTP {src.status}")
                received = offset
                with part.open("ab" if offset else "wb") as out:
                    while data := src.read(CHUNK):
                        received += len(data)
                        if received > (end or item.limit):
                            raise ValueError("Dosya çok büyük / File too large")
                        out.write(data)
                        speed = (received - start_offset) / max(0.001, monotonic() - start)
                        left = max(0, total - received)
                        eta = f" · {left / max(speed, 1):.0f} s" if total else ""
                        progress(min(0.99, received / (total or item.limit)),
                                 f"{item.label} · {speed/1e6:.1f} MB/s{eta}")
                    out.flush()
                    os.fsync(out.fileno())
                if end and received != end:
                    raise OSError("İndirme kesildi / Incomplete download")
            if not total or received == total:
                break
            offset = received
        if file_sha(part) != item.sha:
            part.unlink()
            raise ValueError("SHA-256 · İndirme doğrulanamadı / Download failed verification")
        os.replace(part, target)
        progress(1, item.label)
        return target


def clean_partials():
    """Keep interrupted transfers resumable for seven days; skip live writers."""
    from .runtimes import ORT_GPU, PROFILES, downloads, files
    from .portable import CHECKPOINT, COMFY_ARCHIVE, managed_comfy

    runtime_names = {item["name"] for profile in PROFILES for item in files(profile)}
    runtime_names.update((ORT_GPU.label, COMFY_ARCHIVE.label))
    known = (
        (catalog.models_dir(), {catalog.location(key).name for key in catalog.CATALOG}),
        (downloads(), runtime_names),
        (managed_comfy() / "ComfyUI/models/checkpoints", {CHECKPOINT.label}),
    )
    cutoff = time() - 7 * 86400
    for root, names in known:
        if not root.is_dir() or root.is_symlink() or root.is_junction():
            continue
        for path in root.glob(".*.part"):
            match = re.fullmatch(r"\.(.+)\.[0-9a-f]{12}\.part", path.name)
            if not match or match[1] not in names or path.is_symlink():
                continue
            try:
                if not path.is_file() or path.stat().st_mtime >= cutoff:
                    continue
                with model_lock(root / match[1]):
                    if not path.is_symlink() and path.stat().st_mtime < cutoff:
                        path.unlink()
            except (OSError, ValueError):
                continue


def download(key, progress, reinstall=False):
    return fetch(resource(key), catalog.location(key), progress, reinstall=reinstall)


def download_many(keys, progress):
    queue = expand(keys)
    for index, key in enumerate(queue):
        download(key, lambda v, text: progress((index + v) / len(queue), f"{index+1}/{len(queue)} · {text}"))


def notices(keys):
    lines = ["PixForge · Model notices", ""]
    for key in keys:
        model = catalog.CATALOG[key]
        license_file, author = REDISTRIBUTABLE[key]
        lines.extend([
            model.label, author, model.license, model.source, model.url,
            f"SHA-256 {model.sha}", f"See licenses/{license_file}", "",
        ])
    return "\n".join(lines)


def export_pack(dest, keys, tick):
    keys = expand(keys)
    if not keys or not set(keys) <= REDISTRIBUTABLE.keys():
        raise ValueError("Yeniden dağıtım izni doğrulanmalı / Redistribution rights required")
    with NamedTemporaryFile(dir=dest.parent, suffix=".part", delete=False) as tmp:
        stage = Path(tmp.name)
    try:
        with ZipFile(stage, "w", ZIP_STORED) as archive:
            for i, key in enumerate(keys):
                tick(i / len(keys), catalog.CATALOG[key].label)
                path = catalog.location(key)
                if not verified(key):
                    raise ValueError("SHA-256 · " + key)
                with archive.open("models/" + path.name, "w") as writer, path.open("rb") as reader:
                    if copy_hash(reader, writer, resource(key).limit, tick, key) != resource(key).sha:
                        raise ValueError("SHA-256 · " + key)
            archive.writestr("MODELS.txt", notices(keys))
            for name in sorted(license_files(keys)):
                archive.write(LICENSE_DIR / name, "licenses/" + name)
        os.replace(stage, dest)
    finally:
        stage.unlink(missing_ok=True)


def copy_hash(src, dst, limit, tick, label):
    digest = hashlib.sha256()
    size = 0
    while block := src.read(CHUNK):
        size += len(block)
        if size > limit:
            raise ValueError("Dosya çok büyük / File too large")
        digest.update(block)
        dst.write(block)
        tick(min(0.99, size / limit), label)
    return digest.hexdigest()


def import_pack(source, tick):
    # Recognize only catalogue names and copy into temporary files. No ZIP extraction.
    names = {"models/" + catalog.location(k).name: k for k in catalog.CATALOG}
    with ZipFile(source) as archive:
        entries = archive.infolist()
        if len(entries) > len(names) + 20 or len({x.filename for x in entries}) != len(entries):
            raise ValueError("Model paketi / Model pack")
        selected = []
        allowed_docs = {"licenses/" + name for name in license_files(REDISTRIBUTABLE)} | {"MODELS.txt"}
        for entry in entries:
            if entry.filename in allowed_docs and entry.file_size <= 100_000:
                continue
            key = names.get(entry.filename)
            if not key or entry.file_size > resource(key).limit or entry.flag_bits & 1:
                raise ValueError("Geçersiz paket girdisi / Invalid package entry")
            selected.append((key, entry))
        if not selected:
            raise ValueError("Paket model içermiyor / No models in pack")
        # Verify the complete set before exposing any new weight to inference.
        from tempfile import TemporaryDirectory

        root = catalog.models_dir()
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="pack-", dir=root) as folder:
            for i, (key, entry) in enumerate(selected):
                with archive.open(entry) as src, (Path(folder) / key).open("wb") as dst:
                    progress = lambda v, label: tick((i + v) / len(selected), label)
                    if copy_hash(src, dst, resource(key).limit, progress, key) != resource(key).sha:
                        raise ValueError("SHA-256 · " + key)
            for key, _ in selected:
                target = catalog.location(key)
                with model_lock(target):
                    if not verified(key):
                        os.replace(Path(folder) / key, target)
    return len(selected)


def configure_storage(target, tick, *, copy_existing):
    from .files import write_json

    target = Path(target).resolve(strict=True)
    if not target.is_dir() or target.drive.startswith(chr(92) * 2):
        raise ValueError("Yerel klasör gerekli / Local directory required")
    current = catalog.storage().resolve()
    if current == target:
        return
    if copy_existing:
        if target.is_relative_to(current / "models") or target.is_relative_to(current / "torch"):
            raise ValueError("Model klasörünün dışında bir depo seçin / Choose a folder outside the model store")
        for name in ("models", "torch"):
            srcdir = current / name
            destdir = target / name
            if destdir.is_symlink() or destdir.resolve().parent != target:
                raise ValueError("Model path · junction")
            destdir.mkdir(exist_ok=True)
            for path in srcdir.iterdir() if srcdir.is_dir() else ():
                if path.is_symlink() or not path.is_file() or path.suffix not in {
                    ".onnx", ".data", ".json", ".pt", ".pth", ".safetensors"
                }:
                    continue
                tick(0, path.name)
                dest = destdir / path.name
                with model_lock(dest):
                    if dest.exists():
                        if file_sha(path) != file_sha(dest):
                            raise FileExistsError(dest)
                        continue
                    with NamedTemporaryFile(dir=destdir, delete=False) as staged:
                        tmp = Path(staged.name)
                    try:
                        shutil.copyfile(path, tmp)
                        if file_sha(path) != file_sha(tmp):
                            raise ValueError("SHA-256 · " + path.name)
                        os.replace(tmp, dest)
                    finally:
                        tmp.unlink(missing_ok=True)
    config = {"folder": str(target)}
    runtime_base = catalog.runtime_storage()
    if (runtime_base / "runtimes").is_dir():
        config["runtime_folder"] = str(runtime_base)
    write_json(catalog.HOME / "storage.json", config)
