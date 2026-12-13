"""Aynı adaptör sırasını kullanan DXGI ve DirectML için gerçek cihaz seçimi."""

import ctypes as ct
import os
import subprocess
import uuid
from functools import lru_cache
import psutil


@lru_cache
def adapters():
    if os.name != "nt":
        return {}
    # IDXGIFactory::EnumAdapters, IDXGIAdapter::GetDesc, IUnknown::Release
    ptr = ct.c_void_p

    class Desc(ct.Structure):
        _fields_ = [
            ("name", ct.c_wchar * 128),
            ("vendor", ct.c_uint),
            ("ids", ct.c_uint * 3),
            ("video", ct.c_size_t),
            ("system", ct.c_size_t),
            ("shared", ct.c_size_t),
            ("luid", ct.c_uint64),
        ]

    def call(obj, index, *types):
        table = ct.cast(obj, ct.POINTER(ct.POINTER(ptr))).contents
        return ct.WINFUNCTYPE(ct.c_long, ptr, *types)(table[index])

    iid = uuid.UUID("7b7166ec-21c7-44ae-b21a-c9ae321ae369").bytes_le
    factory = ptr()
    result = {}
    if ct.windll.dxgi.CreateDXGIFactory(iid, ct.byref(factory)) != 0:
        return result
    try:
        for index in range(16):
            p = ptr()
            if call(factory, 7, ct.c_uint, ptr)(factory, index, ct.byref(p)) != 0:
                break
            try:
                desc = Desc()
                if call(p, 8, ptr)(p, ct.byref(desc)) == 0 and desc.vendor != 0x1414:
                    result[index] = (desc.name, desc.video >> 20, desc.vendor)
            finally:
                call(p, 2)(p)
    finally:
        call(factory, 2)(factory)
    return result


def preferred():
    devices = adapters()
    return max(devices, key=lambda i: (devices[i][2] == 0x10DE, devices[i][1]), default=0)


def usage():
    ram = psutil.virtual_memory()
    text = f"RAM  {ram.used/2**30:.1f} / {ram.total/2**30:.0f} GB"
    try:
        row = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=3,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        load, used, capacity = map(int, row.splitlines()[0].split(","))
        return f"GPU  {load}%     VRAM  {used/1024:.1f} / {capacity/1024:.1f} GB     {text}", capacity - used
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return text, None


def probe(device):
    """Run an ORT-bundled arithmetic graph with provider fallback disabled."""
    from pathlib import Path
    import numpy as np
    import onnxruntime as ort
    from .neural import open_session

    if device == "gpu" and (not adapters() or "DmlExecutionProvider" not in ort.get_available_providers()):
        raise RuntimeError("DirectML bulunamadı / DirectML unavailable")
    graph = Path(ort.__file__).parent / "datasets" / "mul_1.onnx"
    session = open_session(graph, device == "gpu", strict=device == "gpu")
    provider = "DmlExecutionProvider" if device == "gpu" else "CPUExecutionProvider"
    if session.get_providers()[0] != provider:
        raise RuntimeError(provider)
    entry = session.get_inputs()[0]
    data = np.arange(1, 7, dtype=np.float32).reshape(3, 2)
    value = session.run(None, {entry.name: data})[0]
    if not np.array_equal(value, data * data):
        raise RuntimeError("ONNX inference · invalid result")
    return provider
