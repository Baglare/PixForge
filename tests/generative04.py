"""SDXL Lightning ile gerçek maske ve kenar üretimi."""

from pathlib import Path
import os
from PIL import Image, ImageDraw, ImageChops
import numpy as np
from pixforge.files import read_image, write_json
from pixforge.catalog import HOME
from pixforge.portable import LocalServer
from pixforge.comfy import workflow
from .gpu_meter import GpuMeter


def main():
    folder = HOME / "lab04"
    im = read_image(HOME / "quality/fantasy.png")
    mask = Image.new("L", im.size)
    ImageDraw.Draw(mask).ellipse((236, 27, 550, 263), fill=255)
    mask.save(folder / "zone.png")
    im.save(folder / "gen-source.png")
    srv = LocalServer()

    def tick(*args):
        pass

    data = {}
    try:
        port = srv.start(Path(os.environ["PIXFORGE_COMFYUI_DIR"]), tick)
        for zone, seed in (("file", 340), ("file", 928), ("expand", 61)):
            p = dict(
                recipe="detail",
                checkpoint="sdxl_lightning_4step.safetensors",
                port=port,
                prompt="Fantastical sky, a radiant sun and vapor trails of white curling clouds, sweeping orange sunset, fantasy gouache illustration of an ancient citadel in the mountains, clean and detailed brushstrokes"
                if zone == "file"
                else "mountain cliffs, green pines, tranquil lake reflecting the golden sunset, gouache landscape, fantasy illustration",
                seed=seed,
                zone=zone,
                guide_fill=True,
                fill_strength=79 if zone == "file" else 74,
                transition=40,
                border=12,
                negative="letters, text, watermark",
                generation_mask=str(folder / "zone.png"),
            )
            with GpuMeter(srv.process.pid) as meter:
                out = workflow(im, p, tick)
            if zone == "file":
                delta = abs(np.array(out).astype(int) - np.array(im))
                assert not delta[np.array(mask) == 0].any() and delta.max() > 5
            else:
                x = (out.width - im.width) // 2
                y = (out.height - im.height) // 2
                assert out.crop((x, y, x + im.width, y + im.height)).tobytes() == im.tobytes()
                assert out.width > im.width and out.getpixel((0, 0))[3] == 255
            out.save(folder / f"gen-{seed}.png")
            data[seed] = dict(
                outside_max=0,
                seconds=meter.elapsed,
                vram=meter.peak,
                seed=seed,
                zone=zone,
                size=out.size,
                prompt=p["prompt"],
                strength=p["fill_strength"],
                transition=p["transition"],
            )
            print(data[seed], flush=True)
            write_json(folder / "gen.json", data)
        assert ImageChops.difference(
            *[Image.open(folder / f"gen-{i}.png").convert("RGB") for i in (340, 928)]
        ).getbbox()
    finally:
        srv.close()


if __name__ == "__main__":
    main()
