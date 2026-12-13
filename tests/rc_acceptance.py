"""Fresh-home and 0.4 migration checks on a separate Windows desktop."""

import argparse
import json
import os
from pathlib import Path
import shutil
import time
from zipfile import ZipFile


def wait(app, condition, errors, timeout=65):
    start = time.monotonic()
    while not condition():
        app.processEvents()
        if errors:
            raise RuntimeError(errors)
        if time.monotonic() - start > timeout:
            raise TimeoutError("Qt workflow")
        time.sleep(0.015)
    app.processEvents()
    if errors:
        raise RuntimeError(errors)


def run(args):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QInputDialog
    from PIL import Image, ImageDraw
    from pixforge import __version__, catalog, hardware, model_store, projects, setup, window
    from pixforge.files import export, write_json

    app = QApplication([])
    app.setStyle("Fusion")
    assert app.platformName() == "offscreen"
    dest = args.output
    dest.mkdir(parents=True, exist_ok=True)
    assert not (catalog.HOME / "settings.json").exists()
    window.report = lambda _, title, body: errors.append((title, body))
    errors = []
    w = window.Window()
    w.show()

    def cache_setting(value):
        def choose():
            dialog = app.activeModalWidget()
            if not isinstance(dialog, QInputDialog):
                QTimer.singleShot(20, choose)
                return
            dialog.setIntValue(value)
            dialog.accept()

        action = next(item for item in w.menu.menu().actions()
                      if item.text().startswith(("Disk önbelleği sınırı", "Disk cache limit")))
        QTimer.singleShot(0, choose)
        action.trigger()
        assert projects.cache_mb() == value
        assert not errors, errors

    key = projects.freeze(Image.new("RGBA", (32, 32), (40, 80, 120, 137)))
    assert projects.thaw(key)
    cache_setting(0)
    assert projects.thaw(key) is None
    cache_setting(1024)
    dlg = setup.Setup(w)
    dlg.show()
    wait(app, lambda: dlg.job is None, errors)
    assert dlg.tested and "DirectML" in dlg.hardware.toPlainText()
    dlg.language.setCurrentIndex(1)
    assert "Set up PixForge" in dlg.title.text()
    dlg.mode.setCurrentIndex(1)
    dlg.skip.click()
    assert w.settings["setup_deferred"]
    legacy = dest / "legacy"
    (legacy / "models").mkdir(parents=True)
    write_json(legacy / "settings.json", {"recent": [], "light": False, "favorites": ["up"]})
    src = dest / "Source.png"
    im = Image.new("RGBA", (240, 160), (19, 35, 62, 117))
    drawing = ImageDraw.Draw(im)
    for i in range(11):
        drawing.rectangle((12 + i * 20, 15, 24 + i * 20, 145), fill=(243, 136, 66, 117))
    drawing.text((19, 60), "PixForge 0.4 -> RC", fill=(255, 255, 255, 117))
    im.save(src)
    legacy_project = legacy / "legacy.pixforge"
    write_json(legacy_project, dict(version=1, app="0.4", paths=[str(src)], index=0, steps=[
        dict(op="up", model="pixel", scale=2)
    ]))
    w.open_project(str(legacy_project))
    wait(app, lambda: w.worker is None, errors)
    assert w.result.size == (480, 320)
    assert w.result.getchannel("A").getextrema() == (117, 117)
    output = export(w.result, src, dict(dir=dest, suffix="-CPU"))
    assert output.exists() and legacy_project.is_file()

    w.preview_signature = None
    dlg = setup.Setup(w)
    dlg.show()
    wait(app, lambda: dlg.job is None, errors)
    dlg.mode.setCurrentIndex(0 if args.online else 1)
    dlg.legacy = legacy
    dlg.pack = None if args.online else args.pack or dlg.pack
    dlg.install.click()
    wait(app, lambda: dlg.job is None, errors)
    if not w.settings.get("setup_complete"):
        raise RuntimeError(dlg.status.text())
    assert w.settings["favorites"] == ["up"] and model_store.verified("span")
    assert w.settings["setup_inference"].startswith("SPAN")
    dlg.install.click()

    w.choose("up", {"model": "span", "scale": 2})
    w.applyb.click()
    wait(app, lambda: w.worker is None, errors)
    assert w.result.size == (960, 640)
    w.result.save(dest / "SPAN.png")
    rc1_project = dest / "RC1.pixforge"
    write_json(rc1_project, dict(
        version=1, app="1.0.0rc1", paths=[str(src)], index=0, steps=[dict(op="up", model="span", scale=2)],
    ))
    rc1_before = rc1_project.read_bytes()
    w.dirty = False
    w.open_project(str(rc1_project))
    wait(app, lambda: w.worker is None, errors)
    assert w.result.size == (480, 320) and rc1_project.read_bytes() == rc1_before
    chain, signature = w.steps[:], w.source_stat
    data = w.state()
    data["render_inputs"] = signature
    pack = dest / "Result.pixpack"
    projects.pack(pack, data, w.result, lambda *_: None)
    w.dirty = False
    w.open_project(str(pack))
    wait(app, lambda: w.worker is None, errors)
    assert w.steps == chain and w.result.size == (480, 320)
    reopened = w.source
    if args.edition in ("Standard", "Offline"):
        import cv2
        import numpy as np
        from pixforge.neural import Engine

        engine = Engine("cpu")
        bundled = dlg.pack
        assert bundled and bundled.is_file()
        with ZipFile(bundled) as archive:
            names = {Path(name).stem for name in archive.namelist() if name.startswith("models/")}
        for key in sorted(names):
            assert model_store.verified(key), key
            kind = catalog.CATALOG[key].kind
            if key == "yunet":
                detector = cv2.FaceDetectorYN.create(str(catalog.location(key)), "", im.size)
                detector.detect(np.asarray(im.convert("RGB")))
            elif kind in ("sr", "jpeg", "deblur"):
                result = engine.upscale(im, key, 2 if kind == "sr" else 1, 1, lambda *_: None)
                assert isinstance(result, Image.Image), key
            elif kind in ("mask", "portrait", "depth"):
                result = engine.plane(im, key)
                assert result.size == im.size, (key, result.size)
            else:
                raise AssertionError((key, kind))
        engine.reset()
    else:
        names = set()
    cache_setting(0)
    assert Path(reopened).is_file()
    Image.new("RGBA", (240, 160), (31, 35, 62, 117)).save(reopened)
    try:
        w.require_fresh()
    except ValueError:
        pass
    else:
        raise AssertionError("Stale pixels accepted")
    w.dirty = False
    w.close()
    app.processEvents()
    return {
        "version": __version__, "python": os.sys.version.split()[0], "platform": app.platformName(),
        "adapters": hardware.adapters(), "setup_proof": w.settings["setup_inference"],
        "bundled_models_inferred": sorted(names), "process_network_blocked": args.offline,
        "model_store_bytes": sum(p.stat().st_size for p in catalog.models_dir().glob("*") if p.is_file()),
        "embedded_python": os.sys.executable,
        "scenarios": [
            "empty home", "bilingual setup", "skip and reopen setup",
            "download and verify weights" if args.online else "import verified offline weights",
            "0.4 project and preferences", "RC1 project round trip", "CPU pixel resize", "actual SPAN inference",
            "RGBA export", "PixPack round trip", "modified source rejected",
            "real cache-limit menu and input dialog", "active extracted media protected",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--edition", choices=("Lite", "Standard", "Offline"))
    parser.add_argument("--online", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.offline:
        import sys

        def deny_network(event, _):
            if event in ("socket.connect", "socket.getaddrinfo"):
                raise RuntimeError("Network disabled for the offline package check")

        sys.addaudithook(deny_network)
    result = run(args)
    (args.output / "acceptance.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
