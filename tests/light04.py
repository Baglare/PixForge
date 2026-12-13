from pixforge.pipeline import Pipeline
from pixforge.files import read_image, write_json
from pixforge.catalog import HOME
from tests.gpu_meter import GpuMeter
import numpy as np
from PIL import Image

D = HOME / "lab04"
im = read_image(HOME / "lab03/character.png")
pipe = Pipeline()
records = []
for angle in (175, 5, 315):
    p = dict(
        op="light",
        mode="pixl",
        azimuth=angle,
        strength=65,
        warm=40 if angle == 175 else -32,
        ambient=32,
        distance=75,
        softness=46,
        intensity=125,
    )
    if angle == 315:
        p.update(layer_file=str(D / "character-ai_eyes.png"))
    with GpuMeter() as m:
        out = pipe.run(im, [p])
    out.save(D / f"light-{angle}.png")
    err = np.abs(np.float32(out) - np.float32(im))
    outside = int(err[np.array(Image.open(p["layer_file"])) == 0].max()) if angle == 315 else None
    assert err.max() > 1 and outside in (None, 0) and err[:, :, 3].max() == 0
    records.append(
        dict(
            angle=angle,
            ram=m.ram,
            seconds=m.elapsed,
            average=float(err.mean()),
            outside=outside,
            settings={k: v for k, v in p.items() if k != "layer_file"},
        )
    )
    print(records[-1], flush=True)
    write_json(D / "lighting.json", records)
