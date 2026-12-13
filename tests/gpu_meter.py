"""Windows PDH GPU Process Memory. Eksik sayaçlar sıfır yerine boş raporlanır."""

import ctypes as c
import os
import time
import threading
import psutil


class Info(c.Structure):
    _fields_ = [("status", c.c_uint32), ("value", c.c_double)]


class Item(c.Structure):
    _fields_ = [("name", c.c_wchar_p), ("info", Info)]


class GpuMeter:
    def __init__(self, pid=None):
        self.proc = psutil.Process(pid or os.getpid())
        self.prefix = "pid_" + str(self.proc.pid) + "_"
        self.q = c.c_void_p()
        self.counter = c.c_void_p()
        self.lib = c.WinDLL("pdh")
        if self.lib.PdhOpenQueryW(None, 0, c.byref(self.q)) != 0:
            raise OSError("PDH")
        self.ok = not self.lib.PdhAddEnglishCounterW(
            self.q, r"\GPU Process Memory(*)\Dedicated Usage", 0, c.byref(self.counter)
        )
        self.samples = []
        self.stop = threading.Event()

    def read(self):
        if not self.ok or self.lib.PdhCollectQueryData(self.q):
            return None
        size, count = c.c_uint32(), c.c_uint32()
        get = self.lib.PdhGetFormattedCounterArrayW
        get(self.counter, 0x200, c.byref(size), c.byref(count), None)
        if size.value == 0:
            return None
        buffer = c.create_string_buffer(size.value)
        if get(self.counter, 0x200, c.byref(size), c.byref(count), buffer):
            return None
        items = c.cast(buffer, c.POINTER(Item))
        valid = [
            items[i].info.value
            for i in range(count.value)
            if items[i].name.startswith(self.prefix) and items[i].info.status <= 1
        ]
        return round(sum(valid) / 2**20, 1) if valid else None

    def monitor(self):
        while not self.stop.wait(0.08):
            self.samples.append((self.read(), self.proc.memory_info().rss >> 20))

    def __enter__(self):
        self.read()
        self.thread = threading.Thread(target=self.monitor, daemon=True)
        self.thread.start()
        self.start = time.perf_counter()
        return self

    def __exit__(self, *exc):
        self.elapsed = round(time.perf_counter() - self.start, 3)
        self.stop.set()
        self.thread.join()
        self.samples.append((self.read(), self.proc.memory_info().rss >> 20))
        self.lib.PdhCloseQuery(self.q)
        self.peak = max((n for n, _ in self.samples if n is not None), default=None)
        self.ram = max(n for _, n in self.samples)
