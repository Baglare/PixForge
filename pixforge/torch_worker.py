"""Spandrel için bağımsız Python işçisi. ComfyUI veya düğüm yüklemez."""

import json
import math
from pathlib import Path
import sys
import zipfile

import numpy as np
from PIL import Image
import torch
from spandrel import ModelLoader, ImageModelDescriptor


def load(path):
    if path.suffix.lower() == ".safetensors":
        from safetensors.torch import load_file

        weights = load_file(str(path), device="cpu")
    else:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                if any("/code/" in p or p.endswith("/constants.pkl") for p in z.namelist()):
                    raise ValueError("TorchScript")
                if sum(i.file_size for i in z.infolist()) > 1_500_000_000:
                    raise ValueError("Weight archive > 1.5 GB")
        weights = torch.load(path, map_location="cpu", weights_only=True)
    if not isinstance(weights, dict):
        raise ValueError("state_dict")
    model = ModelLoader().load_from_state_dict(weights)
    if (
        not isinstance(model, ImageModelDescriptor)
        or model.input_channels != 3
        or model.output_channels != 3
        or model.scale not in (1, 2, 3, 4, 8)
    ):
        raise ValueError("Spandrel RGB · 1×–4× / 8×")
    return model.eval()


@torch.inference_mode()
def main(directory, model=None):
    cfg = json.loads((directory / "request.json").read_text(encoding="utf8"))
    cold = model is None
    if cold:
        model = load(Path(cfg["file"]))
    scale = model.scale
    device = "cuda" if cfg["device"] != "cpu" and torch.cuda.is_available() else "cpu"
    if cfg["device"] == "gpu" and device == "cpu":
        raise RuntimeError("CUDA")
    torch.set_num_threads(4)
    model.to(device)
    half = cfg.get("half") and device == "cuda" and model.supports_half
    if half:
        model.half()
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    info = dict(
        arch=model.architecture.id,
        scale=scale,
        device=device,
        cold=cold,
        precision="FP16" if half else "FP32",
    )
    if cfg["inspect"]:
        sample = model(torch.full((1, 3, 64, 64), 0.4, device=device))
        if sample.shape != (1, 3, 64 * scale, 64 * scale) or not torch.isfinite(sample).all():
            raise ValueError("Model output")
    else:
        with Image.open(directory / "src.png") as image:
            a = np.array(image.convert("RGB"))
        h, w = a.shape[:2]
        target = cfg["scale"]
        result = Image.new("RGB", (w * target, h * target))
        free = torch.cuda.mem_get_info()[0] / 2**20 if device == "cuda" else 0
        tile = min(cfg["tile"] or 192, 192 if free > 3800 else 128 if free > 1750 else 64)
        pad = 24
        src = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode="reflect")
        while True:
            try:
                count = math.ceil(h / tile) * math.ceil(w / tile)
                n = 0
                for y in range(0, h, tile):
                    for x in range(0, w, tile):
                        dh, dw = min(tile, h - y), min(tile, w - x)
                        p = src[y : y + dh + pad * 2, x : x + dw + pad * 2].copy()
                        frame = torch.from_numpy(p).to(device).permute(2, 0, 1)[None].float() / 255.0
                        out = model(frame.half() if half else frame)[0].float().permute(1, 2, 0)
                        if not torch.isfinite(out).all():
                            raise ValueError("Non-finite")
                        block = Image.fromarray((out.clamp(0, 1) * 255).round().byte().cpu().numpy())
                        if scale != target:
                            block = block.resize(
                                ((dw + pad * 2) * target, (dh + pad * 2) * target), Image.Resampling.LANCZOS
                            )
                        result.paste(
                            block.crop(
                                (pad * target, pad * target, (pad + dw) * target, (pad + dh) * target)
                            ),
                            (x * target, y * target),
                        )
                        del frame, out
                        n += 1
                        (directory / "progress").write_text(str(n / count))
                break
            except torch.cuda.OutOfMemoryError:
                if tile <= 64:
                    raise
                tile = max(64, tile // 2)
                torch.cuda.empty_cache()
        result.save(directory / "out.png", compress_level=1)
        info.update(
            tile=tile,
            allocated=round(torch.cuda.max_memory_allocated() / 2**20, 1) if device == "cuda" else None,
        )
    temp = directory / "answer.part"
    temp.write_text(json.dumps(info), encoding="utf8")
    temp.replace(directory / "answer.json")
    return model


if __name__ == "__main__":
    if sys.argv[1] == "--serve":
        model = None
        for line in sys.stdin.buffer:
            model = main(Path(line.decode("utf8").strip()), model)
    else:
        main(Path(sys.argv[1]))
