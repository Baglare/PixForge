"""PIXLRelight renderer. Analytic target illumination, no Marigold decomposition."""

import math
import time
import numpy as np
from PIL import Image
from .files import read_image, RES
from .neural import byte


def render(im, p, engine):
    if not p.get("strength", 65):
        return im.copy()
    model = "pixlrelight_renderer_int4"
    color = np.float32(im.resize((512, 512), RES.LANCZOS).convert("RGB")) / 255
    if p.get("light_file"):
        lamps = np.float32(read_image(p["light_file"]).convert("RGB").resize((512, 512), RES.BILINEAR)) / 255
    else:
        y, x = np.mgrid[-1:1:512j, -1:1:512j]
        angle = math.radians(p.get("azimuth", 315))
        offset = p.get("distance", 55) / 100
        r2 = (x - offset * math.cos(angle)) ** 2 + (y - offset * math.sin(angle)) ** 2
        lamps = np.float32(np.exp(-r2 / (2 * (max(5, p.get("softness", 52)) / 100) ** 2)))[:, :, None]
    t = p.get("warm", 15) / 200
    irradiance = np.clip(
        p.get("ambient", 60) / 300 + lamps * (p.get("intensity", 100) / 100) * np.float32([1 + t, 1, 1 - t]),
        0,
        1,
    )
    # Approximate albedo and residual from RGB, following the ONNX demo's light-map convention.
    target = np.concatenate(
        (0.85 * color + 0.15, irradiance, 0.45 * (irradiance - 0.5) + 0.12 * color + 0.5), axis=-1
    )
    engine._load(model)

    def nchw(a):
        return np.ascontiguousarray(a.transpose(2, 0, 1)[None], np.float32)

    result = engine.session.run(["rgb"], {"source_images": nchw(color), "target_intrinsics": nchw(target)})[0]
    if result.shape != (1, 3, 512, 512) or not np.isfinite(result).all():
        raise ValueError("PIXLRelight · RGB")
    engine.used.append((model, engine.backend))
    engine.last_run = time.monotonic()
    # Upsample the lighting difference, not the picture. Keep high-resolution source edges.
    delta = result[0].transpose(1, 2, 0) - color
    channels = []
    for i in range(3):
        correction = Image.fromarray(np.float32(delta[:, :, i])).resize(im.size, RES.BICUBIC)
        channel = np.float32(im.getchannel(i)) + np.asarray(correction) * (2.55 * p.get("strength", 65))
        channels.append(Image.fromarray(byte(channel)))
    return Image.merge("RGBA", (*channels, im.getchannel("A")))
