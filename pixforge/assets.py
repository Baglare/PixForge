"""Oyun dokuları. PBR kanalları tek görüntüden sezgisel tahminlerdir."""

from math import ceil, sqrt
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageFilter

from .files import check_size, read_image, RES, export
from .neural import byte


def seamless(im, amount):
    check_size(im.size, 40)
    # Mix with a half-period translation along each axis, preserving the centre.
    a = np.asarray(im.convert("RGBa"), np.float32)
    for axis in (0, 1):
        n = a.shape[axis]
        t = np.abs(np.linspace(-1, 1, n, dtype=np.float32))
        weight = np.clip((1 - t) / (amount * 0.01), 0, 1)
        weight = (weight * weight * (3 - 2 * weight)).reshape((-1, 1, 1) if axis == 0 else (1, -1, 1))
        a = a * weight + np.roll(a, n // 2, axis=axis) * (1 - weight)
    return Image.frombytes("RGBa", im.size, byte(a).tobytes()).convert("RGBA")


def periodic(a, radius, sigma=None):
    # Use opposite texture borders for all filter taps, including the corners.
    ext = cv2.copyMakeBorder(a, radius, radius, radius, radius, cv2.BORDER_WRAP)
    n = 2 * radius + 1
    blurred = cv2.GaussianBlur(ext, (n, n), sigma) if sigma else cv2.blur(ext, (n, n))
    return blurred[radius:-radius, radius:-radius].copy()


def surface(im, mode, p):
    check_size(im.size, 64)
    intensity = p.get("strength", 40) / 10
    lum = np.asarray(im.convert("L"), np.float32) / 255
    if p.get("invert"):
        lum = 1 - lum
    soft = max(0.1, p.get("smooth", 10) / 10)
    h = periodic(lum, ceil(3 * soft), soft)
    if mode == "height":
        a = 0.5 + (h - 0.5) * intensity / 4
    elif mode == "normal":
        x = (np.roll(h, 1, 1) - np.roll(h, -1, 1)) * intensity
        y = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * intensity
        if p.get("dx"):
            y *= -1
        norm = np.sqrt(x * x + y * y + 1)
        a = np.dstack((x / norm, y / norm, 1 / norm)) * 0.5 + 0.5
    elif mode == "roughness":
        mean = periodic(h, 3)
        sigma = np.sqrt(np.maximum(0, periodic(h * h, 3) - mean**2))
        a = 0.32 + sigma * intensity
    elif mode == "ao":
        cavities = sum(np.maximum(0, periodic(h, r // 2) - h) for r in (5, 17, 41))
        a = 1 - intensity * cavities / 3
    elif mode == "orm":
        # occlusion, roughness, metallic (default non-metal).
        ao, rough = [surface(im, k, p).getchannel(0) for k in ("ao", "roughness")]
        return Image.merge("RGB", (ao, rough, Image.new("L", im.size, p.get("metal", 0)))).convert("RGBA")
    else:
        raise ValueError(mode)
    return Image.fromarray(byte(255 * a)).convert("RGBA")


def cleanup(im, p):
    low, high = p.get("low", 12), p.get("high", 242)
    if low >= high:
        raise ValueError("Alt eşik < üst eşik / Low < High")
    alpha = im.getchannel("A").point(
        [max(0, min(255, round(255 * (n - low) / (high - low)))) for n in range(256)]
    )
    grow = p.get("grow", 0)
    if grow:
        cls = ImageFilter.MinFilter if grow < 0 else ImageFilter.MaxFilter
        alpha = alpha.filter(cls(2 * abs(grow) + 1))
    if p.get("bleed", True):
        # Propagate nearest opaque colours into transparent texels, keeping alpha intact.
        check_size(im.size, 40)
        holes = np.uint8((np.asarray(alpha) == 0) | (np.asarray(im.getchannel("A")) == 0))
        if 0 < holes.sum() < holes.size:
            _, labels = cv2.distanceTransformWithLabels(holes, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
            palette = np.zeros((int(labels.max()) + 1, 3), np.uint8)
            keep = holes == 0
            palette[labels[keep]] = np.asarray(im)[keep, :3]
            result = Image.fromarray(palette[labels])
        else:
            result = im.copy()
    else:
        result = im.copy()
    result.putalpha(alpha)
    return result


def channels(im, p):
    bands = {}
    for ch in "RGBA":
        name = p.get(ch, ch)
        if name == "file":
            band = read_image(p[ch + "_file"]).convert("L").resize(im.size, RES.LANCZOS)
        elif name == "L":
            band = im.convert("L")
        elif name in ("0", "255"):
            band = Image.new("L", im.size, int(name))
        else:
            band = im.getchannel(name)
        bands[ch] = band
    return Image.merge("RGBA", tuple(bands.values()))


def adapt(src, steps):
    from .audit import generated

    if not any(s.get("op") == "smart" for s in steps):
        return steps
    auto = generated(src)
    return [dict(s, generated=auto) if s["op"] == "smart" else s for s in steps]


def batch_image(path, steps, opts, run, tick):
    from .projects import checked, stored_render

    chain = opts.get("_by_source", {}).get(str(path), steps)
    device = opts.get("_device", "auto")
    cached = stored_render(opts.get("_render", {}).get(str(path)), path, chain, device)
    if cached is not None:
        return cached
    result, _ = checked(path, chain, device, lambda: run(read_image(path), adapt(path, chain), tick))
    return result


def atlas(paths, steps, opts, config, run, tick):
    cols = config["columns"] or ceil(sqrt(len(paths)))
    rows = ceil(len(paths) / cols)
    tw, th, gap = (config[k] for k in ("w", "h", "gap"))
    border = max(0, min(64, int(config.get("extrude", 0))))
    gap = max(gap, 2 * border)
    size = cols * (tw + gap) + gap, rows * (th + gap) + gap
    check_size(size)
    sheet = Image.new("RGBA", size)
    frames = []
    for i, path in enumerate(paths):
        tick(i / len(paths), Path(path).name)
        im = batch_image(path, steps, opts, run, lambda v, s: tick((i + v) / len(paths), s))
        source_size = im.size
        bounds = im.getbbox() if config.get("trim") else None
        if bounds:
            im = im.crop(bounds)
        cell = ImageOps.contain(im, (tw, th), RES.NEAREST if config["pixel"] else RES.LANCZOS)
        x = gap + i % cols * (tw + gap) + (tw - cell.width) // 2
        y = gap + i // cols * (th + gap) + (th - cell.height) // 2
        if border:
            padded = cv2.copyMakeBorder(
                np.asarray(cell), border, border, border, border, cv2.BORDER_REPLICATE
            )
            sheet.paste(Image.fromarray(padded), (x - border, y - border))
        else:
            sheet.paste(cell, (x, y))
        frames.append(
            dict(
                name=Path(path).name,
                x=x,
                y=y,
                w=cell.width,
                h=cell.height,
                source=source_size,
                trim=bounds,
                extrusion=border,
            )
        )
    path = export(sheet, None, {**opts, "size": None, "fmt": "PNG"}, "_atlas", tick)
    meta = path.with_suffix(".json")
    # Only remove the PNG allocated by this call on metadata failure.
    created = False
    try:
        with meta.open("x", encoding="utf8") as file:
            created = True
            import json

            json.dump(
                dict(image=path.name, frames=frames, columns=cols, rows=rows, gap=gap, cell=[tw, th]),
                file,
                ensure_ascii=False,
                indent=2,
            )
    except OSError:
        if created:
            meta.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
        raise
    return [path, meta]


def parts(im, mode, cfg):
    if mode == "split":
        cols, rows = cfg["columns"], cfg["rows"]
        gap = cfg["gap"]
        if not cols or rows * cols > 4096:
            raise ValueError("1–4096")
        w, h = im.width - gap * (cols + 1), im.height - gap * (rows + 1)
        if w < cols or h < rows:
            raise ValueError("Izgara / Grid")
        for j in range(rows):
            for i in range(cols):
                x, y = gap * (i + 1), gap * (j + 1)
                yield (
                    f"_{j*cols+i:04d}",
                    im.crop(
                        (
                            x + i * w // cols,
                            y + j * h // rows,
                            x + (i + 1) * w // cols,
                            y + (j + 1) * h // rows,
                        )
                    ),
                )
    elif mode == "channels":
        for name in "RGBA":
            yield "_" + name, im.getchannel(name).convert("RGBA")
    elif mode == "pbr":
        yield "_albedo", im
        for name in ("height", "normal", "roughness", "ao", "orm"):
            yield "_" + name, surface(im, name, cfg)
    else:
        yield "", im
