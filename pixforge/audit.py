"""Yerel fotoğraf incelemesi. Kurallar ve göreli ölçümler, kesin sınıflandırma değildir."""

from pathlib import Path
import math
import cv2
import numpy as np
from PIL import Image
from .files import RES
from .catalog import location

TYPES = {
    "auto": "Otomatik|Auto",
    "photo": "Fotoğraf|Photo",
    "portrait": "Portre|Portrait",
    "anime": "Anime",
    "fantasy": "Yarı gerçekçi çizim|Semi-realistic art",
    "ui": "Oyun arayüzü|Game UI",
    "pixel": "Piksel sanatı|Pixel art",
    "texture": "Doku|Texture",
    "synthetic": "Üretken kaynak|Generated source",
}
GOALS = {
    "fast": "Hızlı|Fast",
    "balanced": "Dengeli|Balanced",
    "detail": "Ayrıntı|Detail",
    "faithful": "Sadık|Faithful",
}


def small(im, edge=960):
    factor = min(1, edge / max(im.size))
    return im.resize(tuple(max(1, round(v * factor)) for v in im.size), RES.LANCZOS) if factor < 1 else im


def faces(im):
    from .neural import verify

    if not location("yunet").is_file() or min(im.size) < 48:
        return []
    thumb = small(im, 1280)
    detector = cv2.FaceDetectorYN.create(str(verify("yunet")), "", thumb.size, 0.73, 0.3, 500)
    _, items = detector.detect(cv2.cvtColor(np.asarray(thumb), cv2.COLOR_RGBA2BGR))
    if items is None:
        return []
    return [
        (
            round(x * im.width / thumb.width),
            round(y * im.height / thumb.height),
            round(w * im.width / thumb.width),
            round(h * im.height / thumb.height),
        )
        for x, y, w, h in items[:40, :4]
    ]


def generated(path):
    if not path or not Path(path).is_file():
        return False
    with Image.open(path) as img:
        return bool(
            set(img.info.keys()) & {"workflow", "parameters", "prompt"}
            or any(
                x in str(img.info.get("Software", "")).lower()
                for x in ("comfyui", "stable diffusion", "automatic1111")
            )
        )


def metrics(im):
    a = np.asarray(small(im))
    rgb = a[:, :, :3]
    mask = a[:, :, 3] > 50
    if not mask.any():
        mask = np.ones_like(mask)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    v = gray[mask]
    lap = cv2.Laplacian(gray, cv2.CV_32F)
    edges = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1))
    flat = (edges < max(15, np.percentile(edges[mask], 40))) & mask
    noise = float(np.median(abs(lap[flat])) / 3.016) if flat.any() else 0.0
    low, high = np.percentile(v, [3, 97])
    diffs = []
    for arr in (gray, gray.T):
        if arr.shape[1] > 32:
            delta = abs(np.diff(arr, axis=1))
            diffs.append(float((delta[:, 7::8].mean() + 0.7) / (delta.mean() + 0.7)))
    return dict(
        light=round(float(v.mean()), 1),
        range=round(float(high - low), 1),
        noise=round(noise, 2),
        texture=round(float(np.mean(abs(lap[mask]))), 2),
        block=round(float(np.mean(diffs)) if diffs else 1.0, 2),
        flat=round(float((edges[mask] < 9).mean()), 3),
        clip=round(float(((v < 3) | (v > 252)).mean()) * 100, 1),
        color=np.round(rgb[mask].mean(0), 1).tolist(),
    )


def compare(reference, result):
    b = small(result, 1024)
    a = reference.resize(b.size, RES.LANCZOS)
    pa, pb = [np.float32(x.convert("RGB")) for x in (a, b)]
    va, vb = [cv2.cvtColor(x, cv2.COLOR_RGB2GRAY) for x in (pa, pb)]

    def mean(x):
        return cv2.GaussianBlur(x, (11, 11), 1.5)

    x, y = mean(va), mean(vb)
    sim = ((2 * x * y + 6.5025) * (2 * (mean(va * vb) - x * y) + 58.5225)) / (
        (x * x + y * y + 6.5025) * (mean(va * va) - x * x + mean(vb * vb) - y * y + 58.5225)
    )
    mse = float(np.mean((pa - pb) ** 2))
    delta = float(np.abs(mean(pa) - mean(pb)).mean())
    ga, gb = [np.abs(cv2.Laplacian(z, cv2.CV_32F)) for z in (va, vb)]
    return dict(
        psnr=round(10 * math.log10(65025 / mse), 2) if mse else None,
        ssim=round(float(sim.mean()), 4),
        tone=round(delta, 2),
        detail=round(float((gb.mean() + 0.5) / (ga.mean() + 0.5)), 2),
        added=round(float(((ga < 8) & (gb > 40)).mean()) * 100, 2),
        alpha=round(float(abs(np.float32(a.getchannel("A")) - np.float32(b.getchannel("A"))).mean()), 2),
    )


def analyse(im, kind="auto", goal="balanced", path=None):
    sample = small(im, 480)
    m = metrics(im)
    count = len(faces(im))
    colors = sample.getcolors(128)
    transparent = sample.getchannel("A").getextrema()[0] < 220
    sat = float(cv2.cvtColor(np.asarray(sample.convert("RGB")), cv2.COLOR_RGB2HSV)[:, :, 1].mean())
    reasons = []
    automatic = kind == "auto"
    if kind == "auto":
        if generated(path):
            kind = "synthetic"
            reasons.append(
                "Üretimle ilişkili metadata var. Kaynak doğrulanamaz.|Generation metadata found. Provenance is uncertain."
            )
        elif colors and max(im.size) <= 160:
            kind = "pixel"
            reasons.append("Az renk ve küçük ızgara.|Few colors on a small grid.")
        elif transparent or colors or (m["flat"] > 0.7 and im.width > im.height * 2):
            kind = "ui"
            reasons.append(
                "Alfa, sınırlı palet veya geniş düz alanlar.|Alpha, a limited palette or large flat areas."
            )
        elif count:
            kind = "portrait"
            reasons.append("YuNet · " + str(count) + " yüz|YuNet · " + str(count) + " face(s)")
        elif m["flat"] > 0.44 and sat > 38:
            kind = "anime"
            reasons.append("Düz alanlar ve renkli konturlar.|Flat regions and colorful contours.")
        elif 0.93 < im.width / im.height < 1.08 and (m["texture"] > 12 or sat < 18) and m["flat"] < 0.4:
            kind = "texture"
            reasons.append("Kare kadraj ve yaygın yüzey ayrıntısı.|Square frame with distributed texture.")
        elif sat > 87:
            kind = "fantasy"
            reasons.append("Doygun palet ve ton geçişleri.|Saturated palette with tonal gradients.")
        else:
            kind = "photo"
            reasons.append(
                "Doğal ton dağılımı. Türü elle düzeltebilirsin.|Natural tonal range. Override the type if needed."
            )
    if kind not in TYPES or goal not in GOALS:
        raise ValueError("Profile")
    if automatic:
        reasons.append(
            "Tür güveni orta · yüz veya palet ipucu.|Type confidence: moderate · face or palette cue."
            if count or colors
            else "Tür güveni düşük · istatistiksel tahmin.|Type confidence: low · heuristic estimate."
        )
    problems = []

    def issue(condition, text, step):
        if condition:
            reasons.append(text)
            problems.append(step)

    if kind not in ("ui", "pixel"):
        issue(
            m["light"] < 78,
            "Düşük ışık → gölgeleri aç.|Low light → lift shadows.",
            dict(op="light", mode="low", strength=48),
        )
        issue(
            m["light"] > 192,
            "Parlak kadraj → açık tonları azalt.|Bright scene → lower highlights.",
            dict(op="adjust", highlight=-26),
        )
        issue(
            m["range"] < 123,
            "Dar ton aralığı → yerel kontrast.|Narrow tonal range → local contrast.",
            dict(op="light", mode="clarity", strength=34),
        )
        issue(
            m["block"] > 1.27,
            "8 px sınırlarında olası JPEG izi.|Possible JPEG blocking at 8 px intervals.",
            dict(op="repair", task="jpeg", strength=64),
        )
        issue(
            m["noise"] >= 5,
            "Düz alanlarda yüksek frekanslı değişim.|High-frequency variation in flat areas.",
            dict(op="repair", task="denoise", strength=65),
        )
        issue(
            m["texture"] < 4 and m["flat"] < 0.7,
            "Düşük kenar enerjisi, olası netlik kaybı.|Weak edges, possible detail loss.",
            dict(op="repair", task="deblur", strength=48),
        )
    if goal == "fast":
        problems = [
            dict(op="restore", mode={"denoise": "noise"}.get(x["task"], x["task"]), strength=52)
            if x["op"] == "repair"
            else x
            for x in problems
        ]
    steps = problems[:3]
    if kind == "pixel":
        steps.append(dict(op="up", model="pixel", scale=4))
        reasons.append("4× en yakın komşu renkleri korur.|4× nearest neighbor preserves pixel colors.")
    else:
        model = {
            "anime": "swin",
            "ui": "swin",
            "fantasy": "swin",
            "portrait": "span",
            "texture": "swin",
            "synthetic": "swin",
        }.get(kind, "span")
        if goal == "fast":
            model = "span"
        if goal == "faithful" and kind != "ui":
            model = "swin"
        if goal == "detail" and kind in ("photo", "fantasy", "anime", "portrait", "texture"):
            model = "plk" if location("plk").is_file() else "swin"
            reasons.append(
                "İki örnek ve iki ölçekte RealPLKSR daha düşük ortalama LPIPS verdi. İnce yazıları kontrol et.|RealPLKSR gave lower mean LPIPS on two samples at two scales. Inspect lettering."
                if model == "plk"
                else "RealPLKSR kurulu değil. SwinIR seçildi.|RealPLKSR unavailable. Using SwinIR."
            )
        if goal == "faithful" and not problems and min(im.size) >= 1080:
            reasons.append(
                "Belirgin kusur yok. Ek işlem önerilmiyor.|No clear defect. Leave the image as is."
            )
            return dict(kind=kind, metrics=m, count=count, reasons=reasons, steps=[])
        scale = 4 if goal == "detail" else 2
        if im.width * im.height * scale**2 > 50_000_000:
            scale = 1
        if scale > 1:
            steps.append(
                dict(
                    op="up",
                    model=model,
                    scale=scale,
                    strength={"faithful": 38, "balanced": 65, "fast": 75, "detail": 88}[goal],
                    protect_faces=bool(count),
                    protect_lines=kind == "ui",
                    keep_color=kind in ("fantasy", "portrait", "ui", "synthetic") or goal == "faithful",
                )
            )
            reasons.append(
                f"{model.upper()} · {scale}×  "
                + (
                    "Yüz alanını koru.|Protect face region."
                    if count
                    else "Özgün ayrıntıyla harmanla.|Blend with original detail."
                )
            )
        elif not steps:
            reasons.append("Büyük kaynakta ek büyütme önerilmiyor.|No further enlargement recommended.")
    return dict(kind=kind, metrics=m, count=count, reasons=reasons, steps=steps)
