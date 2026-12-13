"""Yalnız doğrulama sırasında üretilen örnekleri taşınabilir HTML ve ZIP'e alır."""

from pathlib import Path
from base64 import b64encode, b64decode
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from html import escape
from hashlib import sha256
import json
import re
import subprocess
from PIL import Image, ImageDraw
from .boards import font
from pixforge.catalog import HOME, CATALOG
from pixforge.files import load_json

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT.parents[1] / "Artifacts/PixForge-0.3"
D = HOME / "lab03"
Q = HOME / "quality"
DEST.mkdir(exist_ok=True, parents=True)
NAMES = {
    "portrait": "Portre",
    "photo": "Fotoğraf",
    "texture": "Doku",
    "fantasy": "Fantastik çizim",
    "anime": "Anime",
    "pixel": "Piksel sanatı",
    "ui": "Oyun arayüzü",
}
METHODS = {
    **{k: m.label for k, m in CATALOG.items()},
    "pixel": "En yakın komşu",
    "lanczos": "Lanczos",
    "torch": "Spandrel · Real-ESRGAN Plus 4×",
    "gentle": "YuNet + General",
    "extend": "LaMa • genişletme",
    "normal": "Normal tahmini",
    "seam": "Doku geçişi",
}
library = {}


def add(name, p=None):
    if name not in library:
        p = p or D / (name + ".png")
        with Image.open(p) as im:
            im.verify()
        library[name] = p
    return name


def contact():
    img = Image.new("RGB", (1440, 1072), "#111620")
    d = ImageDraw.Draw(img)

    def text(x, y, label, size, color="#f5f7fc", b=False):
        d.text((x, y), label, font=font(size, b), fill=color)

    text(42, 25, "PIXFORGE" + "   /   0.3     +     RTX 4060 LAPTOP", 17, "#ff995c", True)
    text(41, 55, "Bölgesel işlemler ve üretken dolgu", 38, b=True)
    text(
        43,
        117,
        "İlk sırada maskelenen yüzü ve büyütülmüş farkı, ikinci sırada iki farklı SDXL sonucunu inceleyebilirsin.",
        20,
        "#bac6d9",
    )
    for i, (key, label) in enumerate(
        [
            ("character", "Kaynak  ·  768 × 640"),
            ("hybrid", "SPAN + SwinIR-S  ·  yüz korumalı"),
            ("residual", "Mutlak RGB farkı  ·  10 kat görünür"),
            ("gen-source", "Kaynak  ·  768 × 640"),
            ("gen-340", "Maske içi üretim  ·  seed 340"),
            ("gen-928", "Maske içi üretim  ·  seed 928"),
        ]
    ):
        x, y = 42 + (i % 3) * 457, 185 + (i // 3) * 431
        with Image.open(D / (key + ".png")) as frame:
            img.paste(frame.resize((442, 368), Image.Resampling.LANCZOS), (x, y))
        text(x, y + 377, label, 19, "#ffaf7e" if i in (1, 4, 5) else "#e2e9f2", True)
    path = DEST / "PixForge-0.3-Karsilastirma.png"
    img.save(path)
    return path


def figure(key, title, src=None):
    add(key, src)
    uri = "data:image/png;base64," + b64encode(library[key].read_bytes()).decode()
    return (
        '<figure><button class="photo" data-zoom="'
        + key
        + '"><img src="'
        + uri
        + '" loading="lazy" data-img="'
        + key
        + '" alt="'
        + escape(title)
        + '"></button><figcaption>'
        + escape(title)
        + "</figcaption></figure>"
    )


def gallery(pairs):
    return '<div class="grid">' + "".join(figure(*it) for it in pairs) + "</div>"


def number(x):
    return "—" if x is None else str(x).replace(".", ",")


def row(items):
    return "<tr>" + "".join("<td>" + escape(number(x)) + "</td>" for x in items) + "</tr>"


def main():
    scores = load_json(D / "scores.json")
    assert len(scores) == 111 and all("lpips" in s for s in scores)
    assert len({(s["model"], s["key"]) for s in scores}) == len(scores)
    stats = load_json(Q / "measure.json")
    stress = load_json(Q / "stress.json")
    endurance = load_json(Q / "repeat.json")
    gen = load_json(D / "gen.json")
    flows = load_json(D / "flows.json")
    assert len(stats) == 21 and len(gen) == 3 and len(flows) >= 12
    for s in scores:
        add(s["key"])
        add(s["key"][:-1] + "-ref")
        add(s["key"] + "-" + s["model"])
    members = set(library)
    cold = "".join(
        row(
            [METHODS[r["model"]], r["sec"], r["warm"], r["vram"], r["tile"], r["psnr"], r["ssim"], r["lpips"]]
        )
        for r in scores
        if r["warm"] is not None
    )
    best = ""
    for key in dict.fromkeys(x["key"] for x in scores):
        rows = [s for s in scores if s["key"] == key]
        a = max(rows, key=lambda x: x["ssim"])
        b = min(rows, key=lambda x: x["lpips"])
        best += row(
            [
                NAMES[key[:-1]] + " " + key[-1] + "×",
                METHODS[a["model"]],
                a["ssim"],
                METHODS[b["model"]],
                b["lpips"],
            ]
        )
    scene = gallery(
        [
            ("character", "Kaynak · SDXL Lightning, seed 219"),
            ("hybrid", "SPAN %60 ve SwinIR-S %40 · yoğunluk %90"),
            ("residual", "Mutlak RGB farkı ×10 · siyah değişmedi"),
            ("face-lock", "YuNet merkezli yüz koruması"),
            ("skin", "Tahmini ten · örneklenen renk"),
            ("hair", "Tahmini saç · konum ve MODNet"),
            ("clothes", "Tahmini gövde · konum ve MODNet"),
            ("background", "Arka plan · U²-Net P"),
            ("transfer", "Renk aktarımı · anime karesinden"),
        ]
    )
    generation = gallery(
        [
            ("gen-source", "Özgün manzara"),
            ("zone", "Beyaz alanda üretim · 40 px iç geçiş"),
            ("gen-340", "Maske içi · 340"),
            ("gen-928", "Maske içi · 928"),
            ("gen-61", "Genişletme · 61 · LaMa ve SDXL"),
            ("live-comfy", "Yerel sunucu · Spandrel", Q / "comfy-ui.png"),
        ]
    )
    table_gen = "".join(
        row([s["seed"], " × ".join(map(str, s["size"])), s["strength"], s["seconds"], s["vram"]])
        for s in gen.values()
    )
    maps = gallery(
        [
            ("map_albedo", "Albedo olarak kullanılan giriş"),
            ("map_height", "Yükseklik tahmini"),
            ("map_normal", "Normal · OpenGL"),
            ("map_roughness", "Pürüzlülük tahmini"),
            ("map_ao", "Ortam gölgeleme tahmini"),
            ("map_orm", "ORM · metal değeri 0"),
            ("tile", "2 × 2 doku önizleme"),
            ("cut-4k", "4K alfa testi · merkez kırpımı", Q / "alpha-3840.png"),
            ("cut-8k", "8K alfa testi · merkez kırpımı", Q / "alpha-7680.png"),
        ]
    )
    extras = gallery(
        [
            ("lit", "Derinlikle ışık yönü · 65°"),
            ("layers", "Altı göreli derinlik seviyesi"),
            ("parallax", "Paralaks · yatay öteleme −21 px"),
            ("ocr", "Kaynak · Türkçe ve İngilizce"),
            ("ocr-edit", "OCR ve klasik düzeltme · 17 → 24"),
            ("ocr-protected", "Yazı korumalı SwinIR-S · 896 × 237"),
        ]
    )
    studio = gallery(
        [
            ("analysis", "Analiz ve gerekçeler"),
            ("mask-ui", "Dikdörtgen ile bölgesel seçim"),
            ("tabs-ui", "Bağımsız sekmeler"),
            ("tabs-en", "İngilizce görünüm"),
            ("portrait-ui", "Maske sürgüsü", Q / "studio.png"),
            ("face-ui", "Yüz onarımı", Q / "face-ui.png"),
            ("up-ui", "Model ve ayarlar", Q / "up-ui.png"),
            ("model-list", "Model kataloğu", HOME / "models.png"),
            ("export-ui", "Çıktı ayarları", HOME / "output.png"),
        ]
    )
    qa = ""
    for k, x in stats.items():
        name = escape(METHODS[k])
        if "error" in x:
            qa += f'<details><summary>{name} · Tamamlanamadı</summary><p>{escape(x["error"])}</p></details>'
            continue
        files = [
            ("qa-" + k + "-in", "Giriş", Q / (k + "-in.png")),
            ("qa-" + k + "-out", "Sonuç", Q / (k + "-out.png")),
        ]
        if "before" in x:
            files.append(("qa-" + k + "-ref", "Referans", Q / (k + "-ref.png")))
        change = f' · PSNR {number(x["before"])} → {number(x["after"])} dB' if "before" in x else ""
        qa += (
            f'<details><summary>{name} <span>{x["backend"].split(" · ")[0]} · {number(x["sec"])} sn{change}</span></summary><p>Örneklenen işlem belleği {x["ram"]} MiB RAM ve {number(x["vram"])} MiB ayrılmış GPU belleği. Parça {x["tile"] or "—"} px.</p>'
            + gallery(files)
            + "</details>"
        )
    links = ""
    for k, m in CATALOG.items():
        links += f'<tr><td><a href="{escape(m.source)}" rel="noreferrer">{escape(m.label)}</a></td><td>{number(m.mb)}</td><td>{escape(m.license)}</td><td><code>{m.sha[:12]}</code></td></tr>'
    counts = len([x for x in stats.values() if "error" not in x])
    scene_metrics = flows["hybrid"]
    tab = "{:,}".format(scene_metrics["protected"]).replace(",", ".")
    data = dict(scores=scores, labels=METHODS, names=NAMES)
    file = contact()
    image_data = {
        k: "data:image/png;base64," + b64encode(p.read_bytes()).decode() for k, p in library.items()
    }
    inline = {k: v for k, v in image_data.items() if k in members}
    template = Path(__file__).with_name("report03.html").read_text(encoding="utf8")
    values = dict(
        COLD=cold,
        BEST=best,
        SCENE=scene,
        GEN=generation,
        GTABLE=table_gen,
        MAPS=maps,
        EXTRA=extras,
        STUDIO=studio,
        QA=qa,
        LINKS=links,
        COUNT=len(library) + 1,
        OK=counts,
        FACE=tab,
        CHANGED=scene_metrics["changed"],
        FACESEC=number(scene_metrics["sec"]),
        OCR=flows["ocr-protected"]["protected"],
        TIME4=number(stress["3840"]["seconds"]),
        TIME8=number(stress["7680"]["seconds"]),
        VM=number(stress["7680"]["peak"]),
        IDLE=number(endurance["idle"]),
        ITER=number(endurance["elapsed"]),
        AFTER=endurance["after"],
        RAM="".join(row(values) for values in endurance["samples"]),
        INTRO="data:image/png;base64," + b64encode(file.read_bytes()).decode(),
        DATA=json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"),
        INITIALRIGHT=inline["fantasy4-swin"],
        INITIALLEFT=inline["fantasy4-lanczos"],
        IMAGES=json.dumps(inline, separators=(",", ":")),
    )
    html = re.sub(r"@@([A-Z0-9]+)@@", lambda m: str(values[m[1]]), template)
    main_path = DEST / "PixForge-0.3-Rapor.html"
    main_path.write_text(html, encoding="utf8", newline="\n")
    assert not re.search(r"@@[A-Z0-9]+@@", html)
    assert 'src="http' not in html
    for name in re.findall(r'data-img="([^"]+)"', html):
        assert name in library, name
    recovered = json.loads(html.split('id="bitmaps">', 1)[1].split("</script>", 1)[0])
    recovered.update(
        {
            key: uri
            for uri, key in re.findall(
                r'<img src="(data:image/png;base64,[^"]+)" loading="lazy" data-img="([^"]+)"', html
            )
        }
    )
    assert set(recovered) == set(library)
    assert all('src="data:image/png;base64,' in tag for tag in re.findall("<img [^>]*>", html))
    for k, uri in recovered.items():
        src = b64decode(uri.split(",", 1)[1], validate=True)
        assert src == library[k].read_bytes()
        with Image.open(BytesIO(src)) as check:
            check.verify()
    code = html.rsplit("<script>", 1)[1].split("</script>", 1)[0]
    subprocess.run(["node", "--check"], input=code, encoding="utf8", check=True)
    out = DEST / "PixForge-0.3-Rapor.zip"
    with ZipFile(out, "w", ZIP_DEFLATED, compresslevel=5) as z:
        z.write(main_path, "index.html")
        z.write(file, file.name)
        for name, p in library.items():
            z.write(p, "gorseller/" + name + ".png")
        for f in (
            D / "scores.json",
            D / "dml.json",
            D / "flows.json",
            D / "gen.json",
            Q / "measure.json",
            Q / "stress.json",
            Q / "repeat.json",
        ):
            z.write(f, "veriler/" + f.name)
        z.writestr(
            "veriler/modeller.json",
            json.dumps({k: vars(v) for k, v in CATALOG.items()}, ensure_ascii=False, indent=2),
        )
    with ZipFile(out) as z:
        assert not z.testzip() and z.read("index.html") == main_path.read_bytes()
        print("archive", len(z.namelist()), out.stat().st_size, sha256(out.read_bytes()).hexdigest())
    print(
        "images",
        len(image_data) + 1,
        "results",
        len(scores),
        "cases",
        counts,
        "html",
        main_path.stat().st_size,
    )


if __name__ == "__main__":
    main()
