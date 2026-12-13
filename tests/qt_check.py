"""Ekran dışı Qt kontrolü. Kullanıcının uygulama verisine dokunmaz."""

import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
    raise SystemExit("QT_QPA_PLATFORM=offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from pixforge import window
from pixforge.dialogs import Models, Output
from pixforge.catalog import HOME


def main():
    app = QApplication([])
    from PySide6.QtGui import QFontDatabase

    for font in ["segoeui", "seguisb", "segoeuib"]:
        print(font, QFontDatabase.addApplicationFont("C:/Windows/Fonts/" + font + ".ttf"))
    print("Segoe UI" in QFontDatabase.families(), app.font().family())
    app.setStyle("Fusion")
    assert app.platformName() == "offscreen"
    errors = []
    sys.excepthook = lambda kind, err, tb: (errors.append(err), sys.__excepthook__(kind, err, tb))

    def wait():
        start = time.monotonic()
        while win.worker:
            app.processEvents()
            time.sleep(0.01)
            assert time.monotonic() - start < 25
        app.processEvents()
        assert not errors, errors

    def shot(name, widget):
        app.processEvents()
        print(name, widget.width(), widget.height())
        assert widget.grab().save(str(HOME / (name + ".png")))

    with (
        tempfile.TemporaryDirectory() as dest,
        patch.object(window, "HOME", Path(dest)),
        patch.object(window, "report", lambda parent, title, msg: print("report", str(msg)[:250])),
    ):
        win = window.Window()
        try:
            win.resize(1360, 825)
            win.show()
            wait()
            shot("empty", win)
            path = str(Path(dest) / "Renk örneği.png")
            im = Image.new("RGBA", (360, 252), "#2c374e")
            draw = ImageDraw.Draw(im)
            for n in range(10):
                draw.ellipse(
                    (25 + n * 24, 20 + n * 13, 130 + n * 24, 120 + n * 12),
                    fill=(240 - n * 7, 70 + n * 10, 12 + n * 15),
                )
            im.save(path)
            win.add_paths([path])
            wait()
            assert win.source == path
            win.form.inputs["model"].setCurrentIndex(win.form.inputs["model"].findData("pixel"))
            win.tryb.click()
            wait()
            assert win.preview and win.preview[1].size == (720, 504)
            win.applyb.click()
            wait()
            assert win.result.size == (720, 504)
            assert win.recovery.is_file()
            win.undo()
            wait()
            saved = Path(dest) / "recovery-0-test.pixforge"
            saved.write_bytes(win.recovery.read_bytes())
            assert window.load_json(saved)["redo"][0]["model"] == "pixel"
            with (
                patch.object(window, "ask", return_value=True),
                patch.object(window.psutil, "pid_exists", return_value=False),
            ):
                win.open_project(str(saved))
                wait()
                assert win.recovered == saved and win.dirty
            assert win.result.size == (360, 252)
            win.redo()
            wait()
            win.choose("adjust")
            win.form.inputs["temp"].setValue(-80)
            win.tryb.click()
            wait()
            win.view.setCurrentIndex(2)
            shot("split", win)
            assert not win.view.geometry().intersects(win.pinb.geometry())
            win.pinb.click()
            assert win.pin is not None
            win.form.inputs["temp"].setValue(24)
            assert win.preview is None
            win.pinb.click()
            win.view.setCurrentIndex(0)
            win.choose("mask")
            win.form.inputs["source"].setCurrentIndex(win.form.inputs["source"].findData("brush"))
            from PySide6.QtTest import QTest

            QTest.mouseClick(win.canvas, Qt.LeftButton, Qt.NoModifier, win.canvas.rect().center())
            assert win.canvas.strokes
            win.undo()
            assert not win.canvas.strokes
            win.redo()
            assert win.canvas.strokes
            win.tryb.click()
            wait()
            assert win.preview and win.preview[1].getpixel((0, 0))[3] == 0
            win.discard()
            with patch.object(
                window.QFileDialog, "getSaveFileName", return_value=(str(Path(dest) / "project.pixforge"), "")
            ):
                win.save_project()
            assert not saved.exists() and not win.recovery.exists()
            win.open_project(str(Path(dest) / "project.pixforge"))
            wait()
            assert win.result.size == (720, 504) and len(win.steps) == 1
            path2 = str(Path(dest) / "B.png")
            im.save(path2)
            win.add_paths([path2])
            wait()
            win.export_paths(win.paths.copy(), win.steps.copy(), dict(dir=dest, fmt="PNG"), "single", {})
            wait()
            assert len(list(Path(dest).glob("*_pix.png"))) == 2
            win.choose("pbr")
            win.form.inputs["strength"].setValue(59)
            win.applyb.click()
            wait()
            preview = win.result.tobytes()

            def output_dialog(dlg):
                dlg.form.inputs["dir"].setText(dest)
                dlg.form.inputs["mode"].setCurrentIndex(dlg.form.inputs["mode"].findData("pbr"))
                assert dlg.form.inputs["strength"].value() == 59
                return True

            with patch.object(Output, "exec", output_dialog):
                win.export()
                wait()
            assert window.read_image(Path(dest) / "B_pix_normal.png").tobytes() == preview
            assert (
                window.read_image(Path(dest) / "B_pix_albedo.png").tobytes()
                == im.resize((720, 504), Image.Resampling.NEAREST).tobytes()
            )
            win.undo()
            wait()
            win.choose("up")
            shot("batch", win)
            for key in window.TOOLS:
                win.tools[key].click()
                wait()
                assert win.form.step()["op"] == key
                print(key, win.form.minimumSizeHint().width(), win.form.width())
            win.choose("mask")
            win.resize(1050, 650)
            shot("small", win)
            win.tab(2)
            win.tab(1)
            win.tab(0)
            win.choose("up")
            win.language()
            win.theme()
            wait()
            shot("light", win)
            for dialog, name in [(Output(win, path, 1, im.size, {}), "output"), (Models(win), "models")]:
                dialog.show()
                wait()
                shot(name, dialog)
                if name == "output":
                    for n in range(5):
                        dialog.form.inputs["mode"].setCurrentIndex(n)
                        wait()
                        dialog.options()
                dialog.reject()
            wait()
            if (HOME / "quality" / "astronaut.png").is_file():
                win.dirty = False
                win.clear()
                win.theme()
                win.language()
                win.resize(1430, 900)
                win.add_paths([str(HOME / "quality" / "astronaut.png")])
                wait()
                win.choose("mask")
                for key, value in [("source", "portrait"), ("mode", "solid")]:
                    c = win.form.inputs[key]
                    c.setCurrentIndex(c.findData(value))
                win.form.inputs["color"].setText("#174949")
                win.form.inputs["edge"].setChecked(True)
                win.tryb.click()
                wait()
                assert win.preview and win.preview[1].size == (512, 512)
                win.view.setCurrentIndex(2)
                win.canvas.ratio = 0.42
                shot("quality/studio", win)
            print("Qt offscreen OK")
        finally:
            win.dirty = False
            win.preview = None
            win.close()
            app.processEvents()


if __name__ == "__main__":
    main()
