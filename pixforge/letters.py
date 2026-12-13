"""Türkçe ve İngilizce Tesseract. Yerel kelime kutuları ve piksel maskeleri."""

from pathlib import Path
import hashlib
import os
import sys
from PIL import Image, ImageDraw, ImageFont
import cv2
import numpy as np
from .files import RES, check_size
from .catalog import HOME

ROOT = HOME / "ocr"
DIGESTS = {
    "tur": "7393381111e1152420fc4092cb44eef4237580d21b92bf30d7d221aad192c6b7",
    "eng": "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2",
}


def install_data(progress=lambda *_: None):
    from .model_store import Resource, fetch

    for index, (lang, digest) in enumerate(DIGESTS.items()):
        dest = ROOT / (lang + ".traineddata")
        item = Resource(
            "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/" + dest.name,
            digest, 6_000_000, "OCR · " + lang,
        )
        fetch(item, dest, lambda v, label: progress((index + v) / len(DIGESTS), label))


def recognize(im, lang="tur+eng", confidence=35):
    if lang not in ("tur+eng", "eng", "tur"):
        raise ValueError("OCR")
    if (ROOT / "engine").is_dir() and str(ROOT / "engine") not in sys.path:
        sys.path.insert(0, str(ROOT / "engine"))
    try:
        import tesserocr as ocr

        for part in lang.split("+"):
            if hashlib.sha256((ROOT / (part + ".traineddata")).read_bytes()).hexdigest() != DIGESTS[part]:
                raise FileNotFoundError()
    except (ImportError, OSError) as exc:
        raise RuntimeError("OCR-Kur.cmd dosyasını çalıştırın / Run OCR-Kur.cmd") from exc
    factor = min(2, 3200 / max(im.size))
    size = tuple(max(1, round(v * factor)) for v in im.size)
    frame = im.resize(size, RES.LANCZOS)
    paper = Image.new("RGB", size, "white")
    paper.paste(frame, mask=frame.getchannel("A"))
    gray = cv2.cvtColor(np.array(paper), cv2.COLOR_RGB2GRAY)
    if np.median(gray) < 114:
        gray = 255 - gray
    words = []
    with ocr.PyTessBaseAPI(path=str(ROOT), lang=lang, psm=ocr.PSM.AUTO) as api:
        api.SetImage(Image.fromarray(gray))
        api.Recognize()
        if not api.GetUTF8Text().strip():
            api.SetPageSegMode(ocr.PSM.SINGLE_BLOCK)
            api.Recognize()
        it = api.GetIterator()
        if it:
            level = ocr.RIL.WORD
            for r in ocr.iterate_level(it, level):
                if r.Confidence(level) < confidence:
                    continue
                rect = r.BoundingBox(level)
                if not rect:
                    continue
                word = (r.GetUTF8Text(level) or "").strip()
                if word:
                    words.append(
                        dict(
                            text=word,
                            score=round(r.Confidence(level)),
                            box=tuple(round(x / factor) for x in rect),
                            start=r.IsAtBeginningOf(ocr.RIL.TEXTLINE),
                        )
                    )
    return words


def text_of(words):
    return "".join(("\n" if w["start"] else " ") + w["text"] for w in words).strip()


def mask(im, p, words=None):
    words = recognize(im, p.get("lang", "tur+eng"), p.get("confidence", 35)) if words is None else words
    match = p.get("match", "").strip().casefold()
    selection = Image.new("L", im.size)
    draw = ImageDraw.Draw(selection)
    pad = p.get("pad", 3)
    for w in words:
        if not match or match in w["text"].casefold():
            x, y, u, v = w["box"]
            draw.rectangle((x - pad, y - pad, u + pad, v + pad), fill=255)
    return selection


def process(im, p, engine):
    check_size(im.size, 40)
    m = mask(im, p)
    if not m.getbbox():
        raise ValueError("Metin bulunamadı / No matching text")
    if p.get("mode") == "mask":
        return m.convert("RGBA")
    if p.get("method") == "lama":
        out = engine.inpaint(im, m)
    else:
        a = cv2.inpaint(np.array(im.convert("RGB")), np.array(m), 5, cv2.INPAINT_TELEA)
        out = Image.fromarray(a).convert("RGBA")
    if p.get("mode") == "replace":
        message = p.get("content", "").strip()
        if not message:
            raise ValueError("Yeni metin / Replacement")
        x, y, w, h = m.getbbox()
        draw = ImageDraw.Draw(out)
        fontpath = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts/seguisb.ttf"
        font = ImageFont.truetype(str(fontpath), 64)
        a, b, c, d = draw.textbbox((0, 0), message, font=font)
        size = max(1, int(63 * min((w - x) / max(c - a, 1), (h - y) / max(d - b, 1))))
        draw.text(
            ((x + w) / 2, (y + h) / 2),
            message,
            font=ImageFont.truetype(str(fontpath), size),
            anchor="mm",
            fill=p.get("ink", "#ffffff"),
        )
        # Replacement occupies the whole bounding line, including spaces.
        ImageDraw.Draw(m).rectangle((x, y, w - 1, h - 1), fill=255)
    out.putalpha(im.getchannel("A"))
    return Image.composite(out, im, m)
