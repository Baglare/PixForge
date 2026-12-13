"""İşlem parametreleri. Ekran ve kayıtlı zincirler aynı anahtarları kullanır."""

from copy import deepcopy
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QCheckBox,
    QSlider,
    QFileDialog,
    QColorDialog,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QComboBox,
)
from .design import tr, label, button, combo, spin, row, panel
from .catalog import CATALOG, DESCRIPTIONS, custom, location
from .effects import recommend
from . import forms03, torch_bridge
from .regions import AREAS
from . import semantic
from .files import PRESETS

GROUPS = {
    "Yapay zekâ|AI studio": {
        "smart": "Akıllı analiz|Smart analysis",
        "up": "Büyüt|Upscale",
        "enhance": "AI iyileştirme|AI enhance",
        "repair": "AI restorasyon|AI restoration",
        "face": "Yüz onarımı|Restore faces",
        "color": "Renklendir|Colorize",
        "depth": "Derinlik|Depth",
    },
    "Seçim ve dolgu|Select & fill": {
        "mask": "Maske ve arka plan|Mask & backdrop",
        "extend": "Tuvali genişlet|Outpaint",
        "letters": "Metin ve OCR|Text & OCR",
    },
    "Düzenleme|Edit": {
        "adjust": "Işık ve renk|Light & color",
        "light": "Işık ve kusurlar|Light & defects",
        "optics": "Lens ve perspektif|Lens & perspective",
        "grade": "Renk düzeni|Color grading",
        "geometry": "Kırp ve döndür|Crop & rotate",
        "resize": "Boyutlandır|Resize",
        "restore": "Klasik onarım|Classic repair",
        "filter": "Efektler|Effects",
    },
    "Oyun araçları|Game tools": {
        "seam": "Kesintisiz doku|Seamless texture",
        "pbr": "PBR haritaları|PBR maps",
        "pack": "Kanal paketle|Pack channels",
        "alpha": "Alfa temizliği|Clean alpha",
    },
    "Bağlantılar|Integrations": {"comfy": "ComfyUI"},
}
TOOLS = {k: t for group in GROUPS.values() for k, t in group.items()}
HOW = {
    "fit": "Sığdır ve doldur (alfa)|Fit with padding",
    "fill": "Kırparak doldur|Fill and crop",
    "stretch": "Esnet|Stretch",
    "inside": "Sınırlar içine sığdır|Fit inside",
}


class Form(QWidget):
    edited = Signal()

    def __init__(self, initial=None, margin=12):
        super().__init__()
        self.initial = initial or {}
        self.box = QVBoxLayout(self)
        self.box.setAlignment(Qt.AlignTop)
        self.box.setContentsMargins(margin, margin, margin, margin)
        self.box.setSpacing(8)
        self.inputs = {}
        self.groups = {}

    def watch(self, key, w, field):
        self.inputs[key] = w
        self.groups[key] = field
        self.box.addWidget(field)
        if isinstance(w, QSpinBox):
            w.valueChanged.connect(lambda *_: self.edited.emit())
        elif isinstance(w, QComboBox):
            w.currentIndexChanged.connect(lambda *_: self.edited.emit())
        elif isinstance(w, QCheckBox):
            w.toggled.connect(lambda *_: self.edited.emit())
        else:
            w.textChanged.connect(lambda *_: self.edited.emit())
        return w

    def section(self, name):
        self.box.addWidget(label(tr(name).upper(), "section"))

    def hint(self, text):
        self.box.addWidget(label(text, "muted", True))

    def choice(self, key, name, entries, default=None):
        w = combo(entries, self.initial.get(key, default))
        field, layout = panel(gap=4)
        if name:
            layout.addWidget(label(name, "strong"))
        layout.addWidget(w)
        return self.watch(key, w, field)

    def number(self, key, name, lo, hi, default, slider=True):
        sp = spin(lo, hi, self.initial.get(key, default))
        sp.setFixedWidth(82)
        field, layout = panel(gap=1)
        layout.addWidget(row(label(name), None, sp))
        if slider:
            s = QSlider(Qt.Horizontal)
            s.setRange(lo, hi)
            s.setValue(sp.value())
            sp.valueChanged.connect(s.setValue)
            s.valueChanged.connect(sp.setValue)
            layout.addWidget(s)
        return self.watch(key, sp, field)

    def check(self, key, name, default=False):
        c = QCheckBox(tr(name))
        c.setChecked(self.initial.get(key, default))
        return self.watch(key, c, c)

    def text(self, key, name, default="", kind=""):
        field, l = panel(gap=4)
        if name:
            l.addWidget(label(name))
        w = QPlainTextEdit() if kind == "prompt" else QLineEdit()
        if kind == "prompt":
            w.setPlainText(self.initial.get(key, default))
            w.setFixedHeight(80)
        else:
            w.setText(str(self.initial.get(key, default)))
        if kind in ("color", "image", "dir", "json"):

            def pick():
                if kind == "color":
                    c = QColorDialog.getColor(parent=self)
                    path = c.name() if c.isValid() else ""
                elif kind == "dir":
                    path = QFileDialog.getExistingDirectory(self, tr(name), w.text())
                else:
                    path = QFileDialog.getOpenFileName(
                        self, tr(name), "", "JSON (*.json)" if kind == "json" else "*.*"
                    )[0]
                if path:
                    w.setText(path)

            l.addWidget(row(w, button("", pick, "color" if kind == "color" else "open", "", name)))
        else:
            l.addWidget(w)
        return self.watch(key, w, field)

    def depends(self, key, c, values):
        def update():
            self.groups[key].setVisible(c.currentData() in values)

        c.currentIndexChanged.connect(update)
        update()

    def values(self):
        out = {}
        for k, w in self.inputs.items():
            if isinstance(w, QSpinBox):
                out[k] = w.value()
            elif isinstance(w, QCheckBox):
                out[k] = w.isChecked()
            elif isinstance(w, QComboBox):
                out[k] = w.currentText() if w.isEditable() else w.currentData()
            elif isinstance(w, QPlainTextEdit):
                out[k] = w.toPlainText()
            else:
                out[k] = w.text()
        return out

    def dimensions(self, w, h, include_original=False):
        opts = {"custom": "Özel|Custom", **{k: f"{k}   ·   {x} × {y}" for k, (x, y) in PRESETS.items()}}
        if include_original:
            opts = {"same": "İşlenen boyut|Processed size", **opts}
        c = self.choice("preset", "Boyut|Size", opts)
        x = self.number("w", "Genişlik|Width", 1, 65500, w, False)
        y = self.number("h", "Yükseklik|Height", 1, 65500, h, False)
        lock = self.check("lock", "Oranı kilitle|Lock aspect ratio", False)
        self.choice("how", "Yerleşim|Placement", HOW)

        def follow(origin, target, ratio):
            if lock.isChecked():
                target.blockSignals(True)
                target.setValue(round(origin.value() * ratio))
                target.blockSignals(False)

        x.valueChanged.connect(lambda: follow(x, y, h / w))
        y.valueChanged.connect(lambda: follow(y, x, w / h))

        def apply():
            key = c.currentData()
            if key in PRESETS:
                lock.setChecked(False)
                w1, h1 = PRESETS[key]
                x.setValue(w1)
                y.setValue(h1)
            for k in ("w", "h", "how", "lock"):
                self.groups[k].setVisible(key != "same" and (k != "lock" or key == "custom"))
            x.setEnabled(key == "custom")
            y.setEnabled(key == "custom")

        c.currentIndexChanged.connect(apply)
        apply()


class Inspector(Form):
    inspect_image = Signal()
    expand_analysis = Signal()
    save_mask = Signal()
    show_models = Signal(str)
    start_server = Signal()
    query_server = Signal()
    stop_server = Signal()

    def __init__(self, op, im, canvas, initial=None):
        super().__init__(initial)
        self.op, self.canvas = op, canvas
        self.box.addWidget(label(TOOLS[op], "title"))
        self.box.addSpacing(4)
        strength = "Yoğunluk|Strength"
        self.sr = {k: v.label for k, v in CATALOG.items() if v.kind == "sr"}
        self.sr.update({k: k[22:] for k in custom()})
        self.sr.update({key: meta["label"] for key, meta in torch_bridge.models().items()})
        if op in ("smart", "light", "optics", "grade", "letters"):
            forms03.fields(self, op)
        elif op == "up":
            self.choice("scale", "Ölçek|Scale", {2: "2×", 4: "4×", 8: "8×"})
            self.choice(
                "style",
                "Görsel türü|Content",
                {
                    "auto": "Otomatik|Automatic",
                    "photo": "Fotoğraf|Photo",
                    "art": "İllüstrasyon|Illustration",
                    "fantasy": "Yarı gerçekçi çizim|Semi-realistic art",
                    "ui": "Oyun arayüzü|Game UI",
                    "anime": "Anime",
                    "texture": "Oyun dokusu|Game texture",
                    "pixel": "Piksel sanatı|Pixel art",
                },
            )
            self.choice(
                "model",
                "Model",
                {
                    "auto": "Öneriyi kullan|Use suggestion",
                    **self.sr,
                    "pixel": "En yakın komşu|Nearest neighbor",
                    "lanczos": "Lanczos",
                },
            )
            self.check("half", "Spandrel · CUDA FP16 (deneysel)|Spandrel · CUDA FP16 (experimental)")
            self.depends("half", self.inputs["model"], list(torch_bridge.models()))
            info = label("", "accent", True)
            purpose = label("", "muted", True)
            rec, body = panel(role="pane", margin=8, gap=4)
            body.addWidget(info)
            body.addWidget(purpose)
            self.box.addWidget(rec)
            self.browse_model = button(
                "Modeli incele|Review model", lambda: self.show_models.emit(self.current_model), "depth"
            )
            body.addWidget(self.browse_model)
            self.number("strength", strength, 0, 100, 90)
            self.check("faithful", "Orijinale sadık kal|Preserve original")
            self.choice(
                "tile",
                "Parça boyutu|Tile size",
                {0: "Otomatik|Automatic", 64: "64 px", 128: "128 px", 192: "192 px", 256: "256 px"},
            )
            self.check("custom", "Özel hedef boyutu|Custom target size")
            self.number("width", "Genişlik|Width", 1, 65500, im.width * 2 if im else 1920, False)
            self.number("height", "Yükseklik|Height", 1, 65500, im.height * 2 if im else 1080, False)
            self.check("aspect", "Oranı koru|Lock ratio", True)
            if im:

                def pair(key, other, ratio):
                    def sync(n):
                        if self.inputs["aspect"].isChecked():
                            target = self.inputs[other]
                            target.blockSignals(True)
                            target.setValue(round(n * ratio))
                            target.blockSignals(False)
                            update()

                    self.inputs[key].valueChanged.connect(sync)

                pair("width", "height", im.height / im.width)
                pair("height", "width", im.width / im.height)
            self.hint(
                "AI en yakın üst ölçeği işler, ardından hedefe örnekler. 8× iki geçiş kullanır. Üretken düzenleme için ComfyUI seç.|AI runs the next supported scale and resamples. 8× uses two passes. Use ComfyUI for generation."
            )
            forms03.protection(self)
            more = button("Gelişmiş ayarlar|Advanced settings", role="ghost")
            more.setCheckable(True)
            more.setChecked(
                bool(
                    initial
                    and any(
                        initial.get(k)
                        for k in (
                            "keep_color",
                            "protect_faces",
                            "protect_lines",
                            "protect_text",
                            "shield",
                            "custom",
                            "tile",
                        )
                    )
                )
            )
            self.box.insertWidget(6, more)
            auto = recommend(im, "auto") if im else "general"

            def update():
                v = self.values()
                key = v["model"]
                if key == "auto":
                    key = auto if v["style"] == "auto" else recommend(im, v["style"])
                use = key not in ("pixel", "lanczos")
                for k in ("strength", "faithful", "tile"):
                    self.groups[k].setVisible(use)
                self.groups["style"].setVisible(v["model"] == "auto")
                self.groups["scale"].setVisible(not v["custom"])
                self.groups["custom"].setVisible(True)
                for k in ("width", "height", "aspect"):
                    self.groups[k].setVisible(v["custom"])
                for k in ("tile", "shield", "keep_color", "protect_faces", "protect_text", "protect_lines"):
                    self.groups[k].setVisible(use and more.isChecked())
                size = f"{im.width*v['scale']} × {im.height*v['scale']} px\n" if im else ""
                if v["custom"]:
                    size = f"{v['width']} × {v['height']} px\n"
                name = self.sr.get(
                    key, tr("En yakın komşu|Nearest neighbor") if key == "pixel" else "Lanczos"
                )
                if im:
                    w, h = (
                        (v["width"], v["height"])
                        if v["custom"]
                        else (im.width * v["scale"], im.height * v["scale"])
                    )
                    size += tr("Çıktı belleği|Output buffer") + f"  {4*w*h/1048576:.1f} MiB\n"
                self.current_model = key
                self.browse_model.setVisible(use)
                self.browse_model.setText(
                    tr("Modeli indir…|Get model…")
                    if use and not location(key).exists()
                    else tr("Model ve lisans|Model and license")
                )
                if use and not location(key).exists():
                    name += tr(" · İndir| · Download")
                info.setText(
                    size + name if use and v["strength"] else size + (name if not use else "Lanczos")
                )
                purpose.setText(
                    tr(
                        DESCRIPTIONS.get(
                            key, "Spandrel · CUDA / CPU" if key.startswith("pt-") else "Özel ONNX|Custom ONNX"
                        )
                        if use and v["strength"]
                        else "Klasik yeniden boyutlandırma. Sinir ağı kullanılmaz.|Classical resampling. No neural inference."
                    )
                )

            self.edited.connect(update)
            more.toggled.connect(update)
            update()
        elif op == "enhance":
            self.choice("model", "Model", self.sr, "general")
            self.number("strength", strength, 0, 100, 80)
            self.hint(
                "Yerel kontrast ve AI ayrıntı onarımı. Boyutu korur.|Local contrast and AI detail recovery at the input resolution."
            )
        elif op == "repair":
            task = self.choice(
                "task",
                "Sorun|Defect",
                {
                    "denoise": "Sensör gürültüsü|Sensor noise",
                    "deblur": "Hareket bulanıklığı|Motion blur",
                    "jpeg": "JPEG sıkıştırma|JPEG compression",
                },
            )
            details = label("", "muted", True)
            self.box.addWidget(details)

            def describe():
                k = task.currentData()
                details.setText(
                    CATALOG[k].label
                    + (" · 1×" if location(k).is_file() else tr(" · İndir| · Download"))
                    + "\n"
                    + tr(DESCRIPTIONS[k])
                )

            task.currentIndexChanged.connect(describe)
            describe()
            self.number("strength", strength, 1, 100, 85)
            self.hint(
                "Çözünürlük ve alfa korunur. Yoğunluğu düşürerek özgün dokuyu geri katabilirsin.|Keeps size and alpha. Lower strength to bring original texture back."
            )
        elif op == "face":
            method = self.choice(
                "method",
                "Yöntem|Method",
                {"gentle": "Ayrıntı · Real-ESRGAN|Detail · Real-ESRGAN", "gfpgan": "GFPGAN v1.4 · CPU"},
            )
            self.hint(
                "YuNet yüzü bulur. Ayrıntı modu yalnızca ince dokuyu güçlendirir. İsteğe bağlı GFPGAN yüz özelliklerini değiştirebilir.|YuNet detects faces. Detail boosts fine textures only. Optional GFPGAN may change facial features."
            )
            self.number("strength", strength, 1, 100, 45)
            self.number("fidelity", "Yüz sadakati|Face fidelity", 0, 100, 48)
            self.depends("fidelity", method, ["gfpgan"])
            self.groups["fidelity"].layout().addWidget(
                label(
                    "Sadakati yükseltmek özgün yüzün genel şeklini ve tonunu daha çok korur. Kimlik garantisi vermez.|Higher fidelity retains more of the original tone and broad features. Identity can still change.",
                    "muted",
                    True,
                )
            )
        elif op == "color":
            self.hint(
                "DDColor Tiny · CPU. Siyah beyaz fotoğrafların renklerini tahmin eder. Gerçek tarihî renkler bilinemez.|DDColor Tiny · CPU. Estimates colors for monochrome photos. Historical colors are unknown."
            )
            self.number("strength", strength, 1, 150, 100)
        elif op == "depth":
            self.hint(
                "Depth Anything V2 Small · Göreli derinlik, yakın yüzeyler açık.|Depth Anything V2 Small · Relative depth, near surfaces are light."
            )
            self.check("invert", "Ters çevir|Invert")
            self.check("existing", "Girdiyi harita olarak kullan|Use input as depth")
            self.text("depthmap", "Harita dosyası · isteğe bağlı|Optional depth map", "", "image")
            self.number("smooth_depth", "Yumuşatma|Smooth", 0, 40, 0)
            self.number("levels", "Katman · 0 kapalı|Levels · 0 off", 0, 32, 0)
            self.check("parallax", "Paralaks görünümü|Parallax view")
            self.number("offset", "Yatay hareket|Horizontal shift", -120, 120, 26)
        elif op == "restore":
            self.hint(
                "Bu filtreler CPU üzerinde çalışır. Öğrenilmiş modeller için AI restorasyon aracını seç.|CPU filters. Choose AI restoration for learned models."
            )
            self.choice(
                "mode",
                "İşlem|Operation",
                {
                    "auto": "Otomatik|Auto",
                    "dark": "Düşük ışık|Low light",
                    "noise": "Gürültü gider|Denoise",
                    "jpeg": "JPEG izlerini azalt|Reduce JPEG artifacts",
                    "deblur": "Bulanıklık gider|Deblur",
                    "sharp": "Keskinleştir|Sharpen",
                    "old": "Eski fotoğraf|Old photo",
                },
            )
            self.number("strength", strength, 0, 100, 75)
        elif op == "adjust":
            self.section("Işık|Light")
            for k, t in [
                ("ev", "Pozlama × 0,01 EV|Exposure × 0.01 EV"),
                ("light", "Parlaklık|Brightness"),
                ("contrast", "Kontrast|Contrast"),
                ("shadow", "Gölgeler|Shadows"),
                ("highlight", "Açık tonlar|Highlights"),
                ("gamma", "Gamma × 0,01|Gamma × 0.01"),
            ]:
                m = 300 if k == "ev" else 100
                self.number(
                    k, t, -m if k != "gamma" else 10, m if k != "gamma" else 300, 100 if k == "gamma" else 0
                )
            self.section("Renk|Color")
            for k, t in [
                ("sat", "Doygunluk|Saturation"),
                ("vivid", "Canlılık|Vibrance"),
                ("temp", "Sıcaklık|Temperature"),
                ("tint", "Yeşil ton|Tint"),
                ("hue", "Renk tonu|Hue"),
                ("red", "Kırmızı|Red"),
                ("green", "Yeşil|Green"),
                ("blue", "Mavi|Blue"),
            ]:
                m = 180 if k == "hue" else 100
                self.number(k, t, -m, m, 0)
            self.section("RGB eğrisi|RGB curve")
            for k, v in zip(("lo", "mid", "hi"), (64, 128, 192)):
                self.number(k, f"{v} →", 0, 255, v)
        elif op == "filter":
            self.choice(
                "mode",
                "Efekt|Effect",
                {
                    "mono": "Siyah beyaz|Monochrome",
                    "sepia": "Sepya|Sepia",
                    "cyan": "Siyanotip|Cyanotype",
                    "negative": "Negatif|Negative",
                    "poster": "Poster",
                    "blur": "Bulanıklaştır|Blur",
                    "vignette": "Vinyet|Vignette",
                },
            )
            self.number("strength", strength, 0, 100, 80)
        elif op == "resize":
            self.dimensions(*(im.size if im else (1920, 1080)))
        elif op == "geometry":
            self.choice(
                "ratio",
                "Oran|Aspect",
                {
                    "free": "Serbest|Free",
                    **{x: x for x in ("1:1", "4:5", "3:2", "4:3", "16:9", "9:16", "21:9")},
                },
            )
            self.check("smart", "Orana akıllı kırp · U²-Net P|Smart crop to ratio · U²-Net P")
            ratio = self.inputs["ratio"]
            self.depends("smart", ratio, [ratio.itemData(i) for i in range(1, ratio.count())])
            self.choice(
                "flip",
                "Yansıt|Mirror",
                {
                    "none": "Yok|None",
                    "x": "Yatay|Horizontal",
                    "y": "Dikey|Vertical",
                    "both": "Her ikisi|Both",
                },
            )
            self.number("angle", "Döndür °|Rotate °", -180, 180, 0)
            self.section("Kenarları kırp (%)|Trim edges (%)")
            for k, t in zip(
                ("left", "right", "top", "bottom"), ("Sol|Left", "Sağ|Right", "Üst|Top", "Alt|Bottom")
            ):
                self.number(k, t, 0, 99, 0)
        elif op == "mask":
            self.mask()
        elif op == "extend":
            self.choice("mode", "Dolgu|Fill", {"lama": "LaMa · CPU", "transparent": "Şeffaf|Transparent"})
            self.number("x", "Sol ve sağ %|Left and right %", 0, 75, 15)
            self.number("y", "Üst ve alt %|Top and bottom %", 0, 75, 15)
        elif op == "pbr":
            mode = self.choice(
                "mode",
                "Harita|Map",
                {
                    "normal": "Normal",
                    "height": "Yükseklik|Height",
                    "roughness": "Pürüzlülük|Roughness",
                    "ao": "Ortam gölgeleme · AO|Ambient occlusion",
                    "orm": "ORM",
                },
            )
            self.number("strength", strength, 1, 100, 40)
            self.number("smooth", "Yumuşatma|Smoothness", 1, 80, 10)
            self.number("metal", "ORM · Metal|ORM · Metallic", 0, 255, 0)
            self.check("dx", "DirectX · Y−")
            self.depends("metal", mode, ["orm"])
            self.depends("dx", mode, ["normal"])
            self.check("invert", "Yüksekliği ters çevir|Invert height")
            self.depends("invert", mode, ["normal", "height", "ao", "orm"])
            self.hint(
                "Parlaklık tabanlı tahmin. Tüm set için Dışa aktar → PBR.|Estimated from luminance. Export → PBR for a full set."
            )
        elif op == "seam":
            self.check("repeat", "2 × 2 tekrar görünümü|2 × 2 repeat view")
            self.number("strength", "Geçiş genişliği %|Blend width %", 1, 100, 33)
            self.hint(
                "Doku iki eksende yarım periyot kaydırılıp harmanlanır.|Blends half-period offsets along both axes."
            )
        elif op == "alpha":
            self.check("trim", "Şeffaf alanı kırp|Trim transparent area")
            self.number("low", "Alt eşik|Low", 0, 254, 12)
            self.number("high", "Üst eşik|High", 1, 255, 242)
            self.number("grow", "Genişlet / daralt|Expand / shrink", -10, 10, 0)
            self.check("bleed", "Şeffaf kenarlara renk yay|Bleed edge colors", True)
        elif op == "pack":
            for key in "RGBA":
                c = self.choice(
                    key,
                    key,
                    {
                        **{k: k for k in "RGBA"},
                        "L": "Parlaklık|Luminance",
                        "0": "0",
                        "255": "255",
                        "file": "Görselden|From file",
                    },
                    key,
                )
                self.text(key + "_file", "", "", "image")
                self.depends(key + "_file", c, ["file"])
        elif op == "comfy":
            recipe = self.choice(
                "recipe",
                "İş akışı|Workflow",
                {
                    "detail": "SDXL Lightning · Üretken|SDXL Lightning · Generative",
                    "spandrel": "Spandrel · Büyüt|Spandrel · Upscale",
                    "custom": "API JSON",
                },
                "custom" if self.initial.get("workflow") else "detail",
            )
            self.number("port", "127.0.0.1", 1024, 65535, 8188, False)
            self.stop_button = button("Durdur|Stop", self.stop_server.emit)
            self.box.addWidget(
                row(
                    button("Başlat|Start", self.start_server.emit),
                    button("Bağlan|Connect", self.query_server.emit),
                    self.stop_button,
                )
            )
            self.hint(
                "Başlat ile taşınabilir kurulumu seç. Bağlan açık sunucudaki modelleri listeler. Yalnızca PixForge’un açtığı sunucu durdurulur.|Start a portable install or connect to list models. Stop only affects a server started here."
            )
            self.text("workflow", "API JSON", "", "json")
            self.text(
                "checkpoint",
                "SDXL Lightning · 4 adım|SDXL Lightning · 4 steps",
                "sdxl_lightning_4step.safetensors",
            )
            self.text("upscaler", "Spandrel", "realesrganX4plus_v1.pt")
            self.text("prompt", "Komut|Prompt", "", "prompt")
            self.text("negative", "Negatif komut|Negative prompt")
            zone = self.choice(
                "zone",
                "Üretim alanı|Generation region",
                {
                    "frame": "Sahne tamamı|Entire scene",
                    "file": "Maske içinde|Inpaint mask",
                    "expand": "Dışa genişlet|Outpaint",
                },
            )
            self.text("generation_mask", "Beyaz alanı doldur|Fill white region", "", "image")
            self.number("border", "Kenar payı %|Border %", 1, 45, 12)
            self.check(
                "guide_fill",
                "Kenar rehberi · LaMa CPU|Border guidance · LaMa CPU",
                location("lama").is_file(),
            )
            self.number("transition", "İçe geçiş · px|Inner feather · px", 0, 96, 24)
            self.number("fill_strength", "Üretim yoğunluğu %|Fill denoise %", 5, 100, 72)
            self.text("node", "CLIPTextEncode ID")
            self.number("strength", "Değişim %|Denoise %", 1, 100, 32)
            self.number("seed", "Tohum|Seed", 0, 2147483647, 419, False)
            for field in ("workflow", "node", "checkpoint", "upscaler", "prompt", "strength", "seed"):
                self.depends(
                    field,
                    recipe,
                    {
                        "workflow": ["custom"],
                        "node": ["custom"],
                        "prompt": ["custom", "detail"],
                        "upscaler": ["spandrel"],
                    }.get(field, ["detail"]),
                )

            def region_visibility():
                detail = recipe.currentData() == "detail"
                for key in ("zone", "negative"):
                    self.groups[key].setVisible(detail)
                for key in ("transition", "fill_strength"):
                    self.groups[key].setVisible(detail and zone.currentData() != "frame")
                for key, what in (
                    ("generation_mask", "file"),
                    ("border", "expand"),
                    ("guide_fill", "expand"),
                    ("strength", "frame"),
                ):
                    self.groups[key].setVisible(detail and zone.currentData() == what)

            zone.currentIndexChanged.connect(region_visibility)
            recipe.currentIndexChanged.connect(region_visibility)
            region_visibility()
            hints = {
                "detail": "SDXL Lightning · 4 adım, en çok 1024 px. Maskede özgün alfa korunur. Genişletme yeni, opak kenarlara çizim ekler.|4-step SDXL Lightning, up to 1024 px. Inpainting keeps alpha. Outpainting adds opaque borders.",
                "spandrel": "Sunucuda kurulu büyütme modelinin doğal ölçeği kullanılır. Şeffaflık ayrı büyütülür. Büyük çıktılar bellek gerektirir.|Uses the installed upscaler's native scale and resizes alpha separately. Large outputs require more memory.",
                "custom": "Güvenilir API JSON’da LoadImage girdileri değiştirilir. Metin için düğüm kimliği veya {prompt} kullan. Son çıkış alınır.|Trusted API JSON replaces LoadImage inputs. Use a node ID or {prompt} for text. Uses final output.",
            }
            help_text = label("", "muted", True)
            self.box.addWidget(help_text)

            def describe():
                help_text.setText(tr(hints[recipe.currentData()]))

            recipe.currentIndexChanged.connect(describe)
            describe()
            self.hint("Harici sunucu girdileri saklayabilir.|An external server may retain inputs.")

        if op not in ("geometry", "resize", "pack", "seam", "extend", "alpha", "comfy", "pbr"):
            toggle = button("Katman ve koruma|Layer & protection")
            toggle.setCheckable(True)
            self.box.addWidget(toggle)
            self.text("layer_name", "Katman adı|Layer name")
            self.number("opacity", "Opaklık %|Opacity %", 0, 100, 100)
            self.text("layer_file", "Etki maskesi · beyaz|Apply to white", "", "image")
            self.number("layer_blur", "Geçiş · px|Feather · px", 0, 60, 0)
            self.text("guard_file", "Koruma · beyaz|Protect white", "", "image")
            self.check("guard_face", "Yüzü kilitle · SegFormer (araştırma)|Lock face · SegFormer (research)")
            group = ("layer_name", "opacity", "layer_file", "layer_blur", "guard_file", "guard_face")

            def expand(visible):
                for k in group:
                    self.groups[k].setVisible(visible)

            toggle.toggled.connect(expand)
            toggle.setChecked(any(self.initial.get(k) for k in group))
            expand(toggle.isChecked())

    def mask(self):
        mode = self.choice(
            "mode",
            "İşlem|Action",
            {
                "cut": "Arka planı kaldır|Remove background",
                "hybrid": "Bölgesel AI · A + B|Regional AI · A + B",
                "reference": "Referanstan yapıştır|Composite reference",
                "blur": "Arka planı bulanıklaştır|Blur background",
                "solid": "Arka plan rengi|Solid backdrop",
                "image": "Arka planı değiştir|Replace background",
                "mask": "Maskeyi göster|Output mask",
                "replace_alpha": "Alfa kanalını değiştir|Replace alpha",
                "erase": "Klasik silgi · Telea|Classic erase · Telea",
                "lama": "AI dolgu · LaMa CPU|AI fill · LaMa CPU",
            },
        )
        self.text("bg", "Arka plan|Background", "", "image")
        self.depends("bg", mode, ["image", "reference"])
        self.text("color", "Renk|Color", "#f6f2ed", "color")
        self.depends("color", mode, ["solid"])
        self.number("blur", "Yarıçap|Radius", 1, 80, 15)
        self.depends("blur", mode, ["blur"])
        source = self.choice(
            "source",
            "Seçim|Selection",
            {
                "u2netp": "Nesne · U²-Net P|Object · U²-Net P",
                "u2net": "Nesne · U²-Net|Object · U²-Net",
                "biref": "İnce detay · BiRefNet|Fine detail · BiRefNet",
                "portrait": "Kişi · MODNet|Person · MODNet",
                "brush": "Yalnız fırça|Brush only",
                "alpha": "Alfa|Alpha",
                "file": "Maske dosyası|Mask file",
                **semantic.LABELS,
                **AREAS,
            },
        )

        def adapt():
            if mode.currentData() in ("erase", "lama") and source.currentData() == "u2netp":
                source.setCurrentIndex(source.findData("brush"))

        mode.currentIndexChanged.connect(adapt)
        note = label("", "muted", True)
        self.box.addWidget(note)

        def describe():
            key = source.currentData()
            key = next(iter(semantic.required(key)), key)
            note.setText(
                tr(
                    DESCRIPTIONS.get(
                        key,
                        "Beyaz alan seçilir. Fırçayla seçim ekleyip silebilirsin.|White selects. Paint to add or remove areas.",
                    )
                )
                + (tr(" · İndir| · Download") if key in CATALOG and not location(key).is_file() else "")
            )

        source.currentIndexChanged.connect(describe)
        describe()
        self.text("file", "Maske|Mask", "", "image")
        self.depends("file", source, ["file"])
        self.check("invert", "Seçimi ters çevir|Invert selection")
        self.choice(
            "candidate",
            "SAM 2 · Aday|SAM 2 · Candidate",
            {0: "En yüksek skor|Top score", 1: "Alternatif 2|Alternative 2", 2: "Alternatif 3|Alternative 3"},
        )
        self.depends("candidate", source, ["sam2"])
        forms03.hybrid(self, mode, source)
        self.section("Fırça|Brush")
        self.hint(
            "Sonuç görünümünde sol tuşla ekle, sağla sil. Orta tuşla taşı. İşaretlenen yerler dolgu alanıdır.|In Result, left adds, right erases, middle pans. Mark the area to fill."
        )
        radius = self.number("brush", "Çap · ‰|Diameter · ‰", 2, 400, 65)
        self.canvas.brush = radius.value() / 1000
        radius.valueChanged.connect(lambda n: setattr(self.canvas, "brush", n / 1000))

        self.eraser = button("Silgi|Eraser")
        self.eraser.setCheckable(True)
        self.eraser.setChecked(self.canvas.erase)
        self.eraser.toggled.connect(lambda checked: setattr(self.canvas, "erase", checked))
        self.box.addWidget(
            row(button("Geri|Undo", self.undo_brush, "undo"), button("İleri|Redo", self.redo_brush, "redo"))
        )
        self.box.addWidget(row(self.eraser, button("Temizle|Clear", lambda: self.undo_brush(True))))
        self.section("Kenarlar|Edges")
        self.check("edge", "Saç ve ince kenarlar|Refine fine edges")
        self.number("grow", "Genişlet / daralt|Expand / shrink", -15, 15, 0)
        self.number("feather", "Yumuşatma|Feather", 0, 35, 0)

    def undo_brush(self, clear=False):
        if self.canvas.strokes:
            self.canvas.undone.append(self.canvas.strokes[:] if clear else [self.canvas.strokes[-1]])
            del self.canvas.strokes[0 if clear else -1 :]
            self.canvas.update()
            self.edited.emit()

    def redo_brush(self):
        if self.canvas.undone:
            self.canvas.strokes.extend(self.canvas.undone.pop())
            self.canvas.update()
            self.edited.emit()

    def step(self):
        p = dict(op=self.op, **self.values())
        if not p.get("half") or not str(p.get("model")).startswith("pt-"):
            p.pop("half", None)
        if self.op == "mask":
            p["strokes"] = deepcopy(self.canvas.strokes)
        if self.op == "up" and self.current_model in ("lanczos", "pixel"):
            for k in ("keep_color", "protect_lines", "protect_faces", "protect_text", "shield"):
                p.pop(k, None)
        for k in (
            "workflow",
            "generation_mask",
            "bg",
            "file",
            "light_file",
            "depthmap",
            "shield",
            "reference",
            "lut",
            "R_file",
            "G_file",
            "B_file",
            "A_file",
        ):
            if k in p and self.groups[k].isHidden():
                p.pop(k, None)
        for k, v in (
            ("guard_face", False),
            ("layer_name", ""),
            ("opacity", 100),
            ("layer_file", ""),
            ("guard_file", ""),
            ("layer_blur", 0),
        ):
            if p.get(k) == v:
                p.pop(k, None)
        return p
