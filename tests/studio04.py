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
            import numpy as np

            click("mask")
            select("mode", "mask")
            select("source", "sam2")
            assert w.canvas.shape == "point"
            w.canvas.strokes = [[False, 0.01, [(0.49, 0.3)]], [True, 0.01, [(0.05, 0.1)]]]
            w.tryb.click()
            wait()
            assert w.preview and w.preview[1].getchannel(0).getextrema() == (0, 255)
            shot("sam-studio")
            w.discard()
            select("source", "ai_hair")
            select("mode", "hybrid")
            select("first", "classic")
            select("second", "original")
            select("amount", 95)
            w.canvas.strokes = []
            w.form.inputs["layer_name"].setText("Saç")
            w.applyb.click()
            wait()
            assert len(w.steps) == 1 and w.result.tobytes() != frame.tobytes()
            hair = w.result.copy()
            click("adjust")
            select("light", 45)
            select("opacity", 80)
            w.form.inputs["layer_file"].setText(str(LAB / "character-ai_clothes.png"))
            w.form.inputs["guard_file"].setText(str(LAB / "character-ai_face.png"))
            w.form.inputs["layer_name"].setText("Pelerin")
            w.applyb.click()
            wait()
            assert len(w.steps) == 2 and hair.tobytes() != w.result.tobytes()
            w.tab(1)
            w.history.setCurrentRow(2)
            w.layer_lock.click()
            assert w.steps[-1]["locked"] and not w.layer_edit.isEnabled()
            w.layer_lock.click()
            w.layer_show.click()
            wait()
            assert w.result.tobytes() == hair.tobytes()
            w.layer_show.click()
            wait()
            w.layer_edit.click()
            assert w.edit_index == 1
            select("opacity", 40)
            w.tryb.click()
            wait()
            w.applyb.click()
            wait()
            assert len(w.steps) == 2 and w.steps[1]["opacity"] == 40
            w.tab(1)
            w.history.setCurrentRow(2)
            with patch.object(window.QFileDialog, "getExistingDirectory", return_value=str(base)):
                w.layer_export.click()
                wait()
            mask = next(base.glob("*_mask*.png"))
            effect = read_image(mask).getchannel(0)
            assert effect.getextrema() == (0, 102)
            assert np.array_equal(
                np.asarray(w.result)[np.asarray(effect) == 0], np.asarray(hair)[np.asarray(effect) == 0]
            )
            effect.save(LAB / "layer-mask.png")
            w.result.save(LAB / "layer-result.png")
            before = w.result.tobytes()
            shot("layers")
            filename = base / "katman.pixpack"
            with patch.object(window.QFileDialog, "getSaveFileName", return_value=(str(filename), "")):
                w.pack_project()
                wait()
            w.clear()
            w.open_project(str(filename))
            wait()
            assert w.result.tobytes() == before and w.steps[0]["layer_name"] == "Saç"
            assert Path(w.steps[1]["guard_file"]).is_file()
            w.rebuild(w.steps, [])
            wait()
            assert w.result.tobytes() == before
            print("SAM 2, layer edit, visibility, opacity, lock, mask, PixPack replay OK")
            w.language()
            w.tab(1)
            shot("layers-en")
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
