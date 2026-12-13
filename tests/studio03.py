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

LAB = HOME / "lab03"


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
        frame = read_image(LAB / "character.png")
        if "--compact" in sys.argv:
            frame = frame.resize((288, 240))
        print("source", frame.size, flush=True)
        frame.save(paths[0])
        read_image(LAB / "ocr.png").save(paths[1])
        w = window.Window()
        try:
            w.resize(1450, 920)
            w.show()
            w.add_paths(list(map(str, paths)))
            wait()
            assert w.docs.count() == 2 and w.original.size == frame.size
            w.toggle_sides()
            assert w.left.isHidden() and w.right.isHidden()
            w.toggle_sides()
            head = w.cats[0][0]
            head.click()
            assert w.tools["smart"].isHidden()
            w.search.setText("smart")
            assert not w.tools["smart"].isHidden()
            w.search.clear()
            head.click()
            w.favorite("smart")
            w.quick_open(0)
            assert w.op == "smart"
            select("kind", "fantasy")
            w.form.inspect_image.emit()
            wait()
            assert "SWIN" in w.form.explanation.text()
            shot("analysis")
            w.form.inputs["goal"].setCurrentIndex(0)
            assert not w.form.explanation.text()
            w.set_separate(True)
            w.form.inspect_image.emit()
            wait()
            assert w.form.expand_button.isVisible()
            print("expand")
            w.form.expand_button.click()
            wait()
            assert w.steps[-1]["op"] == "up" and w.stack.currentIndex() == 1
            w.rebuild([], [])
            wait()
            click("grade")
            select("shift", 40)
            w.tryb.click()
            wait()
            prior = w.preview[1].tobytes()
            select("shift", 110)
            w.tryb.click()
            wait()
            assert len(w.variants) == 2 and w.preview[1].tobytes() != prior
            print("variants")
            w.next_variant()
            wait()
            assert w.preview[1].tobytes() == prior and w.form.step()["shift"] == 40
            w.discard()
            click("mask")
            select("source", "brush")
            select("mode", "hybrid")
            select("shape", "rect")
            select("protect_faces", True)
            select("keep_color", True)
            c = w.canvas.rect().center()
            start = c - QPoint(214, 157)
            end = c + QPoint(230, 251)
            QTest.mousePress(w.canvas, Qt.LeftButton, Qt.NoModifier, start)
            QTest.mouseMove(w.canvas, end)
            QTest.mouseRelease(w.canvas, Qt.LeftButton, Qt.NoModifier, end)
            QTest.qWait(650)
            assert load_json(w.recovery)["draft"]["strokes"]
            shot("mask-ui")
            w.tryb.click()
            wait()
            assert w.preview and w.preview[1].tobytes() != w.result.tobytes()
            print("preview", w.pipe.engine.used)
            recovery = base / "recovery-0-capture.pixforge"
            recovery.write_bytes(w.recovery.read_bytes())
            before = w.preview[1].tobytes()
            with patch.object(window.psutil, "pid_exists", return_value=False):
                w.open_project(str(recovery))
                wait()
            assert w.preview and w.preview[1].tobytes() == before and w.canvas.strokes
            print("recovered", w.pipe.engine.used)
            w.applyb.click()
            wait()
            assert len(w.steps) == 1 and w.result.tobytes() == before
            w.docs.setCurrentIndex(1)
            wait()
            assert w.source == str(paths[1]) and not w.steps
            click("up")
            select("model", "pixel")
            w.applyb.click()
            wait()
            assert w.result.size == (1120, 296)
            click("adjust")
            select("temp", -43)
            w.applyb.click()
            wait()
            w.tab(1)
            w.hist_actions[0].click()
            wait()
            assert [s["op"] for s in w.steps] == ["adjust", "up"]
            w.hist_actions[2].click()
            wait()
            assert [s["op"] for s in w.steps] == ["up"]
            assert w.tab_cache.get(str(paths[0]), w.individual[str(paths[0])]["steps"]) is not None
            w.switch_tab(-1)
            wait()
            assert w.result.tobytes() == before and w.steps[0]["op"] == "mask"
            shot("tabs-ui")
            for suffix, save in (("pixforge", w.save_project), ("pixpack", w.pack_project)):
                filename = base / ("tekrar." + suffix)
                with patch.object(window.QFileDialog, "getSaveFileName", return_value=(str(filename), "")):
                    save()
                    wait()
                assert filename.is_file()
                if suffix == "pixpack":
                    for path in paths:
                        path.unlink()
                w.clear()
                w.open_project(str(filename))
                wait()
                assert w.result.tobytes() == before and w.separate
                w.docs.setCurrentIndex(1)
                wait()
                assert w.result.size == (1120, 296)
                w.docs.setCurrentIndex(0)
                wait()
                assert w.result.tobytes() == before
                print(suffix, "OK")
            w.language()
            shot("tabs-en")
            print("0.3 UI OK")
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
