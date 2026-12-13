"""Yalnızca PixForge ortamını ve yerel çalıştırma bağımlılıklarını doğrular."""

import os
import struct
import sys
from pathlib import Path


def check():
    root = Path(__file__).resolve().parent
    if (
        struct.calcsize("P") != 8
        or sys.version_info[:2] != (3, 14)
        or Path(sys.prefix).resolve() != root / ".venv"
    ):
        raise RuntimeError("Python 3.14 x64 · .venv")
    import cv2
    from PySide6 import QtCore, QtSvg, QtWidgets
    from PySide6.QtCore import QLibraryInfo
    from PIL import Image, features
    import onnxruntime as ort
    from pixforge.window import Window
    from pixforge.hardware import preferred, adapters

    if not (Path(QLibraryInfo.path(QLibraryInfo.PluginsPath)) / "platforms/qwindows.dll").is_file():
        raise RuntimeError("PySide6 · qwindows.dll")
    assert all(
        (
            cv2.FaceDetectorYN,
            QtCore.QTimer,
            QtWidgets.QApplication,
            QtSvg.QSvgRenderer,
            Window,
            Image.Resampling,
        )
    )
    if not (
        "CPUExecutionProvider" in ort.get_available_providers()
        and features.check("avif")
        and features.check("webp")
    ):
        raise RuntimeError("Pillow AVIF + WebP, ONNX Runtime")
    if "--verbose" in sys.argv:
        from pixforge import __version__

        print(f"PixForge {__version__} · Python", sys.version.split()[0], "· Qt", QtCore.qVersion())
        print(" / ".join(ort.get_available_providers()))
        print(adapters().get(preferred(), ("CPU",))[0])
        if "DmlExecutionProvider" not in ort.get_available_providers():
            print("DirectML bulunamadi. Yalnizca CPU etkin.")


if __name__ == "__main__":
    os.environ.setdefault("QT_API", "pyside6")
    check()
