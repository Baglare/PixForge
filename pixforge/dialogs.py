from pathlib import Path

from PySide6.QtWidgets import (
    QDialog,
    QAbstractItemView,
    QInputDialog,
    QLineEdit,
    QComboBox,
    QVBoxLayout,
    QTreeWidget,
    QTreeWidgetItem,
    QHeaderView,
    QProgressBar,
    QMessageBox,
    QFileDialog,
    QPlainTextEdit,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor

from .design import INK, tr, label, button, row, scroll
from .catalog import CATALOG, DESCRIPTIONS, custom, location, install
from .inspector import Form
from .files import FORMATS
from .jobs import Job
from .neural import import_sr
from . import model_store, torch_bridge
from .files import load_json, write_json
from .catalog import HOME, storage


def report(parent, title, body):
    d = QDialog(parent)
    d.setWindowTitle(tr(title))
    d.resize(610, 430)
    l = QVBoxLayout(d)
    t = QPlainTextEdit()
    t.setReadOnly(True)
    t.setPlainText(body)
    l.addWidget(t)
    l.addWidget(button("Kapat|Close", d.accept))
    d.exec()
    d.deleteLater()


def ask(parent, title, text):
    q = QMessageBox(parent)
    q.setWindowTitle(tr(title))
    q.setTextFormat(Qt.PlainText)
    q.setText(tr(text))
    yes = q.addButton(tr("Devam|Continue"), QMessageBox.AcceptRole)
    no = q.addButton(tr("Vazgeç|Cancel"), QMessageBox.RejectRole)
    q.setDefaultButton(no)
    q.exec()
    result = q.clickedButton() == yes
    q.deleteLater()
    return result


class Models(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.job = None
        self.key = "general"
        self.bad = set()
        self.downloading = set()
        self.setWindowTitle(tr("PixForge · Modeller|PixForge · Models"))
        self.resize(800, 640)
        l = QVBoxLayout(self)
        l.setContentsMargins(20, 20, 20, 20)
        l.addWidget(label("Yerel modeller|Local models", "title"))
        l.addWidget(
            label(
                "Yalnızca seçtiğin model indirilir. Katalog sürümleri SHA-256 ile doğrulanır.|Only selected models are downloaded. Catalog versions are checked with SHA-256.",
                "muted",
                True,
            )
        )
        self.find = QLineEdit()
        self.find.setPlaceholderText(tr("Model, işlem veya lisans ara|Find model, task or license"))
        self.filter = QComboBox()
        self.filter.addItems(
            [tr("Tümü|All"), tr("Kurulu|Installed"), tr("İndirilebilir|Available"), "ONNX", "Spandrel", tr("Ticari kullanım|Commercial use"), tr("Onarım gerekli|Repair needed")]
        )
        l.addWidget(row(self.find, self.filter))
        self.table = QTreeWidget()
        self.table.setRootIsDecorated(False)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setHeaderLabels(
            [tr(s) for s in ["Model", "İşlem|Task", "MB", "Lisans|License", "Durum|Status"]]
        )
        self.table.header().setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in [(1, 116), (2, 65), (3, 175), (4, 116)]:
            self.table.setColumnWidth(i, w)
        self.table.currentItemChanged.connect(self.selection)
        l.addWidget(self.table)
        self.info = QPlainTextEdit()
        self.info.setReadOnly(True)
        self.info.setFixedHeight(125)
        l.addWidget(self.info)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(5)
        self.bar.hide()
        self.bar.setTextVisible(False)
        l.addWidget(self.bar)
        self.add = button("Model ekle|Import model", self.browse, "add")
        self.remove = button("Kaldır|Remove", self.delete, "close")
        self.get = button("İndir|Download", self.download, "export", "primary")
        self.cancel = button("İptal|Cancel", self.abort)
        self.cancel.hide()
        self.pause = button("Duraklat|Pause", self.toggle_pause)
        self.pause.hide()
        self.job_info = label("", "muted", True)
        l.addWidget(self.job_info)
        l.addWidget(
            row(
                self.add,
                self.remove,
                button("Lisanslar|Licenses", self.licenses),
                None,
                self.pause,
                self.cancel,
                self.get,
            )
        )
        self.storage_button = button("Depo…|Storage…", self.storage)
        self.check_button = button("Bütünlüğü denetle|Verify files", self.check_models)
        self.storage_button.setToolTip(str(storage()))
        self.extras = QComboBox()
        self.extras.addItems([tr(s) for s in (
            "Paketler ve bileşenler|Packs and components",
            "İlk kurulum / model paketleri…|First-run setup / model packs…",
            "Arşivden model ekle…|Import model pack…",
            "Seçili modelleri çevrimdışı paketle…|Pack selected models for offline use…",
            "Türkçe ve İngilizce OCR…|Turkish and English OCR…",
            "PyTorch ve Spandrel ortamı…|PyTorch and Spandrel runtime…",
            "LaMa CUDA ortamı…|LaMa CUDA runtime…",
            "PixForge ComfyUI kurulumu…|Install PixForge ComfyUI…",
            "SDXL Lightning ağırlığı…|SDXL Lightning weights…",
        )])
        self.extras.activated.connect(self.extra)
        l.addWidget(row(self.storage_button, self.check_button, self.extras))
        self.refresh()
        self.find.textChanged.connect(self.filter_rows)
        self.filter.currentIndexChanged.connect(self.filter_rows)

    def storage(self):
        dest = QFileDialog.getExistingDirectory(self, tr("Model depolama alanı|Model storage"), str(storage()))
        if not dest:
            return
        target = Path(dest).resolve()
        if str(target).startswith(("\\\\", "//")):
            raise ValueError("Yerel klasör / Local directory")
        if ask(self, "PixForge", tr(
            "Modelleri ve Spandrel ağırlıklarını yeni depoya kopyala? Önceki dosyalar korunur."
            "|Copy models and Spandrel weights to the new store? Existing files are preserved."
        ) + "\n" + str(target)):
            self.task(lambda job: model_store.configure_storage(target, job.tick, copy_existing=True))

    def extra(self, action):
        self.extras.setCurrentIndex(0)
        if action == 1:
            self.accept()
            self.parent().first_run()
        elif action == 2:
            name, _ = QFileDialog.getOpenFileName(self, "PixForge", "", "PixForge (*.pixmodels)")
            if name:
                self.task(lambda job: model_store.import_pack(name, job.tick))
        elif action == 3:
            keys = self.selected_keys()
            if not keys or not set(keys) <= model_store.REDISTRIBUTABLE.keys():
                report(self, "PixForge", tr(
                    "Yeniden dağıtım izni doğrulanmış modelleri seç.|Select models with confirmed redistribution rights."
                ))
                return
            name, _ = QFileDialog.getSaveFileName(self, "PixForge", "PixForge-models.pixmodels", "PixForge (*.pixmodels)")
            if name:
                path = Path(name)
                if path.suffix.lower() != ".pixmodels":
                    path = path.with_suffix(".pixmodels")
                if path.exists() and str(path) != name and not ask(self, "PixForge", "Üzerine yazılsın mı?|Overwrite?"):
                    return
                self.task(lambda job: model_store.export_pack(path, keys, job.tick))
        elif action == 5:
            from . import runtimes
            from .hardware import adapters

            choices = ["cpu"]
            if any(vendor == 0x10DE for _, _, vendor in adapters().values()):
                choices.append("cu130")
            names = {
                f"{runtimes.PROFILES[key]} · {sum(x['bytes'] for x in runtimes.files(key))/1e6:.0f} MB": key
                for key in choices
            }
            chosen, ok = QInputDialog.getItem(
                self, "PixForge", tr("İzole çalışma ortamı|Isolated runtime"), list(names), 0, False,
            )
            if ok:
                profile = names[chosen]
                size = sum(x["bytes"] for x in runtimes.files(profile))
                license_note = "Python PSF · PyTorch/Torchvision BSD-3-Clause · Spandrel MIT"
                if profile == "cu130":
                    license_note += " · NVIDIA CUDA/cuDNN EULA"
                if ask(self, "PixForge", tr(
                    "İzole ortama en çok {size:.2f} GB indirilecek. Geçici disk gereksinimi {disk:.2f} GB."
                    "|The isolated runtime downloads up to {size:.2f} GB. Temporary disk requirement is {disk:.2f} GB."
                ).format(size=size / 1e9, disk=runtimes.required_bytes(size) / 1e9) + "\n" + license_note):
                    self.task(lambda job: ("runtime", profile, runtimes.install(profile, job.tick)))
        elif action == 6:
            from . import runtimes
            from .hardware import adapters

            if not any(vendor == 0x10DE for _, _, vendor in adapters().values()):
                report(self, "LaMa", tr("NVIDIA GPU gerekli.|NVIDIA GPU required."))
                return
            size = runtimes.lama_download_bytes()
            if ask(self, "LaMa CUDA", tr(
                "En çok {size:.2f} GB indirme, yaklaşık {disk:.2f} GB geçici alan. Kurulum gerçek dolgu ile sınanır."
                "|Up to {size:.2f} GB download and about {disk:.2f} GB temporary space. Setup runs real inpainting."
            ).format(size=size / 1e9, disk=runtimes.required_bytes(size) / 1e9)
                + "\nLaMa Apache-2.0 · ONNX Runtime MIT · PyTorch BSD-3-Clause · NVIDIA CUDA/cuDNN EULA"):
                self.task(lambda job: ("lama", "cu130", runtimes.install_lama(job.tick)))
        elif action == 7:
            from .portable import COMFY_VERSION, install_comfy
            if ask(self, "ComfyUI", tr(
                "ComfyUI {version} · NVIDIA · 2,05 GB indirme · 12 GB boş disk. "
                "PixForge ayrı bir klasör kullanır.|ComfyUI {version} · NVIDIA · 2.05 GB download · 12 GB free disk. "
                "PixForge uses a separate folder."
            ).format(version=COMFY_VERSION) + "\nComfyUI GPL-3.0 · NVIDIA CUDA/cuDNN EULA"):
                self.task(lambda job: ("comfy", install_comfy(job.tick), None))
        elif action == 8:
            from .portable import CHECKPOINT_LICENSE, install_checkpoint, managed_comfy
            if not (managed_comfy() / "pixforge-runtime.json").is_file():
                report(self, "ComfyUI", tr("Önce PixForge ComfyUI kurulumunu tamamla.|Install PixForge ComfyUI first."))
                return
            if ask(self, "SDXL Lightning", tr(
                "SDXL Lightning 4-step · 6,94 GB indirme · 7,24 GB boş disk. "
                "CreativeML Open RAIL++-M kullanım koşullarıyla devam et?"
                "|SDXL Lightning 4-step · 6.94 GB download · 7.24 GB free disk. "
                "Continue under the CreativeML Open RAIL++-M terms?"
            ) + "\n" + CHECKPOINT_LICENSE):
                self.task(lambda job: ("checkpoint", install_checkpoint(job.tick), None))
        elif action == 4:
            from .letters import install_data

            if ask(self, "OCR", "Türkçe ve İngilizce dil dosyaları indirilsin mi?|Download Turkish and English language data?"):
                self.task(lambda job: install_data(job.tick))

    def selected_keys(self):
        return tuple(x.data(0, Qt.UserRole) for x in self.table.selectedItems())

    def check_models(self):
        from .neural import verify

        def run(job):
            keys = [key for key in (*CATALOG, *custom(), *torch_bridge.models()) if location(key).is_file()]
            bad = []
            for i, key in enumerate(keys):
                job.tick(i / len(keys), key)
                try:
                    if key.startswith("pt-"):
                        if "pt-" + torch_bridge.digest(location(key)) != key:
                            bad.append(key)
                    else:
                        verify(key)
                except (ValueError, OSError):
                    bad.append(key)
            job.tick(1, "SHA-256")
            return (len(keys), bad)

        self.task(run)

    def filter_rows(self):
        chosen = None
        for i in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(i)
            key = item.data(0, Qt.UserRole)
            ready = location(key).is_file()
            visible = (
                True, ready, not ready, not key.startswith("pt-"), key.startswith("pt-"),
                key in model_store.REDISTRIBUTABLE, key in self.bad,
            )[
                self.filter.currentIndex()
            ]
            visible = (
                visible and self.find.text().casefold() in " ".join(item.text(j) for j in range(5)).casefold()
            )
            item.setHidden(not visible)
            if visible and chosen is None:
                chosen = item
        if not self.table.currentItem() or self.table.currentItem().isHidden():
            self.table.setCurrentItem(chosen)
        if not chosen:
            self.info.clear()
            self.get.hide()
            self.remove.setEnabled(False)

    def licenses(self):
        root = Path(__file__).resolve().parent.parent / "licenses"
        docs = sorted(root.glob("*.txt"))
        name = {
            "face": "GFPGAN",
            "biref": "BiRefNet",
            "denoise": "NAFNet",
            "deblur": "NAFNet",
            "jpeg": "CC-BY-4.0",
            "span": "CC-BY-4.0",
            "swin": "Apache-2.0",
            "portrait": "MODNet",
            "yunet": "YuNet",
            "u2net": "U-2-Net",
            "u2netp": "U-2-Net",
            "color": "DDColor",
            "depth": "Apache-2.0",
            "lama": "Apache-2.0",
        }.get(self.key, "Real-ESRGAN")
        docs.sort(key=lambda f: f.stem != name)
        report(
            self,
            "Lisanslar|Licenses",
            "\n\n".join(f.stem + "\n" + f.read_text(encoding="utf8", errors="replace") for f in docs),
        )

    def refresh(self, key="general"):
        self.table.clear()
        tasks = dict(
            sr="Büyütme|Upscale",
            denoise="Gürültü|Denoise",
            deblur="Bulanıklık|Deblur",
            jpeg="JPEG",
            light="Işık · CPU|Lighting · CPU",
            mask="Nesne|Object",
            depth="Derinlik|Depth",
            portrait="Kişi|Portrait",
            detect="Yüz bulma|Detect face",
            face="Yüz onarımı|Restore face",
            color="Renklendir|Colorize",
            fill="Dolgu · CPU|Fill · CPU",
        )
        imported = torch_bridge.models()
        self.measurements = {}
        try:
            data = load_json(Path(__file__).with_name("measurements.json"))
            self.measurements = {x["model"]: x for x in data if x.get("key") == "portrait2"}
            self.measurements.update(
                {x["key"]: x for x in data if "cold" in x and "warm" in x and "error" not in x}
            )
        except (OSError, ValueError, KeyError, TypeError):
            pass
        for name in [*sorted(CATALOG, key=lambda k: CATALOG[k].kind), *custom(), *imported]:
            m = CATALOG.get(name)
            path = location(name)
            ready = path.exists()
            mb = path.stat().st_size / 1e6 if ready else m.mb
            item = QTreeWidgetItem(
                [
                    m.label if m else imported.get(name, {}).get("label", name[22:]),
                    tr(tasks[m.kind if m else "sr"]),
                    f"{mb:.1f}",
                    m.license if m else tr("Kullanıcı|User"),
                    tr("Onarım gerekli|Repair needed") if name in self.bad else
                    tr("İndiriliyor|Downloading") if name in self.downloading else
                    tr("Kurulu|Installed") if ready else tr("Eksik|Missing"),
                ]
            )
            item.setToolTip(3, item.text(3))
            item.setData(0, Qt.UserRole, name)
            item.setForeground(4, QColor(INK["hot"] if ready else INK["sub"]))
            self.table.addTopLevelItem(item)
            if name == key:
                self.table.setCurrentItem(item)
        self.filter_rows()

    def selection(self, item, previous=None):
        if not item:
            return
        self.key = item.data(0, Qt.UserRole)
        m = CATALOG.get(self.key)
        ready = location(self.key).exists()
        self.get.setVisible(bool(m))
        self.get.setText(tr("Sürümü yenile|Reinstall version") if ready else tr("İndir|Download"))
        self.remove.setEnabled(ready)
        self.info.setPlainText(
            tr(DESCRIPTIONS.get(self.key, ""))
            + "\n"
            + f"{m.license}   ·   {m.source}\n{m.url}\nSHA-256   {m.sha}"
            if m
            else str(location(self.key))
        )

        if self.key in self.measurements:
            v = self.measurements[self.key]
            self.info.setPlainText(
                (
                    tr("96 × 80 → 4× · RTX 4060 · İlk / sıcak|96 × 80 → 4× · RTX 4060 · Cold / warm")
                    + f"  {v['cold']['seconds']} / {v['warm']['seconds']} s  ·  {v['warm']['vram']} MiB\n"
                    if "cold" in v
                    else tr("0.3 · Portre 128 → 256|0.3 · Portrait 128 → 256")
                    + f"  {v['sec']} s  ·  SSIM {v['ssim']}\n"
                )
                + self.info.toPlainText()
            )

    def task(self, fn):
        for w in [
            self.get,
            self.add,
            self.remove,
            self.table,
            self.find,
            self.filter,
            self.storage_button,
            self.check_button,
            self.extras,
        ]:
            w.setEnabled(False)
        self.bar.setValue(0)
        self.bar.show()
        self.cancel.show()
        self.pause.show()
        self.pause.setText(tr('Duraklat|Pause'))
        self.job = Job(fn)
        self.job.status.connect(self.progress)
        self.job.finished.connect(self.job_done)
        self.job.start()

    def progress(self, v, s):
        self.bar.setValue(int(v * 100))
        self.job_info.setText(s)

    def job_done(self):
        job, self.job = self.job, None
        self.cancel.hide()
        self.pause.hide()
        self.bar.hide()
        if not job.error and not job.cancelled:
            self.bad.difference_update(self.downloading)
        self.downloading.clear()
        self.job_info.setText(tr(
            "Kısmi dosya saklandı. İndir ile devam et.|Partial file kept. Select Download to resume."
        ) if job.cancelled else tr("İşlem tamamlandı|Completed") if not job.error else job.error)
        self.storage_button.setToolTip(str(storage()))
        for w in [
            self.get,
            self.add,
            self.remove,
            self.table,
            self.find,
            self.filter,
            self.storage_button,
            self.check_button,
            self.extras,
        ]:
            w.setEnabled(True)
        self.refresh(job.result if isinstance(job.result, str) else self.key)
        if isinstance(job.result, tuple) and len(job.result) == 3:
            from .runtimes import activate, activate_lama

            kind, value, proof = job.result
            settings = self.parent().settings
            if kind == "runtime" and activate(value):
                settings["torch_profile"] = value
            elif kind == "lama" and activate_lama():
                settings["lama_cuda"] = True
            elif kind in ("comfy", "checkpoint"):
                settings["comfy_folder"] = str(value)
                proof = tr("Yerel ComfyUI CUDA bağlantısı doğrulandı.|Local ComfyUI CUDA connection verified.")
                if kind == "checkpoint":
                    proof += " · SDXL Lightning"
            self.parent().save_settings()
            self.job_info.setText(proof or tr("Ortam bulunamadı.|Runtime unavailable."))
        elif isinstance(job.result, tuple):
            count, bad = job.result
            self.bad = set(bad)
            self.refresh(self.key)
            report(
                self,
                "SHA-256",
                tr("Doğrulanan|Verified")
                + f"  {count-len(bad)} / {count}"
                + ("\n" + tr("Hatalı|Invalid") + "\n" + "\n".join(bad) if bad else ""),
            )
        if job.error:
            report(self, "Model", job.error)
        job.deleteLater()

    def download(self):
        keys = tuple(key for key in self.selected_keys() if key in CATALOG)
        if not keys:
            return
        mega = sum(CATALOG[key].mb for key in model_store.expand(keys))
        if not ask(self, "PixForge", tr(
            "Katalog kaynaklarından HTTPS ile indir. Lisans koşulları model yöneticisinde gösterilir."
            "|Download from the catalogue sources using HTTPS. License terms appear in the model manager."
        ) + f"\n{mega:.1f} MB"):
            return
        self.downloading = set(model_store.expand(keys))
        for i in range(self.table.topLevelItemCount()):
            item = self.table.topLevelItem(i)
            if item.data(0, Qt.UserRole) in self.downloading:
                item.setText(4, tr("İndiriliyor|Downloading"))
        self.task(lambda job: model_store.download_many(keys, job.tick))

    def toggle_pause(self):
        if self.job and self.job.paused.is_set():
            self.job.paused.clear()
            self.pause.setText(tr("Duraklat|Pause"))
        elif self.job:
            self.job.paused.set()
            self.pause.setText(tr("Devam et|Resume"))

    def browse(self):
        if not ask(
            self,
            "ONNX",
            "Güvendiğin modelleri seç. ONNX için RGB 2×/4×, PyTorch için Spandrel gerekir. Dosya yerel depoya kopyalanır. Lisansını kontrol et.|Use trusted weights only. RGB 2×/4× ONNX or PyTorch with Spandrel. A local copy is stored. Verify the license.",
        ):
            return
        p = QFileDialog.getOpenFileName(self, "Model", "", "Model (*.onnx *.safetensors *.pt *.pth)")[0]
        if p:
            self.task(
                lambda job: import_sr(p)
                if Path(p).suffix.lower() == ".onnx"
                else torch_bridge.install(p, job.tick)
            )

    def delete(self):
        if ask(self, "Model", "Seçili modelin yerel kopyası silinsin mi?|Remove this local model copy?"):
            try:
                location(self.key).unlink()
                if self.key.startswith("pt-"):
                    (torch_bridge.store() / (self.key + ".json")).unlink(missing_ok=True)
                self.refresh()
            except OSError as e:
                report(self, "Model", str(e))

    def abort(self):
        if self.job:
            self.job.stop.set()

    def reject(self):
        if self.job:
            self.abort()
        else:
            super().reject()


class Output(QDialog):
    def __init__(self, parent, source, count, size, last):
        super().__init__(parent)
        self.setWindowTitle(tr("PixForge · Dışa aktar|PixForge · Export"))
        self.resize(508, min(735, parent.screen().availableGeometry().height() - 80))
        box = QVBoxLayout(self)
        f = self.form = Form(last)
        box.addWidget(scroll(f))
        f.box.addWidget(label("Dışa aktar|Export", "title"))
        scope = f.choice(
            "scope",
            "Kaynak|Source",
            {"single": "Seçili görsel|Selected image", "all": f"Tüm kuyruk ({count})|Entire queue ({count})"},
        )
        mode = f.choice(
            "mode",
            "Çıktı|Output",
            {
                "single": "İşlenmiş görsel|Processed image",
                "pbr": "PBR tahmini · 6 PNG|Estimated PBR · 6 PNG",
                "atlas": "Sprite sheet / Atlas · PNG + JSON",
                "split": "Sprite sheet → PNG",
                "channels": "RGBA → 4 PNG",
            },
        )
        f.text("dir", "Hedef klasör|Destination", str(Path(source).parent / "PixForge"), "dir")
        f.text("prefix", "Seri adı · boşsa özgün|Series name · blank keeps original", "")
        f.text("suffix", "Ad son eki|Name suffix", "_pix")
        f.check("tree", "Alt klasör yapısını koru|Preserve folder structure")
        f.hint(
            "Aynı ad varsa numara eklenir. Asıl dosya korunur.|File names are numbered on collision. Originals are preserved."
        )
        fmt = f.choice("fmt", "Biçim|Format", {s: s for s in FORMATS})
        f.number("quality", "Kalite|Quality", 1, 100, 92)
        f.number("compression", "PNG sıkıştırma|PNG compression", 0, 9, 6)
        f.check("lossless", "Kayıpsız WebP|Lossless WebP")
        f.text("matte", "Şeffaf alan dolgusu|Matte", "#ffffff", "color")
        f.check("keep", "EXIF ve desteklenen metadata’yı koru|Keep EXIF and supported metadata")
        f.choice("profile", "Renk profili|Color profile", {
            "srgb": "sRGB", "source": "Kaynak RGB profili|Source RGB profile",
        })
        f.hint(
            "Çalışma alanı 8 bit RGBA ve tek karedir. JPEG ve BMP şeffaflığı düzleştirir. JPEG kayıplıdır.|The working image is single-frame 8-bit RGBA. JPEG and BMP flatten alpha. JPEG is lossy."
        )
        f.dimensions(*size, include_original=True)
        f.number("columns", "Sütun|Columns", 1, 256, 4, False)
        f.number("rows", "Satır|Rows", 1, 256, 4, False)
        f.number("gap", "Boşluk (px)|Spacing (px)", 0, 256, 0, False)
        f.number("cellw", "Hücre genişliği|Cell width", 1, 8192, 256, False)
        f.number("cellh", "Hücre yüksekliği|Cell height", 1, 8192, 256, False)
        f.check("pixel", "Piksel sanatı|Pixel art")
        f.number("extrude", "Kenar uzatma · boşluk en az 2×|Extrude · gap at least 2×", 0, 64, 0, False)
        f.check("trim", "Şeffaf sınırları kırp|Trim transparent borders")
        f.check("dx", "DirectX · Y−")
        f.number("strength", "PBR yoğunluğu|PBR strength", 1, 100, 40)
        f.number("metal", "Metalik|Metallic", 0, 255, 0)
        f.number("smooth", "PBR yumuşatma|PBR smoothing", 1, 80, 10)
        f.groups["smooth"].layout().addWidget(
            label(
                "Altı dosya parlaklık ve komşuluk tahminlerine dayanır. Zincir PBR ile bitiyorsa son haritanın girdisi kullanılır.|Six files use luminance and neighborhood estimates. A final PBR step supplies its input texture.",
                "muted",
                True,
            )
        )
        f.check("invert", "Yüksekliği ters çevir|Invert height")

        def update():
            m = mode.currentData()
            if m == "atlas":
                scope.setCurrentIndex(1)
            scope.setEnabled(m != "atlas")
            p = fmt.currentData()
            one = m == "single"
            show = dict(
                fmt=one,
                tree=m != "atlas" and scope.currentData() == "all" and count > 1,
                extrude=m == "atlas",
                trim=m == "atlas",
                quality=one and p in ("JPEG", "AVIF", "WEBP"),
                compression=not one or p == "PNG",
                lossless=one and p == "WEBP",
                matte=one and p in ("JPEG", "BMP"),
                keep=one and p not in ("BMP", "TIFF"),
                profile=one and p != "BMP",
                preset=one,
                columns=m in ("split", "atlas"),
                rows=m == "split",
                gap=m in ("split", "atlas"),
                cellw=m == "atlas",
                cellh=m == "atlas",
                pixel=m == "atlas",
                dx=m == "pbr",
                strength=m == "pbr",
                metal=m == "pbr",
                smooth=m == "pbr",
                invert=m == "pbr",
            )
            for key in ("w", "h", "lock", "how"):
                show[key] = (
                    one
                    and f.inputs["preset"].currentData() != "same"
                    and (key != "lock" or f.inputs["preset"].currentData() == "custom")
                )
            for key, v in show.items():
                f.groups[key].setVisible(v)

        mode.currentIndexChanged.connect(update)
        fmt.currentIndexChanged.connect(update)
        scope.currentIndexChanged.connect(update)
        update()
        box.addWidget(
            row(
                button("Vazgeç|Cancel", self.reject),
                None,
                button("Dışa aktar|Export", self.accept, "export", "primary"),
            )
        )

    def options(self):
        v = self.form.values()
        if not v["dir"].strip():
            raise ValueError(tr("Hedef klasör seç.|Select a destination."))
        opts = v.copy()
        if v["mode"] != "single":
            opts.update(fmt="PNG", keep=False, profile="srgb")
        elif v["preset"] != "same":
            opts["size"] = v["w"], v["h"]
        v.update(w=v["cellw"], h=v["cellh"])
        return v["scope"], v["mode"], opts, v
