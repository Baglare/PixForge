"""Tek iş parçacığında, tek açık ONNX oturumuyla yerel çıkarım."""

import hashlib
import os
from math import ceil
import time
from pathlib import Path
import shutil
import tempfile

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from .catalog import CATALOG, models_dir, location
from .files import check_size, Cancelled, RES
from .hardware import preferred, adapters, usage


def byte(a):
    return np.clip(np.rint(a), 0, 255).astype(np.uint8)


def normal(a):
    if not np.isfinite(a).all() or np.ptp(a) < 1e-6:
        raise ValueError("Model sabit çıktı verdi / Flat model output")
    return (a - a.min()) / np.ptp(a)


def verify(key):
    path = location(key)
    if not path.is_file():
        raise FileNotFoundError(f"Modeller → {CATALOG[key].label if key in CATALOG else key} · İndir / Download")
    with path.open("rb") as file:
        sha = hashlib.file_digest(file, "sha256").hexdigest()
    if (key in CATALOG and sha != CATALOG[key].sha) or (
        key.startswith("user-") and not sha.startswith(key[5:21])
    ):
        raise ValueError("SHA-256 · Modeli yeniden kurun / Reinstall model")
    return path


def open_session(path, gpu, *, strict=False):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 4
    opts.enable_mem_pattern = False
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.log_severity_level = 3
    providers = ["CPUExecutionProvider"]
    if gpu:
        providers.insert(0, ("DmlExecutionProvider", {"device_id": str(preferred())}))
        if strict:
            providers = providers[:1]
            opts.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
    # Reading bytes also prevents loading external data files for custom models.
    graph = Path(path).read_bytes()
    if path.name == "pixlrelight_renderer_int4.onnx" and path == location("pixlrelight_renderer_int4"):
        # Only the pinned graph can reference the verified sidecar.
        side = verify("pixldata")
        if side.is_symlink() or path.is_symlink():
            raise ValueError("PIXLRelight · symlink")
        graph = str(path)
    session = ort.InferenceSession(graph, sess_options=opts, providers=providers)
    session.disable_fallback()
    return session


def import_sr(path):
    path = Path(path)
    if path.stat().st_size > 300_000_000:
        raise ValueError("ONNX ≤ 300 MB")
    MODELS = models_dir()
    MODELS.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=MODELS, suffix=".part", delete=False) as f:
        tmp = Path(f.name)
    try:
        shutil.copyfile(path, tmp)
        sess = open_session(tmp, False)
        (inp,) = sess.get_inputs()
        if (
            len(inp.shape) != 4
            or inp.shape[1] != 3
            or inp.type != "tensor(float)"
            or any(isinstance(n, int) for n in inp.shape[2:])
        ):
            raise ValueError("RGB NCHW float32 · dynamic H/W")
        sample = sess.run(None, {inp.name: np.full((1, 3, 32, 32), 0.5, np.float32)})[0]
        if sample.shape not in [(1, 3, 64, 64), (1, 3, 128, 128)] or not np.isfinite(sample).all():
            raise ValueError("RGB 2× / 4×")
        with tmp.open("rb") as file:
            sha = hashlib.file_digest(file, "sha256").hexdigest()
        dest = MODELS / ("user-" + sha[:16] + "-" + path.stem[:48] + ".onnx")
        tmp.replace(dest)
        return dest.stem
    finally:
        tmp.unlink(missing_ok=True)


def memory_error(exc):
    return isinstance(exc, MemoryError) or any(
        s in str(exc).lower()
        for s in ("out of memory", "allocate", "8007000e", "out of resource", "bad alloc")
    )


def tile_edge(key, free, requested=0):
    limit = {
        "two": 160,
        "plus": 160,
        "swin": 128,
        "dat": 192,
        "plk": 192,
        "mosr": 192,
        "jpeg": 128,
        "denoise": 256,
        "deblur": 320,
    }.get(key, 384)
    if requested:
        return min(limit, requested)
    budget = (
        128
        if free is None
        else 64
        if free < 950
        else 128
        if free < 1850
        else 192
        if free < 3000
        else 256
        if free < 4600
        else 384
    )
    return min(limit, budget)


class Engine:
    def __init__(self, device="auto"):
        self.device = device
        self.reset()

    def close_torch(self):
        if getattr(self, "torch_session", None):
            self.torch_session.close()
        self.torch_session = None

    def reset(self):
        self.close_torch()
        self.half = False
        self.selection_cache = None
        self.session = self.active = None
        self.backend = ""
        self.failed = set()
        self.free = None
        self.last_run = 0
        self.last_tile = 0
        self.last_probe = 0
        self.used = []

    def expire(self, seconds=40):
        if (
            self.session is not None or self.torch_session is not None
        ) and time.monotonic() - self.last_run >= seconds:
            self.reset()
            return True
        return False

    def _load(self, key):
        self.close_torch()
        if self.active == (key, self.device):
            return
        self.session = self.active = None
        path = verify(key)
        available = "DmlExecutionProvider" in ort.get_available_providers()
        self.free = usage()[1] if self.device != "cpu" and available else None
        self.last_probe = time.monotonic()
        gpu = available and self.device != "cpu" and key not in self.failed
        if (
            self.free is not None
            and self.free < {"biref": 3500, "deblur": 1450, "face": 1450}.get(key, 730)
            and self.device == "auto"
        ):
            gpu = False
        # This FP16 GFPGAN graph silently changed skin tone on DirectML in the reference test.
        # DDColor also produced a strong colour cast. Quantized LaMa cannot initialize.
        if key == "biref":
            import psutil

            if psutil.virtual_memory().available < 10 * 2**30:
                raise MemoryError(
                    "BiRefNet için 10 GiB boş RAM gerekli. MODNet veya U²-Net P deneyin. / Free 10 GiB of RAM or try MODNet or U²-Net P."
                )
        cpu_only = key in (
            "lama",
            "face",
            "color",
            "parse",
            "garment",
            "sam2",
            "sam2dec",
            "pixlrelight_renderer_int4",
        )
        if cpu_only:
            gpu = False
        if self.device == "gpu" and not gpu and not cpu_only:
            raise RuntimeError("DirectML kullanılamıyor / unavailable")
        try:
            self.session = open_session(path, gpu)
        except Exception:
            if not gpu or self.device == "gpu":
                raise
            self.failed.add(key)
            self.session = open_session(path, False)
        if "DmlExecutionProvider" in self.session.get_providers():
            self.backend = "DirectML · " + adapters().get(preferred(), ("GPU",))[0]
        elif self.device == "gpu" and not cpu_only:
            raise RuntimeError("DirectML kullanılamıyor / unavailable")
        else:
            self.backend = "CPU"
        self.active = key, self.device
        self.last_run = time.monotonic()

    def predict(self, key, a, *, shrink=False):
        self._load(key)
        inp = self.session.get_inputs()[0]
        dtype = np.float16 if inp.type == "tensor(float16)" else np.float32
        data = np.ascontiguousarray(a.transpose(2, 0, 1)[None], dtype)
        try:
            out = self.session.run([self.session.get_outputs()[0].name], {inp.name: data})[0][0]
            if key in ("denoise", "deblur", "jpeg") and (out.min() < -2 or out.max() > 3):
                raise ValueError("Model aralık dışı / Invalid prediction range")
        except Exception as exc:
            if shrink and memory_error(exc):
                raise
            if self.device != "auto" or self.backend == "CPU":
                raise
            self.failed.add(key)
            self.active = None
            return self.predict(key, a)
        if not np.isfinite(out).all() and self.device == "auto" and self.backend != "CPU":
            self.failed.add(key)
            self.active = None
            return self.predict(key, a)
        if not np.isfinite(out).all():
            raise ValueError("Geçersiz model çıktısı / Non-finite prediction")
        self.last_run = time.monotonic()
        if (key, self.backend) not in self.used:
            self.used.append((key, self.backend))
        return out.astype(np.float32, copy=False)

    def plane(self, im, key):
        size = {"depth": 518, "portrait": 512, "biref": 1024}.get(key, 320)
        x = np.asarray(im.convert("RGB").resize((size, size), RES.LANCZOS), np.float32) / 255
        if key == "portrait":
            x = x * 2 - 1
        else:
            if key not in ("depth", "biref"):
                x /= max(x.max(), 1 / 255)
            x = (x - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])
        out = self.predict(key, x).squeeze()
        if key == "biref":
            a = 1 / (1 + np.exp(-np.clip(out, -40, 40)))
        else:
            a = np.clip(out, 0, 1) if key == "portrait" else normal(out)
        return Image.fromarray(byte(a * 255)).resize(im.size, RES.LANCZOS)

    def upscale(self, im, key, scale, strength, tick, tile=0):
        w, h = im.size
        size = w * scale, h * scale
        check_size(size, 16)
        if key == "pixel":
            return im.resize(size, RES.NEAREST)
        if key == "lanczos" or strength == 0:
            return im.resize(size, RES.LANCZOS)
        if scale == 8:
            stage = self.upscale(im, key, 4, strength, lambda p, s: tick(p * 0.25, s), tile)
            return self.upscale(stage, key, 2, strength, lambda p, s: tick(0.25 + p * 0.75, s), tile)
        if key.startswith("pt-"):
            from .torch_bridge import run

            return run(self, key, im, scale, strength, tick, tile)
        if key in ("deblur", "denoise", "jpeg") and scale != 1:
            raise ValueError("Restoration · 1×")
        if (
            self.active == (key, self.device)
            and self.backend != "CPU"
            and time.monotonic() - self.last_probe > 2
        ):
            self.free = usage()[1]
            self.last_probe = time.monotonic()
        self._load(key)
        edge = tile_edge(key, self.free if self.backend != "CPU" else None, tile)
        while True:
            self.last_tile = edge
            try:
                return self._tiles(im, key, scale, strength, tick, edge)
            except Cancelled:
                raise
            except Exception as exc:
                if not memory_error(exc):
                    raise
                if edge > 64 and key != "deblur":
                    edge = max(64, edge // 2)
                elif self.device == "auto" and self.backend != "CPU":
                    self.failed.add(key)
                    edge = 128
                else:
                    raise MemoryError("Daha küçük bir görselle deneyin / Reduce dimensions") from exc
            # Drop traceback references and the previous GPU allocations before retrying.
            self.active = self.session = None
            self._load(key)

    def _tiles(self, im, key, scale, strength, tick, edge):
        w, h = im.size
        count = ceil(w / edge) * ceil(h / edge)
        size = w * scale, h * scale
        output = Image.new("RGB", size)
        # Reflect context around each tile. Discard the context after inference.
        pad = 32 if key in ("deblur", "denoise", "jpeg", "swin", "dat", "plk", "mosr") else 24
        n = 0
        for y in range(0, h, edge):
            for x in range(0, w, edge):
                tick(n / count, f"{self.backend}   {n+1}/{count}")
                tw, th = min(edge, w - x), min(edge, h - y)
                x0, y0 = max(0, x - pad), max(0, y - pad)
                patch = np.asarray(im.crop((x0, y0, min(w, x + tw + pad), min(h, y + th + pad))))
                raw = patch[:, :, :3].copy()
                hole = np.uint8(patch[:, :, 3] == 0)
                if hole.all():
                    n += 1
                    continue
                if hole.any():
                    # Never interpolate hidden matte colours into visible pixels.
                    _, idx = cv2.distanceTransformWithLabels(
                        hole, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
                    )
                    lut = np.zeros((int(idx.max()) + 1, 3), np.uint8)
                    lut[idx[hole == 0]] = raw[hole == 0]
                    raw = lut[idx]
                left, top = pad - (x - x0), pad - (y - y0)
                # REDS can return finite but wildly invalid predictions below its pooling window.
                align = 64 if key in ("jpeg", "swin") else 16 if key in ("denoise", "deblur") else 2
                width = ceil((tw + 2 * pad) / align) * align
                height = ceil((th + 2 * pad) / align) * align
                if key in ("swin", "deblur", "dat"):
                    # The exported SwinIR graph reshapes a square grid of full 64px windows.
                    height = width = 384 if key == "deblur" else 256 if key == "dat" else max(width, height)
                    left += (width - tw - 2 * pad) // 2
                    top += (height - th - 2 * pad) // 2
                right, bottom = width - left - raw.shape[1], height - top - raw.shape[0]
                patch = cv2.copyMakeBorder(raw, top, bottom, left, right, cv2.BORDER_REFLECT_101)
                rgb = self.predict(key, patch.astype(np.float32) / 255, shrink=True).transpose(1, 2, 0)
                ratio = rgb.shape[1] // patch.shape[1]
                allowed = (1,) if key in ("deblur", "denoise", "jpeg") else (2, 4)
                if ratio not in allowed or rgb.shape != (height * ratio, width * ratio, 3):
                    raise ValueError("RGB NCHW · Invalid scale")
                tile = Image.fromarray(byte(rgb * 255))
                if ratio != scale:
                    tile = tile.resize((patch.shape[1] * scale, patch.shape[0] * scale), RES.LANCZOS)
                px, py = (left + x - x0) * scale, (top + y - y0) * scale
                crop = tile.crop((px, py, px + tw * scale, py + th * scale))
                output.paste(crop, (x * scale, y * scale))
                n += 1
        if strength < 1:
            reference = im.resize(size, RES.LANCZOS).convert("RGB") if scale != 1 else im.convert("RGB")
            output = Image.blend(reference, output, strength)
        output.putalpha(im.getchannel("A").resize(size, RES.LANCZOS))
        tick(1, self.backend)
        return output

    def colorize(self, im, strength):
        check_size(im.size, 60)
        lab = cv2.cvtColor(np.asarray(im.convert("RGB"), np.float32) / 255, cv2.COLOR_RGB2LAB)
        grey = cv2.resize(lab, (512, 512), interpolation=cv2.INTER_AREA)
        grey[:, :, 1:] = 0
        ab = self.predict("color", cv2.cvtColor(grey, cv2.COLOR_LAB2RGB))
        lab[:, :, 1:] = cv2.resize(ab.transpose(1, 2, 0), im.size) * strength
        return Image.fromarray(byte(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB) * 255))

    def inpaint(self, im, mask, tick=None):
        bounds = mask.getbbox()
        if not bounds or mask.getextrema()[0] == 255:
            raise ValueError("Dolgu için alanı ve çevresini belirtin / Select a region with visible context")
        x0, y0, x1, y1 = bounds
        margin = max(64, max(x1 - x0, y1 - y0) // 2)
        box = (
            max(0, x0 - margin),
            max(0, y0 - margin),
            min(im.width, x1 + margin),
            min(im.height, y1 + margin),
        )
        crop = im.crop(box)
        alpha = mask.crop(box)
        x = np.asarray(crop.convert("RGB").resize((512, 512)), np.float32) / 255
        m = (np.asarray(alpha.resize((512, 512))) > 8).astype(np.float32)[:, :, None]
        data = np.concatenate((x * (1 - m), m), axis=2)
        out = None
        if self.device != "cpu" and os.getenv("PIXFORGE_CUDA_PYTHON") and "lama" not in self.failed:
            from .torch_bridge import cuda_fill

            path = verify("lama")
            try:
                out = cuda_fill(self, path, data, tick or getattr(self, "inference_tick", lambda *_: None))
            except (OSError, RuntimeError, ValueError, EOFError, MemoryError):
                self.close_torch()
                self.failed.add("lama")
        if out is None:
            out = self.predict("lama", data)
        result = im.copy()
        result.paste(
            Image.fromarray(byte(out.transpose(1, 2, 0) * 255)).resize(crop.size, RES.LANCZOS), box, alpha
        )
        return result

    def restore_faces(self, im, strength, tick, method="gentle", fidelity=0):
        check_size(im.size, 42)
        thumb = im.convert("RGB")
        thumb.thumbnail((1440, 1440))
        detector = cv2.FaceDetectorYN.create(str(verify("yunet")), "", thumb.size, 0.76, 0.3, 500)
        _, faces = detector.detect(cv2.cvtColor(np.asarray(thumb), cv2.COLOR_RGB2BGR))
        if faces is None:
            raise ValueError("Yüz bulunamadı / No face found")
        if method == "gentle":
            return self.face_detail(im, faces, thumb.size, strength, tick)
        base = np.array(im.convert("RGB"))
        template = np.float32([[192, 240], [319, 240], [256, 315], [202, 371], [311, 371]])
        feather = np.zeros((512, 512), np.uint8)
        cv2.ellipse(feather, (256, 280), (155, 193), 0, 0, 360, 255, -1)
        feather = cv2.GaussianBlur(feather, (0, 0), 20)
        for n, row in enumerate(faces):
            tick(n / len(faces), "YuNet · GFPGAN")
            pts = row[4:14].reshape(5, 2) * np.float32([im.width / thumb.width, im.height / thumb.height])
            matrix, _ = cv2.estimateAffinePartial2D(pts, template, method=cv2.LMEDS)
            if matrix is None:
                raise ValueError("Yüz hizalama / Alignment")
            face = cv2.warpAffine(base, matrix, (512, 512), borderMode=cv2.BORDER_REFLECT)
            face = self.predict("face", face.astype(np.float32) / 127.5 - 1)
            restored = byte((face.transpose(1, 2, 0) + 1) * 127.5)
            if fidelity:
                # Transfer detail back to the original low-frequency structure.
                source = cv2.warpAffine(base, matrix, (512, 512), borderMode=cv2.BORDER_REFLECT)
                change = cv2.GaussianBlur(restored.astype(np.float32) - source, (0, 0), 4)
                restored = byte(restored - change * fidelity)
            inv = cv2.invertAffineTransform(matrix)
            patch = cv2.warpAffine(restored, inv, im.size)
            weight = cv2.warpAffine(feather, inv, im.size).astype(np.float32) / 255 * strength
            for i in range(3):
                base[:, :, i] = byte(base[:, :, i] * (1 - weight) + patch[:, :, i] * weight)
        return Image.fromarray(base)

    def face_detail(self, im, faces, detected_size, strength, tick):
        # Transfer only high frequencies. Keep facial geometry and low frequencies.
        result = im.convert("RGB")
        sx, sy = im.width / detected_size[0], im.height / detected_size[1]
        for i, row in enumerate(faces):
            x, y, w, h = row[:4] * np.float32([sx, sy, sx, sy])
            box = (
                max(0, int(x - 0.18 * w)),
                max(0, int(y - 0.18 * h)),
                min(im.width, int(x + 1.18 * w)),
                min(im.height, int(y + 1.18 * h)),
            )
            crop = im.crop(box)
            detail = self.upscale(crop, "general", 1, 1, lambda v, s: tick((i + v) / len(faces), s))
            a = np.float32(crop.convert("RGB"))
            b = np.float32(detail.convert("RGB"))
            high = b - cv2.GaussianBlur(b, (0, 0), 1.5)
            target = byte(a + np.clip(high, -28, 28) * strength)
            yy, xx = np.ogrid[0 : crop.height, 0 : crop.width]
            dist = ((xx + box[0] - x - w * 0.5) / (0.64 * w)) ** 2 + (
                (yy + box[1] - y - h * 0.5) / (0.66 * h)
            ) ** 2
            weight = Image.fromarray(byte(np.clip((1 - dist) * 2.6, 0, 1) * 255))
            result.paste(Image.fromarray(target), box, weight)
        return result
