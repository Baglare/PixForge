"""Test çıktılarından etiketli karşılaştırma sayfaları. Orijinal PNG'ler değişmez."""

from pathlib import Path
from PIL import Image, ImageOps, ImageDraw, ImageFont
from .quality_run import OUT
from pixforge.files import read_image, RES

DEST = Path(__file__).resolve().parents[3] / "Artifacts" / "PixForge-0.2"
BG = "#11141b"
TEXT = "#f4f5f9"
SUB = "#a8b5c8"
HOT = "#ff9959"


def font(size, bold=False):
    return ImageFont.truetype("C:/Windows/Fonts/" + ("seguisb" if bold else "segoeui") + ".ttf", size)


def board(name, title, caption, rows, w=366, h=245):
    dest = DEST / (name + ".png")
    cols = len(rows[0])
    width = 64 + cols * (w + 16) - 16
    img = Image.new("RGB", (width, 155 + (h + 69) * len(rows) + 30), BG)
    pen = ImageDraw.Draw(img)
    pen.text(
        (32, 20),
        "PIXFORGE    /    0.2                                       RTX 4060 LAPTOP     •     8 GB",
        HOT,
        font(16, True),
    )
    pen.text((30, 48), title, TEXT, font(34, True))
    pen.text((32, 102), caption, SUB, font(17))
    for j, row in enumerate(rows):
        for i, (key, label, *more) in enumerate(row):
            x = 32 + i * (w + 16)
            y = 155 + j * (h + 69)
            frame = read_image(OUT / (key + ".png"))
            if more:
                frame = frame.crop(more[0])
            if key in ("pixel-out", "atlas", "hud-out"):
                frame = ImageOps.contain(frame, (w, h), RES.NEAREST)
            elif key in ("detail", "fantasy", "extend-out", "extend-in", "depth-out", "lama-in", "lama-out"):
                frame = ImageOps.contain(frame, (w, h), RES.LANCZOS)
            else:
                frame = ImageOps.fit(frame, (w, h), RES.LANCZOS)
            pen.rounded_rectangle((x, y, x + w - 1, y + h - 1), 8, "#1c393f")
            img.paste(frame, (x + (w - frame.width) // 2, y + (h - frame.height) // 2), frame)
            pen.text((x, y + h + 11), label, TEXT, font(17, True))
    pen.line((32, img.height - 41, width - 32, img.height - 41), "#36404b")
    pen.text(
        (32, img.height - 32),
        "13 ARALIK 2026     /     Yerel test çıktıları     •     Tam boyutlar ve ölçümler raporda",
        SUB,
        font(14),
    )
    img.save(dest)


if __name__ == "__main__":
    DEST.mkdir(exist_ok=True, parents=True)
    region = (103, 16, 231, 144)
    board(
        "Restorasyon",
        "Onarım neyi değiştirdi?",
        "Aynı portreden eşit büyütülmüş 128 × 128 px kesitler. Sağ sütun sıkıştırma öncesi referansı gösterir.",
        [
            [
                ("denoise-in", "Gürültülü girdi", region),
                ("denoise-out", "NAFNet SIDD", region),
                ("denoise-ref", "Referans", region),
            ],
            [
                ("jpeg-in", "JPEG  •  kalite 14", region),
                ("jpeg-out", "DeJPG SRFormer", region),
                ("jpeg-ref", "Referans", region),
            ],
            [
                ("face-in", "JPEG  •  kalite 14", region),
                ("face-out", "GFPGAN  •  sadakat %48", region),
                ("face-ref", "Referans", region),
            ],
        ],
        330,
        330,
    )
    board(
        "Secim",
        "Ön planı ayırma",
        "Aynı girdi ve aynı mat zemin. Alt sırada saç kenarlarının yakın görünümü.",
        [
            [
                (k + "-out", n)
                for k, n in zip(
                    ("u2netp", "portrait", "biref"),
                    ("U²-Net P   /   320 px", "MODNet   /   512 px", "BiRefNet Lite   /   1024 px"),
                )
            ],
            [
                (k + "-out", n, (140, 0, 323, 183))
                for k, n in zip(("u2netp", "portrait", "biref"), ("Genel ön plan", "Portre", "İnce detay"))
            ],
        ],
        345,
        345,
    )
    board(
        "Uretken",
        "Dolgu, genişletme ve üretken düzenleme",
        "İlk sütun girdi. LaMa çevreden örnekler, SDXL komutu izlerken mimariyi de değiştirebilir.",
        [
            [
                ("lama-in", "Özgün sahne"),
                ("lama-out", "LaMa   /   seçili alana dolgu"),
                ("extend-out", "LaMa   /   tuval genişletme"),
            ],
            [
                ("fantasy", "SDXL ile üretilen girdi"),
                ("detail", "SDXL Lightning   /   %32 değişim"),
                ("depth-out", "Depth Anything V2   /   göreli"),
            ],
        ],
        395,
        320,
    )
    board(
        "Oyun",
        "Doku ve oyun varlıkları",
        "Üstteki haritalar fotoğrafın parlaklık ve komşuluk ilişkilerinden tahmin edildi.",
        [
            [("pbr_albedo", "Kaynak doku"), ("pbr_height", "Yükseklik"), ("pbr_normal", "Normal   /   Y+")],
            [
                ("pbr_roughness", "Pürüzlülük"),
                ("pbr_ao", "Ortam gölgeleme"),
                ("pbr_orm", "ORM   /   metal 31"),
            ],
            [
                ("atlas", "4 kare   /   atlas"),
                ("pixel-out", "Piksel sanatı   /   8×"),
                ("hud-out", "Oyun arayüzü   /   4×"),
            ],
        ],
        350,
        285,
    )
    board(
        "Renk",
        "Yürütme ortamının renk üzerindeki etkisi",
        "DDColor Tiny  •  Aynı gri fotoğraf. Yeşil renk kayması nedeniyle bu sürümde CPU yolu seçildi.",
        [
            [
                ("color-in", "Girdi"),
                ("color-dml", "DirectML   /   deneme"),
                ("color-out", "CPU   /   uygulamanın çıktısı"),
            ]
        ],
        335,
        335,
    )
    print(DEST)
