"""Piksel işlemleri ve maske araçları. Görüntü zinciri her adımda yeni bir RGBA döndürür."""

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from .files import check_size, read_image, resize, RES
from .neural import byte


def with_alpha(im, rgb):
    result = Image.fromarray(rgb) if isinstance(rgb, np.ndarray) else rgb.convert("RGB")
    result.putalpha(im.getchannel("A"))
    return result


def palette(im, n=8):
    sample = im.copy()
    sample.thumbnail((400, 400))
    a = np.asarray(sample)
    colors = a[a[:, :, 3] > 32, :3]
    if not colors.size:
        return []
    q = Image.fromarray(colors.reshape(1, -1, 3)).quantize(n, method=Image.Quantize.MEDIANCUT)
    table = q.getpalette()
    return [
        "#%02X%02X%02X" % tuple(table[i * 3 : i * 3 + 3]) for count, i in sorted(q.getcolors(), reverse=True)
    ]


def recommend(im, style):
    if style != "auto":
        return {
            "photo": "general",
            "art": "art",
            "anime": "anime",
            "texture": "mosr",
            "ui": "dat" if max(im.size) <= 1600 else "swin",
            "fantasy": "swin",
            "pixel": "pixel",
        }[style]
    scale = min(1, 180 / max(im.size))
    thumb = im.resize(tuple(max(1, round(v * scale)) for v in im.size), RES.NEAREST)
    if thumb.getcolors(96) and max(im.size) <= 600:
        return "pixel"
    rgb = np.asarray(thumb.convert("RGB"))
    edges = cv2.absdiff(rgb, cv2.GaussianBlur(rgb, (5, 5), 1))
    return "anime" if (edges.max(axis=2) < 2).mean() > 0.52 else "general"


def adjust(im, p):
    def value(k):
        return p.get(k, 0) / 100

    out = Image.new("RGBA", im.size)
    lut = np.interp(
        np.arange(256), [0, 64, 128, 192, 255], [0, p.get("lo", 64), p.get("mid", 128), p.get("hi", 192), 255]
    ).astype(np.uint8)
    for y in range(0, im.height, 256):
        part = im.crop((0, y, im.width, min(im.height, y + 256)))
        a = np.asarray(part.convert("RGB"), np.float32) / 255
        a *= 2 ** value("ev")
        a = (a - 0.5) * (1 + value("contrast")) + 0.5 + value("light") * 0.55
        l = a @ np.float32([0.2126, 0.7152, 0.0722])
        a += (
            (1 - np.clip(l, 0, 1)) ** 2 * value("shadow") * 0.55
            + np.clip(l, 0, 1) ** 2 * value("highlight") * 0.55
        )[:, :, None]
        a += (
            np.float32(
                [value("temp") + value("red"), value("tint") + value("green"), value("blue") - value("temp")]
            )
            * 0.28
        )
        a = np.clip(a, 0, 1) ** (100 / p.get("gamma", 100))
        hsv = cv2.cvtColor(a, cv2.COLOR_RGB2HSV)
        hsv[:, :, 0] = (hsv[:, :, 0] + p.get("hue", 0)) % 360
        s = hsv[:, :, 1]
        hsv[:, :, 1] = np.clip(s * (1 + value("sat") + value("vivid") * (1 - s)), 0, 1)
        out.paste(with_alpha(part, lut[byte(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB) * 255)]), (0, y))
    return out


def restore(im, p):
    check_size(im.size, 42)
    a = np.asarray(im.convert("RGB"))
    mode = p.get("mode", "auto")
    amount = p.get("strength", 75) / 100
    if mode in ("old", "auto", "jpeg", "noise"):
        if mode == "noise":
            b = cv2.fastNlMeansDenoisingColored(a, None, 9, 9, 7, 17)
        else:
            b = cv2.bilateralFilter(a, 7, 45 if mode == "jpeg" else 30, 5)
    else:
        b = a
    if mode in ("auto", "old", "dark"):
        lab = cv2.cvtColor(b, cv2.COLOR_RGB2LAB)
        l = lab[:, :, 0]
        if mode == "dark":
            l = byte((l / 255) ** 0.60 * 255)
        lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8)).apply(l)
        b = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
        if mode == "old":
            b = np.array(ImageOps.autocontrast(Image.fromarray(b), cutoff=0.8))
    if mode == "deblur":
        # Richardson–Lucy on luminance with a Gaussian point spread function.
        lab = cv2.cvtColor(b, cv2.COLOR_RGB2LAB)
        obs = lab[:, :, 0].astype(np.float32) + 0.01
        est = obs.copy()
        for _ in range(6):
            ratio = obs / (cv2.GaussianBlur(est, (7, 7), 1.2) + 0.01)
            est *= cv2.GaussianBlur(ratio, (7, 7), 1.2)
        lab[:, :, 0] = byte(est)
        b = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    elif mode in ("auto", "sharp", "jpeg", "old"):
        gain = 1.8 if mode == "sharp" else 0.58
        b = cv2.addWeighted(b, 1 + gain, cv2.GaussianBlur(b, (0, 0), 1.25), -gain, 0)
    return with_alpha(im, cv2.addWeighted(a, 1 - amount, b, amount, 0))


def filters(im, p):
    rgb = im.convert("RGB")
    mode = p.get("mode", "mono")
    if mode in ("mono", "sepia", "cyan"):
        dark, light = {
            "mono": ("#11151b", "#f6f4f0"),
            "sepia": ("#301b10", "#fff0c1"),
            "cyan": ("#091e43", "#d1fff4"),
        }[mode]
        result = ImageOps.colorize(rgb.convert("L"), dark, light)
    elif mode == "negative":
        result = ImageOps.invert(rgb)
    elif mode == "poster":
        result = ImageOps.posterize(rgb, 4)
    elif mode == "blur":
        result = rgb.filter(ImageFilter.GaussianBlur(7))
    else:
        check_size(im.size, 38)
        y, x = np.ogrid[-1 : 1 : complex(im.height), -1 : 1 : complex(im.width)]
        result = Image.fromarray(
            byte(np.asarray(rgb) * np.clip(1.12 - 0.45 * (x * x + y * y), 0, 1)[:, :, None])
        )
    return with_alpha(im, Image.blend(rgb, result, p.get("strength", 80) / 100))


def geometry(im, p, engine):
    box = [
        im.width * p.get("left", 0) // 100,
        im.height * p.get("top", 0) // 100,
        im.width * (100 - p.get("right", 0)) // 100,
        im.height * (100 - p.get("bottom", 0)) // 100,
    ]
    if box[2] <= box[0] or box[3] <= box[1]:
        raise ValueError("Kırpma sınırlarını azaltın / Invalid crop")
    crop = im.crop(box)
    flip = p.get("flip")
    if flip in ("x", "both"):
        crop = ImageOps.mirror(crop)
    if flip in ("y", "both"):
        crop = ImageOps.flip(crop)
    angle = p.get("angle", 0)
    if angle:
        import math

        c, s = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
        check_size((int(c * crop.width + s * crop.height) + 2, int(s * crop.width + c * crop.height) + 2))
        crop = crop.rotate(-angle, RES.BICUBIC, expand=True)
    ratio = p.get("ratio", "free")
    if ratio != "free":
        a, b = map(int, ratio.split(":"))
        w, h = crop.size
        tw, th = min(w, round(h * a / b)), min(h, round(w * b / a))
        cx, cy = w / 2, h / 2
        if p.get("smart"):
            m = cv2.moments(np.asarray(engine.plane(crop, "u2netp")))
            if m["m00"]:
                cx, cy = m["m10"] / m["m00"], m["m01"] / m["m00"]
        x, y = min(w - tw, max(0, round(cx - tw / 2))), min(h - th, max(0, round(cy - th / 2)))
        crop = crop.crop((x, y, x + max(1, tw), y + max(1, th)))
    return crop


def mask_for(im, p, engine):
    source = p.get("source", "brush")
    from .regions import area, AREAS, click_mask

    shape = p.get("shape", "brush")
    from .semantic import LABELS, segment

    if source in LABELS:
        mask = segment(im, p, engine)
    elif shape == "point":
        mask = click_mask(im, p.get("strokes", []), p.get("tolerance", 24))
    elif source in AREAS:
        mask = area(im, p, engine)
    elif source == "brush":
        mask = Image.new("L", im.size)
    elif source == "alpha":
        mask = im.getchannel("A")
    elif source == "file":
        mask = read_image(p["file"]).convert("L").resize(im.size, RES.LANCZOS)
    else:
        mask = engine.plane(im, source)
    if p.get("invert"):
        mask = ImageOps.invert(mask)
    draw = ImageDraw.Draw(mask)
    for erase, size, points in [] if shape == "point" or source == "sam2" else p.get("strokes", []):
        width = max(1, round(size * min(im.size)))
        pts = [(int(x * im.width), int(y * im.height)) for x, y in points]
        color = 0 if erase else 255
        if shape == "rect" and len(pts) >= 2:
            x, y = pts[0]
            u, v = pts[-1]
            draw.rectangle((min(x, u), min(y, v), max(x, u), max(y, v)), fill=color)
            continue
        if shape == "free" and len(pts) > 2:
            draw.polygon(pts, fill=color)
            continue
        if len(pts) > 1:
            draw.line(pts, color, width, joint="curve")
        for x, y in pts[:: max(1, len(pts) - 1)]:
            r = width // 2
            draw.ellipse((x - r, y - r, x + r, y + r), fill=color)
    grow = p.get("grow", 0)
    if grow:
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (abs(grow) * 2 + 1,) * 2)
        mask = Image.fromarray((cv2.dilate if grow > 0 else cv2.erode)(np.asarray(mask), kernel))
    if p.get("edge"):
        # Luminance-guided alpha refinement (guided filter).
        check_size(im.size, 62)
        guide = np.asarray(im.convert("L"), np.float32) / 255
        m = np.asarray(mask, np.float32) / 255

        def mean(v):
            return cv2.boxFilter(v, -1, (7, 7))

        g, b = mean(guide), mean(m)
        a = (mean(guide * m) - g * b) / (mean(guide * guide) - g * g + 0.002)
        refined = mean(a) * guide + mean(b - g * a)
        # Keep high-confidence pixels. Avoid spreading the matte into the background.
        refined = np.clip(refined, m - 0.12, m + 0.08)
        mask = Image.fromarray(byte(255 * (refined - 0.055) / 0.915))
    if p.get("feather", 0):
        mask = mask.filter(ImageFilter.GaussianBlur(p["feather"]))
    if not mask.getbbox():
        raise ValueError("Tuvale bir maske çizin / Paint a mask on the canvas")
    return mask


def selection(im, p, engine, tick=lambda *_: None):
    mask = mask_for(im, p, engine)
    mode = p.get("mode", "cut")
    if mode == "hybrid":
        from .regions import hybrid

        return hybrid(im, mask, p, engine, tick)
    if mode == "reference":
        other = resize(read_image(p["bg"]), im.size, "fill")
        return Image.composite(other, im, mask)
    if mode == "mask":
        return mask.convert("RGBA")
    if mode == "lama":
        return engine.inpaint(im, mask)
    if mode == "erase":
        a = np.asarray(im.convert("RGB"))
        healed = cv2.inpaint(a, np.asarray(mask), 4, cv2.INPAINT_TELEA)
        return Image.composite(with_alpha(im, healed), im, mask)
    obj = im.copy()
    if p.get("edge") and mode != "replace_alpha":
        # Estimate foreground colours at the transition from nearby opaque pixels.
        matte = np.float32(mask) / 255
        weights = np.clip((matte - 0.72) / 0.26, 0, 1)
        mass = cv2.GaussianBlur(weights, (0, 0), 2.1)
        amount = (1 - matte) * np.minimum(1, mass * 6) * 0.86
        rgb = np.array(im.convert("RGB"))
        for i in range(3):
            avg = cv2.GaussianBlur(rgb[:, :, i] * weights, (0, 0), 2.1) / np.maximum(mass, 1e-6)
            rgb[:, :, i] = byte(rgb[:, :, i] * (1 - amount) + avg * amount)
        obj = Image.fromarray(rgb)
    # Selection by source alpha already includes partially covered pixels.
    if mode == "replace_alpha":
        obj.putalpha(mask)
    else:
        combine = ImageChops.darker if p.get("source") == "alpha" else ImageChops.multiply
        obj.putalpha(combine(im.getchannel("A"), mask))
    if mode in ("cut", "replace_alpha"):
        return obj
    if mode == "blur":
        bg = im.filter(ImageFilter.GaussianBlur(p.get("blur", 15)))
    elif mode == "solid":
        bg = Image.new("RGBA", im.size, p.get("color", "#ffffff"))
    else:
        bg = resize(read_image(p["bg"]), im.size, "fill")
    return Image.alpha_composite(bg, obj)


def extend(im, p, engine):
    x, y = (im.width * p.get("x", 15) // 100, im.height * p.get("y", 15) // 100)
    size = im.width + x * 2, im.height + y * 2
    check_size(size)
    if not x + y:
        raise ValueError("Kenar payı / Margin > 0")
    canvas = Image.new("RGBA", size)
    canvas.paste(im, (x, y))
    if p.get("mode", "lama") == "transparent":
        return canvas
    mask = Image.new("L", size, 255)
    mask.paste(0, (x, y, x + im.width, y + im.height))
    return engine.inpaint(canvas, mask)
