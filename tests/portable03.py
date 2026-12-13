"""Gömülü Python ile ayrı ortamda gerçek açılış, görüntü işleme ve PNG çıktısı."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep, monotonic
import traceback
from unittest.mock import patch


def check():
    assert os.getenv("QT_QPA_PLATFORM") == "offscreen"
    import onnxruntime as ort
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QLibraryInfo
    from pixforge import window
    from pixforge.files import export, read_image
    from PIL import Image
    import tesserocr

    root = Path.cwd()
    assert all(Path(p).resolve().is_relative_to(root) for p in sys.path)
    assert (Path(QLibraryInfo.path(QLibraryInfo.PluginsPath)) / "platforms/qwindows.dll").is_file()
    a = QApplication([])
    a.setStyle("Fusion")
    assert a.platformName() == "offscreen"
    errors = []
    sys.excepthook = lambda t, e, tb: errors.append(e)
    with (
        TemporaryDirectory() as tmp,
        patch.object(window, "HOME", Path(tmp)),
        patch.object(window, "report", lambda *args: errors.append(str(args[1:]))),
    ):
        img = Path(tmp) / "Örnek.png"
        Image.new("RGBA", (53, 60), (19, 90, 54, 199)).save(img)
        w = window.Window()
        w.show()

        def wait():
            start = monotonic()
            while w.worker:
                a.processEvents()
                sleep(0.01)
                assert monotonic() - start < 20
            a.processEvents()
            assert not errors, errors

        try:
            w.add_paths([str(img)])
            wait()
            w.choose("up", dict(model="pixel", scale=2))
            w.applyb.click()
            wait()
            fn = export(w.result, img, dict(dir=tmp))
            assert read_image(fn).size == (106, 120)
            assert w.result.getpixel((2, 3)) == (19, 90, 54, 199)
        finally:
            w.dirty = False
            w.close()
            a.processEvents()
    return str(
        (
            sys.version.split()[0],
            len(window.TOOLS),
            ort.get_available_providers(),
            tesserocr.__version__,
            "PNG OK",
        )
    )


if __name__ == "__main__":
    try:
        report = check()
    except Exception:
        report = traceback.format_exc()
        Path("portable-check.txt").write_text(report, encoding="utf8")
        raise
    Path("portable-check.txt").write_text(report, encoding="utf8")
