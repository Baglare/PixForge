"""Derinlik destekli ışık ve klasik fotoğraf araçları. Görüntü düzeni 8 bit sRGB RGBA."""

import math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageOps, ImageFilter
from .files import RES, read_image, check_size
from .neural import byte


def blend(im, arr, percent):
    out = arr if isinstance(arr, Image.Image) else Image.fromarray(byte(arr))
    out = out.convert("RGBA")
    out.putalpha(im.getchannel("A"))
    return Image.blend(im, out, percent / 100)


def light(im, p, engine):
    check_size(im.size, 110)
    mode = p.get("mode", "relight")
    if mode == "pixl":
        from .relight import render

        return render(im, p, engine)
    rgb = np.float32(im.convert("RGB")) / 255
    y = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    def smooth(a, s=18):
        return cv2.GaussianBlur(a, (0, 0), s)

    if mode == "relight":
        if p.get("depthmap"):
            z = np.float32(read_image(p["depthmap"]).convert("L").resize(im.size, RES.BICUBIC)) / 255
        else:
            z = np.float32(engine.plane(im, "depth")) / 255
        # A depth jump at an occlusion is not the slope of a lit surface.
        depth_span = cv2.dilate(z, np.ones((5, 5), np.uint8)) - cv2.erode(z, np.ones((5, 5), np.uint8))
        confidence = 1 - np.clip((depth_span - 0.035) / 0.13, 0, 1)
        z = smooth(z, 1.2)
        ang = math.radians(p.get("azimuth", 315))
        el = math.radians(p.get("elevation", 35))
        factor = min(im.size) * 0.042
        dx, dy = (-cv2.Sobel(z, cv2.CV_32F, i, 1 - i) * factor * confidence for i in (1, 0))
        incidence = (math.cos(el) * (dx * math.cos(ang) + dy * math.sin(ang)) + math.sin(el)) / np.sqrt(
            dx * dx + dy * dy + 1
        )
        tint = p.get("warm", 15) * 0.0035
        gain = p.get("ambient", 60) / 100 + np.clip(incidence, 0, 1)[:, :, None] * np.float32(
            [1 + tint, 1, 1 - tint]
        )
        result = rgb * gain
    elif mode == "dehaze":
        dark = cv2.erode(rgb.min(2), np.ones((15, 15), np.uint8))
        air = np.percentile(rgb[dark >= np.percentile(dark, 99.5)], 90, axis=0).astype(np.float32)
        trans = np.clip(1 - 0.83 * smooth(dark, 4) / max(float(air.max()), 0.1), 0.26, 1)
        result = (rgb - air) / trans[:, :, None] + air
    elif mode in ("low", "shadow"):
        base = smooth(y, 15)
        lifted = np.sqrt(np.maximum(0, base)) if mode == "low" else base + 0.35 * (1 - base) ** 2
        result = rgb * np.clip((lifted + 0.04) / (base + 0.04), 1, 3.2)[:, :, None]
    elif mode == "glare":
        # Compress specular highlights. Clipped source detail cannot be recovered.
        hi = np.clip((smooth(y, 3) - 0.65) / 0.35, 0, 1)
        result = (
            rgb * (1 - 0.31 * hi[:, :, None]) + np.clip(rgb - smooth(rgb, 3), -0.08, 0.08) * hi[:, :, None]
        )
    elif mode == "clarity":
        local = np.clip((y - smooth(y, 6)) * 0.78, -0.13, 0.13)
        result = rgb + local[:, :, None]
    elif mode == "sharp":
        high = y - smooth(y, 1.35)
        result = rgb + np.clip(high * np.clip((abs(high) - 0.009) * 60, 0, 1), -0.10, 0.10)[:, :, None]
    elif mode == "damage":
        g = byte(y * 255)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        changes = cv2.max(
            cv2.morphologyEx(g, cv2.MORPH_TOPHAT, k), cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, k)
        )
        hard = np.uint8(changes > p.get("threshold", 68)) * 255
        n, labels, stats, _ = cv2.connectedComponentsWithStats(hard)
        valid = np.zeros(n, np.uint8)
        for i, (x, y0, w, h, area) in enumerate(stats[1:], 1):
            if 2 <= area <= 60 or (area > 5 and max(w, h) > min(w, h) * 4 and min(w, h) <= 8):
                valid[i] = 255
        mask = valid[labels]
        if p.get("maskonly"):
            return Image.fromarray(mask).convert("RGBA")
        result = cv2.inpaint(byte(rgb * 255), mask, 3, cv2.INPAINT_TELEA) / 255
    else:
        raise ValueError(mode)
    return blend(im, result * 255, p.get("strength", 60))


def optics(im, p):
    check_size(im.size, 65)
    w, h = im.size
    if min(w, h) < 2:
        raise ValueError("2 px")
    src = np.asarray(im.convert("RGBa"))
    v = p.get("vertical", 0) / 200
    u = p.get("horizontal", 0) / 200
    if v or u:
        rect = np.float32([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]])
        quad = rect + np.float32(
            [
                [max(0, v) * w, max(0, u) * h],
                [-max(0, v) * w, max(0, -u) * h],
                [-max(0, -v) * w, -max(0, -u) * h],
                [max(0, -v) * w, -max(0, u) * h],
            ]
        )
        mat = cv2.getPerspectiveTransform(quad, rect)
        src = cv2.warpPerspective(src, mat, (w, h), flags=cv2.INTER_CUBIC)
    lens = p.get("lens", 0) * 0.0035
    ca = p.get("fringe", 0) * 0.00025
    if lens or ca:
        x = (np.arange(w, dtype=np.float32) - (w - 1) / 2)[None, :]
        y = (np.arange(h, dtype=np.float32) - (h - 1) / 2)[:, None]
        r2 = (x * x + y * y) / (max(w, h) / 2) ** 2
        planes = []
        for i, delta in enumerate((ca, 0, -ca, 0)):
            k = 1 + lens * r2 + delta
            planes.append(cv2.remap(src[:, :, i], x * k + (w - 1) / 2, y * k + (h - 1) / 2, cv2.INTER_CUBIC))
        src = cv2.merge(planes)
    return Image.frombytes("RGBa", (w, h), src.tobytes()).convert("RGBA")


def cube(path):
    path = Path(path)
    if path.stat().st_size > 32_000_000:
        raise ValueError("LUT ≤ 32 MB")
    entries = []
    n = 0
    lo, hi = np.zeros(3, np.float32), np.ones(3, np.float32)
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        parts = line.split("#")[0].split()
        if not parts or parts[0] == "TITLE":
            continue
        if parts[0] == "LUT_3D_SIZE":
            n = int(parts[1])
            if not 2 <= n <= 65:
                raise ValueError("LUT · 2–65")
        elif parts[0] == "DOMAIN_MIN":
            lo = np.float32(parts[1:])
        elif parts[0] == "DOMAIN_MAX":
            hi = np.float32(parts[1:])
        elif len(parts) == 3 and len(entries) < 65**3:
            entries.append([float(v) for v in parts])
        else:
            raise ValueError("3D .cube")
    table = np.array(entries, np.float32)
    if (
        n < 2
        or table.shape != (n**3, 3)
        or not np.isfinite(table).all()
        or lo.shape != (3,)
        or hi.shape != (3,)
        or not (hi > lo).all()
    ):
        raise ValueError("3D .cube")
    return table.reshape(n, n, n, 3), lo, hi


def grade(im, p):
    check_size(im.size, 68)
    mode = p.get("mode", "select")
    color = im.convert("RGB")
    if mode == "lut":
        lut, lo, hi = cube(p["lut"])
        out = Image.new("RGB", im.size)
        for y in range(0, im.height, 96):
            strip = np.float32(color.crop((0, y, im.width, min(im.height, y + 96)))) / 255
            xyz = np.clip((strip - lo) / (hi - lo), 0, 1) * (len(lut) - 1)
            base = np.minimum(np.int32(xyz), len(lut) - 2)
            f = xyz - base
            arr = np.zeros_like(strip)
            for dr in (0, 1):
                for dg in (0, 1):
                    for db in (0, 1):
                        r, g, b = (base + (dr, dg, db)).transpose(2, 0, 1)
                        weight = np.prod(np.where([dr, dg, db], f, 1 - f), axis=2)
                        arr += lut[b, g, r] * weight[:, :, None]
            out.paste(Image.fromarray(byte(arr * 255)), (0, y))
    elif mode == "transfer":
        ref = read_image(p["reference"]).convert("RGB")
        ref.thumbnail((900, 900))
        a = cv2.cvtColor(np.asarray(color), cv2.COLOR_RGB2LAB).astype(np.float32)
        b = cv2.cvtColor(np.asarray(ref), cv2.COLOR_RGB2LAB).astype(np.float32)
        ma, sa = cv2.meanStdDev(a)
        mb, sb = cv2.meanStdDev(b)
        for k in (1, 2) if p.get("keep_luma", True) else (0, 1, 2):
            a[:, :, k] = (a[:, :, k] - ma[k, 0]) * np.clip(sb[k, 0] / max(sa[k, 0], 1), 0.3, 3) + mb[k, 0]
        out = cv2.cvtColor(byte(a), cv2.COLOR_LAB2RGB)
    elif mode == "curves":
        bands = list(color.split())
        k = "RGB".index(p.get("channel", "R"))
        lut = byte(
            np.interp(
                np.arange(256),
                [0, 64, 128, 192, 255],
                [0, p.get("lo", 64), p.get("mid", 128), p.get("hi", 192), 255],
            )
        )
        bands[k] = bands[k].point(lut.tolist())
        out = Image.merge("RGB", bands)
    else:
        hsv = cv2.cvtColor(np.float32(color) / 255, cv2.COLOR_RGB2HSV)
        dist = np.abs((hsv[:, :, 0] - p.get("target", 25) + 180) % 360 - 180)
        select = np.clip(1 - dist / max(1, p.get("band", 35)), 0, 1) * np.clip(hsv[:, :, 1] * 10, 0, 1)
        hsv[:, :, 0] = (hsv[:, :, 0] + select * p.get("shift", 20)) % 360
        hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (1 + select * p.get("chroma", 12) / 100), 0, 1)
        out = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB) * 255
    return blend(im, out, p.get("strength", 75))


def depth(im, p, engine):
    check_size(im.size, 48)
    source = p.get("depthmap")
    if source:
        z = read_image(source).convert("L").resize(im.size, RES.LANCZOS)
    elif p.get("existing"):
        z = im.convert("L")
    else:
        z = engine.plane(im, "depth")
    if p.get("invert"):
        z = ImageOps.invert(z)
    if p.get("smooth_depth"):
        z = z.filter(ImageFilter.GaussianBlur(p["smooth_depth"] / 2))
    if p.get("levels", 0) > 1:
        k = p["levels"] - 1
        z = z.point([round(round(n * k / 255) * 255 / k) for n in range(256)])
    if p.get("parallax"):
        yy, xx = np.indices((im.height, im.width), dtype=np.float32)
        xx -= (np.float32(z) / 255 - 0.5) * p.get("offset", 26)
        out = cv2.remap(np.array(im.convert("RGBa")), xx, yy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        return Image.frombytes("RGBa", im.size, out.tobytes()).convert("RGBA")
    return z.convert("RGBA")
