"""First-run setup for the embedded Windows build and existing installations."""

import os
from pathlib import Path
import platform
import shutil

import psutil
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QPlainTextEdit,
    QProgressBar, QScrollArea, QVBoxLayout, QWidget,
)

from . import catalog, design, hardware, model_store
from .design import button, label, row, tr
from .files import load_json, write_json
from .jobs import Job

PENDING = catalog.HOME / "setup-pending.json"


def bundled_pack():
    path = catalog.APP_DIR / "PixForge-models.pixmodels"
    return path if path.is_file() else None


def startup_settings(window):
    env = window.settings
    if os.getenv("PIXFORGE_SAFE_MODE") == "1":
        return
    from .runtimes import activate, activate_lama

    activate(env.get("torch_profile"))
    if env.get("lama_cuda") and not os.getenv("PIXFORGE_CUDA_PYTHON"):
        activate_lama()
    folder = env.get("comfy_folder")
    if isinstance(folder, str):
        root = Path(folder)
        python = root / "python_embeded/python.exe"
        if python.is_file() and (root / "ComfyUI/main.py").is_file() and python.is_absolute():
            os.environ.setdefault("PIXFORGE_TORCH_PYTHON", str(python))


class Setup(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.job = None
        self.target = catalog.storage()
        self.legacy = None
        self.pack = bundled_pack()
        self.gpu_ok = False
        self.tested = False
        self.mode = QComboBox()
        self.language = QComboBox()
        self.language.addItems(["Türkçe", "English"])
        self.language.setCurrentIndex(bool(design.EN))
        self.language.currentIndexChanged.connect(self.translate)
        self.groups = {name: QCheckBox() for name in model_store.GROUPS}
        self.ocr = QCheckBox()
        self.hardware = QPlainTextEdit()
        self.hardware.setReadOnly(True)
        self.hardware.setMaximumHeight(104)
        self.status = label("", "muted", True)
        self.path = label(str(self.target), "muted", True)
        self.total = label("", "muted", True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.choose = button("", self.choose_storage)
        self.old = button("", self.choose_previous)
        self.offline = button("", self.choose_pack)
        self.runtime = button("", self.choose_comfy)
        self.install = button("", self.start_install, "check", "primary")
        self.pause = button("", self.toggle_pause)
        self.cancel_button = button("", self.cancel)
        self.skip = button("", self.reject)
        self.title = label("", "title")
        self.mode.currentIndexChanged.connect(self.estimate)
        for checkbox in (*self.groups.values(), self.ocr):
            checkbox.toggled.connect(self.estimate)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addWidget(self.title)
        layout.addWidget(self.hardware)
        layout.addWidget(self.mode)
        form = QFormLayout()
        for name in self.groups.values():
            form.addRow(name)
        form.addRow(self.ocr)
        layout.addLayout(form)
        layout.addWidget(row(self.choose, self.old, self.offline, None))
        layout.addWidget(row(self.runtime, None))
        layout.addWidget(self.path)
        layout.addWidget(self.total)
        layout.addWidget(self.status)
        layout.addWidget(self.bar)
        scroller = QScrollArea()
        scroller.setWidget(content)
        scroller.setWidgetResizable(True)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        outer = QVBoxLayout(self)
        outer.addWidget(row(self.language, None))
        outer.addWidget(scroller)
        outer.addWidget(row(self.skip, None, self.cancel_button, self.pause, self.install))
        self.resize(730, min(735, self.screen().availableGeometry().height() - 70))
        self.translate()
        if self.pack:
            self.mode.setCurrentIndex(1)
        self.restore_pending()
        self.launch(self.probe, self.probed)

    def translate(self, *_):
        design.EN = bool(self.language.currentIndex())
        mode = max(0, self.mode.currentIndex())
        self.mode.blockSignals(True)
        self.mode.clear()
        self.mode.addItems([tr(s) for s in (
            "Önerilen · hafif büyütme ve maskeleme|Recommended · lightweight upscale and masking",
            "Minimal · temel görüntü araçları|Minimal · basic image tools",
            "Özelleştir · model paketlerini seç|Custom · pick model packs",
        )])
        self.mode.setCurrentIndex(mode)
        self.mode.blockSignals(False)
        self.setWindowTitle(tr("PixForge kurulumu|PixForge setup"))
        self.title.setText(tr("PixForge’u hazırla|Set up PixForge"))
        for text, checkbox in self.groups.items():
            checkbox.setText(tr(text))
        for widget, text in (
            (self.choose, "Depo seç|Storage"), (self.old, "0.4 verilerini bul|Find 0.4 data"),
            (self.offline, "Çevrimdışı paket|Offline pack"), (self.runtime, "Mevcut ComfyUI’ı seç|Use existing ComfyUI"),
            (self.install, "Kur ve sına|Install and test"), (self.pause, "Duraklat|Pause"),
            (self.cancel_button, "İptal|Cancel"), (self.skip, "Daha sonra|Later"),
            (self.ocr, "OCR dil dosyaları · Türkçe ve İngilizce|OCR language data · Turkish and English"),
        ):
            widget.setText(tr(text))
        self.show_hardware()
        self.estimate()

    def selected(self):
        if self.mode.currentIndex() == 1:
            return ()
        if self.mode.currentIndex() == 0:
            return ("span", "u2netp", "yunet")
        return model_store.expand(
            key for name, checkbox in self.groups.items() if checkbox.isChecked() for key in model_store.GROUPS[name]
        )

    def estimate(self, *_):
        custom = self.mode.currentIndex() == 2
        for box in self.groups.values():
            box.setVisible(custom)
        self.ocr.setVisible(self.mode.currentIndex() != 1)
        keys = self.selected()
        base = self.target / "models"
        total = sum(catalog.CATALOG[k].mb for k in keys)
        present = sum((base / catalog.location(k).name).stat().st_size / 1e6 for k in keys
                      if (base / catalog.location(k).name).is_file())
        net = max(0, total - present)
        if self.mode.currentIndex() != 1 and self.ocr.isChecked():
            total += 6
            net += 6
        self.path.setText(str(self.target))
        disk_root = self.target if self.target.exists() else self.target.parent
        while not disk_root.exists() and disk_root != disk_root.parent:
            disk_root = disk_root.parent
        free = shutil.disk_usage(disk_root).free
        text = tr(
            "Tahmini indirme {net:.1f} MB · seçili içerik {total:.1f} MB · boş {free:.1f} GiB"
            "|Estimated download {net:.1f} MB · selected content {total:.1f} MB · free {free:.1f} GiB"
        ).format(net=net, total=total, free=free / 2**30)
        if self.pack:
            text += "\n" + tr("Yerel paket|Local pack") + f" · {self.pack.name} ({self.pack.stat().st_size/1e6:.1f} MB)"
        if self.legacy:
            text += "\n" + tr("0.4 verisi|0.4 data") + " · " + str(self.legacy)
        self.total.setText(text)

    def show_hardware(self):
        state = tr("Sınanıyor…|Testing…") if not self.tested else (
            tr("DirectML doğrulandı · otomatik|DirectML verified · automatic") if self.gpu_ok
            else tr("CPU önerilir · GPU doğrulanmadı|CPU recommended · GPU unverified")
        )
        vendor = {0x10DE: "NVIDIA", 0x1002: "AMD", 0x8086: "Intel"}
        cards = [
            f"{vendor.get(v, 'GPU')} · {name} · {mem} MiB VRAM"
            for name, mem, v in hardware.adapters().values()
        ]
        cpu = platform.processor() or os.getenv("PROCESSOR_IDENTIFIER") or platform.machine()
        self.hardware.setPlainText("\n".join((
            f"{platform.system()} {platform.release()} · {platform.machine()}",
            f"{cpu} · {psutil.virtual_memory().total / 2**30:.1f} GiB RAM",
            *cards, state,
        )))

    def probe(self, job):
        job.tick(0, "ONNX · CPU")
        hardware.probe("cpu")
        try:
            job.tick(0.5, "ONNX · DirectML")
            return hardware.probe("gpu") == "DmlExecutionProvider"
        except Exception:
            return False

    def probed(self, result):
        self.tested = True
        self.gpu_ok = result
        self.show_hardware()

    def choose_storage(self):
        path = QFileDialog.getExistingDirectory(self, tr("Model deposu|Model storage"), str(self.target))
        if path:
            self.target = Path(path)
            self.estimate()

    def choose_previous(self):
        path = QFileDialog.getExistingDirectory(self, tr("PixForge 0.4 klasörü|PixForge 0.4 folder"), str(Path.home()))
        if path:
            root = Path(path)
            data = root / ".local" if (root / ".local").is_dir() else root
            if not any((data / name).exists() for name in ("settings.json", "models", "storage.json", "torch")):
                self.status.setText(tr("0.4 verisi bulunamadı.|No 0.4 data found."))
                return
            self.legacy = data.resolve()
            self.estimate()

    def choose_pack(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Çevrimdışı paket|Offline pack"), "", "PixForge (*.pixmodels)")
        if path:
            self.pack = Path(path)
            self.mode.setCurrentIndex(1)
            self.estimate()

    def choose_comfy(self):
        from .dialogs import ask

        root = QFileDialog.getExistingDirectory(self, "ComfyUI", self.window.settings.get("comfy_folder", str(Path.home())))
        if not root:
            return
        base = Path(root)
        if not (base / "python_embeded/python.exe").is_file() or not (base / "ComfyUI/main.py").is_file():
            self.status.setText(tr("ComfyUI portable bulunamadı.|ComfyUI portable was not found."))
            return
        if not ask(self, "ComfyUI", "Yalnız güvendiğin yerel kurulumları seç.|Select only a trusted local installation."):
            return
        self.window.settings["comfy_folder"] = root
        startup_settings(self.window)
        self.window.save_settings()
        self.status.setText(tr(
            "Konum kaydedildi. Çalışma durumu bağlantı sırasında sınanır.|Folder saved. The runtime is tested on connection."
        ))

    def restore_pending(self):
        try:
            data = load_json(PENDING)
            target = Path(data["target"])
            if target.is_absolute():
                self.target = target
            self.mode.setCurrentIndex(data["mode"])
            chosen = data["groups"]
            for name, check in self.groups.items():
                check.setChecked(name in chosen)
            self.ocr.setChecked(bool(data["ocr"]))
            if data.get("pack") and Path(data["pack"]).is_file():
                self.pack = Path(data["pack"])
            if data.get("legacy") and Path(data["legacy"]).is_dir():
                self.legacy = Path(data["legacy"])
            self.status.setText(tr("Yarım kalan kurulum devam edebilir.|Setup can resume the previous selection."))
            self.estimate()
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def start_install(self):
        keys, target = self.selected(), self.target
        ocr = self.mode.currentIndex() != 1 and self.ocr.isChecked()
        pack, legacy = self.pack, self.legacy
        write_json(PENDING, dict(
            target=str(target), groups=[k for k, box in self.groups.items() if box.isChecked()],
            mode=self.mode.currentIndex(), ocr=ocr, pack=str(pack) if pack else None,
            legacy=str(legacy) if legacy else None,
        ))
        device = "gpu" if self.gpu_ok else "cpu"

        def run(job):
            from .letters import install_data

            target.mkdir(parents=True, exist_ok=True)
            model_store.configure_storage(target, job.tick, copy_existing=True)
            imported_settings = migrate_legacy(legacy, job.tick) if legacy else {}
            if pack:
                model_store.import_pack(pack, job.tick)
            model_store.download_many(keys, job.tick)
            if ocr:
                install_data(job.tick)
            job.tick(0.97, "ONNX")
            backend = hardware.probe(device)
            if model_store.verified("span"):
                # Enforce the selected backend for a real model, including on NVIDIA.
                from PIL import Image
                from .neural import Engine

                engine = Engine(device)
                try:
                    im = Image.new("RGBA", (32, 32), (47, 125, 206, 181))
                    out = engine.upscale(im, "span", 2, 1, job.tick)
                    if out.size != (64, 64) or out.getchannel("A").getextrema() != (181, 181):
                        raise RuntimeError("SPAN · inference output")
                    backend = "SPAN · " + engine.backend
                finally:
                    engine.reset()
            return backend, imported_settings

        def done(result):
            backend, imported_settings = result
            self.window.settings.update(imported_settings)
            self.window.settings.update(
                setup_complete=True, en=bool(self.language.currentIndex()),
                device=("auto" if self.gpu_ok else "cpu"), setup_inference=backend,
            )
            self.window.save_settings()
            self.window.pipe.engine.device = self.window.settings["device"]
            self.window.pipe.engine.reset()
            self.window.redraw()
            PENDING.unlink(missing_ok=True)
            self.status.setText(tr("Kurulum tamamlandı|Setup complete") + " · " + backend)
            self.install.setText(tr("Bitir|Finish"))
            self.install.clicked.disconnect()
            self.install.clicked.connect(self.accept)

        self.launch(run, done)

    def launch(self, fn, done):
        self.job = Job(fn)
        self.job.status.connect(self.progress)
        self.job.finished.connect(self.job_finished)
        self.on_success = done
        self.busy(True)
        self.job.start()

    def busy(self, active):
        for w in (self.language, self.mode, self.choose, self.old, self.offline, self.runtime,
                  self.install, self.skip, self.ocr, *self.groups.values()):
            w.setEnabled(not active)
        self.pause.setEnabled(active)
        self.cancel_button.setEnabled(active)
        self.pause.setText(tr("Duraklat|Pause"))

    def progress(self, value, text):
        self.bar.setValue(round(value * 1000))
        self.status.setText(text)

    def job_finished(self):
        job, self.job = self.job, None
        self.busy(False)
        if job.error:
            self.status.setText(job.error)
            self.install.setText(tr("Yeniden dene|Retry"))
        elif job.cancelled:
            self.status.setText(tr("İptal edildi. İndirilen parçalar saklandı.|Cancelled. Downloaded parts were kept."))
        else:
            self.on_success(job.result)
        job.deleteLater()

    def toggle_pause(self):
        if self.job.paused.is_set():
            self.job.paused.clear()
            self.pause.setText(tr("Duraklat|Pause"))
        else:
            self.job.paused.set()
            self.pause.setText(tr("Devam et|Resume"))

    def cancel(self):
        if self.job:
            self.job.stop.set()
            self.status.setText(tr("İptal isteniyor…|Cancelling…"))

    def reject(self):
        if self.job:
            self.cancel()
            return
        self.window.settings["en"] = bool(self.language.currentIndex())
        self.window.settings["setup_deferred"] = True
        self.window.redraw()
        super().reject()


def migrate_legacy(source, tick):
    """Import selected legacy metadata while keeping the original store in place."""
    if source.resolve() == catalog.HOME.resolve():
        return {}
    storage = source
    config = source / "storage.json"
    if config.is_file():
        candidate = Path(load_json(config)["folder"])
        if candidate.is_absolute() and candidate.is_dir():
            storage = candidate
    previous = catalog.storage()
    # Model binaries stay in the old local store unless the user chose another destination.
    if previous.resolve() == catalog.HOME.resolve() and (storage / "models").is_dir():
        model_store.configure_storage(storage, tick, copy_existing=True)
    from .letters import ROOT, DIGESTS

    ROOT.mkdir(parents=True, exist_ok=True)
    for language, digest in DIGESTS.items():
        old = source / "ocr" / (language + ".traineddata")
        current = ROOT / old.name
        if not current.exists() and old.is_file() and model_store.file_sha(old) == digest:
            current.write_bytes(old.read_bytes())
    settings = source / "settings.json"
    if not settings.is_file():
        return {}
    state = load_json(settings)
    if not isinstance(state, dict):
        return {}
    return {key: state[key] for key in ("recent", "light", "recent_tools", "favorites", "fold") if key in state}
