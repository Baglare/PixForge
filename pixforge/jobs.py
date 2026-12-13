"""Bir seferde bir hesaplama. İptal ve duraklatma kontrol noktaları."""

import threading
import time
from pathlib import Path
import logging

from PySide6.QtCore import QThread, Signal
from . import assets
from .files import export, Cancelled


class Job(QThread):
    status = Signal(float, str)
    item = Signal(str, str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.paused = threading.Event()
        self.stop = threading.Event()
        self.cancelled = False
        self.error = None
        self.result = None
        self.start_time = time.monotonic()
        self.last = 0

    def tick(self, value, title):
        while self.paused.is_set() and not self.stop.wait(0.08):
            pass
        if self.stop.is_set():
            raise Cancelled()
        now = time.monotonic()
        if now - self.last > 0.07 or value >= 1:
            self.status.emit(value, title)
            self.last = now

    def run(self):
        try:
            self.result = self.fn(self)
        except Cancelled:
            self.cancelled = True
        except Exception as exc:
            self.error = str(exc)[:1600] or exc.__class__.__name__
            logging.getLogger('pixforge').exception('Background task failed')


def batch(job, paths, pipe, steps, opts, mode, cfg):
    done, failed = [], {}
    if mode == "atlas":
        return assets.atlas(paths, steps, opts, cfg, pipe.run, job.tick), failed
    for i, src in enumerate(paths):

        def step(p, s):
            job.tick((i + p * 0.8) / len(paths), f"{i+1}/{len(paths)} · {Path(src).name} · {s}")

        step(0, "")
        job.item.emit(str(src), "run")
        try:
            im = assets.batch_image(src, steps, opts, pipe.run, step)
            settings = {**opts, "_number": opts.get("_order", {}).get(str(src), i + 1)}
            if opts.get("tree") and opts.get("_root"):
                sub = Path(src).resolve().parent.relative_to(Path(opts["_root"]).resolve())
                target = Path(opts["dir"]).resolve()
                folder = (target / sub).resolve()
                if not folder.is_relative_to(target):
                    raise ValueError("Output path")
                settings["dir"] = str(folder)
            job.tick((i + 0.8) / len(paths), Path(src).name)
            for tag, part in assets.parts(im, mode, cfg):
                done.append(
                    export(part, src, settings, tag, lambda _, s: job.tick((i + 0.95) / len(paths), s))
                )
            job.item.emit(str(src), "done")
            del im, part
        except Cancelled:
            raise
        except Exception as err:
            failed[str(src)] = str(err)[:400]
            job.item.emit(str(src), "failed")
            pipe.engine.reset()
    return done, failed
