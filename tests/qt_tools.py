"""Ayrı test masaüstünde gerçek Qt araçları, işçi ve yerel ComfyUI akışı."""

from pathlib import Path
import os
import sys
import tempfile
import time
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
    raise SystemExit("QT_QPA_PLATFORM=offscreen")
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton, QLabel, QCheckBox
from PySide6.QtGui import QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPoint
from pixforge import window
from pixforge.files import read_image
from pixforge.catalog import CATALOG, HOME
from pixforge.dialogs import Models
from tests.quality_run import OUT


def main():
    app = QApplication([])
    for name in ("segoeui", "seguisb", "segoeuib"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + name + ".ttf")
    app.setStyle("Fusion")
    assert app.platformName() == "offscreen"
    errors = []
    reports = []
    sys.excepthook = lambda t, e, tb: (errors.append(e), sys.__excepthook__(t, e, tb))

    def wait():
        start = time.monotonic()
        while win.worker:
            app.processEvents()
            time.sleep(0.01)
            assert time.monotonic() - start < 85
        app.processEvents()
        assert not errors, errors
        assert not reports, reports

    def select(key, value):
        field = win.form.inputs[key]
        if isinstance(field, QComboBox):
            i = field.findData(value)
            assert i >= 0, (key, value)
            field.setCurrentIndex(i)
        elif isinstance(field, QCheckBox):
            field.setChecked(value)
        else:
            field.setValue(value)

    def shot(name):
        app.processEvents()
        assert win.grab().save(str(OUT / (name + ".png")))

    def tool(key):
        win.tools[key].click()
        app.processEvents()
        assert win.op == key and win.form.op == key
        assert win.form.minimumSizeHint().width() <= win.form.width(), key

    with (
        tempfile.TemporaryDirectory() as d,
        patch.object(window, "HOME", Path(d)),
        patch.object(window, "report", lambda parent, title, msg: reports.append(str(msg)[:350])),
        patch.object(window, "ask", return_value=True),
    ):
        win = window.Window()
        try:
            win.resize(1390, 870)
            win.show()
            sample = Path(d) / "Portre.png"
            read_image(OUT / "astronaut.png").resize((256, 256)).save(sample)
            win.add_paths([str(sample)])
            wait()
            assert win.result
            for language in (False, True):
                if window.d.EN != language:
                    win.language()
                count = 0
                for key in window.TOOLS:
                    tool(key)
                    for w in win.form.findChildren((QLabel)):
                        assert "|" not in w.text(), w.text()
                    for field in win.form.inputs.values():
                        count += 1
                        if isinstance(field, QComboBox):
                            for i in range(field.count()):
                                assert "|" not in field.itemText(i)
                                field.setCurrentIndex(i)
                print("language", language, "fields", count)
                model = Models(win)
                assert model.table.topLevelItemCount() >= len(CATALOG)
                for i in range(model.table.topLevelItemCount()):
                    model.table.setCurrentItem(model.table.topLevelItem(i))
                    assert "|" not in model.info.toPlainText()
                model.reject()
            win.language()
            tool("up")
            select("model", "span")
            select("tile", 64)
            win.tryb.click()
            win.pauseb.click()
            assert win.worker and win.worker.paused.is_set() and win.canvas.isEnabled()
            win.scale.click()
            win.view.setCurrentIndex(3)
            assert abs(win.canvas.base() * win.canvas.factor - 1) < 0.001
            QTest.qWait(180)
            win.pauseb.click()
            win.cancel()
            wait()
            assert win.preview is None and win.result.size == (256, 256)
            win.view.setCurrentIndex(0)
            args = {
                "up": {"model": "span"},
                "enhance": {},
                "repair": {"task": "jpeg"},
                "face": {"method": "gfpgan", "fidelity": 70},
                "color": {},
                "depth": {},
                "mask": {"source": "portrait", "edge": True},
                "extend": {"x": 10, "y": 0},
                "adjust": {"temp": 22},
                "geometry": {"angle": 90, "ratio": "4:5", "smart": True},
                "resize": {"w": 187},
                "restore": {"mode": "sharp"},
                "filter": {},
                "seam": {},
                "pbr": {"mode": "orm"},
                "pack": {"G": "B"},
                "alpha": {"grow": -1},
                "smart": {"kind": "portrait"},
                "light": {"mode": "relight"},
                "grade": {"mode": "select"},
                "optics": {"lens": 9},
                "letters": {"mode": "mask", "confidence": 1},
            }
            assert set(args) == set(window.TOOLS) - {"comfy"}
            for key, cfg in args.items():
                if key == "letters":
                    win.add_paths([str(HOME / "lab03/ocr.png")])
                    wait()
                tool(key)
                for field, value in cfg.items():
                    select(field, value)
                win.tryb.click()
                wait()
                assert win.preview and win.preview[0]["op"] == key
                if key != "alpha":
                    assert win.preview[1].tobytes() != win.result.tobytes(), key
                print("preview", key, win.preview[1].size)
                if key == "face":
                    win.view.setCurrentIndex(2)
                    win.canvas.ratio = 0.5
                    c = win.canvas.rect().center()
                    QTest.mousePress(win.canvas, Qt.LeftButton, Qt.NoModifier, c)
                    QTest.mouseMove(win.canvas, c + QPoint(60, 0))
                    QTest.mouseRelease(win.canvas, Qt.LeftButton, Qt.NoModifier, c + QPoint(60, 0))
                    assert win.canvas.ratio > 0.51
                    shot("face-ui")
                win.cancel_preview.click()
            win.filelist.setCurrentRow(0)
            wait()
            next(a for a in win.profiles.menu().actions() if "SPAN" in a.text()).trigger()
            wait()
            assert win.steps and win.result.size == (512, 512)
            win.tab(1)
            win.copy_settings.click()
            assert win.op == "up" and win.form.step()["model"] == "span"
            shot("up-ui")
            win.undo()
            wait()
            win.redo()
            wait()
            win.undo()
            wait()
            win.fullscreen()
            app.processEvents()
            assert win.full
            win.fullscreen()
            win.resize(1390, 870)
            if "--comfy" in sys.argv:
                tool("comfy")
                select("recipe", "spandrel")
                with patch.object(
                    window.QFileDialog, "getExistingDirectory", return_value=str(HOME / "ComfyUI_windows_portable")
                ):
                    next(w for w in win.form.findChildren(QPushButton) if w.text() == "Başlat").click()
                    wait()
                assert win.server.port and win.pipe.managed_port == win.server.port
                assert win.form.step()["upscaler"] == "realesrganX4plus_v1.pt"
                win.tryb.click()
                wait()
                assert win.preview and win.preview[1].size == (1024, 1024)
                win.view.setCurrentIndex(3)
                shot("comfy-ui")
                win.form.stop_button.click()
                wait()
                assert not win.server.process and not win.pipe.managed_port
                print("ComfyUI UI OK")
            print("Qt tools OK")
        finally:
            win.preview = None
            win.dirty = False
            win.close()
            app.processEvents()


if __name__ == "__main__":
    main()
