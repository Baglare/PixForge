"""Local SAM 2 Tiny prompts and portrait / clothing SegFormer classes."""

import hashlib
import time
import numpy as np
import cv2
from PIL import Image
from .files import RES
from .neural import byte

LABELS = {
    "sam2": "SAM 2 · Nesne + / −|SAM 2 · Object + / −",
    "ai_hair": "Saç · SegFormer|Hair · SegFormer",
    "ai_eyes": "İki göz · SegFormer|Both eyes · SegFormer",
    "ai_face": "Yüz · SegFormer|Face · SegFormer",
    "ai_skin": "Cilt · SegFormer|Skin · SegFormer",
    "ai_lips": "Dudaklar · SegFormer|Lips · SegFormer",
    "ai_brows": "Kaşlar · SegFormer|Brows · SegFormer",
    "ai_jewels": "Takı ve gözlük · SegFormer|Jewelry and glasses · SegFormer",
    "ai_clothes": "Kıyafet · SegFormer B2|Clothing · SegFormer B2",
    "ai_accessory": "Aksesuar · SegFormer B2|Accessories · SegFormer B2",
    "ai_bodyhair": "Saç · tam boy B2|Hair · full body B2",
    "ai_back": "Kişi dışı · SegFormer B2|Outside person · SegFormer B2",
}
CLASSES = {
    "ai_hair": (13,),
    "ai_eyes": (4, 5),
    "ai_face": tuple(range(1, 13)),
    "ai_skin": (1, 2, 8, 9, 17),
    "ai_lips": (10, 11, 12),
    "ai_brows": (6, 7),
    "ai_jewels": (3, 14, 15, 16),
    "ai_clothes": (4, 5, 6, 7, 9, 10),
    "ai_accessory": (1, 3, 8, 16, 17),
    "ai_bodyhair": (2,),
    "ai_back": (0,),
}


def required(key):
    if key == "sam2":
        return ["sam2", "sam2dec"]
    if key not in CLASSES:
        return []
    return ["garment" if key in ("ai_clothes", "ai_accessory", "ai_bodyhair", "ai_back") else "parse"]


def normalized(a):
    return (np.float32(a) / 255 - np.float32([0.485, 0.456, 0.406])) / np.float32([0.229, 0.224, 0.225])


def cached(engine, key, pixels, compute):
    # Cache exactly one encoder result. Hash resized pixels, never trust a source path.
    token = (key, pixels.size, hashlib.sha256(pixels.tobytes()).digest())
    if not engine.selection_cache or engine.selection_cache[0] != token:
        engine.selection_cache = (token, compute())
    engine.last_run = time.monotonic()
    if (key, "CPU") not in engine.used:
        engine.used.append((key, "CPU"))
    return engine.selection_cache[1]


def prompts(p, size):
    coords, labels = [], []
    for subtract, _, stroke in p.get("strokes", []):
        if not stroke:
            continue
        if p.get("shape") == "rect" and len(stroke) > 1 and not subtract:
            a, b = stroke[0], stroke[-1]
            coords.extend([np.minimum(a, b), np.maximum(a, b)])
            labels.extend([2, 3])
        else:
            coords.append(stroke[-1])
            labels.append(0 if subtract else 1)
    if not any(labels) or len(labels) > 64:
        raise ValueError(
            "SAM 2 · Nesneye sol tıklayın veya bir kutu çizin. En fazla 64 nokta. / Left-click or draw a box. Max 64 points."
        )
    if 2 not in labels:
        coords.append((0, 0))
        labels.append(-1)
    return np.clip(np.float32([coords]), 0, 1) * np.float32(size), np.float32([labels])


def sam(im, p, engine):
    scale = 1024 / max(im.size)
    size = tuple(max(1, round(k * scale)) for k in im.size)
    points, labels = prompts(p, size)
    image = im.resize(size, RES.BILINEAR).convert("RGB")

    def encode():
        x = np.zeros((1024, 1024, 3), np.float32)
        x[: size[1], : size[0]] = normalized(image)
        engine._load("sam2")
        session = engine.session
        return dict(
            zip(
                [out.name for out in session.get_outputs()],
                session.run(None, {"pixel_values": np.ascontiguousarray(x.transpose(2, 0, 1)[None])}),
            )
        )

    features = cached(engine, "sam2", image, encode)
    engine._load("sam2dec")
    masks, scores = engine.session.run(
        ["pred_masks", "iou_scores"],
        dict(
            features,
            input_points=points,
            input_labels=labels,
            input_masks=np.zeros((1, 1, 256, 256), np.float32),
            has_input_masks=np.zeros(1, np.float32),
        ),
    )
    engine.used.append(("sam2dec", engine.backend))
    if not np.isfinite(scores).all() or not np.isfinite(masks).all():
        raise ValueError("SAM 2 · NaN")
    index = np.argsort(-scores[0])[p.get("candidate", 0)]
    logits = cv2.resize(masks[0, index], (1024, 1024))[: size[1], : size[0]]
    # SAM predicts region membership, not opacity. Keep a subpixel contour
    # but prevent low negative logits from tinting the unselected background.
    alpha = 255 * np.clip(0.5 + logits * 1.5, 0, 1)
    return Image.fromarray(byte(alpha)).resize(im.size, RES.BILINEAR)


def segment(im, p, engine):
    key = p["source"]
    if key == "sam2":
        return sam(im, p, engine)
    model = required(key)[0]
    image = im.resize((512, 512), RES.BILINEAR).convert("RGB")
    values = cached(engine, model, image, lambda: engine.predict(model, normalized(image)))
    expected = 19 if model == "parse" else 18
    if values.shape[0] != expected:
        raise ValueError("SegFormer · class count")
    # Interpolate logits first. Hard low-resolution argmax erases tiny eye contours.
    logits = cv2.resize(values.transpose(1, 2, 0), (512, 512))
    chosen = np.max(logits[:, :, CLASSES[key]], axis=-1)
    rest = np.max(logits[:, :, [i for i in range(expected) if i not in CLASSES[key]]], axis=-1)
    margin = chosen - rest
    a = np.clip(0.5 + margin * 0.7, 0, 1)
    return Image.fromarray(byte(255 * a)).resize(im.size, RES.BILINEAR)
