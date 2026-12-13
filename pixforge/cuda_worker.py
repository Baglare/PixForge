"""Single-purpose LaMa CUDA worker. Only invoked with a user-specified runtime."""

import hashlib
import os
from pathlib import Path
import sys
import json
import numpy as np
import torch

if os.environ.get("PIXFORGE_CUDA_ORT"):
    root = Path(os.environ["PIXFORGE_CUDA_ORT"])
    if not root.is_absolute() or not (root / "onnxruntime/__init__.py").is_file():
        raise ValueError("PIXFORGE_CUDA_ORT")
    sys.path.insert(0, str(root))
import onnxruntime as ort


def load(request):
    if not torch.cuda.is_available() or torch.cuda.mem_get_info()[0] < 1500 * 2**20:
        raise RuntimeError("CUDA · VRAM")
    graph = Path(request["file"]).read_bytes()
    if hashlib.sha256(graph).hexdigest() != request["sha"]:
        raise ValueError("LaMa · SHA-256")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 4
    options.enable_mem_pattern = False
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    settings = dict(
        device_id="0", use_tf32="0", gpu_mem_limit=str(3 * 1024**3), arena_extend_strategy="kSameAsRequested"
    )
    session = ort.InferenceSession(
        graph, sess_options=options, providers=[("CUDAExecutionProvider", settings), "CPUExecutionProvider"]
    )
    session.disable_fallback()
    if "CUDAExecutionProvider" not in session.get_providers():
        raise RuntimeError("CUDA EP")
    return session


def serve():
    session = None
    for line in sys.stdin.buffer:
        work = Path(line.decode("utf8").strip())
        if session is None:
            session = load(json.loads((work / "request.json").read_text(encoding="utf-8-sig")))
        data = np.load(work / "image.npy", allow_pickle=False)
        if data.shape != (1, 4, 512, 512) or data.dtype != np.float32:
            raise ValueError("LaMa · NCHW")
        out = session.run(None, {session.get_inputs()[0].name: data})[0]
        np.save(work / "result.npy", out[0].astype(np.float32))
        (work / "answer.json").touch()


if __name__ == "__main__":
    serve()
