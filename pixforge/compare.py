"""Synchronized comparison of identical full resolution source crops."""

import time
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QDialog, QGridLayout, QVBoxLayout
from .canvas import Canvas
from .design import button, label, row, tr, combo
from .catalog import CATALOG, location


class Linked(Canvas):
    def __init__(self, peers):
        super().__init__()
        self.peers = peers
        peers.append(self)

    def sync(self):
        for canvas in self.peers:
            if canvas is not self:
                canvas.factor = self.factor
                canvas.pan = QPointF(self.pan)
                canvas.update()

    def zoom(self, *args):
        super().zoom(*args)
        self.sync()

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        if self.drag:
            self.sync()


class Viewer(QDialog):
    def __init__(self, win, results, scale, roi):
        super().__init__(win)
        self.setWindowTitle(tr("Model karşılaştırması|Model comparison"))
        self.resize(1050, 760)
        self.peers = []
        self.pick = None
        body = QVBoxLayout(self)
        body.setContentsMargins(16, 16, 16, 16)
        body.addWidget(
            row(
                label(f"{roi.width} × {roi.height} px  →  {scale}×", "title"),
                None,
                button("1:1", lambda: self.peers[0].zoom()),
                button("Sığdır|Fit", lambda: [c.fit() for c in self.peers]),
            )
        )
        grid = QGridLayout()
        body.addLayout(grid, 1)
        for i, (k, im, sec) in enumerate(results):
            title = CATALOG[k].label if k in CATALOG else k.title()
            view = Linked(self.peers)
            view.set_images(im, im)
            action = button("Modeli seç|Use model", lambda key=k: self.select(key))
            grid.addWidget(
                row(label(title, "strong"), None, label(f"{sec:.2f} s", "muted"), action), 2 * (i // 2), i % 2
            )
            grid.addWidget(view, 2 * (i // 2) + 1, i % 2)
            grid.setRowStretch(2 * (i // 2) + 1, 1)
            grid.setColumnStretch(i % 2, 1)
        body.addWidget(
            label(
                "Kaydırma ve yakınlaştırma eşzamanlı. Süre oturum açılışını içerebilir. Kesit kenarları tam çıktıdan farklı olabilir.|Zoom and pan are linked. Time may include loading. Crop boundaries can differ from full results.",
                "muted",
                True,
            )
        )

    def select(self, key):
        self.pick = key
        self.accept()


def compare(win):
    if not win.result or win.worker:
        return
    models = {
        "lanczos": "Lanczos",
        "pixel": "Nearest",
        **{k: m.label for k, m in CATALOG.items() if m.kind == "sr" and location(k).is_file()},
    }
    dialog = QDialog(win)
    dialog.setWindowTitle(tr("Kesitte karşılaştır|Compare a crop"))
    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(20, 20, 20, 20)
    layout.addWidget(
        label(
            "Görünümün merkezinden 160 × 160 piksele kadar bir alan karşılaştırılır. Kaynak, son uygulanmış katmandır.|Compares up to 160 × 160 source pixels at the viewport center using the committed image.",
            "muted",
            True,
        )
    )
    dialog.setFixedWidth(420)
    saved = win.settings.get("compare_models", ["lanczos", "span", "swin", "plk"])
    fields = []
    for i in range(4):
        choices = ({"": "—"} if i >= 2 else {}) | models
        target = (
            saved[i]
            if i < len(saved) and saved[i] in choices
            else list(choices)[i]
            if i < len(choices)
            else ""
        )
        widget = combo(choices, target)
        fields.append(widget)
        layout.addWidget(widget)
    scale = combo({2: "2×", 4: "4×"}, win.settings.get("compare_scale", 4))
    layout.addWidget(scale)
    layout.addWidget(
        row(
            button("Vazgeç|Cancel", dialog.reject),
            button("Karşılaştır|Compare", dialog.accept, role="primary"),
        )
    )
    if not dialog.exec():
        return
    keys = list(dict.fromkeys(w.currentData() for w in fields if w.currentData()))
    if len(keys) < 2:
        raise ValueError(tr("İki farklı yöntem seçin.|Choose two different methods."))
    factor = scale.currentData()
    win.settings.update(compare_models=[w.currentData() for w in fields], compare_scale=factor)
    win.save_settings()
    x, y = win.canvas.unit(QPointF(win.canvas.area() / 2, win.canvas.height() / 2))
    w, h = win.result.size
    l = max(0, min(w - 160, round(x * w) - 80))
    t = max(0, min(h - 160, round(y * h) - 80))
    roi = win.result.crop((l, t, min(l + 160, w), min(t + 160, h)))

    def run(job):
        outputs = []
        for i, k in enumerate(keys):
            job.tick(i / len(keys), k)
            start = time.perf_counter()
            image = win.pipe.run(
                roi,
                [dict(op="up", model=k, scale=factor, strength=100)],
                lambda v, s: job.tick((v + i) / len(keys), s),
            )
            outputs.append((k, image, time.perf_counter() - start))
        return outputs

    def done(outputs):
        viewer = Viewer(win, outputs, factor, roi)
        if viewer.exec() and viewer.pick:
            win.choose("up", dict(model=viewer.pick, scale=factor, strength=100))
            win.changed_fields = True

    win.start(run, done)
