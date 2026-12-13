"""Ek araçların iki dilli Qt formları. Form değerleri işlem sözlüğünde saklanır."""

from PySide6.QtWidgets import QPlainTextEdit, QApplication
from .audit import TYPES, GOALS
from .design import label, button, row
from .catalog import CATALOG


def protection(f):
    f.check("protect_faces", "Yüzü koru · YuNet|Protect faces · YuNet")
    f.check("keep_color", "Renk ve tonları koru|Lock color and tone")
    f.check("protect_lines", "İnce çizgileri koru|Protect fine lines")
    f.check("protect_text", "Yazıları koru · OCR|Protect text · OCR")
    f.text("shield", "Koruma maskesi · isteğe bağlı|Optional protection mask", "", "image")


def fields(f, op):
    strength = "Yoğunluk|Strength"
    if op == "smart":
        f.choice("kind", "Görsel türü|Image type", TYPES)
        f.choice("goal", "Öncelik|Priority", GOALS, "balanced")
        f.hint(
            "Kural tabanlı tahmin. Yüz varsa YuNet kullanılır. Öneriyi elle değiştirebilirsin.|Heuristic analysis using YuNet for faces. Override the suggested type if needed."
        )
        f.box.addWidget(button("Görseli incele|Analyze image", f.inspect_image.emit, "info"))
        f.explanation = label("", "muted", True)
        f.box.addWidget(f.explanation)
        f.expand_button = button(
            "Öneriyi adımlar halinde uygula|Apply as editable steps", f.expand_analysis.emit
        )
        f.expand_button.hide()
        f.box.addWidget(f.expand_button)
        f.hint(
            "Ayrı adımlar tüm dosyalarda bu ayarları kullanır. Uyarlamalı toplu işlem için alttaki Uygula düğmesini seç.|Expanded steps reuse these settings. For adaptive batches use Apply below."
        )
        f.hint(
            "Önizle, önerilen zinciri çalıştırır. Kuyrukta her görsel ayrı değerlendirilir.|Preview runs the proposed pipeline. Each queued image is evaluated individually."
        )
    elif op == "letters":
        f.choice(
            "lang",
            "OCR dili|OCR language",
            {"tur+eng": "Türkçe + English", "tur": "Türkçe", "eng": "English"},
        )
        f.box.addWidget(button("Metni oku|Read text", f.inspect_image.emit, "letters"))
        f.transcript = QPlainTextEdit()
        f.transcript.setReadOnly(True)
        f.transcript.setFixedHeight(103)
        f.box.addWidget(f.transcript)
        f.box.addWidget(
            button(
                "Tümünü kopyala|Copy all",
                lambda: QApplication.clipboard().setText(f.transcript.toPlainText()),
            )
        )
        mode = f.choice(
            "mode",
            "İşlem|Action",
            {
                "mask": "Kelime maskesi|Word mask",
                "erase": "Yazıyı sil|Erase text",
                "replace": "Yazıyı değiştir|Replace text",
            },
        )
        f.text("match", "Kelime filtresi · boşsa tümü|Word filter · empty for all")
        f.choice("method", "Dolgu|Fill", {"classic": "Telea · klasik|Telea · classic", "lama": "LaMa · CPU"})
        f.depends("method", mode, ["erase", "replace"])
        f.text("content", "Yeni satır|New line")
        f.text("ink", "Yazı rengi|Text color", "#ffffff", "color")
        for key in ("content", "ink"):
            f.depends(key, mode, ["replace"])
        f.number("confidence", "Güven eşiği|Confidence", 0, 100, 35)
        f.number("pad", "Kenar payı|Margin", 0, 20, 3)
        f.hint(
            "İlk kurulum için OCR-Kur.cmd. Değiştirme tek satıra uygulanır. Tek bir satır seçmek için filtre kullan.|Run OCR-Kur.cmd for initial setup. Replacement draws one line. Filter to select its area."
        )
    elif op == "light":
        c = f.choice(
            "mode",
            "İşlem|Action",
            {
                "relight": "Derinlik · ışık simülasyonu|Depth · simulated light",
                "pixl": "PIXLRelight · AI (CC BY-NC)",
                "low": "Düşük ışık|Low light",
                "shadow": "Gölgeleri azalt|Lift shadows",
                "glare": "Parlamayı azalt|Reduce glare",
                "dehaze": "Pus gider|Dehaze",
                "clarity": "Yerel kontrast|Local contrast",
                "sharp": "Kenar keskinliği|Edge sharpening",
                "damage": "Çizik ve leke|Scratch and spot repair",
            },
        )
        f.number("strength", strength, 0, 100, 65)
        f.number("azimuth", "Işık yönü °|Direction °", 0, 359, 315)
        f.number("elevation", "Yükseklik °|Elevation °", 0, 90, 35)
        f.number("warm", "Sıcaklık|Warmth", -100, 100, 15)
        f.number("ambient", "Ortam %|Ambient %", 0, 150, 60)
        f.text("depthmap", "Derinlik dosyası · isteğe bağlı|Optional depth map", "", "image")
        for key in ("azimuth", "warm", "ambient"):
            f.depends(key, c, ["relight", "pixl"])
        for key in ("elevation", "depthmap"):
            f.depends(key, c, ["relight"])
        f.number("softness", "Yumuşaklık|Softness", 5, 100, 52)
        f.number("distance", "Işık merkez uzaklığı|Offset from center", 0, 100, 55)
        f.number("intensity", "Işık gücü %|Intensity %", 0, 200, 100)
        f.text("light_file", "Işık haritası · isteğe bağlı|Optional light map", "", "image")
        for key in ("softness", "distance", "intensity", "light_file"):
            f.depends(key, c, ["pixl"])
        f.number("threshold", "Hasar eşiği|Damage threshold", 12, 200, 68)
        f.check("maskonly", "Hasar maskesini göster|Show damage mask")
        for key in ("threshold", "maskonly"):
            f.depends(key, c, ["damage"])
        f.hint(
            "PIXLRelight öğrenilmiş ışık aktarımı yapar. İki dosya gerekir. Ticari kullanım yasak. Işık haritası konum ve yumuşaklığın yerini alır. Derinlik modu eğim tabanlıdır.|PIXLRelight uses a learned renderer. Both files required. Noncommercial only. A light map overrides position and softness. Depth mode simulates shading."
        )
    elif op == "optics":
        f.number("vertical", "Dikey perspektif|Vertical perspective", -75, 75, 0)
        f.number("horizontal", "Yatay perspektif|Horizontal perspective", -75, 75, 0)
        f.number("lens", "Radyal distorsiyon|Radial distortion", -80, 80, 0)
        f.number("fringe", "Renk saçılması|Chromatic fringe", -80, 80, 0)
        f.hint(
            "Manuel geometri düzeltmesi. Yüksek ayarlarda boş kenarları Kırp ile temizleyebilirsin.|Manual lens corrections. Crop uncovered edges after large adjustments."
        )
    elif op == "grade":
        c = f.choice(
            "mode",
            "Renk yöntemi|Grading",
            {
                "select": "Seçici renk|Selective color",
                "curves": "Kanal eğrisi|Channel curve",
                "transfer": "Referans paleti|Palette transfer",
                "lut": "3D LUT · .cube",
            },
        )
        f.number("strength", strength, 0, 100, 75)
        f.number("target", "Hedef ton °|Target hue °", 0, 359, 25)
        f.number("band", "Ton genişliği °|Hue width °", 1, 180, 35)
        f.number("shift", "Ton kaydır °|Hue shift °", -180, 180, 20)
        f.number("chroma", "Doygunluk|Saturation", -100, 100, 12)
        f.text("reference", "Referans görsel|Reference image", "", "image")
        f.check("keep_luma", "Parlaklığı koru|Keep luminance", True)
        f.text("lut", "3D .cube · 2–65", "", "image")
        f.choice("channel", "Kanal|Channel", {"R": "Kırmızı|Red", "G": "Yeşil|Green", "B": "Mavi|Blue"})
        for name, value in zip(("lo", "mid", "hi"), (64, 128, 192)):
            f.number(name, str(value) + " →", 0, 255, value)
        for mode, keys in (
            ("select", "target band shift chroma"),
            ("transfer", "reference keep_luma"),
            ("lut", "lut"),
            ("curves", "channel lo mid hi"),
        ):
            for k in keys.split():
                f.depends(k, c, [mode])
        f.hint(
            "Klasik renk işlemleri. Palet aktarımı Lab ortalaması ve yayılımını eşler.|Classical grading. Palette transfer matches Lab mean and spread."
        )


def hybrid(f, mode, source):
    choices = {
        **f.sr,
        **{k: v.label for k, v in CATALOG.items() if k in ("denoise", "deblur", "jpeg")},
        "classic": "Keskinlik · klasik|Classic sharpen",
        "original": "Özgün|Original",
    }
    f.choice("first", "A · Bölgesel model|A · Regional model", choices, "span")
    f.choice("second", "B · İkinci model|B · Second model", choices, "swin")
    f.number("mix", "B payı %|B weight %", 0, 100, 35)
    f.number("amount", "Bölge yoğunluğu|Region strength", 0, 100, 75)
    protection(f)
    for k in (
        "first",
        "second",
        "mix",
        "amount",
        "protect_faces",
        "protect_lines",
        "protect_text",
        "keep_color",
        "shield",
    ):
        f.depends(k, mode, ["hybrid"])
    f.hint(
        "SAM 2 için nesneye sol tıkla, dışarıda kalacak bölgeye sağ tıkla. Kutu da çizebilirsin. SegFormer seçimini fırçayla düzelt.|SAM 2 uses left clicks to include, right clicks to exclude or a box. Refine SegFormer with the brush."
    )
    shape = f.choice(
        "shape",
        "Çizim|Drawing",
        {
            "brush": "Fırça|Brush",
            "rect": "Dikdörtgen|Rectangle",
            "free": "Serbest alan|Lasso",
            "point": "Nokta + / −|Point + / −",
        },
    )
    f.number("tolerance", "Renk toleransı|Color tolerance", 1, 85, 24)
    f.depends("tolerance", shape, ["point"])

    def update():
        sam = source.currentData() == "sam2"
        if sam and shape.currentData() not in ("point", "rect"):
            shape.setCurrentIndex(shape.findData("point"))
        if not sam and source.currentData().startswith("ai_") and shape.currentData() == "point":
            shape.setCurrentIndex(shape.findData("brush"))
        f.canvas.shape = shape.currentData()
        f.groups["tolerance"].setVisible(not sam and f.canvas.shape == "point")
        for k in ("brush", "free"):
            shape.model().item(shape.findData(k)).setEnabled(not sam)
        shape.model().item(shape.findData("point")).setEnabled(not source.currentData().startswith("ai_"))
        f.canvas.update()

    source.currentIndexChanged.connect(update)
    shape.currentIndexChanged.connect(update)
    update()
    overlay = f.check("overlay", "Çizimi göster|Show strokes", True)

    def show():
        f.canvas.show_mask = overlay.isChecked()
        f.canvas.update()

    overlay.toggled.connect(show)
    show()
    f.box.addWidget(row(button("Maskeyi kaydet|Save mask", f.save_mask.emit, "save")))
