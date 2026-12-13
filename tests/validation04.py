"""UI character accuracy, border discontinuity, and RGB conversion of provider outputs."""

from pathlib import Path
import numpy as np
from PIL import Image
import cv2, json, re, unicodedata
from pixforge.catalog import HOME
from pixforge.files import read_image, write_json
from pixforge.letters import text_of, recognize

D = HOME / "lab04"


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFC", text).upper() if c.isalnum())


def cer(ref, text):
    a = normalize(ref)
    b = normalize(text)
    row = list(range(len(b) + 1))
    for i, v in enumerate(a, 1):
        new = [i]
        for j, w in enumerate(b, 1):
            new.append(min(row[j] + 1, new[-1] + 1, row[j - 1] + int(v != w)))
        row = new
    return round(row[-1] / max(len(a), 1), 4)


def ocr():
    rows = []
    for name, expected in (("ui1", "GÖREV Işık Çağı Save game Bölüm 17"), ("ui2", "Kristal 1.280")):
        for method in ["-ref", "lanczos", "swin", "span", "mosr", "dat", "plk", "pixel"]:
            path = D / (name + ("--ref" if method == "-ref" else "-4-" + method) + ".png")
            image = read_image(path)
            output = text_of(recognize(image, confidence=0))
            rows.append(
                dict(
                    image=path.stem, method=method, expected=expected, text=output, cer=cer(expected, output)
                )
            )
    print([(x["image"], x["cer"]) for x in rows])
    return rows


def border(name):
    rgb = np.float32(read_image(D / f"{name}.png"))[:, :, :3]
    thickness = (rgb.shape[0] - 640) // 2
    metrics = []
    for a in [rgb, rgb[::-1], rgb.transpose(1, 0, 2), rgb.transpose(1, 0, 2)[::-1]]:
        a = a[:, thickness:-thickness]
        strip = np.abs(np.diff(a[thickness - 10 : thickness + 1], axis=0)).mean(axis=(1, 2))
        metrics.append(
            dict(
                center_delta=round(float(strip[-1]), 3),
                peak10=round(float(strip.max()), 3),
                mean10=round(float(strip.mean()), 3),
            )
        )
    return metrics


def providers():
    data = json.loads((D / "providers.json").read_text())
    lab = cv2.cvtColor(
        np.asarray(read_image(D / "astronaut.png").convert("RGB"), np.float32) / 255, cv2.COLOR_RGB2LAB
    )
    for name in ("cpu", "dml", "cuda"):
        ab = D / f"provider/ab-{name}.npy"
        if ab.exists():
            lab[:, :, 1:] = cv2.resize(np.load(ab), (lab.shape[1], lab.shape[0]))
            rgb = np.rint(np.clip(cv2.cvtColor(lab, cv2.COLOR_LAB2RGB) * 255, 0, 255)).astype("uint8")
            Image.fromarray(rgb).save(D / f"ep-color-{name}.png")
    for key in ("face", "color", "lama"):
        for provider in ("dml", "cuda"):
            file = D / f"ep-{key}-{provider}.png"
            if not file.exists():
                continue
            ref = np.float32(Image.open(D / f"ep-{key}-cpu.png"))
            diff = abs(np.float32(Image.open(file)) - ref)
            data[key][provider].update(rgb_mean=round(float(diff.mean()), 4), rgb_max=int(diff.max()))
    write_json(D / "providers.json", data)
    print({k: {p: x.get("rgb_mean", x.get("error")) for p, x in v.items()} for k, v in data.items()})


if __name__ == "__main__":
    providers()
    write_json(
        D / "validation.json", dict(ocr=ocr(), borders={x: border(x) for x in ("previous-61", "gen-61")})
    )
