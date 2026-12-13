"""Tek kare, 8 bit RGBA çalışma alanı. Özgün dosyaya hiçbir zaman yazma."""

from functools import lru_cache
from io import BytesIO
import json
import os
from pathlib import Path
import re
import tempfile
import struct
import zlib

import psutil
from PIL import Image, ImageCms, ImageOps, PngImagePlugin

FORMATS = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp", "TIFF": "tif", "BMP": "bmp", "AVIF": "avif"}
EXT = {"." + s for s in [*FORMATS.values(), "jpeg", "tiff", "jfif", "gif", "ico", "tga", "ppm", "jp2"]}
MAX_PIXELS = 120_000_000
PRESETS = {
    "Full HD": (1920, 1080),
    "QHD": (2560, 1440),
    "4K UHD": (3840, 2160),
    "8K UHD": (7680, 4320),
    "Instagram 4:5": (1080, 1350),
    "Instagram 1:1": (1080, 1080),
    "Story 9:16": (1080, 1920),
    "YouTube 16:9": (1280, 720),
    "Steam 920 × 430": (920, 430),
    "Steam 600 × 900": (600, 900),
    "Discord": (512, 512),
    "Icon": (256, 256),
}
RES = Image.Resampling


class Cancelled(Exception):
    pass


def check_size(size, cost=20):
    w, h = size
    if min(size) < 1 or max(size) > 65500 or w * h > MAX_PIXELS:
        raise ValueError(f"{w} × {h} · Boyut sınırı / Size limit 120 MP, 65500 px")
    if w * h > 86_000_000:
        cost = max(cost, 48)
    if w * h * cost > psutil.virtual_memory().available * 0.70:
        raise MemoryError("RAM yetersiz. Boyutu azaltın. / Reduce dimensions.")


@lru_cache(maxsize=1)
def srgb_profile():
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))


def convert_profile(im, source, target):
    try:
        return ImageCms.profileToProfile(im, source, target, outputMode="RGB")
    except (ImageCms.PyCMSError, OSError, ValueError) as exc:
        raise ValueError("ICC profili desteklenmiyor veya bozuk / Unsupported or damaged ICC profile") from exc


def png_color_type(path):
    with Path(path).open("rb") as file:
        return file.read(26)[25]


def image_profile(image, path):
    profile = image.info.get("icc_profile")
    if not profile:
        return None, None
    try:
        cms = ImageCms.ImageCmsProfile(BytesIO(profile))
    except (OSError, ValueError) as exc:
        raise ValueError("ICC profili bozuk / Damaged ICC profile") from exc
    if image.format == "PNG":
        expected = "GRAY" if png_color_type(path) in (0, 4) else "RGB"
        if cms.profile.xcolor_space.strip() != expected:
            return None, None
    return profile, cms


def read_image(path):
    with Image.open(path) as im:
        check_size(im.size)
        upright = ImageOps.exif_transpose(im)
        if upright.mode.startswith("I;16"):
            import numpy as np

            upright = Image.fromarray(((np.asarray(upright, dtype=np.uint32) + 128) // 257).astype(np.uint8))
        _, source = image_profile(im, path)
        if source:
            mode = source.profile.xcolor_space.strip()
            if (mode == "CMYK" and upright.mode != "CMYK"
                or mode == "LAB" and upright.mode != "LAB"):
                raise ValueError("ICC profil ve piksel modu uyuşmuyor / ICC profile and pixel mode conflict")
            rgb = upright if mode in ("CMYK", "LAB") else upright.convert("L" if mode == "GRAY" else "RGB")
            converted = convert_profile(rgb, source, srgb_profile()).convert("RGBA")
            if "A" in upright.getbands() or "transparency" in upright.info:
                converted.putalpha(upright.convert("RGBA").getchannel("A"))
            result = converted
        else:
            result = upright.convert("RGBA")
        result.info = {}
        return result


def depth_bits(path):
    with Path(path).open("rb") as file:
        head = file.read(26)
    if head.startswith(b"\x89PNG\r\n\x1a\n") and len(head) >= 26:
        return head[24]
    if head[:2] in (b"II", b"MM"):
        with Image.open(path) as image:
            bits = getattr(image, "tag_v2", {}).get(258, (8,))
            return max(bits) if isinstance(bits, tuple) else bits
    return 8


def png_chunk(kind, payload):
    body = kind + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body))


def png_pixels(path, has_icc):
    raw = Path(path).read_bytes()
    if not has_icc:
        return raw
    # OpenCV decodes numeric samples. Attach only the verified, compatible ICC to the result.
    chunks = [raw[:8]]
    pos = 8
    while pos + 12 <= len(raw):
        end = pos + 12 + struct.unpack_from(">I", raw, pos)[0]
        if end > len(raw):
            raise ValueError("PNG · invalid chunk")
        if raw[pos + 4:pos + 8] != b"iCCP":
            chunks.append(raw[pos:end])
        if raw[pos + 4:pos + 8] == b"IDAT":
            chunks.append(raw[end:])
            break
        pos = end
    return b"".join(chunks)


def gray_alpha_png(arr):
    height, width = arr.shape[:2]
    comp = zlib.compressobj(4)
    data = [comp.compress(b"\x00" + row[:, (0, 3)].astype(">u2").tobytes()) for row in arr]
    data.append(comp.flush())
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 16, 4, 0, 0, 0))
        + png_chunk(b"IDAT", b"".join(data))
        + png_chunk(b"IEND", b"")
    )


def native_png(path, width, folder, tick=lambda *_: None):
    """Proportional 16-bit PNG export from source. Preserve ICC and unassociated alpha."""
    import cv2
    import numpy as np

    if depth_bits(path) != 16:
        raise ValueError("16-bit PNG")
    with Image.open(path) as source:
        if source.format != "PNG" or getattr(source, "n_frames", 1) != 1 or source.getexif().get(274, 1) != 1:
            raise ValueError("16-bit PNG · single frame, orientation 1")
        check_size(source.size, 65)
        size = (width, max(1, round(source.height * width / source.width)))
        check_size(size, 80)
        has_icc = bool(source.info.get("icc_profile"))
        profile, _ = image_profile(source, path)
    color_type = png_color_type(path)
    tick(0.05, "PNG · 16 bit")
    arr = cv2.imdecode(np.frombuffer(png_pixels(path, has_icc), np.uint8), cv2.IMREAD_UNCHANGED)
    if arr is None or arr.dtype != np.uint16:
        raise ValueError("PNG · uint16")
    if arr.shape[1] != width:
        interpolation = cv2.INTER_AREA if width < arr.shape[1] else cv2.INTER_LANCZOS4
        if arr.ndim == 3 and arr.shape[2] == 4:
            working = arr.astype(np.float32) / 65535
            working[:, :, :3] *= working[:, :, 3:]
            working = cv2.resize(working, size, interpolation=interpolation)
            working[:, :, :3] /= np.maximum(working[:, :, 3:], 1e-7)
            arr = np.rint(np.clip(working, 0, 1) * 65535).astype(np.uint16)
        else:
            arr = cv2.resize(arr, size, interpolation=interpolation)
    tick(0.6, "PNG · 16 bit")
    if color_type == 4:
        raw = gray_alpha_png(arr)
    else:
        ok, encoded = cv2.imencode(".png", arr, [cv2.IMWRITE_PNG_COMPRESSION, 4])
        if not ok:
            raise OSError("PNG")
        raw = encoded.tobytes()
    if profile:
        raw = raw[:33] + png_chunk(b"iCCP", b"ICC\0\0" + zlib.compress(profile)) + raw[33:]
    tick(0.95, "PNG · 16 bit")
    with tempfile.NamedTemporaryFile(dir=folder, suffix=".part", delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(raw)
        for index in range(10000):
            dest = Path(folder) / (Path(path).stem + f"_16bit_{index+1:03d}.png")
            try:
                if os.name == "nt":
                    os.rename(tmp, dest)
                else:
                    os.link(tmp, dest)
                return dest
            except FileExistsError:
                continue
        raise FileExistsError(folder)
    finally:
        tmp.unlink(missing_ok=True)


def details(path):
    with Image.open(path) as im:
        from PIL.ExifTags import TAGS

        info = [
            f"{im.format}   {im.width} × {im.height}   {im.mode}   {Path(path).stat().st_size/1024:.1f} KiB",
            f"Frames   {getattr(im,'n_frames',1)}",
        ]
        info.extend(
            f"{k}   {len(v)} B" if isinstance(v, bytes) else f"{k}   {str(v)[:250]}"
            for k, v in im.info.items()
        )
        info.extend(f"{TAGS.get(k,k)}   {str(v)[:180]}" for k, v in im.getexif().items())
        return "\n".join(info)


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    f = tempfile.NamedTemporaryFile("w", dir=path.parent, suffix=".part", encoding="utf8", delete=False)
    try:
        with f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            if path.suffix in (".pixforge", ".pixchain") and f.tell() > 16_000_000:
                raise ValueError("JSON > 16 MB")
            os.fsync(f.fileno())
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def load_json(path):
    if Path(path).stat().st_size > 16_000_000:
        raise ValueError("JSON > 16 MB")
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def resize(im, size, how="fit", center=(0.5, 0.5)):
    check_size(size)
    if how == "stretch":
        return im.resize(size, RES.LANCZOS)
    if how == "fill":
        return ImageOps.fit(im, size, RES.LANCZOS, centering=center)
    if how == "inside":
        return ImageOps.contain(im, size, RES.LANCZOS)
    return ImageOps.pad(im, size, RES.LANCZOS, color=(0, 0, 0, 0))


def metadata(src, fmt, size):
    out = {}
    with Image.open(src) as im:
        if fmt in ("PNG", "JPEG", "WEBP", "AVIF"):
            exif = im.getexif()
            if exif:
                exif[274] = 1
                for k, v in zip((256, 257), size):
                    if k in exif:
                        exif[k] = v
                out["exif"] = exif.tobytes()
            if im.info.get("xmp") and fmt in ("JPEG", "WEBP", "AVIF"):
                out["xmp"] = im.info["xmp"]
            if fmt == "PNG" and hasattr(im, "text"):
                meta = PngImagePlugin.PngInfo()
                for k, v in im.text.items():
                    meta.add_text(k, v)
                out["pnginfo"] = meta
    return out


def export(im, source, opts, tag="", tick=lambda *_: None):
    target = Path(opts["dir"])
    target.mkdir(parents=True, exist_ok=True)
    fmt = opts.get("fmt", "PNG")
    quality = int(opts.get("quality", 92))
    if opts.get("size"):
        im = resize(im, tuple(opts["size"]), opts["how"])
    extra = metadata(source, fmt, im.size) if source and opts.get("keep") else {}
    if fmt in ("JPEG", "BMP"):
        matte = Image.new("RGB", im.size, opts.get("matte", "#ffffff"))
        matte.paste(im, mask=im.getchannel("A"))
        im = matte
    if fmt != "BMP" and im.mode in ("RGBA", "RGB"):
        extra["icc_profile"] = srgb_profile().tobytes()
        if source and opts.get("profile") == "source":
            with Image.open(source) as original:
                profile, destination = image_profile(original, source)
            if destination:
                if destination.profile.xcolor_space.strip() != "RGB":
                    raise ValueError("Yalnız RGB profiline dönüşüm desteklenir / Only RGB output profiles are supported")
                converted = convert_profile(im.convert("RGB"), srgb_profile(), destination)
                if im.mode == "RGBA":
                    converted.putalpha(im.getchannel("A"))
                im = converted
                extra["icc_profile"] = profile
    if fmt in ("JPEG", "WEBP", "AVIF"):
        extra["quality"] = quality
    if fmt == "JPEG":
        extra.update(optimize=True, progressive=True, subsampling=0 if quality >= 90 else 2)
    elif fmt == "PNG":
        extra["compress_level"] = opts.get("compression", 6)
    elif fmt == "WEBP":
        extra.update(lossless=opts.get("lossless", False), method=5, exact=True)
    elif fmt == "TIFF":
        extra["compression"] = "tiff_deflate"
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", opts.get("suffix", "_pix"))[:60]
    prefix = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", opts.get("prefix", "").strip()).strip(" .")[:100]
    name = Path(source).stem if source else "PixForge"
    if prefix:
        name = f"{prefix}_{opts.get('_number',1):04d}"
    stem = name[:120] + clean + tag
    tmp = tempfile.NamedTemporaryFile(dir=target, suffix=".part", delete=False)
    try:
        with tmp:
            copy = im.copy() if im.info else im
            if copy is not im:
                copy.info.clear()
            copy.save(tmp, format=fmt, **extra)
        tick(0.99, fmt)
        for i in range(100000):
            final = target / (stem + (f"_{i:03d}" if i else "") + "." + FORMATS[fmt])
            if tag == "_atlas" and final.with_suffix(".json").exists():
                continue
            try:
                # Windows rename fails atomically on an existing name, including the source.
                if os.name == "nt":
                    os.rename(tmp.name, final)
                else:
                    os.link(tmp.name, final)
                return final
            except FileExistsError:
                continue
        raise FileExistsError(stem)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
