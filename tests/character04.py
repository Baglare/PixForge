from pixforge.pipeline import Pipeline, PROFILES
from pixforge.catalog import HOME
from pixforge.files import write_json, read_image
from pixforge.projects import stamp
from pixforge.regions import layer_mask
from tests.gpu_meter import GpuMeter
import numpy as np
from PIL import Image

D = HOME / "lab04"


def main():
    pipe = Pipeline()
    chain = next(v for k, v in PROFILES.items() if k.startswith("Fantastik ·"))
    source = im = read_image(D / "character.png")
    rows = []
    for i, p in enumerate(chain):
        mask = layer_mask(im, p, pipe.engine)
        mask.save(D / f"coverage-{i}.png")
        with GpuMeter() as m:
            out = pipe.run(im, [p])
        diff = np.max(abs(np.float32(out) - np.float32(im)), axis=-1)
        changed = int((diff > 0).sum())
        outside = int(diff[np.array(mask) == 0].max())
        assert changed > 0 and outside == 0
        out.save(D / f"role-{i}.png")
        rows.append(
            dict(changed=changed, outside=outside, seconds=m.elapsed, ram=m.ram, vram=m.peak, step=stamp(p))
        )
        print(changed, outside, m.elapsed)
        im = out
    face = np.array(Image.open(D / "character-ai_face.png")) >= 128
    eyes = np.array(Image.open(D / "character-ai_eyes.png")) >= 128
    delta = np.max(abs(np.float32(im) - np.float32(source)), axis=-1)
    write_json(
        D / "character.json",
        dict(
            layers=rows,
            face=int(delta[face].max()),
            eyes=int(delta[eyes].max()),
            face_n=int(face.sum()),
            eyes_n=int(eyes.sum()),
        ),
    )
    assert not delta[face | eyes].any()


if __name__ == "__main__":
    main()
