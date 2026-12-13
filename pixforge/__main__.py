import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import traceback

from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtCore import QTimer


def failure(kind, value, trace):
    logging.getLogger('pixforge').error('Unhandled exception', exc_info=(kind, value, trace))
    if sys.stderr:
        traceback.print_exception(kind, value, trace)
    QMessageBox.critical(None, "PixForge", str(value)[:1400] or kind.__name__)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("PixForge")
    app.setStyle("Fusion")
    sys.excepthook = failure
    from .window import Window

    from .catalog import HOME
    from .setup import startup_settings
    from . import projects, model_store

    HOME.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(HOME / "pixforge.log", maxBytes=1_000_000, backupCount=2, encoding="utf8")
    logging.getLogger("pixforge").addHandler(handler)
    logging.getLogger("pixforge").setLevel(logging.INFO)
    args = [arg for arg in sys.argv[1:] if arg not in ("--safe-mode", "--setup")]
    safe = "--safe-mode" in sys.argv
    if safe:
        os.environ["PIXFORGE_SAFE_MODE"] = "1"
        for key in ("PIXFORGE_TORCH_PYTHON", "PIXFORGE_CUDA_PYTHON", "PIXFORGE_CUDA_ORT"):
            os.environ.pop(key, None)
    win = Window()
    if safe:
        win.device.blockSignals(True)
        win.device.setCurrentIndex(win.device.findData("cpu"))
        win.device.blockSignals(False)
        win.pipe.engine.device = "cpu"
    else:
        startup_settings(win)
    win.show()

    def initial():
        try:
            projects.prune()
            model_store.clean_partials()
        except (OSError, ValueError) as exc:
            logging.getLogger("pixforge").warning("Cache maintenance: %s", exc)
        if not safe and ("--setup" in sys.argv or not (
            win.settings.get("setup_complete") or win.settings.get("setup_deferred")
        )):
            win.first_run()
        if args:
            win.add_paths(args)

    QTimer.singleShot(0, initial)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
