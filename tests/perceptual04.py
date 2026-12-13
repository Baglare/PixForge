"""LPIPS SqueezeNet v0.1, ayrı Torch ortamında test amaçlıdır."""

from pathlib import Path
import json
import os
import sys
import hashlib
from PIL import Image
import numpy as np
import torch

d = Path(__file__).resolve().parents[1] / ".local" / "lab03"
sys.path.insert(0, str(d / "lib"))
os.environ["TORCH_HOME"] = str(d / "torch")
import lpips


def main():
    # The two public weight files are checked before loading.
    path = d / "squeezenet1_1-b8a52dc0.pth"
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "b8a52dc049b60e4b6ab68ad0df457362afab8b6304b2febdc1650a5dab4d7e7b"
    )
    calibration = d / "squeeze.pth"
    assert (
        hashlib.sha256(calibration.read_bytes()).hexdigest()
        == "4a5350f23600cb79923ce65bb07cbf57dca461329894153e05a1346bd531cf76"
    )
    target = d / "torch/hub/checkpoints" / path.name
    target.parent.mkdir(exist_ok=True, parents=True)
    target.write_bytes(path.read_bytes())
    model = lpips.LPIPS(net="squeeze", version="0.1", model_path=str(calibration), verbose=False).eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    def tensor(p):
        with Image.open(p) as im:
            base = Image.new("RGB", im.size, "#293240")
            base.paste(im, mask=im.getchannel("A"))
            return torch.from_numpy(np.array(base)).float().permute(2, 0, 1)[None].to(device) / 127.5 - 1

    folder = d.parent / "lab04"
    data = json.loads((folder / "matrix.json").read_text())
    with torch.inference_mode():
        for row in data:
            a = tensor(folder / (row["key"][:-1] + "-ref.png"))
            b = tensor(folder / (row["key"] + "-" + row["model"] + ".png"))
            row["lpips"] = round(float(model(a, b).item()), 5)
    print("LPIPS", device, len(data))
    (folder / "scores.json").write_text(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
