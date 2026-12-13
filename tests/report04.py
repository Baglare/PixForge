"""Rebuild the self-contained Turkish quality report from local test results."""

import base64, csv, hashlib, io, json, re, subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from PIL import Image, ImageFont, ImageDraw
from .build03 import ROOT, DEST, BUILD
from pixforge.catalog import HOME, CATALOG
from pixforge.files import write_json

D = HOME / "lab04"
TITLE = "PixForge-0.4"


def contact():
    canvas = Image.new("RGB", (1248, 920), "#131820")
    dr = ImageDraw.Draw(canvas)

    def label(pos, s, size, color="#edf3fc"):
        dr.text(pos, s, font=ImageFont.truetype("C:/Windows/Fonts/seguisb.ttf", size), fill=color)

    label((32, 20), "PixForge 0.4", 30, "#ff985e")
    label((238, 23), "Karakter, ışık ve seçim", 26)

    def place(k, x, y, width, height):
        with Image.open(D / (k + ".png")) as src:
            pic = src.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)
            canvas.paste(pic, (x, y))

    for i, (k, name) in enumerate(
        [
            ("character", "Kaynak"),
            ("light-175", "PIXLRelight   /   175°"),
            ("light-5", "PIXLRelight   /   5°"),
        ]
    ):
        x = 32 + 400 * i
        place(k, x, 82, 384, 320)
        label((x, 412), name, 19)
    for i, (k, name) in enumerate(
        [
            ("character-hair", "0.3   /   Yaklaşık saç"),
            ("character-ai_bodyhair", "0.4   /   SegFormer B2"),
            ("character-sam2", "0.4   /   SAM 2, yüz"),
        ]
    ):
        x = 32 + 400 * i
        place(k, x, 476, 384, 320)
        label((x, 806), name, 19)
    label(
        (32, 867),
        "Maskeler tek bir illüstrasyona aittir. Tam çözünürlük ve diğer örnekler HTML raporunda yer alır.",
        18,
        "#adbcd4",
    )
    canvas.save(DEST / (TITLE + "-Karsilastirma.png"))


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    contact()
    records = [
        *(
            "scores matrix perf character lighting segmentation contours gen repeat stress validation armor demo fill".split()
        )
    ]
    if (D / "providers.json").exists():
        records.append("providers")
    data = {name: json.loads((D / (name + ".json")).read_text(encoding="utf8")) for name in records}
    data["models"] = {k: vars(m) for k, m in CATALOG.items()}
    data["fixtures"] = {
        "knight": {
            "checkpoint": "sdxl_lightning_4step.safetensors",
            "seed": 1134,
            "prompt": "Bust portrait, handsome adult knight with long dark hair in elaborate engraved dark steel plate armor and red cloak, blue mountains in background, semi-realistic fantasy character painting, brushstrokes, dramatic natural light",
        },
        "manga": {
            "checkpoint": "sdxl_lightning_4step.safetensors",
            "seed": 556,
            "prompt": "anime cel shaded graphic illustration of a steaming ramen bowl, lanterns and falling autumn leaves on a Japanese restaurant table, confident intricate dark ink outlines, flat pastel colors, manga",
        },
    }
    assert len(data["scores"]) == 176 and len(data["segmentation"]) == 36
    assert (
        "Ran 38 tests" in (D / "unit.txt").read_text(encoding="utf8")
        and "PNG OK" in (BUILD / "portable-check.txt").read_text()
    )
    note = "Spandrel CUDA üzerinde FP16 ve FP32 arasında en büyük fark 2/255 oldu. SPAN ve RealPLKSR için DirectML ile CPU arasındaki en büyük fark 1/255. "
    note += (
        (D / "providers.txt").read_text(encoding="utf8")
        if (D / "providers.txt").exists()
        else "ONNX Runtime CUDA sağlayıcısı bu koşuda doğrulanmadı."
    )
    if "cuda" in data.get("providers", {}).get("span", {}):
        note = "Spandrel FP16 ile FP32 en büyük farkı 2/255. SPAN ve RealPLKSR için DirectML ile CPU farkı en çok 1/255. ONNX Runtime GPU ayrı Python ortamında denendi. Ayrıntılar alttaki tabloda."
    images = {}
    for path in sorted(D.glob("*.png")):
        if path.stem == "hopper":
            continue
        with Image.open(path) as im:
            im.verify()
        images[path.stem] = path.read_bytes()
    images["board"] = (DEST / (TITLE + "-Karsilastirma.png")).read_bytes()
    for label in [
        "demo-mask-0",
        "demo-mask-1",
        "demo-mask-2",
        "knight-result",
        "fill-cpu",
        "fill-warm",
        "stress-output-3840",
        "stress-output-7680",
    ]:
        assert label in images, label
    for row in data["scores"]:
        key = row["key"]
        for name in (key, key[:-1] + "-ref", key + "-" + row["model"]):
            assert name in images, name
    for row in data["segmentation"]:
        assert row["image"] + "-" + row["key"] in images
    for name in (
        "character",
        "knight",
        "grace",
        "role-1",
        "coverage-0",
        "coverage-1",
        "layer-mask",
        "compare",
        "sam-studio",
        "gen-340",
        "gen-928",
        "gen-61",
        "previous-61",
    ):
        assert name in images
    csvfile = io.StringIO()
    w = csv.DictWriter(csvfile, fieldnames=data["scores"][0].keys())
    w.writeheader()
    w.writerows(data["scores"])
    template = (ROOT / "tests/report04.html").read_text(encoding="utf8")
    embedded = {k: base64.b64encode(v).decode() for k, v in images.items()}
    body = json.dumps(
        dict(images=embedded, results=data, note=note), ensure_ascii=False, allow_nan=False
    ).replace("<", r"\u003c")
    html = re.sub(
        r'src="images/([^"]+)\.png"', lambda m: 'src="data:image/png;base64,' + embedded[m[1]] + '"', template
    )
    html = html.replace("{{DATA}}", body)
    assert 'src="images/' not in html and "{{" not in template.replace("{{DATA}}", "")
    subprocess.run(
        ["node", "--check", "-"],
        input=html.rsplit("<script>", 1)[1].split("</script>")[0].encode(),
        check=True,
    )
    big = DEST / (TITLE + "-Rapor.html")
    big.write_text(html, encoding="utf8", newline="\n")
    package = DEST / (TITLE + "-Rapor.zip")
    logs = [
        "studio04-flow-final",
        "reg-studio04-1",
        "all04-release",
        "comparison04-final",
        "soak04",
        "qt-check04-final",
    ]
    with ZipFile(package, "w", ZIP_DEFLATED, compresslevel=3) as z:
        z.write(big, "index.html")
        z.write(DEST / "PixForge-0.4-Zirh.pixpack", "PixForge-0.4-Zirh.pixpack")
        for k, v in images.items():
            z.writestr(f"images/{k}.png", v)
        for key, values in data.items():
            z.writestr(f"data/{key}.json", json.dumps(values, ensure_ascii=False, indent=2))
        z.writestr("data/scores.csv", csvfile.getvalue().encode("utf-8-sig"))
        for f in [D / "unit.txt", BUILD / "portable-check.txt", *(HOME / (tag + ".log") for tag in logs)]:
            z.write(f, "data/" + f.name)
        z.writestr(
            "data/SHA256SUMS.txt",
            "".join(hashlib.sha256(v).hexdigest() + f"  images/{k}.png\n" for k, v in images.items()),
        )
    with ZipFile(package) as z:
        assert z.testzip() is None and z.read("index.html") == big.read_bytes()
        assert z.read("PixForge-0.4-Zirh.pixpack") == (DEST / "PixForge-0.4-Zirh.pixpack").read_bytes()
        payload = json.loads(html.split('id="dataset" type="application/json">')[1].split("</script>")[0])
        assert all(
            z.read("images/" + k + ".png") == base64.b64decode(v, validate=True)
            for k, v in payload["images"].items()
        )
        print(
            "Embedded and standalone PNG",
            len(images),
            "entries",
            len(z.namelist()),
            "HTML",
            big.stat().st_size,
            "ZIP",
            package.stat().st_size,
        )


if __name__ == "__main__":
    main()
