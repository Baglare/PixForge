"""Maske geometrisi, kenar ve renk koruma. Inference motoru yalnız bir modeli açık tutar."""

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFilter, ImageChops
from .audit import faces, small
from .files import RES, check_size, read_image
from .neural import byte
from . import letters

AREAS = {
    "all": "Tüm kare|Entire frame",
    "faces": "Yüz · YuNet|Face · YuNet",
    "hair": "Saç çevresi · yaklaşık|Hair area · estimate",
    "skin": "Yüzde ten · yaklaşık|Facial skin · estimate",
    "clothes": "Gövde · yaklaşık|Clothing · estimate",
    "background": "Arka plan · U²-Net P|Background · U²-Net P",
    "lines": "İnce çizgiler|Linework",
    "letters": "Yazı · OCR|Text · OCR",
}


def face_area(im, kind, engine=None, strict=True):
    rects = faces(im)
    if not rects and strict:
        raise ValueError(
            "YuNet · Yüz bulunamadı. Fırça veya dosya maskesi seçin. / No face. Use brush or mask file."
        )
    m = Image.new("L", im.size)
    d = ImageDraw.Draw(m)
    for x, y, w, h in rects:
        if kind == "clothes":
            d.rectangle((x - w * 1.5, y + h * 0.94, x + w * 2.5, im.height), fill=255)
        elif kind == "hair":
            d.ellipse((x - 0.42 * w, y - 0.74 * h, x + 1.42 * w, y + 1.09 * h), fill=255)
            d.ellipse((x + 0.02 * w, y + 0.04 * h, x + 0.98 * w, y + h), fill=0)
        else:
            d.ellipse((x - 0.18 * w, y - 0.24 * h, x + 1.18 * w, y + 1.22 * h), fill=255)
    if kind in ("hair", "clothes") and engine:
        m = ImageChops.multiply(m, engine.plane(im, "portrait"))
    if kind == "skin":
        # Adapt chroma to the detected cheeks rather than a fixed complexion.
        a = cv2.cvtColor(np.array(im.convert("RGB")), cv2.COLOR_RGB2YCrCb)
        out = np.zeros(a.shape[:2], np.uint8)
        for x, y, w, h in rects:
            crop = a[
                max(0, int(y + 0.5 * h)) : int(y + 0.68 * h), max(0, int(x + w * 0.18)) : int(x + 0.8 * w), 1:
            ]
            if not crop.size:
                continue
            center = np.median(crop.reshape(-1, 2), axis=0)
            out = np.maximum(
                out,
                byte(
                    255
                    * (
                        1
                        - np.clip(
                            (np.linalg.norm(a[:, :, 1:].astype(np.float32) - np.float32(center), axis=2) - 13)
                            / 22,
                            0,
                            1,
                        )
                    )
                ),
            )
        m = ImageChops.multiply(m, Image.fromarray(out))
    return m


def lines(im):
    g = np.asarray(im.convert("L"))
    e = cv2.Canny(g, 55, 120)
    mask = cv2.dilate(e, np.ones((3, 3), np.uint8))
    return Image.fromarray(cv2.GaussianBlur(mask, (3, 3), 0.6))


def area(im, p, engine):
    kind = p["source"]
    if kind == "all":
        return Image.new("L", im.size, 255)
    if kind in ("faces", "skin", "clothes", "hair"):
        return face_area(im, kind, engine)
    if kind == "background":
        return ImageOps.invert(engine.plane(im, "u2netp"))
    if kind == "lines":
        return lines(im)
    if kind == "letters":
        return letters.mask(im, p)
    raise ValueError(kind)


def click_mask(im, strokes, tolerance):
    thumb = small(im, 1600)
    rgb = cv2.cvtColor(np.array(thumb), cv2.COLOR_RGBA2RGB)
    base = cv2.cvtColor(cv2.GaussianBlur(rgb, (3, 3), 0.7), cv2.COLOR_RGB2LAB)
    h, w = base.shape[:2]
    chosen = np.zeros((h, w), np.uint8)
    for erase, _, pts in strokes:
        if not pts:
            continue
        u, v = pts[0]
        point = (min(w - 1, max(0, round(u * w))), min(h - 1, max(0, round(v * h))))
        seed = np.zeros((h + 2, w + 2), np.uint8)
        t = (int(tolerance),) * 3
        cv2.floodFill(
            base,
            seed,
            point,
            (0, 0, 0),
            t,
            t,
            4 | cv2.FLOODFILL_MASK_ONLY | cv2.FLOODFILL_FIXED_RANGE | (255 << 8),
        )
        chosen[seed[1:-1, 1:-1] > 0] = 0 if erase else 255
    return Image.fromarray(chosen).resize(im.size, RES.LANCZOS)


def protection(original, p):
    masks = []
    if p.get("protect_faces"):
        masks.append(face_area(original, "faces", strict=False).filter(ImageFilter.GaussianBlur(2)))
    if p.get("protect_lines"):
        masks.append(lines(original))
    if p.get("protect_text"):
        masks.append(letters.mask(original, {}))
    if p.get("shield"):
        masks.append(read_image(p["shield"]).convert("L").resize(original.size, RES.LANCZOS))
    return masks


def layer_mask(original, p, engine, selection=None):
    """8-bit compositor coverage including strength, all exclusions and opacity."""
    if p.get("hidden"):
        return Image.new("L", original.size)
    if selection is None and p["op"] == "mask":
        from .effects import mask_for

        selection = mask_for(original, p, engine)
    mask = selection if selection is not None else Image.new("L", original.size, 255)
    hybrid = p.get("mode") == "hybrid"
    if hybrid or p["op"] == "up":
        for m in protection(original, p):
            mask = ImageChops.multiply(mask, ImageOps.invert(m))
    for key in ("layer_file", "guard_file"):
        if p.get(key):
            m = read_image(p[key]).convert("L").resize(original.size, RES.BILINEAR)
            if key == "layer_file" and p.get("layer_blur"):
                m = m.filter(ImageFilter.GaussianBlur(p["layer_blur"]))
            mask = ImageChops.multiply(mask, ImageOps.invert(m) if key == "guard_file" else m)
    if p.get("guard_face"):
        from .semantic import segment

        portrait = segment(original, {"source": "ai_face"}, engine)
        # Dilate instead of feathering inward. Protected pixels must stay exact.
        portrait = portrait.point(lambda n: 255 if n >= 64 else 0).filter(ImageFilter.MaxFilter(5))
        mask = ImageChops.multiply(mask, ImageOps.invert(portrait))
    weight = p.get("opacity", 100) / 100
    if hybrid:
        weight *= p.get("amount", 75) / 100
    return mask if weight == 1 else mask.point(lambda n: round(n * weight))


def composite(original, out, p, engine):
    if (
        p.get("opacity", 100) == 100
        and not p.get("layer_file")
        and not p.get("guard_file")
        and not p.get("guard_face")
    ):
        return out
    if p["op"] == "mask" and p.get("mode") == "hybrid":
        return out
    check_size(out.size, 20)
    # The operation already applied any internal selection. Only apply the outer layer here.
    coverage = layer_mask(original, {**p, "op": "outer", "mode": ""}, engine)
    ref = original
    if out.size != original.size:
        ref = original.resize(out.size, RES.LANCZOS)
        coverage = coverage.resize(out.size, RES.BILINEAR)
    return Image.composite(out, ref, coverage)


def preserve(original, edited, p):
    if not any(p.get(k) for k in ("keep_color", "protect_faces", "protect_lines", "protect_text", "shield")):
        return edited
    check_size(edited.size, 24)
    ref = original if original.size == edited.size else original.resize(edited.size, RES.LANCZOS)
    if p.get("keep_color"):
        # Preserve original chroma and low-frequency tone. Tile rows limit temporary RAM.
        output = Image.new("RGBA", edited.size)
        for top in range(0, edited.height, 256):
            box = (0, max(0, top - 18), edited.width, min(edited.height, top + 274))
            base = np.float32(ref.crop(box).convert("RGB"))
            diff = np.float32(edited.crop(box).convert("RGB")) - base
            y = cv2.cvtColor(diff, cv2.COLOR_RGB2GRAY)
            detail = y - cv2.GaussianBlur(y, (0, 0), 4)
            strip = Image.fromarray(byte(base + detail[:, :, None]))
            output.paste(
                strip.crop((0, top - box[1], edited.width, min(strip.height, top - box[1] + 256))), (0, top)
            )
        output.putalpha(edited.getchannel("A"))
        edited = output
    for m in protection(original, p):
        edited = Image.composite(ref, edited, m.resize(edited.size, RES.LANCZOS))
    return edited


def hybrid(im, mask, p, engine, tick):
    from .effects import restore

    check_size(im.size, 36)
    box = mask.getbbox()
    if not box:
        raise ValueError("Mask")
    l, t, r, b = box
    box = (max(0, l - 48), max(0, t - 48), min(im.width, r + 48), min(im.height, b + 48))
    src = im.crop(box)
    mix = p.get("mix", 0) / 100

    def compute(k, offset, size):
        if k == "original":
            return src
        if k == "classic":
            return restore(src, dict(mode="sharp", strength=65))
        return engine.upscale(src, k, 1, 1, lambda v, s: tick(offset + v * size, s))

    a = compute(p.get("first", "span"), 0, 0.5 if mix else 1)
    if mix:
        a = Image.blend(a, compute(p.get("second", "swin"), 0.5, 0.5), mix)
    out = im.copy()
    out.paste(a, box)
    out = preserve(im, out, {"keep_color": p.get("keep_color")})
    m = layer_mask(im, p, engine, mask)
    result = Image.composite(out, im, m)
    result.putalpha(im.getchannel("A"))
    return result
