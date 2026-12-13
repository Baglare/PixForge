"""Tek pencerede tekrarlı çalışma ve boşta oturumun bırakılması."""

from pathlib import Path
import os
import sys
import gc
import time
import tempfile
from unittest.mock import patch
import psutil

if os.getenv("QT_QPA_PLATFORM") != "offscreen":
    raise SystemExit("QT_QPA_PLATFORM=offscreen")
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from pixforge import window
from pixforge.files import write_json, read_image
from tests.quality_run import OUT


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    events = []
    sys.excepthook = lambda t, e, tb: events.append(str(e))
    start = time.monotonic()
    proc = psutil.Process()
    checks = []

    def wait():
        while win.worker:
            app.processEvents()
            time.sleep(0.003)
            assert time.monotonic() - start < 118
        app.processEvents()
        assert not events, events

    with (
        tempfile.TemporaryDirectory() as d,
        patch.object(window, "HOME", Path(d)),
        patch.object(window, "report", lambda a, b, c: events.append(c)),
    ):
        win = window.Window()
        try:
            win.resize(1280, 740)
            win.show()
            p = Path(d) / "test.png"
            read_image(OUT / "astronaut.png").resize((96, 96)).save(p)
            win.add_paths([str(p)])
            wait()
            for i in range(250):
                win.choose("up", dict(model="span", scale=2, strength=95))
                win.tryb.click()
                wait()
                assert win.preview and win.preview[1].size == (192, 192)
                win.cancel_preview.click()
                if i % 25 == 24:
                    if i % 50 == 49:
                        win.theme()
                    app.sendPostedEvents(None, QEvent.DeferredDelete)
                    gc.collect()
                    checks.append([i + 1, proc.memory_info().rss >> 20, proc.num_handles()])
                    print("iteration", checks[-1], flush=True)
                    assert checks[-1][1] < 1600
            assert win.pipe.engine.session
            elapsed = round(time.monotonic() - start, 2)
            idle = time.monotonic()
            while win.pipe.engine.session and time.monotonic() - idle < 50:
                QTest.qWait(250)
            assert not win.pipe.engine.session
            duration = round(time.monotonic() - idle, 2)
            print("idle release", duration, flush=True)
            write_json(
                OUT / "repeat.json",
                dict(samples=checks, elapsed=elapsed, idle=duration, after=proc.memory_info().rss >> 20),
            )
        finally:
            win.preview = None
            win.dirty = False
            win.close()
            app.processEvents()


if __name__ == "__main__":
    main()
