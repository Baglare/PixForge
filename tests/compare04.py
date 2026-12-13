"""Gerçek Qt doküman, çizim, geçmiş, taşıma, yeniden açma ve kurtarma kontrolleri."""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from time import monotonic

if os.getenv("QT_QPA_PLATFORM") != "offscreen":
    raise SystemExit("offscreen")
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import QApplication, QComboBox, QCheckBox
from PySide6.QtGui import QFontDatabase
from pixforge import window, projects
from pixforge.catalog import HOME
from pixforge.files import read_image, load_json

LAB = HOME / "lab04"


def main():
    app = QApplication([])
    assert app.platformName() == "offscreen"
    app.setStyle("Fusion")
    for name in ("segoeui", "seguisb", "segoeuib"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + name + ".ttf")
    errors = []
    sys.excepthook = lambda t, e, tb: (errors.append(e), sys.__excepthook__(t, e, tb))

    def wait():
        start = monotonic()
        while w.worker:
            app.processEvents()
            QTest.qWait(8)
            assert monotonic() - start < 220
        app.processEvents()
        assert not errors, errors

    def select(k, v):
        f = w.form.inputs[k]
        if isinstance(f, QComboBox):
            i = f.findData(v)
            assert i >= 0
            f.setCurrentIndex(i)
        elif isinstance(f, QCheckBox):
            f.setChecked(v)
        else:
            f.setValue(v)
        app.processEvents()

    def shot(name):
        wait()
        assert w.grab().save(str(LAB / (name + ("-compact" if "--compact" in sys.argv else "") + ".png")))

    def click(k):
        w.tools[k].click()
        wait()
        assert w.op == k

    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.object(window, "HOME", Path(tmp)),
        patch.object(projects, "HOME", Path(tmp)),
        patch.object(window, "ask", return_value=True),
        patch.object(window, "report", lambda _, title, msg: errors.append((title, msg[:200]))),
    ):
        base = Path(tmp)
        paths = [base / "Kâşif.png", base / "İkinci.png"]
        frame = read_image(HOME / "lab03/character.png")
        if "--compact" in sys.argv:
            frame = frame.resize((288, 240))
        print("source", frame.size, flush=True)
        frame.save(paths[0])
        read_image(HOME / "lab03/ocr.png").save(paths[1])
        w = window.Window()
        try:
            w.resize(1450, 920)
            w.show()
            w.add_paths(list(map(str, paths)))
            wait()
            assert w.docs.count() == 2 and w.original.size == frame.size
            from pixforge.compare import Viewer
            from PySide6.QtWidgets import QDialog
            from PySide6.QtCore import QTimer

            win_dialogs = []

            def accept():
                modal = app.activeModalWidget()
                if not modal:
                    QTimer.singleShot(90, accept)
                    return
                assert isinstance(modal, QDialog)
                if isinstance(modal, Viewer):
                    assert len(modal.peers) == 4
                    modal.peers[0].zoom(1.35)
                    assert len(set(p.factor for p in modal.peers)) == 1
                    assert modal.grab().save(str(LAB / "compare.png"))
                    win_dialogs.append("viewer")
                    modal.select("plk")
                else:
                    win_dialogs.append("chooser")
                    modal.accept()
                    QTimer.singleShot(90, accept)

            QTimer.singleShot(120, accept)
            w.compare_models()
            wait()
            assert win_dialogs == ["chooser", "viewer"] and w.form.inputs["model"].currentData() == "plk"
            print("comparison, zoom, use model OK")
            shot("studio")
        finally:
            if w.worker:
                w.cancel()
                while w.worker:
                    QTest.qWait(25)
            w.dirty = False
            w.preview = None
            w.close()
            app.processEvents()


if __name__ == "__main__":
    main()
